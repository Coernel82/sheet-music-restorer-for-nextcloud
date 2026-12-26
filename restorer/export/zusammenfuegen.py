"""Seiten (neu_<n>.musicxml von homr) zu einem score-partwise verbinden. Noten werden nicht veraendert; ergaenzt werden nur
Fuellpausen fuer Stimmen, die auf einer Seite fehlen, sowie Wiederholungen, Spruenge und Tempo aus spiel.json."""
import copy
import math
import xml.etree.ElementTree as X
from fractions import Fraction

TON = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def midi_hoehe(note):
    h = note.find("pitch")
    return None if h is None else 12 * (int(h.findtext("octave")) + 1) + TON[h.findtext("step")] + round(float(h.findtext("alter") or 0))


def lies(datei):
    return X.parse(datei).getroot()


# ---- Seiten lesen
def teile(wurzel):
    """-> [dict(name, systeme, takte, kopf)] in Partiturreihenfolge"""
    kopf = {s.get("id"): s for s in wurzel.iter("score-part")}
    aus = []
    for p in wurzel.findall("part"):
        systeme = max([int(e.text) for e in p.iter("staves")] + [int(e.text) for e in p.iter("staff")] + [1])
        k = kopf.get(p.get("id"))
        aus.append(dict(name=(k.findtext("part-name") if k is not None else "") or "", systeme=systeme, takte=p.findall("measure"), kopf=k,
                        schluessel=next((c.findtext("sign") for c in p.iter("clef")), "")))
    return aus


def zuordnen(plaetze, seite):
    """Stimmen einer Seite der Reihe nach auf die Plaetze des Stuecks legen; -> (Plaetze, Platz je Stimme der Seite).
    Gleicher Name und gleiche Systemzahl sind Pflicht, der Schluessel entscheidet; bei Gleichstand gewinnt der untere Platz,
    weil die Begleitung immer unten steht (wie spieldaten.stueck)."""
    n, m = len(plaetze), len(seite)
    wert = lambda i, j: (100 + 10 * (plaetze[i]["schluessel"] == seite[j]["schluessel"]) + i / (n + 1)
                         if (plaetze[i]["name"], plaetze[i]["systeme"]) == (seite[j]["name"], seite[j]["systeme"]) else None)
    B = [[0.] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            w = wert(i - 1, j - 1)
            B[i][j] = max(B[i - 1][j], B[i][j - 1], B[i - 1][j - 1] + w if w is not None else 0)
    paar, i, j = {}, n, m
    while i and j:
        w = wert(i - 1, j - 1)
        if w is not None and B[i][j] == B[i - 1][j - 1] + w:
            paar[j - 1] = i - 1
            i, j = i - 1, j - 1
        elif B[i][j] == B[i - 1][j]:
            i -= 1
        else:
            j -= 1
    # neue Stimmen hinter der vorhergehenden einsortieren
    neu, nach = list(plaetze), []
    letzte = -1
    for j, t in enumerate(seite):
        if j in paar:
            platz = plaetze[paar[j]]
            letzte = neu.index(platz)
        else:
            platz = dict(name=t["name"], systeme=t["systeme"], schluessel=t["schluessel"], kopf=t["kopf"])
            letzte += 1
            neu.insert(letzte, platz)
        nach.append(platz)
    return neu, nach


# ---- Takte auswerten (auch fuer midi und pruefen)
def takt_soll(zeit):
    """'3/4' oder '2+3/8' -> Viertel"""
    z, n = zeit.split("/")
    return Fraction(sum(int(v) for v in z.split("+")) * 4, int(n))


def takt_lesen(takt, teilung):
    """-> (noten, ende): noten = [dict(ab, dauer, hoehe|None, system, stimme, halt, bindet, vorschlag, ganzpause, el)], Zeit in Vierteln"""
    t = beginn = ende = Fraction(0)
    noten = []
    for e in takt:
        if e.tag == "backup":
            t -= Fraction(int(e.findtext("duration")), teilung)
        elif e.tag == "forward":
            t += Fraction(int(e.findtext("duration")), teilung)
            ende = max(ende, t)
        elif e.tag == "note":
            vorschlag = e.find("grace") is not None
            d = Fraction(0 if vorschlag else int(e.findtext("duration") or 0), teilung)
            if e.find("chord") is None:
                beginn = t
                t += d
            r = e.find("rest")
            ganz = r is not None and r.get("measure") == "yes"
            if not ganz:
                ende = max(ende, t)
            arten = {k.get("type") for k in e.findall("tie")}
            noten.append(dict(ab=beginn, dauer=d, hoehe=midi_hoehe(e), system=int(e.findtext("staff") or 1), stimme=e.findtext("voice") or "1",
                              halt="stop" in arten, bindet="start" in arten, vorschlag=vorschlag, ganzpause=ganz, el=e,
                              fuell=(e.get("id") or "").startswith("fuell")))
    return noten, ende


def partitur(wurzel):
    """verbundene Partitur -> (namen je Part, [Takt: dict(nr, seite, soll, takt, teile=[dict(noten, ende, ton)])])"""
    namen = [s.findtext("part-name") or "" for s in wurzel.iter("score-part")]
    T = []
    for p, part in enumerate(wurzel.findall("part")):
        teilung, soll, zeit, ton, seite = 1, Fraction(4), "4/4", "0", 1
        for i, m in enumerate(part.findall("measure")):
            druck = m.find("print")
            if druck is not None and druck.get("new-page") == "yes":
                seite = int(druck.get("page-number") or seite + 1)
            for a in m.findall("attributes"):
                teilung = int(a.findtext("divisions") or teilung)
                if a.find("time/beats") is not None:
                    zeit = a.findtext("time/beats") + "/" + a.findtext("time/beat-type")
                    soll = takt_soll(zeit)
                ton = a.findtext("key/fifths") or ton
            if p == 0:
                T.append(dict(nr=m.get("number"), seite=seite, soll=soll, takt=zeit, teile=[], el=m))
            noten, ende = takt_lesen(m, teilung)
            T[i]["teile"].append(dict(noten=noten, ende=ende, ton=ton, takt=zeit))
    return namen, T


def laenge(takt, erster=False):
    """gemeinsame Taktlaenge aller Stimmen, Regel wie spieldaten.seite: fast volle Takte zaehlen voll; der Auftakt bleibt kurz"""
    m, soll = max((t["ende"] for t in takt["teile"]), default=Fraction(0)), takt["soll"]
    if not m:
        return soll
    return soll if not erster and soll / 2 < m <= soll else m


# ---- Verbinden
def _zahl(eltern, tag, wert):
    e = X.SubElement(eltern, tag)
    e.text = str(wert)
    return e


def _attribute(a, stand, teilung_dazu):
    """nur Aenderungen gegenueber dem Stand behalten; -> neues Element oder None"""
    neu = X.Element("attributes")
    if teilung_dazu:
        _zahl(neu, "divisions", teilung_dazu)
    for c in a:
        if c.tag == "divisions":
            continue
        k = (c.tag, c.get("number") or ("1" if c.tag == "clef" else ""))
        wert = tuple((e.tag, (e.text or "").strip()) for e in c.iter())
        if stand.get(k) != wert:
            stand[k] = wert
            neu.append(copy.deepcopy(c))
    return neu if len(neu) else None


def _merkmal(tag, *felder):
    e = X.Element(tag)
    for name, v in felder:
        _zahl(e, name, v)
    return e


def verbinden(wurzeln, titel="", komponist="", arrangeur="", nummern=None):
    """Seitenwurzeln -> (wurzel, meldungen, zahl der Fuellpausen, Takte je Seite)"""
    nummern = nummern or list(range(1, len(wurzeln) + 1))
    seiten = [teile(w) for w in wurzeln]
    plaetze, lagen = [], [None] * len(seiten)
    for i in sorted(range(len(seiten)), key=lambda i: -len(seiten[i])):
        plaetze, lagen[i] = zuordnen(plaetze, seiten[i])
    teilung = math.lcm(1, *[int(e.text) for w in wurzeln for e in w.iter("divisions")])
    meldungen, fuell = [], 0

    aus = X.Element("score-partwise", version="4.0")
    _zahl(X.SubElement(aus, "work"), "work-title", titel)
    ident = X.SubElement(aus, "identification")
    for art, name in (("composer", komponist), ("arranger", arrangeur)):
        if name:
            _zahl(ident, "creator", name).set("type", art)
    _zahl(X.SubElement(ident, "encoding"), "software", "homr, restorer/export")
    liste = X.SubElement(aus, "part-list")
    for p, platz in enumerate(plaetze):
        sp = copy.deepcopy(platz["kopf"]) if platz["kopf"] is not None else _merkmal("score-part", ("part-name", platz["name"]))
        sp.set("id", f"P{p + 1}")
        for e in sp.iter():
            if e.tag in ("score-instrument", "midi-instrument"):
                e.set("id", f"P{p + 1}-I1")
        for e in sp.iter("midi-channel"):
            e.text = str(p + 1 if p < 9 else p + 2)                                  # Kanal 10 ist Schlagzeug
        liste.append(sp)
    parts = [X.SubElement(aus, "part", id=f"P{p + 1}") for p in range(len(plaetze))]

    staende = [{} for _ in plaetze]
    zeit, ton, nr, je_seite = "4/4", "0", 0, []
    for s, (seite, lage) in enumerate(zip(seiten, lagen)):
        anzahl = max((len(t["takte"]) for t in seite), default=0)
        je_seite.append(anzahl)
        if any(len(t["takte"]) != anzahl for t in seite):
            meldungen.append(f"Seite {nummern[s]}: Stimmen haben verschieden viele Takte {[len(t['takte']) for t in seite]}")
        if len(seite) != len(plaetze):
            meldungen.append(f"Seite {nummern[s]}: {len(seite)} von {len(plaetze)} Stimmen, Rest mit Pausen gefuellt")
        stimme_von = {next(i for i, x in enumerate(plaetze) if x is platz): t for t, platz in zip(seite, lage)}
        teil_alt = [1] * len(plaetze)
        for i in range(anzahl):
            erster = not (s or i)
            da = {p: t["takte"][i] for p, t in stimme_von.items() if i < len(t["takte"])}
            # Takt- und Tonart der vorhandenen Stimmen gelten auch fuer die aufgefuellten
            for m in da.values():
                if m.find("attributes/time/beats") is not None:
                    zeit = m.findtext("attributes/time/beats") + "/" + m.findtext("attributes/time/beat-type")
                if m.find("attributes/key/fifths") is not None:
                    ton = m.findtext("attributes/key/fifths")
            inhalt = Fraction(0)
            for p, m in da.items():
                teil_alt[p] = int(m.findtext("attributes/divisions") or teil_alt[p])
                inhalt = max(inhalt, takt_lesen(m, teil_alt[p])[1])
            neu_takte = []
            for p, platz in enumerate(plaetze):
                stand = staende[p]
                m = X.SubElement(parts[p], "measure", number=str(nr + 1))
                neu_takte.append(m)
                quelle = da.get(p)
                druck = quelle.find("print") if quelle is not None else None
                if i == 0 and (s or nummern[0] != 1):
                    X.SubElement(m, "print", {"new-page": "yes", "page-number": str(nummern[s])})
                elif druck is not None and druck.get("new-system") == "yes":
                    X.SubElement(m, "print", {"new-system": "yes"})
                erste_teilung = teilung if not nr else 0
                if quelle is None:
                    a = X.Element("attributes")
                    k = _merkmal("key", ("fifths", ton))
                    z, n = zeit.split("/")
                    a.extend([k, _merkmal("time", ("beats", z), ("beat-type", n))])
                    if not nr:
                        if platz["systeme"] > 1:
                            _zahl(a, "staves", platz["systeme"])
                        for c in range(platz["systeme"]):
                            zeichen, linie = ("F", 4) if platz["schluessel"] == "F" or c else ("G", 2)
                            cl = _merkmal("clef", ("sign", zeichen), ("line", linie))
                            cl.set("number", str(c + 1))
                            a.append(cl)
                    a = _attribute(a, stand, erste_teilung)
                    if a is not None:
                        m.append(a)
                    dauer = int((inhalt or takt_soll(zeit)) * teilung)
                    for c in range(platz["systeme"]):
                        if c:
                            _zahl(X.SubElement(m, "backup"), "duration", dauer)
                        note = X.SubElement(m, "note")
                        X.SubElement(note, "rest", measure="yes")
                        _zahl(note, "duration", dauer)
                        _zahl(note, "voice", 1 + 4 * c)
                        _zahl(note, "staff", c + 1)
                        fuell += 1
                    continue
                offen = erste_teilung
                alt = int(quelle.findtext("attributes/divisions") or 0)
                if alt:
                    stand["quellteilung"] = alt
                faktor = teilung // stand.get("quellteilung", 1)
                if offen and quelle.find("attributes") is None:
                    _zahl(X.SubElement(m, "attributes"), "divisions", offen)
                for e in quelle:
                    if e.tag == "print":
                        continue
                    if e.tag == "attributes":
                        a = _attribute(e, stand, offen)
                        offen = 0
                        if a is not None:
                            m.append(a)
                        continue
                    e = copy.deepcopy(e)
                    for d in e.iter("duration"):
                        d.text = str(int(d.text) * faktor)
                    m.append(e)
            # ein kurzer erster Takt ist ein Auftakt und zaehlt als Takt 0
            if erster and 0 < inhalt < takt_soll(zeit):
                for m in neu_takte:
                    m.set("implicit", "yes")
            nr += 1
        if not anzahl:
            meldungen.append(f"Seite {nummern[s]}: keine Takte")
    # nach einem Auftakt beginnt die Zaehlung bei 1
    for part in parts:
        t = part.findall("measure")
        if t and t[0].get("implicit"):
            for i, m in enumerate(t):
                m.set("number", str(i))
    return aus, meldungen, fuell, je_seite


# ---- spiel.json: Wiederholungen, Klammern, Spruenge, Tempo
def _strich(takt, ort):
    b = next((b for b in takt.findall("barline") if b.get("location", "right") == ort), None)
    if b is None:
        b = X.Element("barline", location=ort)
        if ort == "left":
            i = 0
            while i < len(takt) and takt[i].tag in ("print", "attributes"):
                i += 1
            takt.insert(i, b)
        else:
            takt.append(b)
    return b


def _angabe(takt, am_ende, typ, klang):
    d = X.Element("direction", placement="above")
    art = X.SubElement(d, "direction-type")
    if typ in ("segno", "coda"):
        X.SubElement(art, typ)
    else:
        _zahl(art, "words", typ)
    X.SubElement(d, "sound", klang)
    if am_ende:
        i = next((i for i, e in enumerate(takt) if e.tag == "barline" and e.get("location", "right") == "right"), len(takt))
    else:
        i = 0
        while i < len(takt) and takt[i].tag in ("print", "attributes", "barline"):
            i += 1
    takt.insert(i, d)


def spiel_ergaenzen(wurzel, spiel, je_seite):
    """-> Meldungen; nichts wird ergaenzt, wenn spiel.json nicht zu den Takten passt"""
    hat = [len(s["takte"]) for s in spiel.get("seiten", [])]
    if hat != je_seite:
        return [f"spiel.json passt nicht zu den Seiten (Takte {hat} statt {je_seite}), Wiederholungen und Tempo nicht uebernommen"]
    T = [t for s in spiel["seiten"] for t in s["takte"]]
    parts = [p.findall("measure") for p in wurzel.findall("part")]
    ende_bei = {}
    for i, t in enumerate(T):
        if "r" in t.get("wdh", "") and t.get("schluss"):
            von = i
            while von and T[von - 1].get("schluss") and "r" not in T[von - 1].get("wdh", ""):
                von -= 1
            ende_bei[i] = (von, t.get("oft") or 1)
    for takte in parts:
        for i, t in enumerate(T):
            w = t.get("wdh", "")
            for zeichen, ort, richtung in (("v", "left", "forward"), ("r", "right", "backward")):
                if zeichen in w:
                    b = _strich(takte[i], ort)
                    r = b.find("repeat")
                    if r is None:
                        r = X.SubElement(b, "repeat", direction=richtung)
                    if zeichen == "r" and (t.get("oft") or 1) > 1:
                        r.set("times", str(t["oft"] + 1))
        for i, (von, oft) in ende_bei.items():
            nummer = ",".join(str(v + 1) for v in range(oft))
            for takt, ort, typ, n in ([(takte[von], "left", "start", nummer), (takte[i], "right", "stop", nummer)]
                                      + ([(takte[i + 1], "left", "start", str(oft + 1)), (takte[i + 1], "right", "discontinue", str(oft + 1))] if i + 1 < len(takte) else [])):
                b = _strich(takt, ort)
                e = X.Element("ending", number=n, type=typ)
                k = next((k for k, c in enumerate(b) if c.tag == "repeat"), len(b))
                b.insert(k, e)
    oben = parts[0] if parts else []
    bpm = None
    for i, t in enumerate(T):
        if t.get("tempo") and t["tempo"] != bpm:
            bpm = t["tempo"]
            d = X.Element("sound", tempo=str(bpm))                                   # ohne Aufdruck: die Zahl kann aus einem Tempowort geschaetzt sein
            k = 0
            while k < len(oben[i]) and oben[i][k].tag in ("print", "attributes", "barline"):
                k += 1
            oben[i].insert(k, d)
    for p in spiel.get("sprung") or []:
        ds = p["nach"] > 0
        coda, fine = "coda" in p, "ende" in p
        _angabe(oben[p["von"]], True, ("D.S." if ds else "D.C.") + (" al Coda" if coda else " al Fine" if fine else ""),
                {"dalsegno": "segno"} if ds else {"dacapo": "yes"})
        if ds:
            _angabe(oben[p["nach"]], False, "segno", {"segno": "segno"})
        if coda:
            _angabe(oben[p["ab"]], True, "To Coda", {"tocoda": "coda"})
            _angabe(oben[p["coda"]], False, "coda", {"coda": "coda"})
        if fine:
            _angabe(oben[p["ende"]], True, "Fine", {"fine": "yes"})
    return [f"nicht gedeutete Sprungangabe: {u}" for u in spiel.get("unklar") or []]


def schreiben(wurzel, datei):
    X.indent(wurzel, " ")
    X.ElementTree(wurzel).write(datei, encoding="utf-8", xml_declaration=True)
