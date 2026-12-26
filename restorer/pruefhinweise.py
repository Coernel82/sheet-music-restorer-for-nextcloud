"""Stellen zum Pruefen (export/pruefen.py) mit Lage im Seitenbild, fuer Pruefbereich und Player. Zwischengespeichert nach Dateistand."""
import json
import os
import pathlib
import threading

import konfig as K
from export import __main__ as ausgabe
from export import pruefen, zusammenfuegen

HIER = pathlib.Path(__file__).resolve().parent
_merk = {}


def stand(ordner):
    """Aendern sich Seiten oder Regeln, gilt der Zwischenspeicher nicht mehr"""
    dateien = [p for muster in ("neu_*.musicxml", "stimmen_*.musicxml", "lage_*.json", "spiel.json", "seiten.json") for p in ordner.glob(muster)]
    dateien += [*HIER.glob("export/*.py"), pathlib.Path(__file__)]
    return sorted([p.name, s.st_mtime_ns, s.st_size] for p in dateien for s in (p.stat(),))


def _json(datei):
    try:
        return json.loads(datei.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def lagen(wurzel, ordner, nummern):
    """-> {(Seite, Takt): (ort, genau)}; ort = [x, y, b, h] als Anteil der Seite.
    Mit spiel.json der Takt, sonst aus lage_<n>.json nur die Notenzeile; passt die Zahl nicht, lieber keine Stelle als eine falsche."""
    namen, T = zusammenfuegen.partitur(wurzel)
    zeilen = len(pruefen.stimmnamen(namen, T))                          # Notenzeilen je System
    teile = [p.findall("measure") for p in wurzel.findall("part")]
    neu = [any((d := m[i].find("print")) is not None and d.get("new-system") == "yes" for m in teile) for i in range(len(T))]
    spiel, groesse = _json(ordner / "spiel.json"), _json(ordner / "seiten.json") or []
    aus = {}
    for pos, n in enumerate(nummern):
        hier = [i for i, t in enumerate(T) if t["seite"] == n]
        takte = spiel["seiten"][pos]["takte"] if spiel and len(spiel["seiten"]) == len(nummern) else []
        if len(takte) == len(hier):
            for j, (i, t) in enumerate(zip(hier, takte)):
                davor = takte[j - 1] if j and takte[j - 1]["system"] == t["system"] else None
                # punkte beginnt bei der ersten Note; links reicht der Takt bis zum Ende des vorigen
                links = davor["punkte"][-1][1] if davor else max(0, t["punkte"][0][1] - .02)
                aus[n, int(T[i]["nr"])] = ([links, t["o"], round(t["punkte"][-1][1] - links, 4), round(t["u"] - t["o"], 4)], True)
            continue
        ort = _json(ordner / f"lage_{n}.json")
        if not ort or len(groesse) < n:
            continue
        systeme = []
        for i in hier:
            if neu[i] or not systeme:
                systeme.append([])
            systeme[-1].append(i)
        li, W, H = ort["linien"], groesse[n - 1]["b"], groesse[n - 1]["h"]
        if len(li) != len(systeme) * zeilen:
            continue
        for s, G in enumerate(systeme):
            z = li[s * zeilen:(s + 1) * zeilen]
            x0, x1 = min(x[0] for x in z), max(x[1] for x in z)
            oben, unten = z[0][2][0] - 3 * z[0][3], z[-1][2][4] + 3 * z[-1][3]
            for i in G:
                aus[n, int(T[i]["nr"])] = ([round(x0 / W, 4), round(oben / H, 4), round((x1 - x0) / W, 4), round((unten - oben) / H, 4)], False)
    return aus


def rechnen(stueck, ordner):
    try:
        wurzel, _, _, dateien = ausgabe.zusammensetzen(stueck, ordner)
    except FileNotFoundError:                                           # keine gelesenen Noten
        return dict(seiten=[], hinweise=[])
    nummern = [int(p.stem.split("_")[1]) for p in dateien]
    liste, _ = ausgabe.abschliessen(wurzel, stueck, marken=False)
    orte = lagen(wurzel, ordner, nummern)
    aus = {}
    for h in liste:
        if h["art"] == "haltebogen":                           # Haltebogen/Bindebogen: zu oft nur verlesen
            continue
        ort, genau = orte.get((h["seite"], h["takt"]), (None, False))
        # mehrere Toene oder Luecken eines Takts melden sonst dasselbe mehrfach
        aus.setdefault((h["seite"], h["takt"], h["stimme"], h["text"]),
                       dict(seite=h["seite"], takt=h["takt"], stimme=h["stimme"], text=h["text"], ort=ort, genau=genau))
    return dict(seiten=nummern, hinweise=list(aus.values()))


def holen(stueck, ordner):
    """-> dict(seiten=gelesene Seiten, hinweise=[...]); aus dem Speicher, solange sich keine Datei geaendert hat"""
    jetzt = stand(ordner)
    merk = K.ARBEIT / "pruefhinweise" / f"{stueck}.json"               # ueberlebt den Neustart, jederzeit loeschbar
    alt = _merk.get(merk) or _json(merk)
    if alt and alt["stand"] == jetzt:
        _merk[merk] = alt
        return alt["daten"]
    daten = rechnen(stueck, ordner)
    _merk[merk] = neu = dict(stand=jetzt, daten=daten)
    try:
        merk.parent.mkdir(parents=True, exist_ok=True)
        tmp = merk.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(neu, ensure_ascii=False), "utf-8")
        tmp.replace(merk)
    except OSError:                                                     # dann beim naechsten Start eben neu
        pass
    return daten
