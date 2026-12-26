"""Standard-MIDI-Datei (Format 1) aus der verbundenen Partitur: eine Spur fuer Takt und Tempo, dann eine je Stimme (Notensystem)."""
import struct
from fractions import Fraction

from .zusammenfuegen import laenge, partitur

TICKS = 480                 # je Viertel: Achtel-, Sechzehntel- und Quintolen-Teilungen bleiben ganzzahlig
OHNE_ANGABE = 92            # wie im Player
VORSCHLAG = Fraction(1, 8)  # Vorschlag: eine 32stel vor der Hauptnote
INSTRUMENT = dict(Voice=71) # Klarinette wie im Player, sonst Klavier


def merkmale(wurzel):
    """Wiederholungen, Klammern, Spruenge, Tempo je Takt (aus allen Parts)"""
    M = []
    for part in wurzel.findall("part"):
        offen = None
        for i, m in enumerate(part.findall("measure")):
            if i == len(M):
                M.append(dict(vor=False, rueck=0, klammer=None, klang={}))
            for b in m.findall("barline"):
                r, e = b.find("repeat"), b.find("ending")
                if r is not None and r.get("direction") == "forward":
                    M[i]["vor"] = True
                elif r is not None:
                    M[i]["rueck"] = int(r.get("times") or 2)
                if e is not None and e.get("type") == "start":
                    offen = {int(v) for v in e.get("number").replace(" ", "").split(",") if v}
            if offen:
                M[i]["klammer"] = offen
            if any(b.find("ending") is not None and b.find("ending").get("type") != "start" for b in m.findall("barline")):
                offen = None
            for s in m.iter("sound"):
                M[i]["klang"].update(s.attrib)
    return M


def _lauf(M, aus, von, bis):
    fertig, anfang, mal, neu = {}, von, 1, False
    i = von
    while i <= bis:
        t = M[i]
        if neu and not t["klammer"]:
            mal, neu = 1, False
        if t["vor"] and i != anfang:
            anfang, mal = i, 1
        if not t["klammer"] or mal in t["klammer"]:
            aus.append(i)
        if t["rueck"]:
            n = fertig.get(i, 0)
            if n < t["rueck"] - 1:
                fertig[i] = n + 1
                mal, i = n + 2, anfang
                continue
            anfang, neu = i + 1, True
        i += 1


def folge(wurzel, mit=True):
    """Takte in der Reihenfolge, in der sie klingen (wie player.js)"""
    M = merkmale(wurzel)
    if not mit:
        return list(range(len(M)))
    wo = lambda name: [i for i, t in enumerate(M) if name in t["klang"]]
    aus, ab = [], 0
    for von in sorted(set(wo("dacapo") + wo("dalsegno"))):
        if von < ab:
            continue
        nach = max((i for i in wo("segno") if i <= von), default=0) if "dalsegno" in M[von]["klang"] else 0
        raus = [i for i in wo("tocoda") if nach <= i < von]
        coda = [i for i in wo("coda") if i > von]
        fine = [i for i in wo("fine") if nach <= i < von]
        _lauf(M, aus, ab, von)
        bis = raus[-1] if raus and coda else fine[0] if fine else von
        # nach dem Sprung ohne Wiederholungen, gleich in den letzten Schluss
        aus += [i for i in range(nach, bis + 1) if not (M[i]["klammer"] and 1 in M[i]["klammer"])]
        if fine and not (raus and coda):
            return aus
        ab = coda[0] if raus and coda else von + 1
    _lauf(M, aus, ab, len(M) - 1)
    return aus


def noten(wurzel, wiederholungen=True):
    """-> (Spuren [dict(name, programm, noten=[[ab, dauer, hoehe]])], tempi [(ab, bpm)], takte [(ab, '4/4')]); Zeit in Vierteln"""
    namen, T = partitur(wurzel)
    M = merkmale(wurzel)
    systeme = [max([n["system"] for t in T for n in t["teile"][p]["noten"]] + [1]) for p in range(len(namen))]
    spuren, nr_von = [], {}
    for p, name in enumerate(namen):
        for s in range(1, systeme[p] + 1):
            nr_von[p, s] = len(spuren)
            spuren.append(dict(name=name + (f" {s}" if systeme[p] > 1 else ""), programm=INSTRUMENT.get(name, 0), noten=[]))
    # Tempo gilt ab dem gedruckten Ort, auch wenn man dort durch eine Wiederholung wieder vorbeikommt
    gedruckt, bpm = [], None
    for t in M:
        bpm = float(t["klang"].get("tempo") or 0) or bpm
        gedruckt.append(bpm)
    erstes = next((b for b in gedruckt if b), OHNE_ANGABE)
    tempi, takte, offen, zeit = [], [], {}, Fraction(0)
    for i in folge(wurzel, wiederholungen):
        t = T[i]
        b = gedruckt[i] or erstes
        if not tempi or tempi[-1][1] != b:
            tempi.append((zeit, b))
        if not takte or takte[-1][1] != t["takt"]:
            takte.append((zeit, t["takt"]))
        for p, teil in enumerate(t["teile"]):
            for n in teil["noten"]:
                if n["hoehe"] is None:
                    continue
                spur = nr_von[p, n["system"]]
                k = spur, n["hoehe"]
                ab, dauer = zeit + n["ab"], n["dauer"]
                if n["vorschlag"]:
                    spuren[spur]["noten"].append([max(Fraction(0), ab - VORSCHLAG), VORSCHLAG, n["hoehe"]])
                    continue
                vor = offen.get(k) if n["halt"] else None
                if vor and vor[0] + vor[1] == ab:
                    vor[1] += dauer
                    if not n["bindet"]:
                        del offen[k]
                    continue
                neu = [ab, dauer, n["hoehe"]]
                spuren[spur]["noten"].append(neu)
                if n["bindet"]:
                    offen[k] = neu
                else:
                    offen.pop(k, None)
        zeit += laenge(t, i == 0)
    # je Kanal kann ein Ton nur einmal klingen: gleichzeitige Doppel zusammenfassen, Ueberlappungen kuerzen
    for s in spuren:
        je = {}
        for n in sorted(s["noten"], key=lambda n: (n[2], n[0], -n[1])):
            liste = je.setdefault(n[2], [])
            if liste and liste[-1][0] == n[0]:
                continue
            if liste and liste[-1][0] + liste[-1][1] > n[0]:
                liste[-1][1] = n[0] - liste[-1][0]
            liste.append(n)
        s["noten"] = sorted((n for liste in je.values() for n in liste), key=lambda n: (n[0], n[2]))
    return spuren, tempi, takte


def _menge(n):
    """Zahl in der variablen MIDI-Schreibweise"""
    b = [n & 127]
    while n > 127:
        n >>= 7
        b.insert(0, n & 127 | 128)
    return bytes(b)


def _spur(ereignisse):
    """[(Tick, Rang, Bytes)] -> MTrk; Rang: Ton aus vor Ton an"""
    d, alt = b"", 0
    for tick, _, inhalt in sorted(ereignisse, key=lambda e: e[:2]):
        d += _menge(tick - alt) + inhalt
        alt = tick
    d += b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(d)) + d


def _text(art, t):
    t = t.encode("utf-8")
    return bytes([0xFF, art]) + _menge(len(t)) + t


def schreiben(wurzel, datei, wiederholungen=True):
    spuren, tempi, takte = noten(wurzel, wiederholungen)
    tick = lambda v: round(v * TICKS)
    kopf = [(0, 0, _text(3, wurzel.findtext("work/work-title") or ""))]
    kopf += [(tick(a), 1, b"\xff\x51\x03" + round(60e6 / b).to_bytes(3, "big")) for a, b in tempi]
    for a, takt in takte:
        z, n = takt.split("/")
        kopf.append((tick(a), 1, bytes([0xFF, 0x58, 4, sum(int(v) for v in z.split("+")), int(n).bit_length() - 1, 24, 8])))
    bloecke = [_spur(kopf)]
    for i, s in enumerate(spuren):
        k = (i if i < 9 else i + 1) % 16                                              # Kanal 10 ist Schlagzeug
        E = [(0, 0, _text(3, s["name"])), (0, 1, bytes([0xC0 | k, s["programm"]]))]
        for ab, dauer, h in s["noten"]:
            an = tick(ab)
            E += [(an, 3, bytes([0x90 | k, h, 80])), (max(an + 1, tick(ab + dauer)), 2, bytes([0x80 | k, h, 0]))]
        bloecke.append(_spur(E))
    with open(datei, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(bloecke), TICKS) + b"".join(bloecke))
