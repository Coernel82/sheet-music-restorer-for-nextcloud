"""homr liest manchmal jede Notenzeile als eigenes System (oder reisst eine Akkolade auseinander): die Zeilen klingen dann
nacheinander statt gleichzeitig. richten() erkennt den Widerspruch am Bild (Zeilen mit gemeinsamem Anfangs- oder Taktstrich stehen
in verschiedenen gelesenen Systemen) und setzt die Systeme nach dem Aufbau des Stuecks neu zusammen. Geaendert wird nur, wenn
genau eine Aufteilung zu Schluesseln, Taktzahlen und Strichen passt; sonst bleibt die Seite und wird gemeldet."""
import collections
import copy
import io
import math
import xml.etree.ElementTree as X

import numpy as np

import stimmen


def durch(bild, a, b, q):
    """laeuft ein Strich von Notenzeile a ohne Unterbrechung bis zur Zeile b (Anfangsstrich oder durchgezogener Taktstrich)?
    Kein Hals und kein Bogen ueberbrueckt den ganzen Zwischenraum."""
    o, u = int(a[2][4]) + 2, int(b[2][0]) - 2
    z = bild[o:u, max(0, int(min(a[0], b[0]) - q)):int(max(a[1], b[1]) + q)] < 140
    if u - o < q or not z.size:
        return False
    return bool((z | np.roll(z, 1, 1) | np.roll(z, -1, 1)).mean(0).max() > .95)


def lesen(datei):
    """-> (wurzel, gruppen): je gelesenem System die Liste seiner Zeilen dict(teil, st, name, schluessel, ab, takte)"""
    r = X.parse(datei, X.XMLParser(target=X.TreeBuilder(insert_comments=True))).getroot()
    namen = {s.get("id"): s.findtext("part-name") or "" for s in r.iter("score-part")}
    parts = r.findall("part")
    if not parts:
        return r, []
    grenzen = [0] + [i for i, m in enumerate(parts[0].findall("measure"))
                     if i and m.find("print") is not None and m.find("print").get("new-system") == "yes"]
    grenzen.append(len(parts[0].findall("measure")))
    G, stand = [[] for _ in grenzen[1:]], {}
    for p, teil in enumerate(parts):
        takte = teil.findall("measure")
        for st in range(1, max([int(e.text) for e in teil.iter("staff")] + [int(e.text) for e in teil.iter("staves")] + [1]) + 1):
            for g, (ab, bis) in enumerate(zip(grenzen, grenzen[1:])):
                da, erster = False, None
                for m in takte[ab:bis]:
                    for e in m:
                        if e.tag == "attributes":
                            for c in e.findall("clef"):
                                if int(c.get("number") or 1) == st:
                                    stand[p, st] = c
                        elif e.tag == "note" and int(e.findtext("staff") or 1) == st:
                            da = True
                            erster = erster if erster is not None else stand.get((p, st))
                if da:
                    G[g].append(dict(p=p, teil=teil, st=st, name=namen.get(teil.get("id"), ""), clef=erster,
                                     schluessel="" if erster is None else erster.findtext("sign"), ab=ab, takte=bis - ab))
    return r, G


def aufbau(seiten):
    """groesstes mehrfach gelesenes System des Stuecks, davon die haeufigste Fassung -> (Zeilen, Vorbildseite) oder None"""
    alle = collections.defaultdict(list)
    for r, G in seiten:
        for g in G:
            alle[tuple((z["name"], z["p"], z["st"], z["schluessel"]) for z in g)].append((r, g))
    zahl = collections.Counter()
    for k, v in alle.items():
        zahl[len(k)] += len(v)
    m = max((n for n, c in zahl.items() if n >= 2 and c >= 2), default=0)
    if not m:
        return None
    k = max((k for k in alle if len(k) == m), key=lambda k: len(alle[k]))
    r, g = alle[k][0]
    return g, r


def aufteilungen(zeilen, sys_, fest, soll):
    """alle Aufteilungen der Zeilen in Systeme (hoechstens zwei, mehr braucht niemand); soll = Schluessel je Zeile eines vollen
    Systems. Kuerzere Systeme (Vorspiel) sind die unteren Zeilen und muessen sichtbar verbunden sein."""
    n, m, merk = len(zeilen), len(soll), {}

    def ab(i):
        if i == n:
            return [[]]
        if i not in merk:
            aus = []
            for L in range(2, m + 1):
                j = i + L
                if j > n or len(aus) > 1:
                    break
                if (j < n and (fest[j - 1] or sys_[j - 1] == sys_[j])      # nichts trennen, was verbunden gelesen oder gezeichnet ist
                        or [z["schluessel"] for z in zeilen[i:j]] != soll[m - L:]
                        or len({z["takte"] for z in zeilen[i:j]}) != 1
                        or L < m and not all(fest[i:j - 1])):
                    continue
                aus += [[L] + rest for rest in ab(j)]
            merk[i] = aus[:2]
        return merk[i]
    return ab(0)


def pruefen(seite, vorbild, bild, linien):
    """-> (Gruppen oder None, Meldung oder None)"""
    _, G = seite
    zeilen = [z for g in G for z in g]
    sys_ = [k for k, g in enumerate(G) for _ in g]
    if vorbild is None or not zeilen:
        return None, None
    m, n = len(vorbild[0]), len(linien)
    if all(len(g) >= m for g in G):
        return None, None
    if len(zeilen) != n:                                    # Zeilen lassen sich nicht den gezeichneten zuordnen
        return None, f"{len(zeilen)} gelesene, {n} gezeichnete Notenzeilen"
    fest = [durch(bild, a, b, a[3]) for a, b in zip(linien, linien[1:])]
    streit = any(f and sys_[i] != sys_[i + 1] and min(len(G[sys_[i]]), len(G[sys_[i + 1]])) < m for i, f in enumerate(fest))
    if not streit:
        if n >= m and all(len(g) == 1 for g in G):          # ohne einen Strich am Rand nur ein Verdacht
            return None, "jede Zeile einzeln gelesen, im Bild kein Verbindungsstrich"
        return None, None
    soll = [z["schluessel"] for z in vorbild[0]]
    a = aufteilungen(zeilen, sys_, fest, soll)
    if len(a) != 1:
        return None, "Zeilen falsch zu Systemen gelesen, " + ("mehrere Aufteilungen moeglich" if a else "keine passende Aufteilung")
    return a[0], None


def umbauen(wurzel, zeilen, gruppen, vorbild):
    """neue Seite im Aufbau des Vorbilds; Noten bleiben unveraendert, fehlende obere Zeilen erhalten Ganztaktpausen"""
    slots, muster = vorbild
    teilung = math.lcm(1, *[int(e.text) for e in wurzel.iter("divisions")])
    vparts = muster.findall("part")
    plaetze = sorted({s["p"] for s in slots})               # Parts des Vorbilds, je mit ihren Zeilen
    staves = {p: [s["st"] for s in slots if s["p"] == p] for p in plaetze}
    aus = X.Element(wurzel.tag, wurzel.attrib)
    for e in wurzel:
        if e.tag not in ("part", "part-list"):
            aus.append(copy.deepcopy(e))
    liste = X.SubElement(aus, "part-list")
    koepfe = {s.get("id"): s for s in muster.iter("score-part")}
    for k, p in enumerate(plaetze):
        sp = copy.deepcopy(koepfe[vparts[p].get("id")])
        sp.set("id", f"P{k + 1}")
        for e in sp.iter():
            if e.tag in ("score-instrument", "midi-instrument"):
                e.set("id", f"P{k + 1}-I1")
        liste.append(sp)
    inhalt = {}
    for z in zeilen:
        if (z["p"], z["st"]) not in inhalt:
            inhalt[z["p"], z["st"]] = stimmen._inhalt(z, teilung)
    # je System: Platz im Vorbild -> gelesene Zeile (kuerzere Systeme fuellen von unten)
    bloecke, i = [], 0
    for L in gruppen:
        bloecke.append({(s["p"], s["st"]): z for s, z in zip(slots[len(slots) - L:], zeilen[i:i + L])})
        i += L
    soll, ton = 4.0, None
    parts = [X.SubElement(aus, "part", id=f"P{k + 1}") for k in range(len(plaetze))]
    stand, nr = [{} for _ in plaetze], 0
    for b, block in enumerate(bloecke):
        for i in range(next(iter(block.values()))["takte"]):
            nr += 1
            Q = {s: inhalt[z["p"], z["st"]][z["ab"] + i] for s, z in block.items()}
            gemein = {t: q["attr"][t] for q in Q.values() for t in ("key", "time") if t in q["attr"]}
            if "time" in gemein:
                soll = float(gemein["time"].findtext("beats")) * 4 / float(gemein["time"].findtext("beat-type"))
            ton = gemein.get("key", ton)
            for k, p in enumerate(plaetze):
                m = X.SubElement(parts[k], "measure", number=str(nr))
                if b and not i:
                    X.SubElement(m, "print", {"new-system": "yes"})
                a = X.Element("attributes")
                if nr == 1:
                    stimmen._zahl(a, "divisions", teilung)
                eigene = [Q.get((p, st)) for st in staves[p]]
                neu = [("key", 0, ton), ("time", 0, gemein.get("time"))]
                if nr == 1 and len(eigene) > 1:
                    stimmen._zahl(a, "staves", len(eigene))
                for s, st in enumerate(staves[p]):
                    z = block.get((p, st))
                    c = eigene[s]["attr"].get("clef") if eigene[s] else None
                    if c is None and z and not i:           # einzeln gelesen: Schluessel stand nur bei seinem Wechsel
                        c = z["clef"]
                    if c is None and not z and nr == 1:
                        c = next(x["clef"] for x in slots if (x["p"], x["st"]) == (p, st))
                    neu.append(("clef", s, c))
                for tag, s, c in neu:
                    if c is None:
                        continue
                    c = copy.deepcopy(c)
                    c.attrib.pop("number", None)
                    if tag == "clef" and len(eigene) > 1:
                        c.set("number", str(s + 1))
                    wert = X.tostring(c).strip()
                    if stand[k].get((tag, s)) != wert:
                        stand[k][tag, s] = wert
                        a.append(c)
                if len(a):
                    m.append(a)
                m.extend(copy.deepcopy(e) for q in eigene[:1] if q for e in q["links"])
                t = 0
                for s, q in enumerate(eigene):
                    ereignisse = q["ereignisse"] if q else []
                    if q is None:                           # Zeile fehlt in diesem System: Ganztaktpause
                        note = X.Element("note")
                        X.SubElement(note, "rest", measure="yes")
                        stimmen._zahl(note, "duration", round(soll * teilung))
                        stimmen._zahl(note, "voice", 4 * s + 1)
                        if len(eigene) > 1:
                            stimmen._zahl(note, "staff", s + 1)
                        ereignisse = [(0, note)]
                    for beginn, e in ereignisse:
                        e = copy.deepcopy(e)
                        note = e.tag == "note"
                        if note:
                            staff = e.find("staff")
                            if len(eigene) > 1:
                                if staff is None:
                                    staff = X.SubElement(e, "staff")
                                staff.text = str(s + 1)
                                stimme = e.find("voice")
                                if stimme is not None:
                                    stimme.text = str(4 * s + (int(stimme.text) - 1) % 4 + 1)
                            elif staff is not None:
                                staff.text = "1"
                            if e.find("chord") is not None:
                                m.append(e)
                                continue
                        if beginn != t:
                            stimmen._zahl(X.SubElement(m, "forward" if beginn > t else "backup"), "duration", abs(beginn - t))
                        m.append(e)
                        t = beginn + (int(e.findtext("duration") or 0) if note else 0)
                m.extend(copy.deepcopy(e) for q in eigene[:1] if q for e in q["rechts"])
    return aus


def richten(dateien, bilder, linien):
    """alle Seiten eines Stuecks (wie stimmen.richten) -> je Seite (Bytes oder None, Zeilen je System oder None, Meldung oder None)"""
    seiten = [lesen(d) for d in dateien]
    vorbild = aufbau(seiten)
    aus = []
    for seite, bild, li in zip(seiten, bilder, linien):
        gruppen, meldung = pruefen(seite, vorbild, bild, li)
        xml = None
        if gruppen:
            f = io.BytesIO()
            zeilen = [z for g in seite[1] for z in g]
            X.ElementTree(umbauen(seite[0], zeilen, gruppen, vorbild)).write(f, encoding="utf-8", xml_declaration=True)
            xml = f.getvalue()
        aus.append((xml, gruppen, meldung))
    return aus
