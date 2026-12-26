"""Musikalischer Fingerabdruck einer Seite (aus dem MusicXML von homr) und Vergleich zweier Stuecke."""
import json
import xml.etree.ElementTree as ET

import konfig as K

STUFE = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
WERT = {"whole": 1, "half": 2, "quarter": 4, "eighth": 8, "16th": 16, "32nd": 32, "64th": 64, "breve": 0}


def aus_musicxml(datei):
    """-> dict(st=[[tonhoehe, wert, tonhoehe, wert, ...] je System], sl=[schluessel], takte, schluss)"""
    r = datei if isinstance(datei, ET.Element) else ET.parse(datei).getroot()
    st, sl, mel, takte, schluss = [], [], [], 0, False
    for p in r.findall("part"):
        ms = p.findall("measure")
        takte = max(takte, len(ms))
        systeme, cl, melodie, erste = {}, {}, {}, {}
        for c in p.iter("clef"):
            cl.setdefault(c.get("number", "1"), (c.findtext("sign") or "").strip() + (c.findtext("line") or "").strip()
                          + ":" + (c.findtext("clef-octave-change") or "0").strip())
        for i, m in enumerate(ms):
            for n in m.findall("note"):
                nr = n.findtext("staff", "1")
                s = systeme.setdefault(nr, [])
                x = n.find("pitch")
                if x is None or n.find("grace") is not None:
                    continue
                if any(t.get("type") == "stop" for t in list(n.findall("tie")) + list(n.iter("tied"))):
                    continue
                s.append(STUFE[x.findtext("step")] + 12 * (int(x.findtext("octave")) + 1) + int(float(x.findtext("alter", "0"))))
                s.append(WERT.get(n.findtext("type", ""), -1))
                # Melodie = hoechster Ton je Akkord der ersten Stimme im System, fuer die Suche nach dem Anfang
                l, h = melodie.setdefault(nr, []), s[-2]
                if n.findtext("voice", "1") == erste.setdefault((nr, i), n.findtext("voice", "1")):
                    if n.find("chord") is not None and l:
                        l[-1] = max(l[-1], h)
                    else:
                        l.append(h)
        if ms:
            schluss |= any((b.findtext("bar-style") or "") == "light-heavy" for b in ms[-1].findall("barline"))
        for s in sorted(systeme):
            st.append(systeme[s])
            sl.append(cl.get(s, "?:0"))
            mel.append(melodie.get(s, [])[:40])
    zt = r.find(".//time")
    return dict(st=st, sl=sl, mel=mel, takte=takte, schluss=schluss, vorz=int(r.findtext(".//key/fifths") or 0),
                takt=f"{zt.findtext('beats')}/{zt.findtext('beat-type')}" if zt is not None else None)


def zeilen(systeme, stimmen, punkt, breite, hoehe):
    """Lage und Zeichen jeder Akkolade: [oben, unten, links (0..1), Notensysteme, gedruckte Taktart, endet mit Schlussstrich].
    Daran erkennt man Liedanfaenge: Platz fuer den Titel, Einzug, Taktangabe, davor ein Schlussstrich."""
    takt, ende = [None] * len(systeme), [False] * len(systeme)
    for st in stimmen:
        z, neu, letztes = 0, True, None
        for x in st:
            if x.rhythm == "newline":
                if letztes == "bolddoublebarline" and z < len(ende):
                    ende[z] = True
                z, neu, letztes = z + 1, True, None
                continue
            if x.rhythm.startswith("timeSignature") and neu and z < len(takt):
                takt[z] = takt[z] or x.rhythm[13:]
            if x.rhythm.startswith(("note", "rest", "measureRest")) or "barline" in x.rhythm:
                neu = False
            letztes = x.rhythm
        if letztes == "bolddoublebarline" and z < len(ende):
            ende[z] = True
    y = lambda s, v: round(float(punkt((s.min_x, v))[1]) / hoehe, 3)
    x = lambda s: round(float(punkt((s.min_x, s.min_y))[0]) / breite, 3)
    return [[y(m.staffs[0], m.staffs[0].min_y), y(m.staffs[-1], m.staffs[-1].max_y), min(x(s) for s in m.staffs), len(m.staffs), t, e]
            for m, t, e in zip(systeme, takt, ende)]


def ab_zeile(stimmen, k):
    """Symbole jeder Stimme ab Akkolade k (ab 0)"""
    r = []
    for st in stimmen:
        i = [n for n, x in enumerate(st) if x.rhythm == "newline"]
        r.append(st[i[k - 1] + 1:] if k and k <= len(i) else st if not k else [])
    return [st for st in r if any(x.rhythm.startswith("note") for x in st)]


def noten(ab):
    return sum(len(s) for s in ab["st"]) // 2


def _paare(s):
    return list(zip(s[::2], s[1::2]))


def _lcs_frei(x, y):
    """Uebereinstimmung der ganzen kuerzeren Folge x mit dem besten Anfang der laengeren y (Seitenumbruch egal)."""
    if len(x) > len(y):
        x, y = y, x
    if not x:
        return 1.0 if not y else 0.0
    v = [0] * (len(y) + 1)
    for i in x:
        d = 0
        for j, k in enumerate(y, 1):
            d, v[j] = v[j], (d + 1 if i == k else (v[j] if v[j] >= v[j - 1] else v[j - 1]))
    n = len(x)
    return max(2 * v[j] / (n + j) for j in range(1, len(y) + 1))


def stimme(a, b, sa, sb, rueckwaerts=False):
    x, y = _paare(a), _paare(b)
    if rueckwaerts:
        x, y = x[::-1], y[::-1]
    w = _lcs_frei(x, y)
    # uebersehene kleine 8 am Violinschluessel (Tenor): nur dann Oktavversatz erlauben
    if w < K.GLEICH and sa[:2] == sb[:2] == "G2" and sa != sb:
        for o in (12, -12):
            w = max(w, _lcs_frei([(h + o, t) for h, t in x], y))
    return w


def _zuordnen(A, B, rw):
    """beste Zuordnung der Stimmen ohne Ueberkreuzung; -> [(aehnlichkeit, gewicht, laenge_min)]"""
    if len(A["st"]) > len(B["st"]):
        A, B = B, A
    na, nb = len(A["st"]), len(B["st"])
    gew = lambda i, j: min(len(A["st"][i]), len(B["st"][j])) // 2
    zelle = lambda i, j: stimme(A["st"][i], B["st"][j], A["sl"][i], B["sl"][j], rw)
    if na == nb:
        return [(zelle(i, i), max(1, gew(i, i)), gew(i, i)) for i in range(na)]
    S = [[zelle(i, j) if j - i <= nb - na and j >= i else 0 for j in range(nb)] for i in range(na)]
    best = [[(-1, [])] * (nb + 1) for _ in range(na + 1)]
    best[0] = [(0, [])] * (nb + 1)
    for i in range(1, na + 1):
        for j in range(i, nb - na + i + 1):
            w, l = best[i - 1][j - 1]
            nimm = (w + S[i - 1][j - 1] * max(1, gew(i - 1, j - 1)), l + [(i - 1, j - 1)])
            best[i][j] = max(nimm, best[i][j - 1], key=lambda t: t[0])
    return [(S[i][j], max(1, gew(i, j)), gew(i, j)) for i, j in best[na][nb][1]]


def vergleiche(A, B, rueckwaerts=False):
    """-> dict(min=schwaechste Stimme, mittel, noten, stimmen=(na,nb)) oder None, wenn zu wenig Noten da sind"""
    z = _zuordnen(A, B, rueckwaerts)
    n = sum(l for _, _, l in z)
    if not z or n == 0:
        return None
    mittel = sum(w * g for w, g, _ in z) / sum(g for _, g, _ in z)
    # Stimmen mit kaum Noten (< 6) zaehlen nur im Mittel, ein einzelner Lesefehler wuerde sonst alles kippen
    m = min([w for w, _, l in z if l >= 6] or [mittel])
    return dict(min=m, mittel=mittel, noten=n, stimmen=(len(A["st"]), len(B["st"])))


def zusammen(ab1, ab2):
    """zwei aufeinanderfolgende Seiten je Stimme aneinanderhaengen (nur bei gleicher Stimmenzahl)"""
    if not ab2 or len(ab1["st"]) != len(ab2["st"]):
        return None
    return dict(st=[a + b for a, b in zip(ab1["st"], ab2["st"])], sl=ab1["sl"], takte=ab1["takte"] + ab2["takte"], schluss=ab2["schluss"])


def ngramme(ab, n=6):
    """Folgen von n Tonhoehen je Stimme; Tonwiederholungen allein zaehlen nicht"""
    r = set()
    for s in ab["st"]:
        h = s[::2]
        for i in range(len(h) - n + 1):
            g = tuple(h[i:i + n])
            if len(set(g)) >= 3:
                r.add(g)
    return r


def laden(text):
    return json.loads(text) if text else None


# homr erfindet auf Titelblaettern und leeren Seiten immer dieselbe Tonfolge. Gemessen am Bestand (26.12.2026):
# sie steht in 101 Seiten von 66 fremden Stuecken; echte Begleitfiguren (auch streng gleiche) enthalten sie nicht.
PHANTOM = (55, 77, 65, 62, 59, 65, 65, 64, 65, 64)
_FENSTER = {tuple((PHANTOM * 2)[i:i + 6]) for i in range(len(PHANTOM))}


def erfunden(ab):
    """True, wenn mindestens die Haelfte der gelesenen Toene aus der erfundenen Folge besteht"""
    alle = treffer = 0
    for s in ab["st"]:
        t, m = s[::2], set()
        for i in range(len(t) - 5):
            if tuple(t[i:i + 6]) in _FENSTER:
                m.update(range(i, i + 6))
        alle, treffer = alle + len(t), treffer + len(m)
    return bool(treffer) and treffer >= .5 * alle
