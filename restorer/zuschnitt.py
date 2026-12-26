"""Weisse Raender ausblenden und fehlende Inhaltsverzeichnisse ergaenzen: setzt je Seite den sichtbaren Ausschnitt (CropBox)
und je gefundenem Lied ein Lesezeichen, haengt beides nur an die Datei an.
Die Originalbytes bleiben vorn unveraendert stehen; zuruecknehmen = Anhang abschneiden. Nichts wird geloescht."""
import ctypes
import hashlib
import io
import os
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pypdf
import pypdfium2 as pdfium
from pypdf.generic import FloatObject, NameObject, RectangleObject

import auswahl as A
import abgleich
import db
from sprache import T
import kennung
import konfig as K
import leerlauf
import lieder

sys.path.append(str(Path(__file__).parent / "aufbereitung"))
import buch  # noqa: E402

RAND = .011            # Rest-Rand als Anteil der Inhaltsbreite, rund 2 mm
LOHNT = 1.03           # so viel groesser muss die Seite auf dem Tablet mindestens werden
TABLET = .72           # Breite : Hoehe
_MASSE = {}            # sha1 -> schon gemessene Seiten: ein dicker Band braucht viele Minuten und wird dabei unterbrochen


def inhalt(g, dpi):
    """Graubild -> (x0,y0,x1,y1) in Anteilen, None = nicht beschneiden (leere Seite, Umschlag, Bildseite).
    Seitenzahlen, Fusszeilen und Bleistift sind Inhalt, Scanschatten, schwarze Raender und Heftloecher nicht."""
    H, W = g.shape
    if buch.umschlag(cv2.resize(g, None, fx=100 / dpi, fy=100 / dpi, interpolation=cv2.INTER_AREA), 100 / 25.4):
        return None                                                     # helle Schrift und Farbflaechen sind auch Druck
    r = buch.reinigen(g.copy(), dpi)[0]
    mm = dpi / 25.4
    grund = cv2.GaussianBlur(cv2.dilate(cv2.medianBlur(r, 3), np.ones((int(6 * mm) | 1,) * 2, np.uint8)), (0, 0), 2 * mm)
    m = (r < np.maximum(grund, 120) * .84).astype(np.uint8)
    # Zeichen zu Woertern verbinden: ein einzelner Punkt ist Schmutz, eine Punktreihe nicht
    n, l, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((max(3, int(1.2 * mm)),) * 2, np.uint8)))
    menge = np.bincount(l[m > 0], minlength=n)
    x, y, w, h = st[:, 0], st[:, 1], st[:, 2], st[:, 3]
    gut = (np.maximum(w, h) >= 1.3 * mm) & (menge >= .5 * mm * mm)
    # Text direkt an der Blattkante (Verlag, Lizenzvermerk): entlang der Zeile wechseln Tinte und Papier staendig, ein Schatten haengt zusammen
    text = np.zeros(n, bool)
    for i in np.flatnonzero(gut & (np.maximum(w, h) > 8 * mm) & (np.minimum(w, h) < 7 * mm) & ((x <= 2) | (y <= 2) | (x + w >= W - 2) | (y + h >= H - 2))):
        z = (r[y[i]:y[i] + h[i], x[i]:x[i] + w[i]] < 150) & (l[y[i]:y[i] + h[i], x[i]:x[i] + w[i]] == i)
        z = z if w[i] >= h[i] else z.T
        wechsel = np.sort(((z[:, 1:] > z[:, :-1]).sum(1)))[::-1]
        text[i] = len(wechsel) >= 4 and wechsel[3] >= max(5, max(w[i], h[i]) / (3.5 * mm)) and z.mean() < .45
    # Schatten und Blattkanten: liegen flach am Bildrand und laufen lang an ihm entlang. Angeschnittener Text tut das nicht
    for ab, tief, lang in ((x, w, h), (W - x - w, w, h), (y, h, w), (H - y - h, h, w)):
        gut &= ~((ab <= 2) & (tief < 7 * mm) & (lang > np.maximum(12 * mm, 3 * tief)) & ~text)
        gut &= ~((ab + tief < 6 * mm) & (tief < 1.5 * mm) & (lang > 25 * mm) & ~text)
    gut[0] = False
    if not gut.any():
        return None
    return x[gut].min() / W, y[gut].min() / H, (x + w)[gut].max() / W, (y + h)[gut].max() / H


def drucktext(s):
    """-> Kasten (Anteile der angezeigten Seite) um alles, was das PDF selbst als Text ausweist, oder None.
    Blass gedruckte Vermerke digital gesetzter Noten findet das Bild nicht sicher."""
    t, gross, r = s.get_textpage(), 10000, []
    try:
        x, y = ctypes.c_int(), ctypes.c_int()
        for i in range(t.count_rects()):
            l, u, rechts, o = t.get_rect(i)
            e = []
            for px, py in ((l, u), (rechts, o)):                        # beachtet Drehung und CropBox
                pdfium.raw.FPDF_PageToDevice(s.raw, 0, 0, gross, gross, 0, px, py, x, y)
                e.append((x.value / gross, y.value / gross))
            x0, x1 = sorted(q[0] for q in e)
            y0, y1 = sorted(q[1] for q in e)
            if x1 > 0 and y1 > 0 and x0 < 1 and y0 < 1:                 # Text ausserhalb des Blatts sieht ohnehin niemand
                r.append((max(x0, 0), max(y0, 0), min(x1, 1), min(y1, 1)))
    finally:
        t.close()
    return (min(k[0] for k in r), min(k[1] for k in r), max(k[2] for k in r), max(k[3] for k in r)) if r else None


def _passt(w, h):
    return min(TABLET / w, 1 / h)


def plan(kaesten, groessen):
    """Inhaltskaesten (Anteile) und sichtbare Seitengroessen (pt) -> (Ausschnitte in Anteilen, Vergroesserung).
    Seiten eines Stuecks bekommen denselben Ausschnitt-Umfang, damit sie beim Blaettern gleich gross bleiben."""
    n = len(kaesten)
    G = np.array(groessen, float)
    aus = [None] * n
    voll = [i for i in range(n) if kaesten[i]]
    if not voll:
        return aus, 1.
    B = {}
    for i in voll:
        x0, y0, x1, y1 = kaesten[i]
        q = RAND * max((x1 - x0) * G[i, 0], .4 * G[i, 0])
        B[i] = [x0 * G[i, 0] - q, y0 * G[i, 1] - q, x1 * G[i, 0] + q, y1 * G[i, 1] + q]
    # die haeufigste Seitengroesse; der Median liegt bei zwei verschiedenen Seiten zwischen beiden
    gruppe = max(([i for i in voll if (abs(G[i] / G[m] - 1) < .04).all()] for m in voll), key=len)
    br, ho = (np.array([B[i][k + 2] - B[i][k] for i in gruppe]) for k in (0, 1))
    # Ausreisser (Titelblatt, Randnotiz) sollen nicht alle anderen klein machen
    W, H = (max(v[v <= np.median(v) * 1.07]) for v in (br, np.append(ho, np.percentile(ho, 75))))
    gewinn = []
    for i in voll:
        b, (sw, sh) = B[i], G[i]
        w, h = b[2] - b[0], b[3] - b[1]
        if i in gruppe:
            w, h = max(w, W), max(h, H)
        w, h = min(w, sw), min(h, sh)
        x = min(max((b[0] + b[2]) / 2 - w / 2, 0), sw - w)
        y = min(max(b[1], 0), sh - h)
        aus[i] = (x / sw, y / sh, (x + w) / sw, (y + h) / sh)
        gewinn.append(_passt(w, h) / _passt(sw, sh))
    return aus, float(np.median(gewinn))


def _recht(seite, a):
    """Ausschnitt der angezeigten Seite -> PDF-Koordinaten (Drehung beachten)"""
    m, c = seite.mediabox, seite.cropbox
    L, U = max(float(m.left), float(c.left)), max(float(m.bottom), float(c.bottom))
    R, O = min(float(m.right), float(c.right)), min(float(m.top), float(c.top))
    w, h, (u0, v0, u1, v1) = R - L, O - U, a
    d = (seite.rotation or 0) % 360
    return {0: (L + u0 * w, O - v1 * h, L + u1 * w, O - v0 * h), 90: (L + v0 * w, U + u0 * h, L + v1 * w, U + u1 * h),
            180: (R - u1 * w, U + v0 * h, R - u0 * w, U + v1 * h), 270: (R - v1 * w, O - u1 * h, R - v0 * w, O - u0 * h)}[d]


def messen(roh, dpi=100, pruefe=lambda: None, masse=None):
    """-> (Ausschnitte, Vergroesserung); masse: (Kasten, Groesse) der schon gemessenen Seiten, wird fortgeschrieben"""
    masse = [] if masse is None else masse
    d = pdfium.PdfDocument(roh)
    try:
        for i in range(len(masse), len(d)):
            pruefe()
            s = d[i]
            w, h = s.get_size()
            f = dpi * 11.69 / max(w, h)                                 # Scans haben oft falsche Seitenmasse: als A4 rechnen
            g = s.render(scale=f, grayscale=True).to_numpy()
            k = inhalt(g.reshape(g.shape[0], g.shape[1]).copy(), dpi)
            if k and (z := drucktext(s)):
                k = (*map(min, k[:2], z[:2]), *map(max, k[2:], z[2:]))
            masse.append((k, (w, h)))
    finally:
        d.close()
    return plan(*map(list, zip(*masse))) if masse else ([], 1.)


def verzeichnis(c, s, pfad):
    """-> [(Titel, Seite ab 1)] fuer Dateien mit mehreren Liedern ohne brauchbares Inhaltsverzeichnis"""
    r = [(" ".join(t.split()), n) for t, n in c.execute("SELECT titel,seite FROM lied WHERE stueck=? ORDER BY seite,zeile", (s["id"],))]
    return r if len(r) >= 2 and not lieder.lesezeichen(pfad, s["seiten"]) else []


def anhaengen(roh, aus, liste=()):
    """-> neue Datei: Originalbytes + Anhang mit Ausschnitten und Lesezeichen; ValueError, wenn etwas nicht stimmt"""
    w = pypdf.PdfWriter(io.BytesIO(roh), incremental=True)
    if len(w.pages) != len(aus):
        raise ValueError("Seitenzahl uneins")
    for s, a in zip(w.pages, aus):
        if a:
            s[NameObject("/CropBox")] = RectangleObject(tuple(FloatObject(round(z, 2)) for z in _recht(s, a)))
    if liste:
        # gibt es schon Lesezeichen (z. B. Namen der Scans), kommen die Lieder als eigene Gruppe dazu
        alt = pypdf.PdfReader(io.BytesIO(roh)).outline
        gruppe = w.add_outline_item(T("Song list"), liste[0][1] - 1, fit=pypdf.generic.Fit.fit()) if alt else None
        for t, n in liste:
            w.add_outline_item(t, n - 1, parent=gruppe, fit=pypdf.generic.Fit.fit())
        w.page_mode = "/UseOutlines"
    b = io.BytesIO()
    w.write(b)
    neu = b.getvalue()
    pruefen(roh, neu, aus, liste)
    return neu


def _marken(d):
    return [((x.get_title() or "").strip(), x.get_dest().get_index() + 1 if x.get_dest() and x.get_dest().get_index() is not None else None) for x in d.get_toc()]


def pruefen(roh, neu, aus, liste=()):
    if neu[:len(roh)] != roh:
        raise ValueError("Original waere veraendert")
    a, b = pdfium.PdfDocument(roh), pdfium.PdfDocument(neu)
    try:
        if len(a) != len(b):
            raise ValueError("Seitenzahl geaendert")
        if liste:
            v, n = _marken(a), _marken(b)
            if n[:len(v)] != v or n[len(v) + bool(v):] != list(liste):
                raise ValueError("Inhaltsverzeichnis nicht lesbar")
        for i, k in enumerate(aus):
            (w, h), (x, y) = a[i].get_size(), b[i].get_size()
            k = k or (0, 0, 1, 1)
            if abs((k[2] - k[0]) * w - x) > 1.5 or abs((k[3] - k[1]) * h - y) > 1.5:
                raise ValueError(f"Ausschnitt Seite {i + 1} falsch")
        for i in {0, len(a) // 2, len(a) - 1}:                          # gleiches Bild wie der Ausschnitt des Originals?
            g, n = (np.squeeze(z[i].render(scale=1, grayscale=True).to_numpy()) for z in (a, b))
            k = aus[i] or (0, 0, 1, 1)
            H, W = g.shape
            t = g[int(round(k[1] * H)):, int(round(k[0] * W)):][:n.shape[0], :n.shape[1]]
            n = n[:t.shape[0], :t.shape[1]]
            t, n = (cv2.GaussianBlur(z, (0, 0), 2).astype(float) for z in (t, n))
            if np.abs(t - n).mean() > 6:
                raise ValueError(f"Bild Seite {i + 1} weicht ab")
    finally:
        a.close()
        b.close()


# ---------- Dateien im Bestand ----------
TAG_BYTES = 1_500_000_000      # so viel darf die Nextcloud je Tag neu abgleichen


def _jetzt_vorschau_weg(sid):
    for p in K.VORSCHAU.glob(f"{sid}_*.jpg"):
        p.unlink(missing_ok=True)


def _db_nachfuehren(c, sid, pfad, alt, neu, groesse, mtime):
    """Der Inhalt ist gleich geblieben: Lesungen, Befunde und Vergleiche gelten weiter"""
    kennung.merken(c, alt, sid, "vor dem Beschneiden oder Aufbereiten")
    c.execute("UPDATE datei SET sha1=?,groesse=?,mtime=? WHERE pfad=?", (neu, groesse, mtime, pfad))
    c.execute("UPDATE stueck SET sha1=?,groesse=? WHERE id=?", (neu, groesse, sid))
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='auf_lauf'").fetchone():
        c.execute("UPDATE auf_lauf SET sha1=? WHERE stueck=? AND sha1=?", (neu, sid, alt))
    c.execute("UPDATE befund SET sha1=replace(sha1,?,?) WHERE stueck=?", (alt, neu, sid))
    c.execute("UPDATE komplett SET sha=replace(sha,?,?) WHERE paar IN(SELECT id FROM paar WHERE a=? OR b=?)", (alt, neu, sid, sid))


def _merke(c, sid, text, gewinn=None, sha_alt=None, groesse_alt=None, sha_neu=None, bytes_=0):
    c.execute("INSERT OR REPLACE INTO zuschnitt VALUES(?,?,?,?,?,?,?,?)", (sid, sha_alt, groesse_alt, sha_neu, gewinn, text, bytes_, time.time()))


def abgleich_laeuft():
    """Laeuft der Nextcloud-Client? Sonst sammeln sich Tausende Aenderungen an, die spaeter auf einmal hochgehen"""
    if not K.NEXTCLOUD:                                                 # Test oder Ordner ohne Nextcloud
        return True
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq nextcloud.exe", "/NH", "/FO", "CSV"], capture_output=True, creationflags=0x08000000, timeout=30)
    except subprocess.TimeoutExpired:                                   # PC voll ausgelastet: spaeter wieder fragen
        return False
    return b"nextcloud.exe" in r.stdout.lower()


def naechstes(c):
    """naechstes Stueck, dessen Raender noch nicht geprueft sind; erst wenn es gelesen ist und kein Duplikat mehr ansteht"""
    if not (db.hole(c, "raender_ausblenden", False) or db.hole(c, "inhaltsverzeichnis", False)) or not abgleich_laeuft():
        return None
    if (c.execute("SELECT sum(bytes) FROM zuschnitt WHERE am>?", (time.time() - 86400,)).fetchone()[0] or 0) > TAG_BYTES:
        return None
    # laengere Dateien erst, wenn ihre Lieder gesucht sind: dann kommt das Inhaltsverzeichnis gleich mit
    return abgleich.erstes(c, c.execute(f"""SELECT s.* {A.RAENDER_VON}
        WHERE {A.RAENDER_ART} AND s.status IN('gelesen','keine_noten') AND z.stueck IS NULL
        AND {A.RAENDER_LIEDER_DA}
        AND {A.OHNE_OFFENES_DUPLIKAT} AND {A.FREI('raender', 's.id')}
        AND coalesce(s.groesse,0)*9<?                                -- gemessen: Lesen und Anhaengen brauchen das 5- bis 9-fache der Dateigroesse
        ORDER BY s.sammelband, s.id LIMIT 20""", (max(300, leerlauf.ram_frei_mb() - 800) * 1e6,)).fetchall())


def ausblenden(c, s, pruefe=lambda: None):
    """ein Stueck bearbeiten -> Text; die Datei waechst nur am Ende"""
    sid = s["id"]
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchone()
    p = K.NOTEN / d["pfad"]
    roh = p.read_bytes()
    alt = hashlib.sha1(roh).hexdigest()
    if alt != d["sha1"]:
        return "gerade geändert, erst nach der nächsten Inventur"     # nicht merken: kommt wieder dran
    try:
        aus, gewinn = messen(roh, pruefe=pruefe, masse=_MASSE.setdefault(alt, [])) if db.hole(c, "raender_ausblenden", False) else ([None] * s["seiten"], 1.)
        raender = gewinn >= LOHNT
        liste = verzeichnis(c, s, p) if db.hole(c, "inhaltsverzeichnis", False) else []
        if not raender and not liste:
            _MASSE.pop(alt, None)
            _merke(c, sid, "Ränder sind schon schmal", gewinn)
            c.commit()
            return "Ränder sind schon schmal"
        neu = anhaengen(roh, aus if raender else [None] * len(aus), liste)
        _MASSE.pop(alt, None)
    except MemoryError:                                                 # nicht merken: kommt wieder dran, wenn mehr frei ist
        db.setze(c, "raender_sperre", time.time() + 1800)
        c.commit()
        return "zu wenig freier Arbeitsspeicher, später noch einmal"
    except (NotImplementedError, pypdf.errors.PyPdfError, pypdf.errors.DependencyError, pdfium.PdfiumError, ValueError, KeyError, TypeError, AttributeError, RecursionError, IndexError, ArithmeticError) as e:
        t = "Datei ist geschützt" if "ncrypt" in str(e) or "AES" in str(e) else f"unverändert gelassen: {type(e).__name__} {e}"[:200]
        _merke(c, sid, t)
        c.commit()
        return t
    st = p.stat()
    sha_neu = hashlib.sha1(neu).hexdigest()
    # erst merken, dann schreiben: nach einem Absturz laesst sich die Datei auf groesse_alt kuerzen
    _merke(c, sid, "schreibt", gewinn, alt, len(roh), sha_neu, len(neu))
    c.commit()
    try:
        with open(p, "r+b") as f:
            f.seek(0, os.SEEK_END)
            if f.tell() != len(roh):
                raise OSError("Datei wurde inzwischen geändert")
            f.write(neu[len(roh):])
            f.flush()
            os.fsync(f.fileno())
        if hashlib.sha1(p.read_bytes()).hexdigest() != sha_neu:
            raise OSError("Kontrolle nach dem Schreiben fehlgeschlagen")
    except OSError as e:
        _kuerzen(p, len(roh), alt, st.st_mtime)
        c.execute("DELETE FROM zuschnitt WHERE stueck=?", (sid,))
        c.commit()
        db.setze(c, "raender_sperre", time.time() + 600)
        return f"nicht möglich, Datei ist wie vorher: {e}"
    os.utime(p, (st.st_atime, st.st_mtime + 2))                         # Datum bleibt, Abgleich merkt die Aenderung trotzdem
    n = p.stat()
    _db_nachfuehren(c, sid, d["pfad"], alt, sha_neu, n.st_size, n.st_mtime)
    c.execute("UPDATE zuschnitt SET text=? WHERE stueck=?", (" + ".join(["ausgeblendet"] * raender + ["Inhaltsverzeichnis"] * bool(liste)), sid))
    c.commit()
    _jetzt_vorschau_weg(sid)
    if liste:
        db.ereignis(c, "lieder", T("{title}: table of contents with {n} entries added", title=s["titel"], n=len(liste)))
        c.commit()
    return ", ".join([f"{(gewinn - 1) * 100:.0f} % größer auf dem Tablet"] * raender + [f"Inhaltsverzeichnis mit {len(liste)} Einträgen"] * bool(liste))


def _kuerzen(p, groesse, sha, mtime):
    """Anhang abschneiden, aber nur, wenn davor wirklich das Original steht"""
    with open(p, "r+b") as f:
        if hashlib.sha1(f.read(groesse)).hexdigest() != sha:
            return False
        f.truncate(groesse)
    os.utime(p, (mtime, mtime))
    return True


def aufraeumen(c):
    """nach einem Absturz mitten im Schreiben: halbe Anhaenge entfernen"""
    for z in c.execute("SELECT * FROM zuschnitt WHERE text='schreibt'").fetchall():
        d = c.execute("SELECT * FROM datei WHERE stueck=?", (z["stueck"],)).fetchone()
        if d and (K.NOTEN / d["pfad"]).is_file():
            _kuerzen(K.NOTEN / d["pfad"], z["groesse_alt"], z["sha_alt"], d["mtime"])
        c.execute("DELETE FROM zuschnitt WHERE stueck=?", (z["stueck"],))
        c.commit()


def zurueck(c, sid):
    """Raender wieder zeigen und ergaenztes Inhaltsverzeichnis entfernen: die Datei ist danach bytegenau das Original"""
    z = c.execute("SELECT * FROM zuschnitt WHERE stueck=? AND sha_neu IS NOT NULL AND text<>'schreibt'", (sid,)).fetchone()
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchone()
    if not z or not d:
        raise ValueError(T("This file was not changed."))
    p = K.NOTEN / d["pfad"]
    m = p.stat().st_mtime + 2
    if hashlib.sha1(p.read_bytes()).hexdigest() != z["sha_neu"] or not _kuerzen(p, z["groesse_alt"], z["sha_alt"], m):
        raise ValueError(T("The file has been changed otherwise in the meantime."))
    _db_nachfuehren(c, sid, d["pfad"], z["sha_neu"], z["sha_alt"], z["groesse_alt"], p.stat().st_mtime)
    c.execute("UPDATE zuschnitt SET text='zurückgenommen',sha_neu=NULL WHERE stueck=?", (sid,))
    c.commit()
    _jetzt_vorschau_weg(sid)


if __name__ == "__main__":                                             # zuschnitt.py zurueck <Stuecknummer>... | alle
    if len(sys.argv) < 3 or sys.argv[1] != "zurueck":
        sys.exit(T("Usage: zuschnitt.py zurueck <piece number> [...] or: zuschnitt.py zurueck alle"))
    c = db.verbinden()
    if sys.argv[2] == "alle":
        db.setze(c, "raender_ausblenden", False)
        db.setze(c, "inhaltsverzeichnis", False)
        c.commit()
        ids = [r[0] for r in c.execute("SELECT stueck FROM zuschnitt WHERE sha_neu IS NOT NULL AND text<>'schreibt'")]
    else:
        ids = map(int, sys.argv[2:])
    for i in ids:
        try:
            zurueck(c, i)
            print(i, T("undone"))
        except (ValueError, OSError) as e:
            print(i, e)
