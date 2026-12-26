"""Aufruf aus restorer/:  python -m export <id> [--ziel ordner] [--ohne-wiederholungen] [--ohne-marken]"""
import argparse
import json
import pathlib
import sqlite3
import subprocess
import sys

from sprache import T as text_

from . import auffuellen, liedtext, midi, pruefen, zusammenfuegen

WURZEL = pathlib.Path(__file__).resolve().parents[2]


def angaben(stueck, db=WURZEL / "temp" / "db" / "bestand.db"):
    """(Titel, Komponist, Arrangeur): gelesene Angaben aus liedtext, sonst der Dateiname aus stueck"""
    if not db.is_file():
        return "", "", ""
    c = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    try:
        s = c.execute("SELECT titel FROM stueck WHERE id=?", (stueck,)).fetchone()
        t = c.execute("SELECT titel, komponist, arrangeur FROM liedtext WHERE stueck=?", (stueck,)).fetchone() or ("", "", "")
    finally:
        c.close()
    return t[0] or (s[0] if s else ""), t[1] or "", t[2] or ""


def sprache(stueck, db=WURZEL / "temp" / "db" / "bestand.db"):
    """Sprache(n) des Liedtexts fuer die Texterkennung, etwa "es+it"; unbekannt = leer"""
    if not db.is_file():
        return ""
    c = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    try:
        t = c.execute("SELECT sprache FROM liedtext WHERE stueck=?", (stueck,)).fetchone()
    finally:
        c.close()
    return (t[0] if t else "") or ""


def abschliessen(wurzel, stueck=None, marken=True):
    """pruefen, lueckenhafte Takte auffuellen, Stellen kennzeichnen -> (hinweise, zahl der Stellen mit Fuellpausen)"""
    hinweise = pruefen.hinweise(wurzel, stueck)
    stellen = auffuellen.auffuellen(wurzel)
    namen, T = zusammenfuegen.partitur(wurzel)
    S = pruefen.stimmnamen(namen, T)
    laenge = {(h["takt"]) for h in hinweise if h["art"].startswith("takt")}
    for i, p, staff in stellen:
        # jede aufgefuellte Stelle steht in den Hinweisen, auch wenn die Taktlaenge selbst stimmte (offene Triole, Luecke)
        if int(T[i]["nr"]) not in laenge:
            hinweise.append(dict(stueck=stueck, seite=T[i]["seite"], takt=int(T[i]["nr"]), stimme=S.get((p, staff), "?"), art="aufgefuellt",
                                 text=text_("Gap or open triplet filled with rests.")))
    hinweise.sort(key=lambda h: (h["takt"], h["stimme"], h["art"]))
    if marken:
        stellen_takte = {i for i, _, _ in stellen} & {i for i, t in enumerate(T) if any(h["takt"] == int(t["nr"]) and h["art"] == "aufgefuellt" for h in hinweise)}
        auffuellen.markieren(wurzel, stellen_takte | {i for i, t in enumerate(T) if int(t["nr"]) in laenge})
    return hinweise, len(stellen)


def zusammensetzen(stueck, o, angabe=("", "", ""), liedsprache=None):
    """gelesene Seiten im Ordner o verbinden -> (wurzel, meldungen, fuellpausen, seitendateien); mit liedsprache (auch "")
    wird der Liedtext gelesen, sonst schreibt die Funktion nichts"""
    dateien = sorted(o.glob("neu_*.musicxml"), key=lambda p: int(p.stem.split("_")[1]))
    if not dateien:
        raise FileNotFoundError(f"{o}: keine gelesenen Seiten (neu_<n>.musicxml)")
    nummern = [int(p.stem.split("_")[1]) for p in dateien]
    gerichtet = [g if (g := o / f"stimmen_{n}.musicxml").is_file() and (o / "spiel.json").is_file() else p for n, p in zip(nummern, dateien)]
    seiten, liedtext_meldung = [zusammenfuegen.lies(p) for p in gerichtet], None
    if liedsprache is not None:                     # vor dem Verbinden: dort kann eine Stimme die Zeile wechseln
        try:
            log, grund = liedtext.eintragen(o, seiten, nummern, liedsprache)
            alle = [s for e in log for s in e["silben"]]
            liedtext_meldung = f"Liedtext: {sum(s['gesetzt'] for s in alle)} von {len(alle)} gelesenen Silben gesetzt" if log else f"ohne Liedtext: {grund}"
        except (ImportError, OSError, subprocess.SubprocessError) as e:       # Export geht auch ohne Texterkennung
            seiten, liedtext_meldung = [zusammenfuegen.lies(p) for p in gerichtet], f"ohne Liedtext: {e}"
    wurzel, meldungen, fuell, je_seite = zusammenfuegen.verbinden(seiten, *angabe, nummern)
    if liedtext_meldung:
        meldungen.append(liedtext_meldung)
    if (o / "seiten.json").is_file():
        fehlt = sorted(set(range(1, len(json.loads((o / "seiten.json").read_text("utf-8"))) + 1)) - set(nummern))
        if fehlt:
            meldungen.append(f"ohne gelesene Noten: Seiten {fehlt}")
    if (o / "spiel.json").is_file():
        meldungen += zusammenfuegen.spiel_ergaenzen(wurzel, json.loads((o / "spiel.json").read_text("utf-8")), je_seite)
    else:
        meldungen.append("kein spiel.json: nur die Wiederholungen aus den Seiten, ohne Klammern, Spruenge und Tempo")
    return wurzel, meldungen, fuell, dateien


def exportieren(stueck, ziel=None, wiederholungen=True, quelle=WURZEL / "temp" / "aufbereitet", marken=True):
    wurzel, meldungen, fuell, dateien = zusammensetzen(stueck, quelle / str(stueck), angaben(stueck), sprache(stueck))
    ziel = pathlib.Path(ziel) if ziel else WURZEL / "temp" / "export" / str(stueck)
    ziel.mkdir(parents=True, exist_ok=True)
    # MIDI vor dem Auffuellen: die Fuellpausen sind fuer Notenprogramme und sollen den Klang nicht verschieben
    midi.schreiben(wurzel, ziel / f"{stueck}.mid", wiederholungen)
    hinweise, gefuellt = abschliessen(wurzel, stueck, marken)
    zusammenfuegen.schreiben(wurzel, ziel / f"{stueck}.musicxml")
    (ziel / f"{stueck}_hinweise.json").write_text(json.dumps(dict(meldungen=meldungen, fuellpausen=fuell, aufgefuellt=gefuellt, hinweise=hinweise), ensure_ascii=False, indent=1), "utf-8")
    return dict(ziel=ziel, wurzel=wurzel, meldungen=meldungen, fuellpausen=fuell, aufgefuellt=gefuellt, hinweise=hinweise, seiten=dateien)


if __name__ == "__main__":
    a = argparse.ArgumentParser(prog="python -m export")
    a.add_argument("id", type=int)
    a.add_argument("--ziel")
    a.add_argument("--ohne-wiederholungen", action="store_true")
    a.add_argument("--ohne-marken", action="store_true", help="kein Text ueber lueckenhaften Takten")
    a = a.parse_args()
    try:
        r = exportieren(a.id, a.ziel, not a.ohne_wiederholungen, marken=not a.ohne_marken)
    except FileNotFoundError as e:
        sys.exit(str(e))
    for m in r["meldungen"]:
        print(m)
    print(f"{r['ziel']}: {len(r['hinweise'])} Hinweise, {r['fuellpausen']} Fuellpausen, {r['aufgefuellt']} Stellen aufgefuellt")
