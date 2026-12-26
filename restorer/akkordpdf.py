"""Vorgeschlagene Akkordsymbole als Vektortext ueber die oberste Notenzeile jedes Systems ins PDF setzen.
Buchstaben und Ziffern in Helvetica-Bold (Standardschrift, kennt jeder Betrachter), ♯ und ♭ als eigene Umrisse, weil sie dort fehlen.
Der Platz wird im gerenderten Seitenbild gesucht; damit zaehlen CropBox und Drehung von selbst. Die Vorlage wird nur gelesen."""
import json
import os
import pathlib

import numpy as np
import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

UNSICHER = .6                                    # wie static/akkorde.js
# Breiten aus Helvetica-Bold.afm (1000 = Schriftgroesse), ♯ und ♭ nach den Umrissen unten
BREITE = dict(A=722, B=722, C=722, D=722, E=667, F=611, G=778, a=556, d=611, g=611, i=278, j=278, m=889, s=556, u=611,
              **{str(z): 556 for z in range(10)}, **{"/": 278, "(": 333, ")": 333, " ": 200, "♯": 500, "♭": 440})
HOEHE = {"g": (-218, 560), "j": (-214, 725), "/": (-19, 737), "(": (-208, 734), ")": (-208, 734), "♯": (-60, 750), "♭": (0, 760)}
NORMAL = (-14, 732)                              # Rundungen ragen etwas ueber Grund- und Oberlinie (718)
KAPITAL = 1.7                                    # Hoehe der Grossbuchstaben in Zwischenraeumen: wie in Liederbuechern, gut neben den Koepfen lesbar
LUFT = (.35, .2)                                 # Abstand zur Tinte in Zwischenraeumen; der knappe nur, bevor ein Symbol entfaellt
STUFEN = (1., .85, .7)                           # kleiner als 0,7 (1,2 Zwischenraeume) liest niemand mehr vom Notenpult
ABSTAND = .8                                     # zwischen Symbolen: mehr als ein Wortzwischenraum, sonst liest man zwei als eines
# ♯: zwei Staender, zwei steigende Balken, alle gegen den Uhrzeigersinn (Fuellregel "nonzero" vereinigt sie)
KREUZ = ("130 -60 55 750 re 315 0 55 750 re 45 150 m 455 265 l 455 370 l 45 255 l h "
         "45 420 m 455 535 l 455 640 l 45 525 l h f")
# ♭: Hals, Bauch aussen gegen den Uhrzeigersinn, innen mit ihm (Loch)
BE = ("70 0 80 760 re 110 0 m 260 100 415 210 415 330 c 415 460 260 470 150 370 c 110 370 l h "
      "150 90 m 150 300 l 220 385 305 390 305 315 c 305 240 240 170 150 90 c h f")


def beschriftung(a):
    """Text samt Klammern fuer Unsichere; None, wenn ein Zeichen nicht gesetzt werden kann"""
    t = str(a["text"]).replace("#", "♯")
    if a.get("sicher", 1) < UNSICHER:            # sicher darf Zahl 0..1 oder False sein
        t = f"({t})"
    return t if t and all(z in BREITE for z in t) else None


def masse(text):
    """(Breite, Unterlaenge nach unten, Hoehe nach oben) je Einheit Schriftgroesse"""
    h = [HOEHE.get(z, NORMAL) for z in text]
    return sum(BREITE[z] for z in text) / 1000, -min(u for u, _ in h) / 1000, max(o for _, o in h) / 1000


def befehle(text, x, y, groesse):
    """PDF-Befehle: Grundlinie links bei (x, y), y nach oben; ActualText, damit Suchen und Kopieren ♯/♭ kennt"""
    aus = [f"/Span <</ActualText <FEFF{text.encode('utf-16-be').hex().upper()}>>> BDC"]
    lauf = ""
    for z in text + "\0":
        if z not in "♯♭\0":
            lauf += z
            continue
        if lauf:
            roh = lauf.replace("(", r"\(").replace(")", r"\)")
            aus.append(f"BT /AkkF {groesse:.3f} Tf {x:.2f} {y:.2f} Td ({roh}) Tj ET")
            x += sum(BREITE[c] for c in lauf) / 1000 * groesse
            lauf = ""
        if z != "\0":
            s = groesse / 1000
            aus.append(f"q {s:.5f} 0 0 {s:.5f} {x:.2f} {y:.2f} cm {KREUZ if z == '♯' else BE} Q")
            x += BREITE[z] * s
    return "\n".join(aus + ["EMC"])


class Blatt:
    """Tinte einer gerenderten Seite; belegte Stellen werden schnell gezaehlt und gesetzte Symbole dazugemalt"""

    def __init__(self, grau, sp):
        self.tinte = grau < 180                  # auch blasse Boegen und Bleistift, Papierton nicht
        self.H, self.W = grau.shape
        self.sp, self.rauschen = sp, int((.15 * sp) ** 2)      # einzelne Scan-Punkte sperren keinen Platz
        self.neu()

    def neu(self):
        self.summe = np.zeros((self.H + 1, self.W + 1), np.int32)
        self.summe[1:, 1:] = self.tinte.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32)

    def frei(self, x0, y0, x1, y1, luft):
        r = luft * self.sp                       # Luft um das Symbol
        a, b, c, d = int(x0 - r), int(y0 - r), int(np.ceil(x1 + r)), int(np.ceil(y1 + r))
        if a < 0 or b < 0 or c > self.W or d > self.H:
            return False
        s = self.summe
        return s[d, c] - s[b, c] - s[d, a] + s[b, a] <= self.rauschen

    def belegen(self, x0, y0, x1, y1):
        self.tinte[max(0, int(y0)):int(np.ceil(y1)), max(0, int(x0)):int(np.ceil(x1))] = True
        self.neu()


def stelle(blatt, wunsch, text, em, grund, gesetzt, luft=LUFT[0]):
    """waagerechte Lage auf gegebener Grundlinie -> Kasten (x0, y0, x1, y1) oder None"""
    sp = blatt.sp
    w, u, o = (v * em for v in masse(text))
    for schub in (0, .5, -.5, 1, -1, 1.5, 2, 2.5):              # erst an der Note, dann ein wenig daneben
        x = max(.3 * sp, min(wunsch + schub * sp, blatt.W - .3 * sp - w))
        if abs(x - wunsch) > 2.6 * sp:
            continue
        # Lesereihenfolge: nie neben ein Symbol desselben Systems quer darueber oder davor rutschen
        if any(x < g["x1"] + ABSTAND * sp and x + w > g["x0"] - ABSTAND * sp or (g["wunsch"] < wunsch) != (g["x0"] < x) for g in gesetzt):
            continue
        k = (x, grund - o, x + w, grund + u)
        if blatt.frei(*k, luft):
            return k
    return None


def system_setzen(blatt, symbole, oben, davor):
    """faellt etwas weg, das ganze System kleiner setzen: lieber etwas kleiner als eine Luecke in der Harmonie
    -> ([dict(text, x0, grund, em, ...)], weggelassen)"""
    beste = None
    for f in STUFEN:
        g, fehlt = zeile_setzen(blatt, symbole, oben, davor, f)
        if beste is None or fehlt < beste[1]:
            beste = g, fehlt
        if not fehlt:
            break
    for g in beste[0]:
        blatt.belegen(g["x0"], g["y0"], g["x1"], g["y1"])
    return beste


def zeile_setzen(blatt, symbole, oben, davor, mass):
    """symbole = [(x-Wunsch, Text)] von links; oben = oberste Linie der Zeile, davor = unterste Linie der Zeile darueber oder None
    mass = Verkleinerung fuer die ganze Zeile; belegt noch nichts"""
    sp = blatt.sp
    voll = mass * KAPITAL * sp / .718
    tief = max(masse(t)[1] for _, t in symbole)
    schritt = max(1., sp / 8)

    def grenze(k):
        """hoechstens 9 Zwischenraeume hoch und nicht so weit, dass es zur Zeile darueber zu gehoeren scheint"""
        return oben - k[3] <= 9 * sp and (davor is None or oben - k[3] <= max(2 * sp, k[1] - davor + 1.5 * sp))

    def grundlinien(u):
        b = oben - .6 * sp - u
        while b > max(0, oben - 12 * sp):
            yield b
            b -= schritt

    def eintrag(i, k, em, grund):
        return dict(nr=i, text=symbole[i][1], wunsch=symbole[i][0], em=em, grund=grund, x0=k[0], y0=k[1], x1=k[2], y1=k[3])

    beste, wert = [], -1e9
    unten = oben - .6 * sp - tief * voll
    for b in grundlinien(tief * voll):                           # gemeinsame Hoehe: moeglichst viele, moeglichst tief
        g = []
        for i, (x, t) in enumerate(symbole):
            k = stelle(blatt, x, t, voll, b, g)
            if k and grenze(k):
                g.append(eintrag(i, k, voll, b))
        w = len(g) / len(symbole) - .02 * (unten - b) / sp       # 1 Zwischenraum hoeher lohnt nur fuer 2 % mehr Symbole
        if g and w > wert:
            beste, wert = g, w
        if len(g) == len(symbole):
            break
    fehlt = 0
    for i, (x, t) in enumerate(symbole):                         # Rest: eigene Hoehe, dann kleiner
        if any(g["nr"] == i for g in beste):
            continue
        for luft, f in ((l, f) for l in LUFT for f in STUFEN if f * mass >= STUFEN[-1] - 1e-9):
            em = voll * f
            treffer = next(((k, b) for b in grundlinien(masse(t)[1] * em) if (k := stelle(blatt, x, t, em, b, beste, luft)) and grenze(k)), None)
            if treffer:
                beste.append(eintrag(i, treffer[0], em, treffer[1]))
                break
        else:
            fehlt += 1
    return beste, fehlt


def seite_setzen(grau, akkorde, lage, breite_pt):
    """eine Seite: grau = sichtbare Seite gerendert, lage mit b (Bildbreite in Punkten von 'linien')
    -> (gesetzt in Renderpixeln, weggelassen)"""
    H, W = grau.shape
    f = W / lage["b"]
    linien = sorted(([y * f for y in s[2]] for s in lage["linien"]), key=lambda y: y[0])
    if not linien:
        return [], len(akkorde)
    sp = float(np.median([(y[4] - y[0]) / 4 for y in linien]))
    blatt = Blatt(grau, sp)
    systeme, fehlt = {}, 0
    for a in akkorde:
        t = beschriftung(a)
        if t is None:
            fehlt += 1
            continue
        # spiel.json: y = oberste Linie des Systems minus drei Zwischenraeume
        z = min(range(len(linien)), key=lambda i: abs(linien[i][0] - 3 * sp - a["y"] * H))
        systeme.setdefault(z, []).append((a["x"] * W - .6 * sp, t))           # linke Kante knapp vor dem Kopf
    aus = []
    for z in sorted(systeme):
        oben = linien[z][0]
        davor = max((y[4] for y in linien if y[4] < oben), default=None)
        g, n = system_setzen(blatt, sorted(systeme[z], key=lambda s: s[0]), oben, davor)
        aus += [dict(x, system=z) for x in g]
        fehlt += n
    return aus, fehlt


def rahmen(seite):
    """sichtbarer Ausschnitt und Drehung -> (Breite, Hoehe wie angezeigt, Matrix 'angezeigt, y nach oben' -> PDF)"""
    m, c = seite.mediabox, seite.cropbox
    x0, y0 = max(float(m.left), float(c.left)), max(float(m.bottom), float(c.bottom))
    x1, y1 = min(float(m.right), float(c.right)), min(float(m.top), float(c.top))
    r = (seite.rotation or 0) % 360
    b, h = (x1 - x0, y1 - y0) if r in (0, 180) else (y1 - y0, x1 - x0)
    return b, h, {0: (1, 0, 0, 1, x0, y0), 90: (0, 1, -1, 0, x1, y0), 180: (-1, 0, 0, -1, x1, y1), 270: (0, -1, 1, 0, x0, y1)}[r]


def anhaengen(w, seite, text):
    """eigenen Inhalt hinter den der Seite; q ... Q, damit deren Zustand nicht auf die Symbole wirkt"""
    def strom(d):
        s = DecodedStreamObject()
        s.set_data(d)
        return w._add_object(s.flate_encode())
    alt = seite.get("/Contents")
    alt = [] if alt is None else list(alt.get_object()) if isinstance(alt.get_object(), ArrayObject) else [seite.raw_get("/Contents")]
    seite[NameObject("/Contents")] = ArrayObject([strom(b"q\n"), *alt, strom(b"\nQ\n" + text.encode("latin-1"))])
    q = seite
    while "/Resources" not in q and "/Parent" in q:
        q = q["/Parent"]
    res = DictionaryObject(q["/Resources"] if "/Resources" in q else {})      # Kopie: Seiten teilen sich die Eintraege oft
    schriften = DictionaryObject(res["/Font"] if "/Font" in res else {})
    schriften[NameObject("/AkkF")] = DictionaryObject({NameObject(k): NameObject(v) for k, v in
        (("/Type", "/Font"), ("/Subtype", "/Type1"), ("/BaseFont", "/Helvetica-Bold"), ("/Encoding", "/WinAnsiEncoding"))})
    res[NameObject("/Font")] = schriften
    seite[NameObject("/Resources")] = res


def erzeuge(quelle_pdf, akkorde, lagen, ziel_pdf):
    """akkorde = [dict(seite ab 0, x, y, text, sicher)] wie akkordvorschlag.fuer_player; lagen = je PDF-Seite der Inhalt von
    lage_<n>.json, ergaenzt um b und h des Bildes (siehe lagen_laden), None = Seite ohne Messung
    -> dict(gesetzt, weggelassen, verkleinert, seiten: je Seite die gesetzten Symbole)"""
    if os.path.abspath(quelle_pdf) == os.path.abspath(ziel_pdf):
        raise ValueError("Die Vorlage wird nicht ueberschrieben")
    r = PdfReader(str(quelle_pdf))
    if r.is_encrypted:
        r.decrypt("")
    w = PdfWriter(clone_from=r)
    bild = pdfium.PdfDocument(str(quelle_pdf))
    stand = dict(gesetzt=0, weggelassen=0, verkleinert=0, seiten={})
    try:
        for n in sorted({a["seite"] for a in akkorde}):
            hier = [a for a in akkorde if a["seite"] == n]
            lage = lagen[n] if 0 <= n < min(len(lagen), len(w.pages)) else None
            if not lage or not lage.get("linien"):
                stand["weggelassen"] += len(hier)
                continue
            seite = w.pages[n]
            bp, hp, matrix = rahmen(seite)
            b = lage.get("b") or bp * 400 / 72                    # ablegen.py schreibt 400 dpi
            h = lage.get("h") or b * hp / bp
            if abs(b / h / (bp / hp) - 1) > .02:                  # Bild und PDF-Seite zeigen nicht dasselbe: lieber nichts
                stand["weggelassen"] += len(hier)
                continue
            zwischen = float(np.median([(s[2][4] - s[2][0]) / 4 for s in lage["linien"]])) * bp / b   # in PDF-Punkten
            mass = min(12 / zwischen, 5000 / max(bp, hp))         # 12 Pixel je Zwischenraum genuegen fuer die Tintensuche
            grau = np.asarray(bild[n].render(scale=mass, grayscale=True).to_pil().convert("L"))
            gesetzt, fehlt = seite_setzen(grau, hier, dict(lage, b=b), bp)
            stand["weggelassen"] += fehlt
            if not gesetzt:
                continue
            kx, ky = bp / grau.shape[1], hp / grau.shape[0]
            voll = max(g["em"] for g in gesetzt)
            stand["verkleinert"] += sum(g["em"] < voll * .99 for g in gesetzt)
            stand["gesetzt"] += len(gesetzt)
            for g in gesetzt:                                     # Anteile der Seite, fuer Tests und Kontrolle
                g["kasten"] = (g["x0"] / grau.shape[1], g["y0"] / grau.shape[0], g["x1"] / grau.shape[1], g["y1"] / grau.shape[0])
            stand["seiten"][n] = gesetzt
            text = "q " + " ".join(f"{v:.4f}" for v in matrix) + " cm 0 g\n" + "\n".join(
                befehle(g["text"], g["x0"] * kx, hp - g["grund"] * ky, g["em"] * ky) for g in gesetzt) + "\nQ\n"
            anhaengen(w, seite, text)
    finally:
        bild.close()
    ziel = pathlib.Path(ziel_pdf)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    halb = ziel.with_name(ziel.name + ".neu")                     # nie ein halbes PDF ausliefern
    with open(halb, "wb") as f:
        w.write(f)
    halb.replace(ziel)
    return stand


def lagen_laden(ordner):
    """abgelegtes Stueck -> lagen fuer erzeuge(); Bildgroessen aus seiten.json"""
    o = pathlib.Path(ordner)
    aus = []
    for i, s in enumerate(json.loads((o / "seiten.json").read_text("utf-8")), 1):
        p = o / f"lage_{i}.json"
        aus.append(dict(json.loads(p.read_text("utf-8")), b=s["b"], h=s["h"]) if p.is_file() else None)
    return aus


def vorlage(ordner, ersatz):
    """PDF zu einem abgelegten Stueck: neu.pdf der Aufbereitung, sonst (ohne Aufbereitung) aus den Seitenbildern nach <ersatz>"""
    o = pathlib.Path(ordner)
    if (o / "neu.pdf").is_file():
        return o / "neu.pdf"
    from PIL import Image
    n = len(json.loads((o / "seiten.json").read_text("utf-8")))
    bilder = [Image.open(o / f"neu_{i}.webp").convert("L") for i in range(1, n + 1)]
    ersatz = pathlib.Path(ersatz)
    ersatz.parent.mkdir(parents=True, exist_ok=True)
    # Breite auf A4: die Bilder ohne Aufbereitung haben keine feste Aufloesung
    bilder[0].save(ersatz, "PDF", save_all=True, append_images=bilder[1:], resolution=bilder[0].width * 72 / 595)
    return ersatz
