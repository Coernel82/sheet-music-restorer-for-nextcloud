"""Liedtext aus dem Seitenbild: die Zeilen unter der obersten Notenzeile jedes Systems mit Tesseract lesen (Wortkaesten),
an Trennstrichen in Silben teilen, mit RapidOCR bestaetigen und jede Silbe der Note zuordnen, unter der sie steht. Ein
Lesefehler bleibt so auf eine Silbe beschraenkt. Was nicht sicher ist, bleibt weg. Alle Laengen in Notenlinienabstaenden (q)."""
import difflib
import functools
import json
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as X

import cv2
import numpy as np

TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
SPRACHEN = dict(en="eng", de="deu", it="ita", es="spa", fr="fra", la="lat")
SICHER = 75         # Tesseract-Sicherheit, ab der eine Zeile als Text gilt
ALLEIN = 93         # so sicher gilt ein Wort auch ohne Bestaetigung durch die zweite Erkennung
STUFEN = 1.2        # Tonstufen: so weit darf eine Note vom ueblichen Versatz Druck/Lesung ihres Systems abweichen
STAND = 1           # hochzaehlen, wenn sich die Lesung aendert (verwirft die gespeicherten Zeilen)
NAH = 1.2           # q zwischen Silbe und Notenkopf; eine Silbe steht unter ihrem Kopf, der Kopf ist 1,3 q breit
WEIT = 2.5          # q: bis hier darf die Ausrichtung eine Silbe auf eine Note legen (dann verworfen, aber Note belegt)
ZEILE = .8          # q: Woerter naeher beieinander stehen auf derselben Zeile (Strophenabstand ist mindestens 1,2 q)
DYNAMIK = re.compile(r"^(p{1,3}|f{1,3}|m[pf]|sfz?|fp|rit\.?|cresc\.?|dim\.?|a tempo|D\.[SC]\..*|Coda|Fine)$", re.I)


def streifen(bild, oben, unten, q):
    """Bildstreifen zwischen Gesangszeile und naechster Zeile ohne Boegen, Haelse, Verlaengerungsstriche"""
    s = bild[int(oben):int(unten)].copy()
    n, marken, st, _ = cv2.connectedComponentsWithStats((s < 160).astype(np.uint8))
    weg = np.flatnonzero((st[:, 3] > 2.2 * q) | (st[:, 2] > 3.5 * q))
    s[np.isin(marken, weg[weg > 0])] = 255
    return s


def lesen(s, q, sprache):
    """Streifen -> [(x0, x1, y, Wort, Sicherheit)] in Streifenkoordinaten"""
    f = 30 / q                                              # Kleinbuchstaben dann etwa 25 bis 30 Bildpunkte
    g = cv2.copyMakeBorder(cv2.resize(s, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    r = subprocess.run([TESS, "stdin", "stdout", "-l", sprache, "--psm", "6", "tsv"], input=cv2.imencode(".png", g)[1].tobytes(),
                       capture_output=True, timeout=120, creationflags=0x08000000, check=True)
    aus = []
    for z in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        z = z.split("\t")
        if len(z) == 12 and z[0] == "5" and z[11].strip():
            x, y, b, h = (int(v) for v in z[6:10])
            aus.append(((x - 20) / f, (x + b - 20) / f, (y + h / 2 - 20) / f, z[11].strip(), float(z[10])))
    return aus


def zeilen(woerter, q):
    """nach Hoehe zu Textzeilen buendeln, jede von links nach rechts"""
    aus = []
    for w in sorted(woerter, key=lambda w: w[2]):
        if aus and w[2] - np.median([a[2] for a in aus[-1]]) < ZEILE * q:
            aus[-1].append(w)
        else:
            aus.append([w])
    return [sorted(z) for z in aus]


@functools.lru_cache(maxsize=1)
def zweitleser():
    """RapidOCR wie in akkorddruck: nur Zeichenerkennung, CPU, mitgelieferte Modelle"""
    from rapidocr import RapidOCR
    return RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 1, "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                            "Global.log_level": "error"})


def zweitlesung(s, zeile, q):
    """dieselbe Zeile als Ganzes mit dem zweiten Programm lesen"""
    y = np.median([w[2] for w in zeile])
    a = s[max(0, int(y - q)):int(y + q), max(0, int(zeile[0][0] - q)):int(max(w[1] for w in zeile) + q)]
    from rapidocr.utils.process_img import ResizeImgError
    try:
        r = zweitleser()(cv2.cvtColor(a, cv2.COLOR_GRAY2BGR), use_det=False, use_cls=False, use_rec=True)
    except ResizeImgError:                                      # Zeile sehr lang und flach: ohne zweite Lesung weiter
        return ""
    return " ".join(r.txts or ())


def bestaetigen(S, zweit):
    """Silbe gilt als bestaetigt, wenn ihre Buchstaben in gleicher Folge auch in der zweiten Lesung stehen; die
    Gross-/Kleinschreibung kommt dann von dort. Einzelbuchstaben ("I", "a") muessen dort auch Nachbarn treffen."""
    a = [(i, k) for i, s in enumerate(S) for k, z in enumerate(s["text"]) if z.isalnum()]
    b = [z for z in zweit if z.isalnum()]
    m = difflib.SequenceMatcher(None, [S[i]["text"][k].lower() for i, k in a], [z.lower() for z in b], autojunk=False)
    paar = {x + d: y + d for x, y, n in m.get_matching_blocks() for d in range(n)}
    for i, s in enumerate(S):
        x = [n for n, (j, _) in enumerate(a) if j == i]
        s["gleich"] = bool(x) and all(n in paar for n in x) and paar[x[-1]] - paar[x[0]] == len(x) - 1
        if s["gleich"]:
            t = list(s["text"])
            for n in x:
                t[a[n][1]] = b[paar[n]]
            s["text"] = "".join(t)


def silben(zeile):
    """Woerter einer Zeile -> [dict(x0, x1, text, vor, nach, sicher)]; vor/nach = haengt am Nachbarn"""
    aus, strich = [], False
    for x0, x1, _, t, c in zeile:
        t = t.replace("—", "-").replace("–", "-").replace("_", "").replace("|", "I").replace("’", "'").replace("‘", "'")
        if not t or DYNAMIK.match(t):
            continue
        cw = (x1 - x0) / max(1, len(t))                     # Silben in einem Kasten: Lage nach Zeichenzahl
        for m in re.finditer(r"-+|[^-]+", t):
            s = m[0]
            if s[0] == "-":
                strich = True
                if aus:
                    aus[-1]["nach"] = True
            elif any(z.isalpha() for z in s):
                gut = not re.search(r"[^\w'.,;:!?\"()…]|\d|_", s)
                aus.append(dict(x0=x0 + m.start() * cw, x1=x0 + m.end() * cw, text=s, vor=strich, nach=False, sicher=c if gut else 0))
                strich = False
    return aus


def ausrichten(S, N, q):
    """Silben (Lage) monoton auf Noten-x legen, Noten duerfen leer bleiben (Melisma) -> [(Index der Note | None, Abstand in q)]"""
    def d(s, x):                                            # mittig unter dem Kopf, bei Melismen linksbuendig mit ihm
        return min(abs((s["x0"] + s["x1"]) / 2 - x), abs(s["x0"] - (x - .65 * q))) / q
    n, m = len(S), len(N)
    C = np.zeros((n + 1, m + 1))
    C[:, 0] = np.arange(n + 1) * WEIT
    W = np.zeros((n + 1, m + 1), int)
    W[:, 0] = 1
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            a = d(S[i - 1], N[j - 1])
            k = (C[i - 1, j - 1] + a if a <= WEIT else 1e9, C[i - 1, j] + WEIT, C[i, j - 1])
            W[i, j] = int(np.argmin(k))
            C[i, j] = k[W[i, j]]
    aus, i, j = [(None, 0.)] * n, n, m
    while i:
        w = W[i, j]
        if w == 0:
            aus[i - 1] = (j - 1, d(S[i - 1], N[j - 1]))
            i, j = i - 1, j - 1
        elif w == 1:
            i -= 1
        else:
            j -= 1
    return aus


def takte(part):
    """oberste Notenzeile der Stimme -> je Takt [(Zeit in Vierteln, note)] ohne Pausen, Vorschlaege, Akkordtoene"""
    teil, aus = 1, []
    for m in part.findall("measure"):
        t, T = 0., {}
        for e in m:
            if e.tag == "attributes":
                teil = int(e.findtext("divisions") or teil)
            elif e.tag in ("backup", "forward"):
                t += int(e.findtext("duration")) / teil * (1 if e.tag == "forward" else -1)
            elif e.tag == "note" and e.find("grace") is None and e.find("chord") is None:
                if e.find("pitch") is not None and e.findtext("staff", "1") == "1":
                    T.setdefault(round(t, 3), e)
                t += int(e.findtext("duration") or 0) / teil
        aus.append(sorted(T.items(), key=lambda a: a[0]))
    return aus


def notenlagen(T, spiel, koepfe, oben, unten, q, W):
    """-> [(x in Bildpunkten, note)] eines Systems. Stimmen je Takt Zahl der gedruckten Koepfe auf der Zeile und gelesene
    Noten ueberein, gilt der Druck; sonst die Zeitachse aus spiel.json, und nur wo sie den Zeitpunkt selbst kennt."""
    aus, K = [], sorted(x for x, y in koepfe if oben - 3 * q < y < unten + 3 * q)
    for noten, takt in zip(T, spiel):
        p = {round(t, 3): x * W for t, x in takt["punkte"]}
        a, b = takt["punkte"][0][1] * W - 1.5 * q, takt["punkte"][-1][1] * W
        k = [x for x in K if a < x < b]
        if len(k) == len(noten) and all(b_ - a_ > .9 * q for a_, b_ in zip(k, k[1:])):
            aus += [(x, e) for x, (_, e) in zip(k, noten)]
        else:
            aus += [(p[t], e) for t, e in noten if t in p]
    return sorted(aus, key=lambda a: a[0])


def anhaengen(note, strophe, s):
    l = X.Element("lyric", number=str(strophe))
    X.SubElement(l, "syllabic").text = ("middle" if s["nach"] else "end") if s["vor"] else "begin" if s["nach"] else "single"
    X.SubElement(l, "text").text = s["text"]
    i = next((i for i, c in enumerate(note) if c.tag in ("play", "listening")), len(note))
    note.insert(i, l)


def systeme(spiel, lage, H):
    """-> (q, [(Nr, Taktindizes, oberste Notenzeile, naechste Notenzeile)]) aus spiel.json und lage"""
    linien = lage["linien"]                                 # [x0, x1, [5 Linien], q]
    q = float(np.median([s[3] for s in linien]))
    gruppen, aus = {}, []
    for i, t in enumerate(spiel["takte"]):
        gruppen.setdefault(t["system"], []).append(i)
    for nr, idx in sorted(gruppen.items()):
        o = spiel["takte"][idx[0]]["o"] * H + 3 * q         # oberste Linie des Systems
        k = min(range(len(linien)), key=lambda i: abs(linien[i][2][0] - o))
        if abs(linien[k][2][0] - o) <= q and k + 1 < len(linien):
            aus.append((nr, idx, linien[k], linien[k + 1]))
    return q, aus


def lies_seite(bild, lage, spiel, sprache):
    """-> [(System, [[Silbe, ...] je Textzeile])]; der teure Teil, haengt nur am Bild"""
    q, S_ = systeme(spiel, lage, bild.shape[0])
    aus = []
    for nr, _, a, b in S_:
        y0, y1 = a[2][4] + .5 * q, b[2][0] - .5 * q
        if y1 - y0 < 1.5 * q:
            continue
        st = streifen(bild, y0, y1, q)
        zz = []
        for z in zeilen(lesen(st, q, sprache), q):
            S = silben(z)
            if not S:
                continue
            bestaetigen(S, zweitlesung(st, z, q))
            # kein Text (Notenreste): weder ein sicheres noch ein bestaetigtes Wort aus mehreren Buchstaben
            if any(sum(c.isalpha() for c in s["text"]) > 1 and s["sicher"] > 0 and (s["gleich"] or s["sicher"] >= SICHER) for s in S):
                for s in S:
                    s["y"] = round(float(y0 + np.median([w[2] for w in z])))
                zz.append(S)
        aus.append((nr, zz))
    return aus


def versatz(note, x, koepfe, linien, q):
    """gedruckte minus gelesene Tonstufe der Note bei x (G-Schluessel als Bezug); None ohne gezeichneten Kopf"""
    p = note.find("pitch")
    stufe = int(p.findtext("octave")) * 7 + "CDEFGAB".index(p.findtext("step")) - 30          # 0 = E4, unterste Linie
    k = [(linien[4] - y) / (q / 2) - stufe for kx, y in koepfe if abs(kx - x) < .8 * q and linien[0] - 3 * q < y < linien[4] + 3 * q]
    return float(min(k, key=abs)) if k else None


def setzen(wurzel, gelesen, lage, spiel, groesse):
    """gelesene Zeilen einer Seite in die erste Stimme eintragen -> Protokoll je Textzeile"""
    T = takte(wurzel.find("part"))
    # ohne gezeichnete Koepfe (Seite nur gesaeubert) ist die Lage der Noten zu ungenau: die Vermerke des Notenlesers
    # liegen oft um eine Note daneben
    if len(T) != len(spiel["takte"]) or not lage["koepfe"]:
        return []
    H, W = groesse
    q, S_ = systeme(spiel, lage, H)
    gelesen = dict(gelesen)
    log = []
    for nr, idx, a, _ in S_:
        N = notenlagen([T[i] for i in idx], [spiel["takte"][i] for i in idx], lage["koepfe"], a[2][0], a[2][4], q, W)
        if not N:
            continue
        strophe, wahl = 0, []
        for S in gelesen.get(nr, []):
            paare = ausrichten(S, [x for x, _ in N], q)
            nah = [j is not None and d <= NAH for j, d in paare]
            if sum(nah) < .6 * len(S):                      # Zeile steht nicht unter den Noten: Anweisung, Rechtevermerk
                continue
            gut = [n and (s["gleich"] or s["sicher"] >= ALLEIN and len(s["text"]) > 1) for s, n in zip(S, nah)]
            # eine Strophe zaehlt nur, wenn etwas gesetzt wird; sonst verschieben Reste die Nummern
            strophe += any(gut)
            eintrag = dict(system=nr, strophe=strophe, y=S[0]["y"], silben=[])
            for s, (j, d), g in zip(S, paare, gut):
                e = dict(text=s["text"], x=round((s["x0"] + s["x1"]) / 2), sicher=round(s["sicher"]), gleich=s["gleich"],
                         abstand=round(float(d), 2), note=None if j is None else round(float(N[j][0])), gesetzt=bool(g))
                eintrag["silben"].append(e)
                if g:
                    wahl.append((e, s, strophe, N[j], versatz(N[j][1], N[j][0], lage["koepfe"], a[2], q)))
            log.append(eintrag)
        # Gegenprobe Tonhoehe: ein falsch gelesener Schluessel verschiebt alle Noten gleich; weicht eine allein ab,
        # hat homr dort eine Note zu viel oder zu wenig, und die Silbe saesse auf der falschen
        v = [w[4] for w in wahl if w[4] is not None] or [0]
        for e, s, stro, (_, note), d in wahl:
            if d is None or abs(d - np.median(v)) > STUFEN:      # ohne gedruckten Kopf an der Stelle: unsicher
                e["gesetzt"] = False
            else:
                anhaengen(note, stro, s)
    return log


def eintragen(o, seiten, nummern, sprache):
    """Liedtext in die Seitenwurzeln (VOR dem Verbinden) eintragen -> (Protokoll, Grund). o = Ordner des Stuecks mit
    spiel.json, neu_<n>.webp, lage_<n>.json; die Lesung wird dort als silben_<n>.json gemerkt."""
    o = pathlib.Path(o)
    if not (o / "spiel.json").is_file():
        return [], "kein spiel.json"
    spiel = json.loads((o / "spiel.json").read_text("utf-8"))
    namen = [n for n, _ in spiel["stimmen"]]
    if namen[0] != "Voice" or "Piano" not in namen:
        return [], "keine Gesangsstimme ueber dem Klavier"
    sp = "+".join(SPRACHEN[s] for s in (sprache or "").split("+") if s in SPRACHEN) or "eng+ita+deu"
    log = []
    for n, w in zip(nummern, seiten):
        if n > len(spiel["seiten"]) or w.findtext("part-list/score-part/part-name") != "Voice":
            continue
        bild, lage, merk = o / f"neu_{n}.webp", o / f"lage_{n}.json", o / f"silben_{n}.json"
        stand = [STAND, sp, bild.stat().st_mtime_ns, lage.stat().st_mtime_ns, (o / "spiel.json").stat().st_mtime_ns]
        alt = json.loads(merk.read_text("utf-8")) if merk.is_file() else {}
        lage = json.loads(lage.read_text("utf-8"))
        if not lage["koepfe"]:                      # spart die Lesung, setzen() wuerde nichts eintragen
            continue
        if alt.get("stand") != stand:
            b = cv2.imdecode(np.fromfile(bild, np.uint8), cv2.IMREAD_GRAYSCALE)
            alt = dict(stand=stand, groesse=b.shape, zeilen=lies_seite(b, lage, spiel["seiten"][n - 1], sp))
            merk.write_text(json.dumps(alt, ensure_ascii=False, default=float), "utf-8")
        log += [dict(seite=n, **e) for e in setzen(w, alt["zeilen"], lage, spiel["seiten"][n - 1], alt["groesse"])]
    return log, sp
