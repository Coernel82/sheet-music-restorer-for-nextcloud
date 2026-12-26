"""Gedruckte Akkordsymbole auf gescannten Notenseiten finden: Text, Lage, Sicherheit; je Stueck "ja" | "nein" | "unsicher".
Woerter ausserhalb der Notensysteme ausschneiden, mit dem vorhandenen RapidOCR (nur Zeichenerkennung, CPU, mitgelieferte Modelle) lesen
und zeilenweise entscheiden: ein einzelnes "A" beweist nichts, eine Zeile aus Symbolen oder ein Griffbild darunter schon.
Alle Masse in Notenlinienabstaenden q der jeweiligen Seite.

Aufruf: akkorddruck.py <stueck-id | pdf-datei> [...]"""
import functools
import re
import sys
from pathlib import Path

import cv2
import numpy as np

import bild

sys.path.append(str(Path(__file__).resolve().parent / "aufbereitung"))
import griff

SEITEN = 3              # so viele Notenseiten ansehen: gedruckte Akkorde beginnen am Anfang

# Wurzel A-H (deutsch H), Vorzeichen, Geschlecht/Zusaetze, Bass. Kleinbuchstaben-Moll (a, d7) bewusst nicht: nicht von Text zu trennen
_V = r"[#b♯♭]"
_Z = r"(?:maj|Maj|MAJ|min|mi|m|M|dim|aug|sus|add|°|º|ø|o(?=7)|\+|-(?=\d)|Δ|△)"
_W = rf"(?:Fis|Cis|Gis|Dis|Ais|Des|Ges|Bes|Es|As|[A-H]{_V}?)"          # auch deutsche und niederlaendische Tonnamen
AKKORD = re.compile(rf"^{_W}(?:{_Z}|[2-7]|9|11|13|{_V}(?=5|9|11|13)|\((?:{_Z}|{_V}|\d)+\)|/(?=9))*(?:/{_W})?$")
OHNE = re.compile(r"^N\.?C\.?$")


def akkord(t):
    """-> 'stark' (Vorzeichen, Zusatz oder Bass) | 'schwach' (nur ein Buchstabe) | None"""
    t = t.strip("()[]|.,:;'\"*")
    if not AKKORD.match(t) and not AKKORD.match(t + ")"):       # schliessende Klammer mit abgeschnitten
        return None
    # ein blosser Tonname ("C", "Es", "As") kann auch Probenbuchstabe oder Textwort sein
    return "schwach" if len(t) == 1 or t in ("Es", "As") else "stark"


# ---------------------------------------------------------------- Notensysteme

def _waagerecht(m, lang):
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, lang), np.uint8))


def gerade(g):
    """Schraeglage bis 2 Grad ausgleichen: dann haeufen sich die Notenlinien am schaerfsten in wenigen Bildzeilen"""
    k = cv2.resize(g, (800, int(800 * g.shape[0] / g.shape[1])), interpolation=cv2.INTER_AREA)
    m = bild.tinte(k)
    def wert(w):
        r = cv2.getRotationMatrix2D((400, m.shape[0] / 2), w, 1)
        z = _waagerecht(cv2.warpAffine(m, r, (800, m.shape[0]), flags=cv2.INTER_NEAREST), 40).sum(1, dtype=np.float64)
        return float((z * z).sum())
    w = max(np.arange(-2, 2.01, .2), key=lambda v: (wert(v), -abs(v)))
    if abs(w) < .15:
        return g
    r = cv2.getRotationMatrix2D((g.shape[1] / 2, g.shape[0] / 2), float(w), 1)
    return cv2.warpAffine(g, r, (g.shape[1], g.shape[0]), flags=cv2.INTER_LINEAR, borderValue=255)


def systeme(m):
    """m: Tinte 0/1 -> ([(oben, unten, links, rechts)] je Fuenfliniensystem, q)"""
    H, W = m.shape
    l = _waagerecht(m, W // 40)
    z = l.sum(1) > .25 * W
    linien, a = [], None
    for y, v in enumerate(list(z) + [False]):
        if v and a is None:
            a = y
        elif not v and a is not None:
            linien.append((a + y - 1) / 2)
            a = None
    gruppen, i = [], 0
    while i + 4 < len(linien):
        d = np.diff(linien[i:i + 5])
        if d.max() - d.min() <= max(3, .3 * np.median(d)) and W / 250 < np.median(d) < W / 50:
            gruppen.append((linien[i:i + 5], float(np.median(d))))
            i += 5
        else:
            i += 1
    if not gruppen:
        return [], 0
    q = float(np.median([d for _, d in gruppen]))
    aus = []
    for ys, d in gruppen:
        if not .7 * q < d < 1.4 * q:
            continue
        sp = np.flatnonzero(l[int(ys[0]) - 1:int(ys[-1]) + 2].max(0))
        aus.append((ys[0], ys[-1], float(sp[0]), float(sp[-1])))
    return aus, q


def baender(S, q, H):
    """Streifen ausserhalb der Systeme -> (y0, y1, Index des zugehoerigen Systems): Symbole gehoeren zum System darunter"""
    aus = [(max(0, S[0][0] - 8 * q), S[0][0] - .3 * q, 0)]
    for i in range(1, len(S)):
        aus.append((S[i - 1][1] + .3 * q, S[i][0] - .3 * q, i))
    aus.append((S[-1][1] + .3 * q, min(H, S[-1][1] + 6 * q), len(S) - 1))
    return [(int(a), int(b), i) for a, b, i in aus if b - a > .8 * q]


# ---------------------------------------------------------------- Woerter ausschneiden und lesen

def _kasten(c):
    """Rahmen um ein Zeichen (Probenbuchstabe): alle vier Seiten fast durchgehend"""
    h, w = c.shape
    r = max(2, h // 8)
    return all(s.max(a).mean() > .85 for s, a in ((c[:r], 0), (c[-r:], 0), (c[:, :r], 1), (c[:, -r:], 1)))


def woerter(m, S, q, sperr):
    """-> [(x, y, w, h, system)] Wortkaesten in den Baendern; sperr: Griffbilder"""
    m = m.copy()
    for x0, y0, x1, y1 in sperr:
        m[max(0, int(y0 - .15 * q)):int(y1 + .2 * q), max(0, int(x0 - .2 * q)):int(x1 + .2 * q)] = 0
    m &= 1 - _waagerecht(m, int(3 * q))                                  # Boegen, Balken, Hilfs- und Verlaengerungslinien
    aus = []
    for y0, y1, i in baender(S, q, m.shape[0]):
        t = m[y0:y1]
        n, l, st, _ = cv2.connectedComponentsWithStats(t)
        gut = np.zeros(n, bool)
        gut[1:] = (st[1:, 3] <= 3.5 * q) & (st[1:, 2] <= 6 * q) & (st[1:, 4] >= .03 * q * q)      # Klammern, Akkoladen raus
        t = gut[l].astype(np.uint8)
        z = cv2.dilate(t, np.ones((3, int(.55 * q) | 1), np.uint8))
        n, l, st, _ = cv2.connectedComponentsWithStats(z)
        for k in range(1, n):
            x, y, w, h = st[k, :4]
            eigen = t[y:y + h, x:x + w] & (l[y:y + h, x:x + w] == k)
            ys, xs = np.nonzero(eigen)
            if not len(ys):
                continue
            x, y, w, h = x + xs.min(), y + ys.min(), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1
            if not (.75 * q <= h <= 3.5 * q and .4 * q <= w <= 30 * q):
                continue
            if w < 4 * q and _kasten(m[y0 + y:y0 + y + h, x:x + w]):
                continue
            aus.append((int(x), int(y0 + y), int(w), int(h), i))
    return aus


@functools.lru_cache(None)
def _ocr():
    from rapidocr import RapidOCR
    return RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 1, "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                            "Global.log_level": "error"})


def lesen(g, kaesten):
    """-> [(text, guete)] je Kasten"""
    aus = []
    for x, y, w, h, _ in kaesten:
        r = max(2, int(.15 * h))
        c = g[max(0, y - r):y + h + r, max(0, x - r):x + w + r]
        c = cv2.copyMakeBorder(c, r, r, 2 * r, 2 * r, cv2.BORDER_CONSTANT, value=int(np.percentile(c, 90)))
        e = _ocr()(cv2.cvtColor(c, cv2.COLOR_GRAY2BGR), use_det=False, use_cls=False, use_rec=True)
        aus.append((e.txts[0].strip(), float(e.scores[0])) if e.txts else ("", 0.))
    return aus


# ---------------------------------------------------------------- Entscheiden

def zeilen(worte, q):
    """Woerter gleicher Hoehe im selben Band"""
    aus = []
    for w in sorted(worte, key=lambda w: (w["system"], w["y"])):
        z = aus[-1] if aus else None
        if z and z[0]["system"] == w["system"] and w["y"] - np.median([v["y"] for v in z]) < .8 * q:
            z.append(w)
        else:
            aus.append([w])
    return aus


def werten(worte, q):
    """worte: [dict(text, guete, x, y, w, h, system, griff, links)] -> Akkordsymbole mit Sicherheit.
    links = steht vor dem Systemanfang (Stimmbezeichnung S A T B, Instrument)"""
    aus = []
    for z in zeilen(worte, q):
        a, rest = [], 0
        for w in z:
            w = dict(w, text=re.sub(r"^([A-H])67", r"\1b7", w["text"]))           # "♭7" wird als "67" gelesen; 6 und 7 zusammen gibt es nicht
            art = akkord(w["text"]) if w["guete"] >= .6 and not w["links"] else None
            if art == "schwach" and w["guete"] < .8:                        # Notenreste lesen sich gern als F, E, H
                art = None
            if art:
                a.append((w, art))
            elif w["guete"] >= .6 and (OHNE.match(w["text"]) is None) and re.search(r"[^\W\d_]{2}", w["text"]):
                rest += 1                                                # ein richtiges Wort
        if not a:
            continue
        stark = sum(art == "stark" for _, art in a)
        rein = len(a) / (len(a) + rest)
        for w, art in a:
            if w["griff"]:
                s = .97 if art == "stark" else .92
            elif rein < .6:
                s = .25                                                  # "A", "Am" mitten im Liedtext oder in einer Anweisung
            elif art == "stark":
                s = .9 if stark >= 2 else .7
            else:
                s = .75 if stark >= 1 else .5 if len(a) >= 2 else .25
            aus.append(dict(w, art=art, sicher=round(s * min(1, w["guete"] + .1), 2)))
    return aus


def urteil(funde, gelesen, griffbilder):
    """funde: alle Symbole aller Seiten; gelesen: sicher gelesene Woerter (Beweis, dass die Schrift lesbar ist) -> 'ja'|'nein'|'unsicher'"""
    # "Hm," und "Hm" sind dasselbe Zeichen
    gut = [dict(f, text=f["text"].strip("()[]|.,:;'\"*")) for f in funde if f["sicher"] >= .5]
    stark = [f for f in gut if f["art"] == "stark"]
    if {f["text"] for f in stark} == {"Hm"}:                             # gesummtes "Hm" ist kein h-Moll, solange es allein steht
        gut, stark = [f for f in gut if f not in stark], []
    verschieden = len({f["text"] for f in gut})
    mit = [f for f in gut if f["griff"]]
    # Striche und Faehnchen lesen sich als E, F, H, A, nie als runde Buchstaben
    rund = {f["text"] for f in gut} & {"B", "C", "D", "G"}
    # ein Stueck mit gedruckten Akkorden nennt mindestens zwei verschiedene
    if len(mit) >= 2 or verschieden >= 2 and (len(stark) >= 3 or len(stark) >= 1 and len(gut) >= 5) or len(gut) >= 8 and (stark or len(rund) >= 2) and verschieden >= 3:
        return "ja"
    if not stark and len(gut) <= 2 and griffbilder < 2 and gelesen >= 5:
        return "nein"
    return "unsicher"


# ---------------------------------------------------------------- Seite und Stueck

def seite(g):
    """g: Seite in Grau (um 2500 Pixel breit) -> None (keine Notenzeilen) oder dict(funde, gelesen, griffbilder, q)"""
    g = gerade(g)
    m = bild.tinte(g)
    m = (m > 0).astype(np.uint8)
    S, q = systeme(m)
    if not S:
        return None
    B = [a["kasten"] for a in griff.finde(1 - g.astype(np.float32) / 255, q) if a["sicher"]]
    K_ = woerter(m, S, q, B)
    worte = []
    for (x, y, w, h, i), (t, guete) in zip(K_, lesen(g, K_)):
        teile = t.split()
        # mehrere Woerter in einem Kasten: Lage nach Zeichenanteil
        pos = 0
        for s in teile:
            a = t.index(s, pos)
            pos = a + len(s)
            xs, ws = x + w * a / len(t), w * len(s) / len(t)
            cx = xs + ws / 2
            unter = any(b[0] - .5 * q < cx < b[2] + .5 * q and -.5 * q < b[1] - (y + h) < 2.5 * q for b in B)
            worte.append(dict(text=s, guete=guete, x=float(xs), y=float(y + h / 2), w=float(ws), h=h, system=i, griff=unter,
                              links=xs + ws < S[i][2] + .5 * q))
    funde = werten(worte, q)
    H, W = g.shape
    for f in funde:
        l, r = S[f["system"]][2:]
        f["rel"] = round(float((f["x"] - l) / max(1, r - l)), 3)            # Lage im System, fuer die Zuordnung zum Takt
    return dict(funde=funde, gelesen=sum(w["guete"] >= .9 and len(w["text"]) >= 3 for w in worte), griffbilder=len(B), q=q,
                breite=W, hoehe=H, systeme=len(S))


def stueck(pfade, anzahl, seiten=SEITEN):
    """pfade: Dateien des Stuecks, anzahl: Seitenzahl -> dict(akkorde: 'ja'|'nein'|'unsicher', seiten: [je Seite])"""
    E, noten = [], 0
    for nr in range(1, anzahl + 1):
        e = seite(bild.rendern(pfade, nr))
        if e is None:
            if nr >= seiten + 2:
                break
            continue
        E.append(dict(e, nr=nr))
        noten += 1
        if noten >= seiten or urteil(E[-1]["funde"], E[-1]["gelesen"], E[-1]["griffbilder"]) == "ja":
            break
    if not E:
        return dict(akkorde="unsicher", seiten=[])
    u = urteil([f for e in E for f in e["funde"]], sum(e["gelesen"] for e in E), sum(e["griffbilder"] for e in E))
    return dict(akkorde=u, seiten=E)


def main():
    import sqlite3

    import pypdfium2 as pdfium

    import konfig as K
    cv2.setNumThreads(1)
    for a in sys.argv[1:]:
        if a.isdigit():
            c = sqlite3.connect(f"file:{Path(K.DB).as_posix()}?mode=ro", uri=True)
            c.row_factory = sqlite3.Row
            pfade = bild.dateien(c, int(a))
            n = c.execute("SELECT seiten FROM stueck WHERE id=?", (int(a),)).fetchone()[0]
            c.close()
        else:
            pfade, n = [Path(a)], len(pdfium.PdfDocument(a))
        e = stueck(pfade, n)
        print(a, e["akkorde"])
        for s in e["seiten"]:
            print(f"  Seite {s['nr']}: " + "  ".join(f"{f['text']}({f['sicher']}{' G' if f['griff'] else ''})"
                                                 for f in sorted(s["funde"], key=lambda f: (f["system"], f["x"]))))


if __name__ == "__main__":
    main()
