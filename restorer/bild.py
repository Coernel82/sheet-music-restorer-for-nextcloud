"""Seiten rendern (nur lesend im Noten-Ordner), Bildvergleich, zusaetzliche Tinte, Vorschaubilder."""
import time

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image

import db
import konfig as K

Image.MAX_IMAGE_PIXELS = 400_000_000
A4 = (2480, 3508)


def bildseiten(dateien):
    """Bildserie: Liste (pfad, frame) ueber alle Dateien"""
    r = []
    for p in dateien:
        with Image.open(p) as im:
            r += [(p, f) for f in range(getattr(im, "n_frames", 1) if p.suffix.lower() in (".tif", ".tiff", ".xif") else 1)]
    return r


def dateien(c, stueck):
    return [K.NOTEN / r[0] for r in c.execute("SELECT pfad FROM datei WHERE stueck=? ORDER BY nr, pfad", (stueck,))]


def drehung(pfade, nr):
    """Grad gegen den Uhrzeiger bis die Seite richtig steht (nur sicher erkannt); je Seite einmal gerechnet und gemerkt"""
    import sqlite3
    import kopfstand
    k = (str(pfade[0]), max(p.stat().st_mtime_ns for p in pfade), nr)
    c = sqlite3.connect(K.DB.parent / "drehung.db", timeout=30)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS drehung(pfad TEXT, stand INTEGER, nr INTEGER, grad INTEGER, PRIMARY KEY(pfad, stand, nr))")
        r = c.execute("SELECT grad FROM drehung WHERE pfad=? AND stand=? AND nr=?", k).fetchone()
        if r:
            return r[0]
        grad, sicher = kopfstand.drehung(_rendern(pfade, nr, 1240, 1754), 150)
        grad = grad if sicher >= kopfstand.SICHER else 0
        with c:
            c.execute("INSERT OR REPLACE INTO drehung VALUES(?,?,?,?)", (*k, grad))
        return grad
    finally:
        c.close()


def rendern(pfade, nr, breite=A4[0], hoehe=A4[1]):
    """wie _rendern, aber richtig herum"""
    grad = drehung(pfade, nr)
    a = _rendern(pfade, nr, hoehe, breite) if grad % 180 else _rendern(pfade, nr, breite, hoehe)
    return np.ascontiguousarray(np.rot90(a, grad // 90))


def _rendern(pfade, nr, breite, hoehe):
    """Seite nr (ab 1) als graues numpy-Bild, eingepasst in breite x hoehe"""
    if pfade[0].suffix.lower() == ".pdf":
        d = pdfium.PdfDocument(pfade[0])
        try:
            s = d[nr - 1]
            w, h = s.get_size()
            return np.array(s.render(scale=min(breite / w, hoehe / h), grayscale=True).to_pil().convert("L"))
        finally:
            d.close()
    p, f = bildseiten(pfade)[nr - 1]
    with Image.open(p) as im:
        im.seek(f)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            g = Image.new("RGBA", im.size, "white")
            im = Image.alpha_composite(g, im)
        a = np.array(im.convert("L"))
    z = min(breite / a.shape[1], hoehe / a.shape[0])
    return cv2.resize(a, None, fx=z, fy=z, interpolation=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC)


def ohne_rand(pfade, nr, g):
    """breite weisse Raender (deutlich mehr als auf A4 ueblich) abschneiden und den Inhalt groesser rendern, damit die Notenerkennung mehr sieht"""
    m = cv2.morphologyEx(tinte(g), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    st = st[1:][st[1:, 4] >= 150]
    if not len(st):
        return g
    H, W = g.shape
    x0, y0, x1, y1 = st[:, 0].min(), st[:, 1].min(), (st[:, 0] + st[:, 2]).max(), (st[:, 1] + st[:, 3]).max()
    if (x1 - x0) > .74 * W or min(x0, W - x1) < .11 * W:
        return g
    r = int(.05 * W)
    x0, y0, x1, y1 = max(0, x0 - r), max(0, y0 - r), min(W, x1 + r), min(H, y1 + r)
    z = min(A4[0] / (x1 - x0), A4[1] / (y1 - y0), 2.)
    gross = rendern(pfade, nr, W * z, H * z)
    f = gross.shape[1] / W
    return gross[int(y0 * f):int(y1 * f), int(x0 * f):int(x1 * f)].copy()


def schreiben(pfad, bild):
    """cv2.imwrite kann unter Windows keine Umlaute im Pfad"""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    ok, puffer = cv2.imencode(pfad.suffix, bild)
    tmp = pfad.with_name(pfad.name + ".neu")
    tmp.write_bytes(puffer.tobytes())
    for versuch in range(20):                       # Virenscanner und Vorschau halten eine Datei kurz fest
        try:
            tmp.replace(pfad)
            break
        except PermissionError:
            if versuch == 19:
                raise
            time.sleep(.1)
    return pfad


def tinte(g):
    """Schwarz-Maske, robust gegen grauen Hintergrund"""
    hell = cv2.GaussianBlur(g, (0, 0), 25)
    return (g.astype(int) < hell.astype(int) - 40).astype(np.uint8)


def signatur(g):
    """kleines, auf den bedruckten Bereich beschnittenes Bild fuer den Bildvergleich"""
    m = tinte(cv2.resize(g, (620, 877), interpolation=cv2.INTER_AREA))
    ys, xs = np.nonzero(m)
    if len(xs) < 300:
        return None
    x0, x1 = np.percentile(xs, (0.5, 99.5)).astype(int)
    y0, y1 = np.percentile(ys, (0.5, 99.5)).astype(int)
    a = cv2.resize(m[y0:y1 + 1, x0:x1 + 1].astype(np.float32) * 255, (96, 136), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(a, (0, 0), 1.0).clip(0, 255).astype(np.uint8).tobytes()


def bildnaehe(a, b):
    if not a or not b:
        return None
    x, y = (np.frombuffer(v, np.uint8).astype(np.float32) for v in (a, b))
    x, y = x - x.mean(), y - y.mean()
    return float((x * y).sum() / (np.sqrt((x * x).sum() * (y * y).sum()) + 1e-6))


def ausrichten(a, b):
    """b passgenau auf a legen; None, wenn es nicht dieselbe Druckvorlage ist"""
    orb = cv2.ORB_create(6000)
    ka, da = orb.detectAndCompute(a, None)
    kb, dbb = orb.detectAndCompute(b, None)
    if da is None or dbb is None:
        return None
    paare = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(dbb, da)
    if len(paare) < 40:
        return None
    paare = sorted(paare, key=lambda m: m.distance)[:2500]
    H, inl = cv2.findHomography(np.float32([kb[m.queryIdx].pt for m in paare]),
                                np.float32([ka[m.trainIdx].pt for m in paare]), cv2.RANSAC, 4.0)
    if H is None or inl.sum() < 60:
        return None
    if not 0.3 < abs(np.linalg.det(H[:2, :2])) < 3.3:                # breite weisse Raender: gleiche Noten, andere Groesse
        return None
    return cv2.warpPerspective(b, H, (a.shape[1], a.shape[0]), borderValue=255)


def mehrtinte(a, b):
    """-> (nur_a, nur_b, deckung, maske_a, maske_b, b_ausgerichtet) oder None.
    nur_*: zusaetzliche Tinte in % der gemeinsamen Tinte, nur zusammenhaengende Flecken ab Strichgroesse"""
    b2 = ausrichten(a, b)
    if b2 is None:
        return None
    ma, mb = tinte(a), tinte(b2)
    r = max(4, a.shape[1] // 250)
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    da, dbb = cv2.dilate(ma, kern), cv2.dilate(mb, kern)
    ges = max(1, int(ma.sum() + mb.sum()) // 2)
    deck = float(((ma & dbb).sum() + (mb & da).sum()) / max(1, ma.sum() + mb.sum()))
    rand = np.zeros_like(ma)
    hh, ww = ma.shape
    rand[int(hh * .03):int(hh * .97), int(ww * .03):int(ww * .97)] = 1

    zeile = cv2.blur((ma | mb).mean(1).reshape(-1, 1).astype(np.float32), (1, 3)).ravel()

    def linienstueck(x, y, w, h, _):                                 # in schwachen Scans fehlen Stuecke der Notenlinien, das ist keine Eintragung
        return h <= ww / 170 and w >= 2 * h and zeile[max(0, y - 2):y + h + 2].max() > .22

    def flecken(m):
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((3, 3), np.uint8)), connectivity=8)
        gut = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= (r * r * 2) and not linienstueck(*st[i])]
        return (np.isin(lab, gut) & (m > 0)).astype(np.uint8)
    na, nb = flecken(ma & (1 - dbb) & rand), flecken(mb & (1 - da) & rand)
    return 100 * na.sum() / ges, 100 * nb.sum() / ges, deck, na, nb, b2


def vorschau(c, stueck, nr, breite):
    breite = max(100, min(int(breite), 2000))
    r = c.execute("SELECT signatur FROM stueck WHERE id=?", (stueck,)).fetchone()
    if r is None:
        raise ValueError("Stück nicht gefunden")
    ziel = K.VORSCHAU / f"{stueck}_{(r[0] or '')[:10]}_{int(nr)}_{breite}.jpg"
    return ziel if ziel.exists() else schreiben(ziel, rendern(dateien(c, stueck), int(nr), breite, breite * 2))


def unterschied(c, paar, nr):
    p = c.execute("SELECT a,b FROM paar WHERE id=?", (paar,)).fetchone()
    if p is None:
        raise ValueError("Paar nicht gefunden")
    nr_b = next((y for x, y in db.seitenpaare(c, *p) if x == int(nr)), None)
    if nr_b is None:
        raise ValueError("Die andere Fassung hat diese Seite nicht.")
    ziel = K.VORSCHAU / f"unterschied_{paar}_{int(nr)}_{nr_b}.png"
    if ziel.exists():
        return ziel
    a, b = (rendern(dateien(c, x), y, 1240, 1754) for x, y in zip(p, (int(nr), nr_b)))
    m = mehrtinte(a, b)
    if m is None:
        raise ValueError("Die beiden Seiten lassen sich nicht übereinanderlegen (andere Druckvorlage).")
    _, _, _, na, nb, _ = m
    grau = np.where(tinte(a) > 0, 150, 255).astype(np.uint8)
    bild = cv2.cvtColor(grau, cv2.COLOR_GRAY2BGR)
    dick = np.ones((3, 3), np.uint8)
    bild[cv2.dilate(na, dick) > 0] = (40, 40, 220)
    bild[cv2.dilate(nb, dick) > 0] = (220, 90, 20)
    return schreiben(ziel, bild)
