"""homr liest jede Seite fuer sich und nennt das Klavier manchmal "Voice" (oder liest untereinander stehende Systeme als viele
Stimmen). richten() baut solche Seiten auf den Aufbau des Stuecks um (Gesangsstimmen, darunter Klavier mit zwei Systemen), damit Player
und Export die Spuren durchhalten. Ohne eindeutigen Beleg bleibt die Seite, wie sie ist."""
import collections
import copy
import io
import math
import xml.etree.ElementTree as X

import cv2
import numpy as np


def akkolade(bild, a, b, q):
    """steht links vor den Notenzeilen a und b eine geschweifte Klammer? Sie reicht ueber beide, ist aber anders als
    Anfangsstrich und Chorklammer in keiner Spalte durchgehend"""
    links, o, u = min(a[0], b[0]), int(a[2][0]), int(b[2][4])
    y0, x0 = max(0, int(o - q)), max(0, int(links - 3.5 * q))
    z = (bild[y0:int(u + q), x0:int(links + .5 * q)] < 140).astype(np.uint8)       # die Linien beginnen oft erst rechts vom Strich
    if not z.size:
        return False
    n, marken, werte, _ = cv2.connectedComponentsWithStats(z)
    for k in range(1, n):
        x, y, w, h, _ = werte[k]
        if .8 * (u - o) <= h <= 1.25 * (u - o) and .4 * q <= w <= 3 * q and (marken[y:y + h, x:x + w] == k).mean(0).max() < .6:
            return True
    return False


def lesen(datei):
    """-> (wurzel, zeilen): je gelesenem Notensystem dict(name, teil, st, schluessel, takte=Zahl der Takte)"""
    r = X.parse(datei, X.XMLParser(target=X.TreeBuilder(insert_comments=True))).getroot()
    Z = []
    for p in r.findall("part"):
        name = next((s.findtext("part-name") for s in r.iter("score-part") if s.get("id") == p.get("id")), "") or ""
        for s in range(1, max([int(e.text) for e in p.iter("staff")] + [int(e.text) for e in p.iter("staves")] + [1]) + 1):
            cl = next((c.findtext("sign") for c in p.iter("clef") if int(c.get("number") or 1) == s), "")
            Z.append(dict(name=name, teil=p, st=s, schluessel=cl, takte=len(p.findall("measure"))))
    systeme = 1 + sum(m.find("print") is not None and m.find("print").get("new-system") == "yes"
                      for m in r.find("part").findall("measure")[1:]) if r.find("part") is not None else 0
    return r, Z, systeme


def aufbau(Z):
    """(Zahl der Gesangssysteme, Zahl der Klaviersysteme)"""
    return sum(z["name"] == "Voice" for z in Z), sum(z["name"] == "Piano" for z in Z)


def bezug(seiten):
    """haeufigster Aufbau mit zweizeiligem Klavier unter den Seiten -> (Gesang, Schluessel je Zeile) oder None"""
    da = [(aufbau(Z), tuple(z["schluessel"] for z in Z)) for _, Z, _ in seiten]
    da = [(a, s) for a, s in da if a[1] == 2 and sum(a) == len(s)]
    if not da:
        return None
    a = collections.Counter(a for a, _ in da).most_common(1)[0][0]
    return a[0], collections.Counter(s for b, s in da if b == a).most_common(1)[0][0]


def belegt(bild, linien, m):
    """Akkolade an mindestens einem untersten Paar und nirgends sonst (beschnittene Raender verschlucken oft einige)"""
    unten = sonst = 0
    for i in range(0, len(linien) - 1):
        a, b = linien[i], linien[i + 1]
        if i % m != m - 1 and akkolade(bild, a, b, a[3]):
            if i % m == m - 2:
                unten += 1
            else:
                sonst += 1
    return unten > 0 and not sonst


def entscheiden(seite, stueck, bild, linien):
    """-> None (lassen) oder (Gesangssysteme, Bloecke): Bloecke nacheinander, je Block die gelesenen Zeilen von oben nach unten"""
    _, Z, systeme = seite
    z, n = len(Z), len(linien)
    if not z or not n or any(x["name"] not in ("Voice", "Piano") for x in Z):
        return None
    heute, ganz = aufbau(Z), [list(range(z))]
    if stueck and Z and stueck[0] > 0:
        v, schluessel = stueck
        m = v + 2
        # untereinander stehende Systeme als gleichzeitige Stimmen gelesen: die Schluessel wiederholen sich im Raster des Stuecks
        if systeme == 1 and z == n and z >= 2 * m and z % m == 0 and all(x["schluessel"] == schluessel[i % m] for i, x in enumerate(Z)):
            bloecke = [list(range(i, i + m)) for i in range(0, z, m)]
            if all(len({Z[i]["takte"] for i in b}) == 1 for b in bloecke):
                return v, bloecke
        if z == m:
            if heute == (v, 2) or n != systeme * m or Z[-1]["schluessel"] != "F" or not belegt(bild, linien, m):
                return None
            return v, ganz
    # zweizeilig und nur "Voice": Akkolade mit Violin- ueber Bassschluessel ist ein Klavier, kein Chor
    if z == 2 and heute == (2, 0) and (Z[0]["schluessel"], Z[1]["schluessel"]) == ("G", "F") and n == systeme * 2 and belegt(bild, linien, 2):
        return 0, ganz
    return None


def _zahl(eltern, tag, wert):
    X.SubElement(eltern, tag).text = str(wert)


def _inhalt(zeile, teilung):
    """Takte eines gelesenen Notensystems -> [dict(neu, attr={(tag, ...): Element}, links, rechts, ereignisse=[(Beginn, Element)])]"""
    aus, alt = [], 1
    for takt in zeile["teil"].findall("measure"):
        d = dict(neu=False, attr={}, links=[], rechts=[], ereignisse=[])
        t = beginn = 0
        for e in takt:
            if e.tag == "print":
                d["neu"] = d["neu"] or e.get("new-system") == "yes"
            elif e.tag == "attributes":
                alt = int(e.findtext("divisions") or alt)
                for c in e:
                    if c.tag in ("key", "time"):
                        d["attr"][c.tag] = c
                    elif c.tag == "clef" and int(c.get("number") or 1) == zeile["st"]:
                        d["attr"]["clef"] = c
            elif e.tag == "barline":
                d["links" if e.get("location") == "left" else "rechts"].append(e)
            elif e.tag in ("backup", "forward"):
                t += (1 if e.tag == "forward" else -1) * int(e.findtext("duration")) * teilung // alt
            elif e.tag == "note":
                e = copy.deepcopy(e)
                dauer = int(e.findtext("duration") or 0) * teilung // alt
                if e.find("duration") is not None:
                    e.find("duration").text = str(dauer)
                if e.find("chord") is None:
                    beginn = t
                    t += dauer
                if int(e.findtext("staff") or 1) == zeile["st"]:
                    d["ereignisse"].append((beginn, e))
            elif zeile["st"] == 1:
                d["ereignisse"].append((t, e))
        aus.append(d)
    return aus


def umbauen(wurzel, Z, v, bloecke):
    """neue Seite: v einzeilige "Voice"-Stimmen, darunter "Piano" mit zwei Systemen; Noten bleiben unveraendert"""
    teilung = math.lcm(1, *[int(e.text) for e in wurzel.iter("divisions")])
    zeilen = [_inhalt(z, teilung) for z in Z]
    namen = {s.findtext("part-name"): s for s in wurzel.iter("score-part")}
    aus = X.Element(wurzel.tag, wurzel.attrib)
    for e in wurzel:
        if e.tag not in ("part", "part-list"):
            aus.append(copy.deepcopy(e))
    liste = X.SubElement(aus, "part-list")
    plaetze = [("Voice", [i]) for i in range(v)] + [("Piano", [v, v + 1])]
    for p, (name, slots) in enumerate(plaetze):
        sp = copy.deepcopy(namen[name]) if name in namen else X.Element("score-part")
        sp.set("id", f"P{p + 1}")
        if name not in namen:
            _zahl(sp, "part-name", name)
        for e in sp.iter():
            if e.tag in ("score-instrument", "midi-instrument"):
                e.set("id", f"P{p + 1}-I1")
        liste.append(sp)
    for p, (name, slots) in enumerate(plaetze):
        part, stand, nr = X.SubElement(aus, "part", id=f"P{p + 1}"), {}, 0
        for b, block in enumerate(bloecke):
            for i in range(Z[block[0]]["takte"]):
                Q = [zeilen[block[s]][i] if i < len(zeilen[block[s]]) else None for s in slots]
                nr += 1
                m = X.SubElement(part, "measure", number=str(nr))
                if (b and not i) or any(q and q["neu"] for q in Q):
                    X.SubElement(m, "print", {"new-system": "yes"})
                a = X.Element("attributes")
                if nr == 1:
                    _zahl(a, "divisions", teilung)
                for tag in ("key", "time", "staves", "clef"):
                    if tag == "staves":
                        if nr == 1 and len(slots) > 1:
                            _zahl(a, "staves", len(slots))
                        continue
                    for s, q in enumerate(Q if tag == "clef" else Q[:1]):
                        if q and tag in q["attr"]:
                            c = copy.deepcopy(q["attr"][tag])
                            c.attrib.pop("number", None)
                            if tag == "clef" and len(slots) > 1:
                                c.set("number", str(s + 1))
                            wert = X.tostring(c)
                            if stand.get((tag, s)) != wert:
                                stand[tag, s] = wert
                                a.append(c)
                if len(a):
                    m.append(a)
                m.extend(copy.deepcopy(e) for e in (Q[0]["links"] if Q[0] else []))
                t = 0
                for s, q in enumerate(Q):
                    for beginn, e in (q["ereignisse"] if q else []):
                        e = copy.deepcopy(e)
                        note = e.tag == "note"
                        if note:
                            staff = e.find("staff")
                            if len(slots) > 1:
                                if staff is None:
                                    staff = X.SubElement(e, "staff")
                                staff.text = str(s + 1)
                                stimme = e.find("voice")
                                if stimme is not None:
                                    stimme.text = str(4 * s + (int(stimme.text) - 1) % 4 + 1)
                            elif staff is not None:
                                e.remove(staff)
                            if e.find("chord") is not None:
                                m.append(e)
                                continue
                        if beginn != t:
                            _zahl(X.SubElement(m, "forward" if beginn > t else "backup"), "duration", abs(beginn - t))
                        m.append(e)
                        t = beginn + (int(e.findtext("duration") or 0) if note else 0)
                m.extend(copy.deepcopy(e) for e in (Q[0]["rechts"] if Q[0] else []))
    return aus


def richten(dateien, bilder, linien):
    """alle Seiten eines Stuecks: je Seite MusicXML-Datei, abgelegtes Bild (Graustufen) und Linien aus lage_<n>.json
    -> je Seite None (so lassen) oder die umgebaute Seite als Bytes; X.parse nimmt io.BytesIO(...)"""
    seiten = [lesen(d) for d in dateien]
    stueck = bezug(seiten)
    aus = []
    for seite, bild, li in zip(seiten, bilder, linien):
        e = entscheiden(seite, stueck, bild, li)
        if e is None:
            aus.append(None)
            continue
        f = io.BytesIO()
        X.ElementTree(umbauen(seite[0], seite[1], *e)).write(f, encoding="utf-8", xml_declaration=True)
        aus.append(f.getvalue())
    return aus
