"""Bildstuecke (jpg, tif, gif ...) fuer die Aufbereitung: verhalten sich wie ein PDF-Dokument (len, [n], get_size, render), damit die Kette ab der Vorstufe
nichts Neues lernen muss. Sicher kopfstehende oder quer liegende Seiten werden gedreht, dunkle Flaechen am Bildrand (offener Deckel, Kopiererrand) weiss.
Ein sicher erkanntes Foto (Blatt auf dunklem Grund, perspektivisch verzerrt) wird entzerrt und gleichmaessig ausgeleuchtet. Es wird nie beschnitten."""
import io, pathlib, sqlite3, sys
import cv2, numpy as np
from PIL import Image, ImageOps
sys.path.append(str(pathlib.Path(__file__).resolve().parent.parent))
import bild, buch, konfig, kopfstand

A4 = (595.3, 841.9)                        # Punkte
A3_LANG = 1190.6


def laden(pfad, frame=0, farbe=False):
    """gedreht nach EXIF, Durchsichtiges auf Weiss -> (numpy grau oder RGB, dpi oder 0, reines Schwarzweiss)"""
    with Image.open(pfad) as im:
        im.seek(frame)
        dpi = float((im.info.get("dpi") or (0, 0))[0] or 0)
        einbit = im.mode == "1" or (im.mode in ("P", "L") and len(im.getcolors(256) or range(256)) <= 2)
        if frame == 0:
            im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
        return np.array(im.convert("RGB" if farbe else "L")), dpi, einbit


def randflecken(g, pt):
    """schwarze Streifen am Bildrand (offener Deckel, Kopiererrand) -> (Maske bei 100 dpi, verkleinertes Bild) oder None.
    Geweisst wird nur, was von der Bildkante aus lueckenlos fast schwarz ist, und nur bis zur glatten Linie des Streifens:
    Der Streifen muss in eine Bildecke laufen;
    was schmaler als 15 mm aus ihm herausragt (Schluessel, Vorzeichen, Buchstaben, Linien), bleibt stehen."""
    f = pt * 100 / 72
    k = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    mm = 100 / 25.4
    papier = float(np.percentile(k, 80))
    if papier < 150 or (k < .6 * papier).mean() > .35:                # so viel Dunkles ist gedruckt (Umschlag)
        return None
    weg = np.zeros_like(k)
    for dreh in range(4):                                             # jede Kante einmal als linke
        dunkel = cv2.medianBlur(np.ascontiguousarray(np.rot90(k, dreh)), 3) < .35 * papier
        dunkel = cv2.morphologyEx(dunkel.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0      # koerniger Kopiererrand
        H, W = dunkel.shape
        start = dunkel[:, :int(5 * mm)].argmax(1)                    # bis 5 mm heller Saum vor dem Streifen zaehlt mit
        spalte = np.arange(W)[None, :]
        hell = ~dunkel & (spalte >= start[:, None])
        ende = np.where(hell.any(1), hell.argmax(1), W)
        satt = dunkel[np.arange(H), start] & (ende - start >= 2.5 * mm)          # duenner ist es ein Taktstrich, kein Streifen
        lauf = np.where(satt & (ende < .3 * W), ende, 0).astype(np.float32)[:, None]
        lauf = cv2.morphologyEx(lauf, cv2.MORPH_CLOSE, np.ones((int(3 * mm) | 1, 1), np.uint8))      # Loecher im Schwarz
        glatt = cv2.morphologyEx(lauf, cv2.MORPH_OPEN, np.ones((int(15 * mm) | 1, 1), np.uint8))
        breite = np.minimum(lauf, glatt + .6 * mm)[:, 0]              # der ausgefranste Saum geht noch mit
        breite[breite < mm] = 0
        _, teil = cv2.connectedComponents(cv2.morphologyEx(satt.astype(np.uint8)[:, None], cv2.MORPH_CLOSE, np.ones((int(3 * mm) | 1, 1), np.uint8)))     # Deckel und Kopiererrand laufen in eine Ecke,
        ecke = teil[np.r_[:int(5 * mm), H - int(5 * mm):H]]                   # ein gedruckter Balken am Rand tut das nicht
        breite[~np.isin(teil[:, 0], ecke[ecke > 0])] = 0
        np.rot90(weg, dreh)[spalte < breite[:, None]] = 1
    if not weg.any() or weg.mean() > .3:
        return None
    return weg, _nur_papier(k)


def _nur_papier(k):
    """Vorlage fuer den Fuellton: Zeichen neben dem Streifen duerfen nicht hineingeschmiert werden"""
    papier = np.percentile(k, 80)
    return np.where(k < .6 * papier, np.uint8(papier), k)


def _ordnen(p):
    """vier Ecken als links oben, rechts oben, rechts unten, links unten"""
    m = p.mean(0)
    p = p[np.argsort(np.arctan2(p[:, 1] - m[1], p[:, 0] - m[0]))]
    return np.roll(p, -int(np.argmin(p.sum(1))), 0)


def _schnitt(a, b):
    (p, r), (q, s) = a, b
    t = np.linalg.solve(np.array([r, -s]).T, q - p)[0]
    return p + t * r


def viereck(g):
    """Ecken des Blatts in Bildpunkten, nur wenn alles dafuer spricht, dass es ein Foto ist - sonst None"""
    f = 1000. / max(g.shape)
    k = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    H, W = k.shape
    zu = cv2.GaussianBlur(cv2.morphologyEx(k, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8)), (0, 0), 2)     # Tinte weg, Papier bleibt
    _, m = cv2.threshold(zu, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    cs, _ = cv2.findContours(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8)), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    huelle = cv2.convexHull(c)
    q = cv2.approxPolyDP(huelle, .02 * cv2.arcLength(huelle, True), True)[:, 0].astype(float)
    if len(q) != 4 or not .2 < cv2.contourArea(c) / (W * H) < .95:
        return None
    q = _ordnen(q)
    # jede Seite als Gerade durch ihre Randpunkte (ohne die Ecken); krumme Kanten -> kein sicheres Viereck
    punkte = c[:, 0].astype(float)
    geraden = []
    for a, b in zip(q, np.roll(q, -1, 0)):
        d = (b - a) / np.linalg.norm(b - a)
        laengs = (punkte - a) @ d / np.linalg.norm(b - a)
        quer = np.abs((punkte - a) @ np.array([-d[1], d[0]]))
        s = punkte[(laengs > .08) & (laengs < .92) & (quer < 15)]
        if len(s) < .5 * np.linalg.norm(b - a):
            return None
        vx, vy, x, y = cv2.fitLine(s.astype(np.float32), cv2.DIST_HUBER, 0, .01, .01).ravel()
        if np.percentile(np.abs((s - (x, y)) @ np.array([-vy, vx])), 95) > 6:
            return None
        geraden.append((np.array([x, y], float), np.array([vx, vy], float)))
    q = np.array([_schnitt(geraden[j - 1], geraden[j]) for j in range(4)])
    if (q < 10).any() or (q[:, 0] > W - 11).any() or (q[:, 1] > H - 11).any():       # ein Rand fehlt: dann ist nicht sicher, wo das Blatt endet
        return None
    innen = cv2.fillConvexPoly(np.zeros_like(k), np.round(q).astype(np.int32), 1)
    if not .97 < cv2.contourArea(c) / max(1, innen.sum()) < 1.03:
        return None
    # ein Flachbett kann kein Trapez erzeugen: rechtwinklige Blaetter (auch schiefe) richtet die Vorstufe selbst
    seiten = [np.linalg.norm(q[(j + 1) % 4] - q[j]) for j in range(4)]
    winkel = [np.degrees(np.arccos(np.clip(np.dot(q[j - 1] - q[j], q[(j + 1) % 4] - q[j]) / seiten[j - 1] / seiten[j], -1, 1))) for j in range(4)]
    schief = max(max(seiten[j], seiten[j + 2]) / min(seiten[j], seiten[j + 2]) for j in (0, 1))
    if max(abs(w - 90) for w in winkel) < 2.5 and schief < 1.04:
        return None
    # ringsum muss eindeutig Nicht-Papier sein, sonst ist es ein gedruckter Kasten oder Text auf dunklem Umschlag
    papier = float(np.median(zu[innen > 0]))
    aussen = cv2.dilate(innen, np.ones((13, 13), np.uint8)) == 0
    if papier < 140 or not aussen.any() or (k[aussen] > papier - 50).mean() > .01:
        return None
    return q / f


def _masse(q, bildmitte, lang):
    """Breite und Hoehe des Blatts. Das Seitenverhaeltnis folgt aus der Lochkamera (Zhang/He, Hauptpunkt in der Bildmitte)"""
    b = max(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[3]))
    h = max(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[2] - q[1]))
    m1, m2, m4, m3 = [np.array([*(p - bildmitte), 1.]) for p in q]
    n2 = np.dot(np.cross(m1, m4), m3) / np.dot(np.cross(m2, m4), m3) * m2 - m1
    n3 = np.dot(np.cross(m1, m4), m2) / np.dot(np.cross(m3, m4), m2) * m3 - m1
    f = .8 * lang                                                    # uebliche Handy-Brennweite (24-28 mm Kleinbild)
    if abs(n2[2]) > .02 and abs(n3[2]) > .02:                        # beide Fluchtpunkte endlich: Brennweite messbar
        f2 = -(n2[0] * n3[0] + n2[1] * n3[1]) / (n2[2] * n3[2])
        if (.5 * lang) ** 2 < f2 < (2.5 * lang) ** 2:
            f = np.sqrt(f2)
    v = np.linalg.norm(n2 / (f, f, 1)) / np.linalg.norm(n3 / (f, f, 1))         # Breite : Hoehe
    if not .6 < v / (b / h) < 1.6:                                   # mehr kann keine brauchbare Aufnahme verkuerzen
        return float(b), float(h)
    return (float(b), float(b / v)) if b / v >= h else (float(h * v), float(h))


def ausleuchten(g):
    """Schatten und Helligkeitsverlauf teilen: Papier ueberall gleich hell (die Punktwolken-Suche nimmt einen Papierton fuer die ganze Seite)"""
    k = cv2.resize(g, None, fx=800. / max(g.shape), fy=800. / max(g.shape), interpolation=cv2.INTER_AREA)
    u = cv2.GaussianBlur(cv2.morphologyEx(k, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))), (0, 0), 8)
    u = cv2.resize(u, g.shape[::-1]).astype(np.float32)
    return np.clip(g * (245. / np.maximum(u, 60)), 0, 255).astype(np.uint8)


class _Feld:
    def __init__(self, a):
        self.a = a

    def to_numpy(self):
        return self.a


_DREHUNG = {}


class Bildseite:
    """wie eine pypdfium2-Seite; Groesse in Punkten"""
    def __init__(self, pfad, frame=0):
        self.pfad, self.frame = pfad, frame
        g, dpi, self.einbit = laden(pfad, frame)
        schluessel = (str(pfad), frame, pathlib.Path(pfad).stat().st_mtime_ns)
        if schluessel not in _DREHUNG:                                # jede Seite wird mehrfach geoeffnet
            self.b, self.h = g.shape[1], g.shape[0]
            grad, sicherheit = kopfstand.drehung(g, 72 / self._punkte(dpi))
            _DREHUNG[schluessel] = grad if sicherheit >= kopfstand.SICHER else 0
        self.drehung = _DREHUNG[schluessel]
        g = np.ascontiguousarray(np.rot90(g, self.drehung // 90))
        q = None if self.einbit else viereck(g)
        self.ecken, self.flecken = q, None
        if q is None:
            self.quelle, self.b, self.h = g, g.shape[1], g.shape[0]
        else:
            # die Ecken etwas nach aussen ruecken, damit nie Papier fehlt; was dabei vom Tisch mitkommt, wird weiss
            rand = max(3, int(.004 * max(g.shape)))
            blatt = cv2.fillConvexPoly(np.zeros_like(g), np.round(q).astype(np.int32), 1)
            kern = np.ones((2 * rand + 1,) * 2, np.uint8)
            weit, eng = cv2.dilate(blatt, kern), cv2.erode(blatt, kern)
            q = q + (q - q.mean(0)) / np.linalg.norm(q - q.mean(0), axis=1)[:, None] * rand
            ton = np.median(g[blatt > 0])
            dunkel = ((weit == 0) | (eng == 0) & (g < ton - 60)).astype(np.uint8)
            _, teile = cv2.connectedComponents(dunkel)               # nur Dunkles, das mit dem Tisch zusammenhaengt: Zeichen am Rand bleiben
            tisch = np.isin(teile, np.unique(teile[(weit == 0)])) & (dunkel > 0)
            tisch = cv2.dilate(tisch.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0       # Uebergangssaum
            self.quelle = np.where(tisch, 255, ausleuchten(np.where(tisch, np.uint8(ton), g))).astype(np.uint8)
            self.q = q.astype(np.float32)
            self.b, self.h = _masse(q, np.array([g.shape[1] / 2, g.shape[0] / 2]), max(g.shape))
            dpi = 0                                                   # die Angabe einer Kamera sagt nichts ueber das Blatt
        self.pt = self._punkte(dpi)                                   # Punkte je Quellpunkt
        if q is None and (flecken := randflecken(g, self.pt)):
            self.flecken = flecken
            self.quelle = buch.fuellen(g, *flecken, 100 / 25.4)
        self.breite, self.hoehe = self.b * self.pt, self.h * self.pt
        if self.breite > 1.75 * self.hoehe:                           # Streifen (einzelne Zeile), keine Doppelseite: unten mit Papier auffuellen
            self.hoehe = self.breite * A4[1] / A4[0]

    def _punkte(self, dpi):
        """Angabe der Datei, wenn sie ein glaubhaftes Blatt ergibt (Regel wie vorstufe.blattmass), sonst A4 bzw. A3 fuer die Doppelseite"""
        lang = max(self.b, self.h)
        if dpi > 96 and 600 <= lang * 72 / dpi <= 1300:               # bis 96 ist es der Vorgabewert des Programms, keine Messung
            return 72 / dpi
        v = self.b / self.h
        if v > 1.75:
            return A4[0] / self.b
        return (A3_LANG if v > 1.2 else A4[1]) / lang

    def get_size(self):
        return self.breite, self.hoehe

    def get_width(self):
        return self.breite

    def get_height(self):
        return self.hoehe

    def raster(self, dpi):
        """Bildpunkte der Ausgabe je Bildpunkt der Vorlage"""
        return dpi * self.pt / 72

    def _bild(self, a, z, rand):
        """a mit Faktor z in einem Schritt aus den Quellpunkten; rand = Papierwert"""
        W, H = max(1, round(self.breite * z)), max(1, round(self.hoehe * z))
        f = self.pt * z
        w, h = max(1, round(self.b * f)), max(1, round(self.h * f))
        if self.ecken is None:
            a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
        else:
            v = min(1., 1.5 * f)                                      # beim starken Verkleinern erst flaechig mitteln, sonst reissen Linien
            if v < 1:
                a = cv2.resize(a, None, fx=v, fy=v, interpolation=cv2.INTER_AREA)
            M = cv2.getPerspectiveTransform((self.q * v).astype(np.float32), np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
            a = cv2.warpPerspective(a, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=rand)
        if (w, h) != (W, H):
            a = cv2.copyMakeBorder(a, 0, max(0, H - h), 0, max(0, W - w), cv2.BORDER_CONSTANT, value=rand)[:H, :W]
        return a

    def render(self, scale=1., grayscale=False, **_):
        if grayscale:
            return _Feld(self._bild(self.quelle, scale, 255))
        a = np.ascontiguousarray(np.rot90(laden(self.pfad, self.frame, farbe=True)[0], self.drehung // 90))
        if self.flecken:
            a = np.dstack([buch.fuellen(a[:, :, j], self.flecken[0], _nur_papier(cv2.resize(a[:, :, j], self.flecken[1].shape[::-1], interpolation=cv2.INTER_AREA)), 100 / 25.4)
                           for j in range(3)])
        return _Feld(self._bild(a, scale, (255, 255, 255)))

    def als_pdf(self):
        """die Seite (gedreht, ohne dunkle Raender) als PDF-Seite (fuer farbige Seiten, die nicht nachgezeichnet werden)"""
        a = self.render(1 / self.pt).to_numpy()                       # Aufloesung der Vorlage, nichts verkleinern
        puffer = io.BytesIO()
        Image.fromarray(a).save(puffer, "PDF", resolution=72 / self.pt, quality=95)
        return puffer.getvalue()


class Bilddokument:
    """alle Bildseiten eines Stuecks in der Reihenfolge wie bild.rendern"""
    def __init__(self, dateien):
        self.seiten = bild.bildseiten(dateien)
        self._letzte = (None, None)

    def __len__(self):
        return len(self.seiten)

    def __getitem__(self, n):
        if self._letzte[0] != n:                                      # nur eine Seite im Speicher
            self._letzte = (n, Bildseite(*self.seiten[n]))
        return self._letzte[1]

    def close(self):
        self._letzte = (None, None)


class _Gedreht:
    """PDF-Seite, die sicher kopfsteht oder quer liegt: gedreht gerendert, alles andere (get_objects) wie bisher"""
    def __init__(self, seite):
        self.seite = seite
        g = seite.render(scale=1754 / max(seite.get_size()), grayscale=True).to_numpy()
        grad, sicherheit = kopfstand.drehung(np.squeeze(g).copy(), 150)
        self.drehung = grad if sicherheit >= kopfstand.SICHER else 0

    def get_size(self):
        b, h = self.seite.get_size()
        return (h, b) if self.drehung % 180 else (b, h)

    def get_width(self):
        return self.get_size()[0]

    def get_height(self):
        return self.get_size()[1]

    def render(self, **kw):
        return _Feld(np.ascontiguousarray(np.rot90(self.seite.render(**kw).to_numpy(), self.drehung // 90)))

    def __getattr__(self, name):
        return getattr(self.seite, name)


class _Aufrecht:
    def __init__(self, d):
        self.d, self._seiten = d, {}

    def __len__(self):
        return len(self.d)

    def __getitem__(self, n):
        if n not in self._seiten:
            s = _Gedreht(self.d[n])
            self._seiten[n] = s if s.drehung else s.seite            # aufrechte Seiten gehen den alten Weg
        return self._seiten[n]

    def close(self):
        self.d.close()


def aufrecht(d):
    """Drehung auch fuer PDF-Dokumente (Bildseiten sind schon gedreht)"""
    return d if isinstance(d, Bilddokument) else _Aufrecht(d)


def lesbar(pfad):
    """pypdf-Leser; mit AES geschuetzte Dateien, die sich ohne Kennwort oeffnen lassen, kann pypdf allein nicht lesen: dann ueber pdfium"""
    import io,pypdf,pypdfium2
    try:
        r=pypdf.PdfReader(pfad);len(r.pages);return r
    except pypdf.errors.DependencyError:
        b=io.BytesIO();d=pypdfium2.PdfDocument(pfad);d.save(b,flags=3);d.close();return pypdf.PdfReader(b)      # 3 = ohne Schutz speichern
def dokument(i):
    """Stueck i oeffnen: PdfDocument oder Bilddokument"""
    c = sqlite3.connect(f"file:{pathlib.Path(konfig.DB).as_posix()}?mode=ro", uri=True)
    try:
        dateien = [konfig.NOTEN / r[0] for r in c.execute("SELECT pfad FROM datei WHERE stueck=? ORDER BY nr, pfad", (i,))]
    finally:
        c.close()
    if dateien[0].suffix.lower() == ".pdf":
        import pypdfium2
        return pypdfium2.PdfDocument(str(dateien[0]))
    return Bilddokument(dateien)
