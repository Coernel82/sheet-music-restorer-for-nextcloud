"""Lueckenhafte Takte so ergaenzen, dass Notenprogramme die Datei annehmen: Pausen auffuellen, offene Triolen schliessen. Noten behalten
Hoehe und Dauer; zu volle Takte bekommen ihre wirkliche Laenge. Fuellpausen tragen id="fuell<n>", damit pruefen sie nicht mitzaehlt."""
import math
import xml.etree.ElementTree as X
from fractions import Fraction

from sprache import T as text_

from .pruefen import kurz_erlaubt
from .zusammenfuegen import partitur, takt_soll

# Notenwerte in Vierteln, bis zur 64stel
WERTE = [(Fraction(4), "whole"), (Fraction(2), "half"), (Fraction(1), "quarter"), (Fraction(1, 2), "eighth"), (Fraction(1, 4), "16th"),
         (Fraction(1, 8), "32nd"), (Fraction(1, 16), "64th")]
ART = {t: w for w, t in WERTE}
TEILUNG = 48            # je Viertel mindestens: 64stel (16) und Triolen (3) ganzzahlig


def binaer(x):
    """laesst sich x aus gewoehnlichen Notenwerten bilden?"""
    return not x.denominator & (x.denominator - 1)


def _kind(eltern, tag, text=None, **attr):
    e = X.SubElement(eltern, tag, attr)
    if text is not None:
        e.text = str(text)
    return e


def _verhaeltnis(note):
    a = note.findtext("time-modification/actual-notes")
    return (int(a), int(note.findtext("time-modification/normal-notes"))) if a else None


def _teilen(takt, teilung):
    """-> (kopf, {stimme: [gruppe]}, schluss); gruppe = dict(ab, dauer, noten, vor, nach); vor/nach = Angaben an dieser Stelle"""
    kopf, stimmen, wartend, letzte = [], {}, [], None
    t = beginn = Fraction(0)
    vorschlaege = []
    for e in takt:
        if e.tag in ("backup", "forward"):
            if letzte is not None:
                letzte["nach"] += wartend
                wartend = []
            t += Fraction(int(e.findtext("duration")), teilung) * (1 if e.tag == "forward" else -1)
        elif e.tag == "note":
            stimme = int(e.findtext("voice") or 1)
            if e.find("grace") is not None:
                vorschlaege.append(e)
                continue
            d = Fraction(int(e.findtext("duration") or 0), teilung)
            if e.find("chord") is not None and letzte is not None:
                letzte["noten"].append(e)
                continue
            beginn = t
            t += d
            letzte = dict(ab=beginn, dauer=d, noten=vorschlaege + [e], haupt=e, vor=wartend, nach=[], stimme=stimme)
            wartend, vorschlaege = [], []
            stimmen.setdefault(stimme, []).append(letzte)
        elif letzte is None and not stimmen:
            kopf.append(e)
        else:
            wartend.append(e)
    schluss = vorschlaege + wartend
    # eine Stimme, die sich selbst ueberlappt, braucht eine zweite Nummer
    for nr in sorted(stimmen):
        ende, frei, rest = Fraction(0), [], []
        for g in sorted(stimmen[nr], key=lambda g: g["ab"]):
            if g["ab"] < ende:
                rest.append(g)
            else:
                frei.append(g)
                ende = g["ab"] + g["dauer"]
        stimmen[nr] = frei
        if rest:
            stimmen[max(stimmen) + 1] = rest
    return kopf, stimmen, schluss


def _staff(g):
    return int(g["haupt"].findtext("staff") or 1)


def _pausen(dauer, verhaeltnis=None):
    """Dauer -> [(dauer, art)] aus gewoehnlichen Werten, bei Triolen in geschriebenen Werten gerechnet"""
    a, n = verhaeltnis or (1, 1)
    offen, aus = dauer * a / n, []
    for wert, art in WERTE:
        while offen >= wert:
            aus.append((wert * n / a, art))
            offen -= wert
    return aus


def _triolen(gruppen):
    """offene Triolengruppen finden -> {Index: (davor, danach)} fehlende Zeit, und die Gruppen je Triole"""
    fehlt, laeufe, i = {}, [], 0
    ende = Fraction(0)
    while i < len(gruppen):
        v = _verhaeltnis(gruppen[i]["haupt"])
        if not v:
            ende = gruppen[i]["ab"] + gruppen[i]["dauer"]
            i += 1
            continue
        j, summe, kleinste = i, Fraction(0), Fraction(4)
        while True:
            g = gruppen[j]
            summe += g["dauer"]
            kleinste = min(kleinste, ART.get(g["haupt"].findtext("type"), g["dauer"] * v[0] / v[1]))
            j += 1
            if binaer(summe) or j == len(gruppen) or _verhaeltnis(gruppen[j]["haupt"]) != v or gruppen[j]["ab"] != g["ab"] + g["dauer"]:
                break
        davor = danach = Fraction(0)
        if not binaer(summe):
            einheit = v[1] * kleinste
            rest = math.ceil(summe / einheit) * einheit - summe
            # steht vor der Gruppe genau diese Luecke, gehoert der fehlende Ton dorthin
            if gruppen[i]["ab"] - ende >= rest:
                davor = rest
            else:
                danach = rest
        laeufe.append((i, j - 1, v, davor, danach))
        ende = gruppen[j - 1]["ab"] + gruppen[j - 1]["dauer"] + danach
        i = j
    return laeufe


def _verlauf(gruppen):
    """Stimme mit geschlossenen Triolen -> (Elemente [('gruppe', g) | ('luecke', dauer) | ('pause', dauer, art, v, lauf)], Ende, ergaenzt)"""
    laeufe = {a: (b, v, davor, danach) for a, b, v, davor, danach in _triolen(gruppen)}
    aus, t, i, ergaenzt = [], Fraction(0), 0, False
    while i < len(gruppen):
        b, v, davor, danach = laeufe.get(i, (i, None, 0, 0))
        start = gruppen[i]["ab"] - davor
        if start > t:
            aus.append(("luecke", start - t))
            t = start
        teile = [("pause", d, art, v) for d, art in _pausen(davor, v)] if davor else []
        teile += [("gruppe", g) for g in gruppen[i:b + 1]]
        teile += [("pause", d, art, v) for d, art in _pausen(danach, v)] if danach else []
        for k, e in enumerate(teile):
            if v:
                e = e + (("start" if not k else "stop" if k == len(teile) - 1 else ""),)
            aus.append(e)
            t += e[1]["dauer"] if e[0] == "gruppe" else e[1]
        ergaenzt |= bool(davor or danach)
        i = b + 1
    return aus, t, ergaenzt


def _klammer(note, art):
    """Triolenklammer sauber setzen (homr laesst oft Anfang oder Ende weg)"""
    for n in note.findall("notations"):
        for t in n.findall("tuplet"):
            n.remove(t)
        if not len(n):
            note.remove(n)
    if art:
        n = note.find("notations")
        if n is None:
            n = X.Element("notations")
            note.insert(next((i for i, c in enumerate(note) if c.tag == "lyric"), len(note)), n)
        X.SubElement(n, "tuplet", type=art)


class _Schreiber:
    def __init__(self):
        self.nr = 0

    def pause(self, takt, dauer, art, v, stimme, staff, klammer=""):
        self.nr += 1
        n = _kind(takt, "note", id=f"fuell{self.nr}")
        _kind(n, "rest")
        _kind(n, "duration", int(dauer * self.teilung))
        _kind(n, "voice", stimme)
        _kind(n, "type", art)
        if v:
            m = _kind(n, "time-modification")
            _kind(m, "actual-notes", v[0])
            _kind(m, "normal-notes", v[1])
        _kind(n, "staff", staff)
        if klammer:
            _klammer(n, klammer)


def _takt_neu(takt, kopf, schluss, verlaeufe, haupt, lang, systeme, s):
    """Takt Stimme fuer Stimme neu schreiben -> Menge der Systeme, in denen Pausen dazukamen"""
    for e in list(takt):
        takt.remove(e)
    rechts = [e for e in kopf + schluss if e.tag == "barline" and e.get("location", "right") == "right"]
    takt.extend(e for e in kopf if e not in rechts)
    gefuellt, t = set(), Fraction(0)
    reihe = sorted(verlaeufe, key=lambda nr: (min([_staff(e[1]) for e in verlaeufe[nr][0] if e[0] == "gruppe"] or [1]), nr))
    da = {staff for staff in haupt}
    for staff in range(1, systeme + 1):
        if staff not in da:
            reihe.append(-staff)
    for nr in reihe:
        if t:
            _kind(_kind(takt, "backup"), "duration", int(t * s.teilung))
        t = Fraction(0)
        if nr < 0:                                                                  # System ohne jede Note
            n = _kind(takt, "note")
            _kind(n, "rest", measure="yes")
            _kind(n, "duration", int(lang * s.teilung))
            _kind(n, "voice", 1 + 4 * (-nr - 1))
            _kind(n, "staff", -nr)
            t = lang
            continue
        teile = verlaeufe[nr][0]
        staff = next((_staff(e[1]) for e in teile if e[0] == "gruppe"), 1)
        voll = nr in haupt.values()
        for i, e in enumerate(teile):
            if e[0] == "luecke":
                naechster = next((_staff(f[1]) for f in teile[i:] if f[0] == "gruppe"), staff)
                if voll and binaer(e[1]):
                    for d, art in _pausen(e[1]):
                        s.pause(takt, d, art, None, nr, naechster)
                    gefuellt.add(naechster)
                else:                                                               # Nebenstimmen setzen erst spaeter ein: ueblich
                    _kind(_kind(takt, "forward"), "duration", int(e[1] * s.teilung))
                t += e[1]
            elif e[0] == "pause":
                s.pause(takt, e[1], e[2], e[3], nr, staff, e[4])
                gefuellt.add(staff)
                t += e[1]
            else:
                g = e[1]
                takt.extend(g["vor"])
                ganz = g["haupt"].find("rest") is not None and g["haupt"].find("rest").get("measure") == "yes"
                if ganz and len(teile) == 1:
                    g["haupt"].find("duration").text = str(int(lang * s.teilung))
                    g["dauer"] = lang
                if len(e) > 2:
                    _klammer(g["haupt"], e[2])
                takt.extend(g["noten"])
                takt.extend(g["nach"])
                staff = _staff(g)
                t += g["dauer"]
        if voll and t < lang and binaer(lang - t):
            for d, art in _pausen(lang - t):
                s.pause(takt, d, art, None, nr, staff)
            gefuellt.add(staff)
            t = lang
    takt.extend(e for e in schluss if e not in rechts)
    takt.extend(rechts)
    return gefuellt


def auffuellen(wurzel):
    """aendert wurzel; -> [(Takt-Index, Part, System)] der Stellen, an denen Pausen dazukamen"""
    namen, T = partitur(wurzel)
    alt = math.lcm(1, *[int(e.text) for e in wurzel.iter("divisions")])
    teilung = math.lcm(alt, TEILUNG)
    for e in wurzel.iter("duration"):
        e.text = str(int(e.text) * (teilung // alt))
    for e in wurzel.iter("divisions"):
        e.text = str(teilung)
    s = _Schreiber()
    s.teilung = teilung
    parts = [p.findall("measure") for p in wurzel.findall("part")]
    systeme = [max([int(e.text) for e in p.iter("staves")] + [int(e.text) for e in p.iter("staff")] + [1]) for p in wurzel.findall("part")]
    zerlegt, enden = [], []
    for i in range(len(T)):
        je = []
        for p, takte in enumerate(parts):
            kopf, stimmen, schluss = _teilen(takte[i], teilung)
            verlaeufe = {nr: _verlauf(g) for nr, g in stimmen.items() if g}
            je.append((kopf, stimmen, schluss, verlaeufe))
        zerlegt.append(je)
        # Laenge aus den Noten selbst; Ganztaktpausen richten sich nach dem Takt
        enden.append(max((g["ab"] + g["dauer"] for _, st, _, _ in je for gs in st.values() for g in gs
                          if not (g["haupt"].find("rest") is not None and g["haupt"].find("rest").get("measure") == "yes")), default=Fraction(0)))
    ganz = [e or t["soll"] for e, t in zip(enden, T)]
    kurz = kurz_erlaubt(wurzel, T, ganz)
    stellen = []
    for i, t in enumerate(T):
        je = zerlegt[i]
        lang = max([ganz[i]] + [v[1] for x in je for v in x[3].values() if enden[i]])
        if i not in kurz:
            lang = max(lang, t["soll"])
        lang = Fraction(math.ceil(lang * 16), 16)
        for p, (kopf, stimmen, schluss, verlaeufe) in enumerate(je):
            # Hauptstimme je System: die mit der meisten Zeit dort
            zeit = {}
            for nr, gruppen in stimmen.items():
                for g in gruppen:
                    zeit[_staff(g), nr] = zeit.get((_staff(g), nr), 0) + g["dauer"]
            haupt = {}
            for (staff, nr), d in sorted(zeit.items(), key=lambda z: (-z[1], z[0])):
                if nr not in haupt.values():
                    haupt.setdefault(staff, nr)
            noetig = (any(_verhaeltnis(g["haupt"]) for gs in stimmen.values() for g in gs)
                      or len(haupt) < systeme[p]
                      or any(verlaeufe[nr][1] != lang or any(e[0] == "luecke" for e in verlaeufe[nr][0]) for nr in haupt.values())
                      or any(g["haupt"].find("rest") is not None and g["haupt"].find("rest").get("measure") == "yes" and g["dauer"] != lang
                             for gs in stimmen.values() for g in gs))
            if noetig:
                stellen += [(i, p, staff) for staff in sorted(_takt_neu(parts[p][i], kopf, schluss, verlaeufe, haupt, lang, systeme[p], s))]
    return stellen


def markieren(wurzel, takte, wort=None):
    """kurzer Text ueber den Takten (Index), in der obersten Stimme"""
    wort = wort or text_("check")
    oben = wurzel.find("part").findall("measure")
    for i in sorted(takte):
        d = X.Element("direction", placement="above")
        _kind(_kind(d, "direction-type"), "words", wort, **{"font-style": "italic"})
        _kind(d, "staff", 1)
        k = 0
        while k < len(oben[i]) and oben[i][k].tag in ("print", "attributes", "barline", "sound"):
            k += 1
        oben[i].insert(k, d)
