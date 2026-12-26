"""Vielseitige Suche: Titel, Komponist, Liedtext, Melodieanfang (Tonart egal oder genau), Taktart, Vorzeichen, Sprache."""
import re

import texte
from sprache import SPRACHE, T

TON = dict(c=0, d=2, e=4, f=5, g=7, a=9, h=11, b=10)
NAME = ["C", "Cis", "D", "Es", "E", "F", "Fis", "G", "As", "A", "B", "H"]
DUR = dict(zip(range(-7, 8), ["Ces", "Ges", "Des", "As", "Es", "B", "F", "C", "G", "D", "A", "E", "H", "Fis", "Cis"]))
MOLL = dict(zip(range(-7, 8), ["as", "es", "b", "f", "c", "g", "d", "a", "e", "h", "fis", "cis", "gis", "dis", "ais"]))


if SPRACHE != "de":                                  # nur die Anzeige der Tonart; Eingabe und Treffer-Toene bleiben deutsch
    DUR = dict(zip(range(-7, 8), ["C♭", "G♭", "D♭", "A♭", "E♭", "B♭", "F", "C", "G", "D", "A", "E", "B", "F♯", "C♯"]))
    MOLL = dict(zip(range(-7, 8), ["A♭", "E♭", "B♭", "F", "C", "G", "D", "A", "E", "B", "F♯", "C♯", "G♯", "D♯", "A♯"]))


def toene(t):
    """'g g a g c h' / 'cis es fis' / 'c# eb' (deutsch: b = B, h = H) -> Tonklassen; ValueError bei Unlesbarem"""
    r = []
    for w in re.split(r"[\s,;|\-–]+", (t or "").strip().lower().replace("♯", "#").replace("♭", "b")):
        if not w:
            continue
        m = re.fullmatch(r"([a-h])(isis|eses|is|es|s|#|b)?", re.sub(r"['’\d]+$", "", w))
        if not m or (m.group(2) == "s" and m.group(1) not in "ea"):
            raise ValueError(T("“{word}” is not a note. Example: g g a g c h", word=w))
        z = {None: 0, "is": 1, "#": 1, "es": -1, "s": -1, "b": -1, "isis": 2, "eses": -2}[m.group(2)]
        r.append((TON[m.group(1)] + z) % 12)
    return r


def namen(midi, n=12):
    return " ".join(NAME[int(x) % 12] for x in midi.split()[:n])


def tonart(v):
    return None if v is None else T("{major} major / {minor} minor", major=DUR.get(v, "?"), minor=MOLL.get(v, "?"))


def _abstand(muster, folge):
    """kleinste Zahl von Lesefehlern, mit der das Muster irgendwo in der Folge vorkommt -> (fehler, ende)"""
    v = list(range(len(muster) + 1))
    best = (v[-1], 0)
    for j, x in enumerate(folge, 1):
        d, v[0] = v[0], 0
        for i, m in enumerate(muster, 1):
            d, v[i] = v[i], min(d + (m != x), v[i] + 1, v[i - 1] + 1)
        if v[-1] < best[0]:
            best = (v[-1], j)
    return best


def finden(c, q="", melodie="", takt="", vorzeichen=None, sprache="", tonart_egal=True, limit=100):
    """-> Liste von dicts: id, titel, gedruckt, komponist, arrangeur, ordner, seiten, sprache, textanfang, melodie, tonart, takt, treffer,
    band (None oder dict(titel, seite) bei einem Lied im Sammelband), seite"""
    zeilen = {("s", r["id"]): dict(r, band=None, seite=1) for r in c.execute("""SELECT s.id,s.titel dateititel,s.ordner,s.seiten,l.titel,l.komponist,l.arrangeur,l.abschrift,l.sprache
        FROM stueck s LEFT JOIN liedtext l ON l.stueck=s.id WHERE s.status NOT IN('fehlt','verschoben')""")}
    for r in c.execute("""SELECT l.id lied,l.stueck id,NULL dateititel,s.ordner,s.seiten,l.titel,l.komponist,l.arrangeur,l.abschrift,l.sprache,l.seite,s.titel bandtitel
            FROM lied l JOIN stueck s ON s.id=l.stueck WHERE s.status NOT IN('fehlt','verschoben')"""):
        zeilen["l", r["lied"]] = dict(r, band=dict(titel=r["bandtitel"], seite=r["seite"]))
    anf = {}
    for r in c.execute("SELECT * FROM anfang ORDER BY stueck,stimme"):
        anf.setdefault(("s", r["stueck"]), []).append(r)
    for r in c.execute("SELECT * FROM lied_anfang ORDER BY lied,stimme"):
        anf.setdefault(("l", r["lied"]), []).append(r)
    worte = lambda t: texte.woerter(t) + re.findall(r"\d+", t or "")
    ws, mus = worte(q), toene(melodie)
    if mus and len(mus) < 3:
        raise ValueError(T("Please enter at least three notes, preferably six or more."))

    def schritt(f):
        return [(b - a) % 12 for a, b in zip(f, f[1:])] if tonart_egal else [x % 12 for x in f]
    ziel, erg = schritt(mus), []
    for i, z in zeilen.items():
        a = anf.get(i, [])
        if takt and not any(x["takt"] == takt for x in a) or vorzeichen is not None and not any(x["vorzeichen"] == vorzeichen for x in a):
            continue
        if sprache and sprache not in (z["sprache"] or "").split("+"):
            continue
        rang, treffer, zeige = 0, [], a[0] if a else None
        if ws:
            felder = [(T("Title"), f"{z['titel'] or ''} {z['dateititel'] or ''}", 0), (T("Person"), f"{z['komponist'] or ''} {z['arrangeur'] or ''}", 1),
                      (T("Lyrics"), z["abschrift"] or "", 2), (T("Folder"), z["ordner"] or "", 3)] + ([(T("Collection"), z["band"]["titel"] or "", 2.5)] if z["band"] else [])
            tx = [(n, " " + " ".join(worte(t)), g) for n, t, g in felder]
            je = [next(((n, g) for n, t, g in tx if " " + w in t), None) for w in ws]
            if None in je:
                continue
            rang += sum(g for _, g in je) / len(je)
            treffer += sorted({n for n, _ in je})
        if ziel:
            b = min(((*_abstand(ziel, schritt([int(t) for t in x["toene"].split()])), k) for k, x in enumerate(a)), default=None)
            if b is None or b[0] > len(ziel) // 5:
                continue
            am_anfang = b[1] <= len(ziel) + 1
            rang += 4 * b[0] + (0 if am_anfang else 1.5) + .1 * b[2]
            zeige = a[b[2]]
            wo = T("Melody at the start") if am_anfang else T("Melody a little later")
            treffer.append(wo if b[0] == 0 else T("{where}, {n} difference", where=wo, n=b[0]) if b[0] == 1 else T("{where}, {n} differences", where=wo, n=b[0]))
        erg.append((rang, (z["titel"] or z["dateititel"]).lower(), i, dict(
            id=z["id"], titel=z["dateititel"] or z["titel"], gedruckt=None if z["band"] else z["titel"], band=z["band"], seite=z["seite"], komponist=z["komponist"], arrangeur=z["arrangeur"], ordner=z["ordner"], seiten=z["seiten"],
            sprache=z["sprache"], textanfang=" ".join((z["abschrift"] or "").split())[:160], melodie=namen(zeige["toene"]) if zeige else None,
            tonart=tonart(zeige["vorzeichen"]) if zeige else None, takt=zeige["takt"] if zeige else None, treffer=treffer)))
    erg.sort(key=lambda t: t[:3])
    return [e[3] for e in erg[:limit]]
