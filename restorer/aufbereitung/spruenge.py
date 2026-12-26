"""Spruenge fuer den Player: D.C., D.S., Segno, Coda, Fine und die Zahlen der Wiederholungsklammern.
Texte kommen aus der Texterkennung ueber den Systemen (spieldaten.tempi liest sie ohnehin), Segno und Coda werden als Form gesucht."""
import re
import subprocess

import cv2
import numpy as np

ZEICHEN = dict(segno=0xE047, coda=0xE048)
# Punkt oder "al" muss dabei stehen: "D C" allein sind meist zwei Akkorde
DC = r"\bd\s?[.,]\s?c\b|\bd\s?c\W+al\b|\bda\s?capo\b"
DS = r"\bd\s?[.,]\s?[s$§]|\bd\s?s\W+(\S{1,2}\W+)?al\b|\bdal\s?segno\b"


def deuten(text):
    """Textzeile -> [(art, Anfang, Ende)]; art: dc, ds, dcf, dsf (al Fine), dcc, dsc (al Coda), zurcoda, coda, fine"""
    t = text.lower().replace("©", "c").replace("|", "l")
    for art, muster in (("dc", DC), ("ds", DS)):
        m = re.search(muster, t)
        if m:
            z = re.search(r"\b(coda|f[il1]ne)\b", t[m.end():])
            return [(art + (z[1][0] if z else ""), m.start(), m.end() + (z.end() if z else 0))]
    m = re.search(r"\b(to|zur?|alla)\b\W*(the\s)?\W*coda\b", t)
    if m:
        return [("zurcoda", m.start(), m.end())]
    m = re.search(r"\bal\W+(\S{1,2}\W+)?(coda|f[il1]ne)\b", t)                        # "D.S." davor unleserlich
    if m:
        return [("dx" + m[2][0], m.start(), m.end())]
    m = re.search(r"\bcoda\b", t)
    if m:
        return [("coda", m.start(), m.end())]
    m = re.search(r"(?<![a-z,] )\bF(INE|ine)\b(?! [a-z])", text)                      # nicht "I feel fine" im Liedtext
    return [("fine", m.start(), m.end())] if m else []


SCHRIFT = dict(segno=(("FinaleMaestro", "Gootville", "Leland", "Bravura"), .69), coda=(("Gootville",), .87))


def formen(bild, q, art, schwelle=None):
    """Segno oder Coda-Zeichen auf der ganzen Seite -> [(x, y, guete)]"""
    import schluessel as S
    T = 10.
    f = T / q
    B = 1 - cv2.resize(bild, None, fx=f, fy=f, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    R = []
    for schrift in SCHRIFT[art][0]:
        G, _, _ = S.glyph(schrift, ZEICHEN[art])
        ys, xs = np.nonzero(G > .2)
        G = G[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32)
        for h in (1.9, 2.2, 2.6, 3.1):
            for br in (.8, 1., 1.2):
                H, W = int(h * T), int(h * T * br * G.shape[1] / G.shape[0])
                M = cv2.copyMakeBorder(cv2.GaussianBlur(cv2.resize(G, (W, H), interpolation=cv2.INTER_AREA), (0, 0), .5), 2, 2, 2, 2, cv2.BORDER_CONSTANT)
                r = cv2.matchTemplate(B, M, cv2.TM_CCOEFF_NORMED)
                # leere Flaechen haben keine Streuung, dort liefert OpenCV sinnlose Hoechstwerte
                m = cv2.boxFilter(B, -1, M.shape[::-1], anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)[:r.shape[0], :r.shape[1]]
                r[(m < .4 * M.mean()) | (m > 2.2 * M.mean()) | ~np.isfinite(r)] = 0
                for y, x in np.argwhere((r > (schwelle or SCHRIFT[art][1])) & (r >= cv2.dilate(r, np.ones((9, 9), np.uint8)))):
                    R.append((float(r[y, x]), float((x + M.shape[1] / 2) / f), float((y + M.shape[0] / 2) / f)))
    aus = []
    for g, x, y in sorted(R, reverse=True):
        if not any(abs(x - a) < 2 * q and abs(y - b) < 2 * q for a, b, _ in aus):
            aus.append((x, y, round(g, 2)))
    return aus


def zeichen(bild, systeme, zeilen, takte, q):
    """-> [(art, Takt, dessen Ende das Zeichen am naechsten ist, Takt, dessen Anfang es ist)], Takte auf der Seite gezaehlt; braucht takt["x"]"""
    F, X = [], []                                                                   # F: (art, x0, x1, y)
    for _, y, w in zeilen:
        text = " ".join(t for *_, t in w)
        ort = lambda i: min(len(w) - 1, text[:i].count(" "))
        for art, a, b in deuten(text):
            F.append((art, w[ort(a)][0], w[ort(max(a, b - 1))][1], y))
    for art in ZEICHEN:
        for x, y, _ in formen(bild, q, art):
            # ein Zeichen in oder neben einer Textangabe gehoert zu ihr ("D.S. $ al O Coda", "To Coda O")
            if not any(abs(y - v) < 2.5 * q and a - 4 * q < x < b + 4 * q for k, a, b, v in F if k != "fine"):
                X.append((art if art == "segno" else "codazeichen", x, x, y))
    aus = []
    for art, a, b, y in F + X:
        abst = [max(o - y, y - u, 0) for o, u in systeme]
        nr = int(np.argmin(abst))
        if abst[nr] > 10 * q:
            continue
        T = [(i, t["x"]) for i, t in enumerate(takte) if t["system"] == nr]
        if not T or abst[nr] == 0 and a > T[0][1][0] + 2 * q:                       # im System selbst stehen Noten, dort zaehlt nur der Platz links davor
            continue
        ende = min(T, key=lambda t: abs(t[1][1] - b))[0]
        anfang = min(T, key=lambda t: abs(t[1][0] - a))[0]
        aus.append((art, ende, anfang))
    return aus


def plan(seiten):
    """Zeichen aller Seiten -> ([{von, nach, ab, coda, ende}], [nicht deutbare Angaben]); Takte im ganzen Stueck gezaehlt.
    Gesprungen wird nur, wenn Absprung und Ziel feststehen."""
    Z, n = [], 0
    for s in seiten:
        Z += [(art, e + n, a + n) for art, e, a in s.pop("zeichen", [])]
        n += len(s["takte"])
    Z.sort(key=lambda z: z[1])
    aus, unklar = [], []
    for art, von, _ in Z:
        if art[:2] not in ("dc", "ds", "dx"):
            continue
        segno = [a for k, _, a in Z if k == "segno" and a <= von]
        if art[:2] == "dx":
            art = ("ds" if segno else "dc") + art[2:]
        name = dict(dc="D.C.", ds="D.S.")[art[:2]] + dict(c=" al Coda", f=" al Fine").get(art[2:], "")
        p = dict(von=von, nach=0)
        if art[:2] == "ds":
            if not segno:
                unklar.append(name)
                continue
            p["nach"] = segno[-1]
        ab = [e for k, e, _ in Z if k == "zurcoda" and p["nach"] <= e < von] or [e for k, e, _ in Z if k == "codazeichen" and p["nach"] <= e < von]
        ziel = [a for k, _, a in Z if k in ("coda", "codazeichen") and a > von]
        ende = [e for k, e, _ in Z if k == "fine" and p["nach"] <= e < von]
        if ab and ziel and art[2:] != "f":
            p.update(ab=ab[-1], coda=ziel[0])
        elif art[2:] == "c" or not ende and art[2:] == "f":
            unklar.append(name)
            continue
        elif ende:
            p["ende"] = ende[0]
        aus.append(p)
    return aus, unklar


def klammerzahl(bild, x, y, oben, q, tess):
    """hoechste Zahl in der Wiederholungsklammer (1.2. -> 2), sonst 1; oben = oberste Notenlinie darunter"""
    s = bild[int(y + .25 * q):int(max(y + 2.6 * q, oben - .2 * q)), int(max(0, x - .8 * q)):int(x + 10 * q)].copy()
    if min(s.shape, default=0) < q:
        return 1
    # Griffbilder, Haken und Notenteile stoeren die Texterkennung: nur Zeichen in Zifferngroesse behalten
    n, l, st, _ = cv2.connectedComponentsWithStats((s < 140).astype(np.uint8))
    for i in range(1, n):
        if max(st[i, 2:4]) > 2.6 * q or st[i, 1] + st[i, 3] >= s.shape[0] and st[i, 3] > q:
            s[cv2.dilate((l == i).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 255
    s = cv2.copyMakeBorder(cv2.resize(s, None, fx=16 / q, fy=16 / q, interpolation=cv2.INTER_AREA), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    r = subprocess.run([tess, "stdin", "stdout", "--psm", "6"], input=cv2.imencode(".png", s)[1].tobytes(),
                       capture_output=True, timeout=60, creationflags=0x08000000).stdout.decode("utf-8", "replace")
    m = re.search(r"(?<![\d#b])[1Il]([ .,–-]{1,4})([2-6])(?:[ .,–-]{1,4}([3-6]))?(?:[ .,–-]{1,4}([4-6]))?(?!\d)", r)
    if not m:
        return 1
    z = [int(v) for v in m.groups()[1:] if v]
    return max(z) if re.search("[–-]", m[1]) or z == list(range(2, len(z) + 2)) else 1
