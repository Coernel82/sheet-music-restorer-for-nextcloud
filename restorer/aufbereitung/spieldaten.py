"""Zeitachse fuer den Player: homr liest Toene und Dauern (MusicXML), die Aufbereitung kennt die genaue Lage von Systemen,
Taktstrichen und Notenkoepfen. Beides zusammen ergibt je Zeitpunkt den Ort auf der Seite.
lage() wird beim Ablegen gespeichert (lage_<n>.json), solange die Zwischenstaende noch da sind; stueck() baut daraus spiel.json, sobald der
Notenleser alle Seiten gelesen hat."""
import json
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as X

import cv2
import numpy as np

import spruenge
import stimmen
import systemzahl
import zeilen

GENUG = 0.7                 # Anteil der Takte, in denen die gelesenen Werte aufgehen muessen; darunter klingt es zu falsch
TON = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def lesen(datei):
    """-> [Takt je Nummer: dict(laenge, soll, neu=neues System, noten=[(t, dauer, midi|None, stimme, x, bogen)])]"""
    r = X.parse(datei, X.XMLParser(target=X.TreeBuilder(insert_comments=True))).getroot()
    T, stimmen, vor = [], [], 0
    for p in r.findall("part"):
        teil, soll, st_max = 1, 4., 1
        name = next((s.findtext("part-name") for s in r.iter("score-part") if s.get("id") == p.get("id")), "")
        for i, m in enumerate(p.findall("measure")):
            while len(T) <= i:
                T.append(dict(laenge=0., soll=4., neu=False, noten=[], wdh="", takt=""))
            t = beginn = 0.
            for e in m:
                if e.tag == "print" and e.get("new-system") == "yes":
                    T[i]["neu"] = True
                elif e.tag == "attributes":
                    teil = int(e.findtext("divisions") or teil)
                    if e.find("time") is not None:
                        soll = float(e.findtext("time/beats")) * 4 / float(e.findtext("time/beat-type"))
                        T[i]["takt"] = e.findtext("time/beats") + "/" + e.findtext("time/beat-type")
                elif e.tag == "barline" and e.find("repeat") is not None:
                    w = "v" if e.find("repeat").get("direction") == "forward" else "r"
                    T[i]["wdh"] += w if w not in T[i]["wdh"] else ""
                elif e.tag == "backup":
                    t -= int(e.findtext("duration")) / teil
                elif e.tag == "forward":
                    t += int(e.findtext("duration")) / teil
                elif e.tag == "note" and e.find("grace") is None:
                    d = int(e.findtext("duration") or 0) / teil
                    if e.find("chord") is None:
                        beginn = t
                        t += d
                    s = int(e.findtext("staff") or 1)
                    st_max = max(st_max, s)
                    h = e.find("pitch")
                    midi = None if h is None else 12 * (int(h.findtext("octave")) + 1) + TON[h.findtext("step")] + int(float(h.findtext("alter") or 0))
                    x = next((int(k.text.split(":")[1].split(",")[0]) for k in e if not isinstance(k.tag, str) and "imgpos" in (k.text or "")), None)
                    T[i]["noten"].append((beginn, d, midi, vor + s - 1, x, {k.get("type") for k in e.findall("tie")}))
                T[i]["laenge"] = max(T[i]["laenge"], t)
            T[i]["soll"] = soll
        stimmen += [(name, s) for s in range(1, st_max + 1)]
        vor += st_max
    return T, stimmen


def koepfe(formen, q):
    """Mittelpunkte der gezeichneten Notenkoepfe"""
    aus = []
    for f in formen:
        for p in (f if isinstance(f, list) else [f]):
            p = np.asarray(p, float)
            if p.ndim != 2 or len(p) < 9:
                continue
            w, h = np.ptp(p, 0)
            if .95 * q < w < 1.9 * q and .7 * q < h < 1.35 * q:
                aus.append(p.mean(0))
    return np.array(aus).reshape(-1, 2)


def taktstriche(bild, a, b, q):
    """x der Striche, die von der obersten Linie a[2][0] bis zur untersten b[2][4] durchgehen; Doppelstriche zaehlen einmal"""
    o, u = int(a[2][0]), int(b[2][4])
    x0, x1 = int(min(a[0], b[0]) - .6 * q), int(max(a[1], b[1]) + .6 * q)
    z = cv2.dilate((bild[o:u, max(0, x0):x1] < 140).astype(np.uint8), np.ones((1, 3), np.uint8)).mean(0) > .97
    X_ = np.flatnonzero(z) + max(0, x0)
    if not len(X_):
        return []
    return [float(g.mean()) for g in np.split(X_, np.flatnonzero(np.diff(X_) > 1.6 * q) + 1)]


def klammer(bild, oben, a, b, links, q, grenze=0):
    """waagerechter Strich ueber dem letzten Takt a..b vor einem Wiederholungszeichen (1. Schluss) -> x des Hakens am Anfang; None = keiner;
    links = die Klammer kommt aus dem vorigen System; grenze = unterste Linie des Systems darueber"""
    o, u = int(max(0, oben - 13 * q, grenze + .6 * q)), int(oben - 1.2 * q)
    x0, x1 = int(max(0, links - 2 * q)), int(b + q)
    z = (bild[o:u, x0:x1] < 140).astype(np.uint8)
    if not z.size:
        return None
    z = cv2.dilate(z, np.ones((2 * max(1, int(.13 * q)) + 1, 1), np.uint8))
    n = max(3, int(min(4 * q, .5 * (b - a))))
    z = cv2.morphologyEx(z, cv2.MORPH_OPEN, np.ones((1, n), np.uint8))              # nur lange waagerechte Striche
    z = cv2.dilate(z, np.ones((2 * max(1, int(.2 * q)) + 1, 1), np.uint8))          # Teilstuecke liegen nicht immer genau auf einer Hoehe
    ia, ib = int(a - x0), int(b - x0)
    beste = None
    for y in range(z.shape[0]):
        r = z[y] > 0
        # Griffbilder unterbrechen die Klammer; ein Griffbild ist hoechstens 7 q breit und seine eigenen Linien sind kuerzer als n
        if r[ia + int(q):ib - int(q)].mean() < min(.85, 1 - 7.5 * q / max(1, b - a - 2 * q)) or r[ia + int(q):ib - int(q)].mean() < .45:
            continue
        k = np.flatnonzero(np.diff(np.pad(r[ia:ib].astype(np.int8), 1)))
        if (k[1::2] - k[::2]).max() < min(6 * q, .5 * (b - a)):                      # nur Griffbilder nebeneinander
            continue
        x = ia + int(q) + int(np.argmax(r[ia + int(q):]))
        while x > 0 and r[max(0, x - int(7 * q)):x].any():                           # Luecken ueberspringen
            x -= 1
        if beste is None or x < beste[0]:
            beste = (x, y)
    if beste is None:
        return None
    x, y = beste
    y0 = o + y                                                                      # Hoehe der Klammer, fuer die Zahlen darin
    haken = (bild[o + y:o + y + int(2.2 * q), max(0, x0 + x - int(.5 * q)):x0 + x + int(.7 * q)] < 140).mean(0)
    if haken.size and haken.max() > .55:
        return float(x0 + x), y0
    return (float(links), y0) if x0 + x < links + 3 * q else None                         # ohne Haken nur glaubhaft, wenn er vom Zeilenanfang kommt


TEMPOWORT = [(r"\b(grave|largo|larghetto)\b", 54), (r"\b(adagio|lento|lentamente|very slow(ly)?|sehr langsam)\b", 62), (r"\b(moderately slow(ly)?|andante|andantino)\b", 80),
             (r"\b(slow(ly)?|ballad|langsam|freely|colla voce|rubato|frei)\b", 70), (r"\b(moderately fast|allegretto|moderately bright)\b", 116),
             (r"\b(moderato|moderatamente|moderate(ly)?|mäßig|medium)\b", 100), (r"\b(allegro|fast|bright(ly)?|lively|schnell|lebhaft|up-?tempo)\b", 132), (r"\b(vivace|presto)\b", 160)]


TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


METRONOM = r"[=≈]\s*\(?(?:ca\.?|c\.|circa|approx\.?)?\s*(\d{2,3})(?:\s*[-–]\s*(\d{2,3}))?\b"


def textzeilen(bild, systeme, q, tess=TESS):
    """Text zwischen den Systemen -> [(Streifen, y, [(x0, x1, Wort)])]; Streifen n liegt ueber System n, der letzte unter dem letzten System"""
    f = 14 / q                                                                      # Schrift in lesbarer, nicht unnoetig grosser Aufloesung
    aus = []
    streifen = [(nr, o, int(max(0, systeme[nr - 1][1] if nr else o - 9 * q, o - 9 * q)), int(o - .3 * q))
                for nr, (o, _) in enumerate(systeme + [(min(bild.shape[0], systeme[-1][1] + 9 * q), 0)] if systeme else [])]
    if systeme:
        # Akkorde und Griffbilder schieben die Metronomzahl ueber den Streifen hinaus (gemessen: 9 bis 13 q);
        # dort steht auch der Titel, darum gilt aus diesem zweiten Streifen nur "= Zahl" oder ein kleines Tempowort am Zeilenanfang
        o = systeme[0][0]
        streifen.append((0, o, int(max(0, o - 15 * q)), int(o - 7 * q)))
    for i, (nr, o, von, bis) in enumerate(streifen):
        s = bild[von:max(0, bis)]
        if s.shape[0] < 2 * q:
            continue
        s = cv2.copyMakeBorder(cv2.resize(s, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), 15, 15, 15, 15, cv2.BORDER_CONSTANT, value=255)
        r = subprocess.run([tess, "stdin", "stdout", "-l", "eng+deu", "--psm", "11", "tsv"], input=cv2.imencode(".png", s)[1].tobytes(), capture_output=True,
                           timeout=120, creationflags=0x08000000)
        W = []
        for z in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
            z = z.split("\t")
            if len(z) == 12 and z[11].strip():
                W.append((int(z[6]), int(z[7]) + int(z[9]) / 2, z[11].strip(), int(z[6]) + int(z[8]), int(z[9])))
        # Woerter derselben Hoehe zusammenfassen
        W.sort(key=lambda w: (round(w[1] / 14), w[0]))
        zeilen = {}
        for x, y, t, x1, h in W:
            zeilen.setdefault(round(y / 14), []).append(((x - 15) / f, (x1 - 15) / f, t, y, h))
        for w in zeilen.values():
            if systeme and i == len(streifen) - 1 and not re.search(METRONOM, " ".join(a[2] for a in w)):
                vorn = " ".join(a[2] for a in w[:2]).lower()
                if not (w[0][0] < .25 * bild.shape[1] and np.median([a[4] for a in w]) / f <= 2 * q and any(re.search(m, vorn) for m, _ in TEMPOWORT)):
                    continue
            aus.append((nr, von + (float(np.median([a[3] for a in w])) - 15) / f, [a[:3] for a in w]))
    return aus


def notenwert(bild, x0, x1, y, q):
    """Note vor dem Gleichheitszeichen (im Wort x0..x1 auf Hoehe y) -> Dauer in Vierteln, None = nicht erkannt"""
    ox, oy = int(max(0, x0 - 6 * q)), int(max(0, y - 3.5 * q))
    z = (bild[oy:int(y + 2.5 * q), ox:int(x1 + q)] < 140).astype(np.uint8)
    if not z.size:
        return None
    n, marken, st, mitte = cv2.connectedComponentsWithStats(z)
    K_ = [(*map(int, st[i][:4]), i, float(st[i][4])) for i in range(1, n)]                 # x, y, b, h, Marke, Flaeche
    nb, _, sb, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(z, cv2.MORPH_OPEN, np.ones((1, max(3, int(.35 * q))), np.uint8)))
    balken = [k for k in [(*map(int, sb[i][:4]), i, float(sb[i][4])) for i in range(1, nb)] if k[2] >= .35 * q and k[3] <= .35 * q and k[2] >= 2.2 * k[3] and k[5] > .6 * k[2] * k[3]
              and x0 - 2 * q < ox + k[0] + k[2] / 2 < x1 + q and abs(oy + k[1] - y) < 1.5 * q
              and st[marken[k[1]:k[1] + k[3], k[0]:k[0] + k[2]].max(), 3] < 1.2 * q]
    paare = [(a, b) for a in balken for b in balken if .1 * q < b[1] - a[1] - a[3] < q and abs(a[0] - b[0]) < .3 * a[2] and abs(a[2] - b[2]) < .3 * a[2]]
    if not paare:
        return None
    a, b = min(paare, key=lambda p: p[0][0])
    links, m = a[0], (a[1] + b[1] + b[3]) / 2
    noten = [k for k in K_ if k[3] >= 1.2 * q and .35 * q < k[2] < 2.2 * q and k[3] > 1.3 * k[2] and k[1] < m < k[1] + k[3] + .5 * q
             and 0 <= links - k[0] - k[2] < 2.5 * q]
    if not noten:
        return None
    x, yy, w, h, i, _ = max(noten, key=lambda k: k[0] + k[2])
    nk = (marken[yy:yy + h, x:x + w] == i).astype(np.uint8)
    hals = np.flatnonzero(cv2.erode(cv2.copyMakeBorder(nk, 1, 1, 0, 0, cv2.BORDER_CONSTANT), np.ones((max(3, int(.65 * h)), 1), np.uint8)).any(0))
    if not len(hals):
        return None
    kopf = nk[int(.62 * h):]
    if not kopf[:, :max(0, hals[0] - int(.25 * q))].any():                                 # Kopf steht links unten am Hals
        return None
    rechts = nk[:int(.65 * h), hals[-1] + max(2, int(.12 * q)):]
    if rechts.size and rechts.any(1).mean() > .3:
        wert = .5                                                                          # Faehnchen
    else:
        g = cv2.resize(nk * 255, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        C, H_ = cv2.findContours((g > 127).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        hohl = any(H_[0][j][3] >= 0 and cv2.contourArea(c) > .012 * (4 * w) * (4 * h) and cv2.boundingRect(c)[1] > .55 * 4 * h for j, c in enumerate(C))
        wert = 2 if hohl else 1
    punkt = any(.12 * q < k[2] < .6 * q and .12 * q < k[3] < .6 * q and k[5] > .5 * k[2] * k[3] and x + w - .1 * q <= k[0] and k[0] + k[2] <= links
                and k[1] + k[3] / 2 > yy + .6 * h for k in K_)
    return wert * 1.5 if punkt else wert


def tempi(zeilen, takt, bild=None, q=0):
    """Tempoangaben ueber den Systemen -> [(System, x, Viertel je Minute, sicher)]"""
    aus = []
    for nr, y, w in zeilen:
        text = " ".join(t for *_, t in w)
        ort = lambda i: w[min(len(w) - 1, text[:i].count(" "))][0]
        m = re.search(METRONOM, text)
        if m and 30 <= int(m[1]) <= 240:
            zahl = (int(m[1]) + int(m[2])) / 2 if m[2] and int(m[1]) < int(m[2]) <= 240 else int(m[1])
            z, n = map(int, (takt or "4/4").split("/"))
            x0, x1, _ = w[min(len(w) - 1, text[:m.start()].count(" "))]
            wert = None if bild is None else notenwert(bild, x0, x1, y, q)
            # Note nicht erkannt: ueblich ist der Grundschlag der Taktart
            faktor = 1.5 if n == 8 and z % 3 == 0 and z > 3 and zahl < 150 else .5 if n == 8 and zahl >= 150 else 2 if n == 2 and zahl < 126 else 1
            v = round(zahl * (wert or faktor))
            if 30 <= v <= 300:
                aus.append((nr, ort(m.start()), v, True))
            continue
        for muster, v in TEMPOWORT:
            m = re.search(muster, text.lower())
            if m:
                aus.append((nr, ort(m.start()), v, False))
                break
    # steht im System eine Zahl, gilt sie; "Moderately" in der Zeile daneben darf sie nicht ueberschreiben
    mit = {a[0] for a in aus if a[3]}
    return [a for a in aus if a[3] or a[0] not in mit]


def zuordnen(xe, xk):
    """Zeitpunkte (gelesene x) monoton auf Kopfspalten legen; jede Spalte hoechstens einmal, Auslassen kostet"""
    n, m = len(xe), len(xk)
    if not n or not m:
        return [None] * n
    weit = 130.
    C = np.full((n + 1, m + 1), 1e9)
    C[0] = 0
    W = np.zeros((n + 1, m + 1), int)
    for i in range(1, n + 1):
        C[i, 0], W[i, 0] = C[i - 1, 0] + weit, 1
        for j in range(1, m + 1):
            w = (C[i - 1, j - 1] + abs(xe[i - 1] - xk[j - 1]), C[i - 1, j] + weit, C[i, j - 1] + 8)
            W[i, j] = int(np.argmin(w))
            C[i, j] = w[W[i, j]]
    aus, i, j = [None] * n, n, m
    while i:
        w = W[i, j] if j else 1
        if w == 0:
            aus[i - 1] = float(xk[j - 1])
            i, j = i - 1, j - 1
        elif w == 1:
            i -= 1
        else:
            j -= 1
    return aus


def lage(linien, vek, breite):
    """Notensysteme und Notenkoepfe einer Seite in Bildpunkten des abgelegten Bildes"""
    H, W, formen = vek[:3]
    f = breite / W
    li = sorted(([float(s[0]) * f, float(s[1]) * f, [float(y) * f for y in s[2]], float(s[3]) * f] for s in linien), key=lambda s: s[2][0])
    q = float(np.median([s[3] for s in li])) / f if li else 1.
    return dict(linien=li, koepfe=(koepfe(formen, q) * f).round(1).tolist())


def verbunden(bild, a, b, q):
    """steht links der gemeinsame Anfangsstrich von Notenzeile a bis zur naechsten Zeile b?"""
    x0, x1 = int(max(0, min(a[0], b[0]) - q)), int(max(a[0], b[0]) + 1.5 * q)
    z = bild[int(a[2][4]):int(b[2][0]), x0:x1] < 140
    if not z.size:
        return False
    return bool((z | np.roll(z, 1, 1) | np.roll(z, -1, 1)).mean(0).max() > .9)


def gruppieren(bild, li, n, erwartet, q):
    """Notenzeilen zu Systemen; meist alle gleich gross, aber ein Vorspiel ohne Gesang hat eine Zeile weniger"""
    gleich = [li[i:i + n] for i in range(0, len(li), n)]
    if len(li) % n == 0 and len(gleich) == erwartet or not li:
        return gleich
    s = [[li[0]]]
    for a, b in zip(li, li[1:]):
        if verbunden(bild, a, b, q):
            s[-1].append(b)
        else:
            s.append([b])
    return s if len(s) == erwartet and max(map(len, s)) <= n else gleich


def umsetzen(G, zeilen, n):
    """System mit weniger Zeilen als Stimmen: homr zaehlt von oben, das Klavier steht aber unten"""
    da = sorted({a[3] for t in G for a in t["noten"] if a[2] is not None})
    if zeilen >= n or not da or len(da) > zeilen:
        return
    neu = {st: n - zeilen + (da.index(st) if len(da) == zeilen else min(st, zeilen - 1)) for st in da}
    for t in G:
        t["noten"] = [(*a[:3], neu.get(a[3], a[3]), *a[4:]) for a in t["noten"] if a[2] is not None or a[3] in neu]


def seite(musicxml, bild, ort, gruppen_je=None):
    """gelesene Noten, abgelegtes Bild, lage(), ggf. Zeilen je System aus zeilen.richten -> dict"""
    T, stimmen = lesen(musicxml)
    li = ort["linien"]
    q = float(np.median([s[3] for s in li])) if li else 1.
    H, W = bild.shape
    K = np.array(ort["koepfe"], float).reshape(-1, 2)
    n = len(stimmen)
    gruppen = []
    for t in T:
        if t["neu"] or not gruppen:
            gruppen.append([])
        gruppen[-1].append(t)
    if gruppen_je:
        folge = iter(li)
        systeme = [[next(folge) for _ in range(g)] for g in gruppen_je]
    else:
        systeme = gruppieren(bild, li, n, len(gruppen), q)
    passend = len(gruppen) == len(systeme) and (len(li) % n == 0 or len({len(s) for s in systeme}) > 1 and max(map(len, systeme)) <= n)
    if passend:
        for s, G in zip(systeme, gruppen):
            umsetzen(G, len(s), n)
    meldung = [] if passend else [f"{len(gruppen)} gelesene, {len(systeme)} gezeichnete Systeme"]
    def striche_von(a, b):
        """taktstriche(); in einer einzelnen Zeile ist ein Strich, an dem ein Kopf haengt, ein Notenhals (Terzenstapel ueber das ganze System)"""
        x = taktstriche(bild, a, b, q)
        if a is not b or not len(K):
            return x
        im = K[(K[:, 1] > a[2][0] - q) & (K[:, 1] < a[2][4] + q), 0]
        return [v for v in x if not len(im) or np.abs(im - v).min() > .8 * q]      # Taktstrich zum Kopf: mindestens eine Kopfbreite

    def striche_je(s, anzahl):
        """rechter Rand jedes Takts eines Systems; anzahl = gelesene Takte"""
        striche = striche_von(s[-2] if len(s) > 1 else s[0], s[-1])
        links, rechts = min(x[0] for x in s), max(x[1] for x in s)
        if striche and striche[0] - links < 3 * q:
            striche = striche[1:]
        if not striche or rechts - striche[-1] > 3 * q:
            striche.append(rechts)
        if len(s) > 1 and len(striche) != anzahl:                 # ohne durchgezogene Taktstriche: was in jeder Zeile an derselben Stelle steht
            je = [striche_von(z, z) for z in s]
            x = [v for v in je[0] if v - links >= 3 * q and all(any(abs(v - w) < q for w in andere) for andere in je[1:])]
            x += [rechts] if not x or rechts - x[-1] > 3 * q else []
            if len(x) == anzahl:
                striche = x
        return striche

    fehlt = []
    if not passend:                                               # je Stimme zuordnen; unsichere Systeme bleiben weg
        systeme = systeme if gruppen_je else systemzahl.gezeichnet(bild, li, n, q, verbunden) or []
        if systeme:
            gruppen, stimmen = systemzahl.richten(musicxml, systeme, lambda s, k: [min(x[0] for x in s)] + striche_je(s, k), lesen, q)
            n = len(stimmen)
            for s, G in zip(systeme, gruppen):
                umsetzen(G, len(s), n)
        else:
            gruppen = []
        fehlt = [nr + 1 for nr, G in enumerate(gruppen) if not G]
    # ist schon das Bild nicht in Systeme teilbar, fehlt die ganze Seite
    zahl = len(systeme) or (0 if passend else max(1, round(len(li) / max(1, n))))
    fehlt = fehlt if systeme else list(range(1, zahl + 1))

    aus = []
    for nr, (s, G) in enumerate(zip(systeme, gruppen)):
        if not G:
            continue
        striche = striche_je(s, len(G))
        links, rechts = min(x[0] for x in s), max(x[1] for x in s)
        gut = len(striche) == len(G)
        if not gut:
            meldung.append(f"System {nr + 1}: {len(G)} Takte gelesen, {len(striche)} gezeichnet")
        o, u = s[0][2][0] - 3 * q, s[-1][2][4] + 3 * q
        for j, t in enumerate(G):
            zeiten = sorted({a[0] for a in t["noten"]})
            xe = [float(np.median([a[4] for a in t["noten"] if a[0] == v and a[4] is not None] or [np.nan])) for v in zeiten]
            if gut:
                a, b = (striche[j - 1] if j else links), striche[j]
            else:
                a, b = min(xe, default=links) - q, (min((x[4] for x in G[j + 1]["noten"] if x[4]), default=rechts) if j + 1 < len(G) else rechts)
            im = K[(K[:, 0] > a + .3 * q) & (K[:, 0] < b) & (K[:, 1] > o) & (K[:, 1] < u)] if len(K) else K
            sp = np.sort(im[:, 0])
            sp = [float(np.median(g)) for g in np.split(sp, np.flatnonzero(np.diff(sp) > .8 * q) + 1)] if len(sp) else []
            klang = [i for i, v in enumerate(zeiten) if any(x[0] == v and x[2] is not None for x in t["noten"])]
            r = zuordnen([xe[i] for i in klang], sp)
            ort = {zeiten[i]: v for i, v in zip(klang, r) if v is not None}
            laenge = t["soll"] if t["laenge"] <= t["soll"] + 1e-6 and t["laenge"] > .5 * t["soll"] else t["laenge"]
            erste = min(ort.values(), default=a + (5 if j == 0 else 1.5) * q)
            punkte = [(0., ort.get(0., min(erste, max(a + 1.2 * q, min((x for x in xe if x == x), default=erste)))))]
            for v, x in sorted(ort.items()):
                if v > 0 and x > punkte[-1][1]:
                    punkte.append((v, x))
            punkte.append((laenge, max(b, punkte[-1][1] + 1)))
            aus.append(dict(system=nr, o=round(o / H, 4), u=round(u / H, 4), laenge=laenge, punkte=[(round(v, 3), round(x / W, 4)) for v, x in punkte],
                            wdh=t["wdh"], x=(a, b), passt=abs(t["laenge"] - t["soll"]) < 1e-6,
                            noten=[(round(v, 3), round(d, 3), h, st, "stop" in bo, "start" in bo) for v, d, h, st, _, bo in t["noten"] if h is not None]))
    # 1. Schluss: vom Wiederholungszeichen rueckwaerts bis zum Haken der Klammer
    for i, t in enumerate(aus):
        j, nr = i, t["system"]
        if "r" not in t["wdh"]:
            continue
        a, b = t["x"]
        while True:
            links = min(x[0] for x in systeme[nr])
            h = klammer(bild, systeme[nr][0][2][0], a, b, links, q, systeme[nr - 1][-1][2][4] if nr else 0)
            if h is None:
                break
            h, y = h
            while j > 0 and aus[j]["system"] == nr and aus[j]["x"][0] > h + 2 * q and aus[j - 1]["system"] == nr:
                j -= 1
            for k in range(j, i + 1):
                aus[k]["schluss"] = 1
            if h > links + 3 * q:
                oft = spruenge.klammerzahl(bild, h, y, systeme[nr][0][2][0], q, TESS)                     # "1.2." gilt fuer beide Durchgaenge
                if oft > 1:
                    t["oft"] = oft
            if h > links + 3 * q or j == 0 or aus[j - 1]["system"] != nr - 1:
                break
            j, nr = j - 1, nr - 1
            a, b = aus[j]["x"]
    hoehen = [(s[0][2][0], s[-1][2][4]) for s in systeme]
    zeilen = textzeilen(bild, hoehen, q) if hoehen else []
    zeichen = spruenge.zeichen(bild, hoehen, zeilen, aus, q)
    for nr, x, v, sicher in tempi(zeilen, next((t["takt"] for t in T if t["takt"]), ""), bild, q):
        ziel = [t for t in aus if t["system"] == nr and t["x"][1] > x + 3 * q]
        if ziel and (sicher or "tempo" not in ziel[0]):
            ziel[0]["tempo"] = v
    for t in aus:
        del t["x"]
        if not t["wdh"]:
            del t["wdh"]
    return dict(takte=aus, stimmen=stimmen, meldung=meldung, zeichen=zeichen, passend=passend, systeme=zahl, fehlt=fehlt, treffer=sum(len(t["punkte"]) - 2 for t in aus))


def stueck(ordner):
    """abgelegtes Stueck -> (Zahl der Takte, '') und spiel.json, oder (0, Grund)"""
    o = pathlib.Path(ordner)
    n = len(json.loads((o / "seiten.json").read_text("utf-8")))
    S = []
    for i in range(1, n + 1):
        if not (o / f"lage_{i}.json").is_file() or not (o / f"neu_{i}.musicxml").is_file():
            return 0, f"Seite {i}: keine Lage oder keine Noten"
    N = [o / f"neu_{i}.musicxml" for i in range(1, n + 1)]
    B = [cv2.imdecode(np.fromfile(o / f"neu_{i}.webp", np.uint8), cv2.IMREAD_GRAYSCALE) for i in range(1, n + 1)]
    L = [json.loads((o / f"lage_{i}.json").read_text("utf-8")) for i in range(1, n + 1)]
    for x in L:
        x["linien"] = systemzahl.echte(x["linien"])                                  # Griffbilder sind keine Notenzeilen
    Z = zeilen.richten(N, B, [x["linien"] for x in L])                               # Notenzeilen, die homr als eigene Systeme gelesen hat
    for i, (neu, _, _) in enumerate(Z, 1):
        if neu:
            N[i - 1] = o / f"stimmen_{i}.musicxml"
            N[i - 1].write_bytes(neu)
    for i, neu in enumerate(stimmen.richten(N, B, [x["linien"] for x in L]), 1):      # Klavier, das homr als Gesang gelesen hat
        ziel = o / f"stimmen_{i}.musicxml"                                            # der Export nimmt dieselbe Fassung
        if neu:
            ziel.write_bytes(neu)
        elif not Z[i - 1][0]:
            ziel.unlink(missing_ok=True)
        N[i - 1] = ziel if neu else N[i - 1]
    for i, (datei, bild, ort) in enumerate(zip(N, B, L), 1):
        s = seite(datei, bild, ort, Z[i - 1][1])
        S.append(s)
    # ist mehr als die Haelfte nicht zuzuordnen, ist es kein Abspielen mehr
    weg = [(s["systeme"], s.pop("fehlt")) for s in S]
    ohne = systemzahl.bericht(weg)
    if 2 * sum(len(f) for _, f in weg) > sum(k for k, _ in weg):
        i = next(i for i, (_, f) in enumerate(weg) if f)
        return 0, f"Seite {i + 1}: {S[i]['meldung'][0]}"
    for s in S:
        del s["systeme"]
    T = [t for s in S for t in s["takte"]]
    gut = sum(t["passt"] for t in T) / max(1, len(T))
    if len(T) < 2 or gut < GENUG:
        return 0, f"nur {gut:.0%} der Takte gehen auf"
    # eine Seite mit weniger Systemen (etwa ein Vorspiel ohne Gesang): von unten zuordnen, das Klavier steht immer unten
    viele = max((s["stimmen"] for s in S), key=len)
    for s in S:
        ab = len(viele) - len(s["stimmen"])
        for t in s["takte"]:
            t["noten"] = [(a[0], a[1], a[2], a[3] + ab, *a[4:]) for a in t["noten"]]
    sprung, unklar = spruenge.plan(S)
    (o / "spiel.json").write_text(json.dumps(dict(stimmen=viele, seiten=S, sprung=sprung, unklar=unklar, **({"fehlt": ohne} if ohne else {}),
                                               zeilenhinweise=[f"Seite {i}: {z[2]}" for i, z in enumerate(Z, 1) if z[2]]), ensure_ascii=False), "utf-8")
    return len(T), "ohne " + ", ".join(ohne) if ohne else ""


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(a, *stueck(a), flush=True)
