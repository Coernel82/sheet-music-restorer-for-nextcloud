"""Schlanke Kopie der Ergebnisse fuer die Nextcloud-App: Noten/_SheetMusicRestorer/bestand.sqlite, zweimal am Tag.
Nicht in einem Ordner namens Temp: den gleicht der Nextcloud-Client nicht ab."""
import contextlib
import hashlib
import json
import logging
import os
import pathlib
import re
import shutil
import sqlite3
import time

import db
import konfig as K
import schlagworte

SCHEMA = """
CREATE TABLE info(name TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE stueck(id INTEGER PRIMARY KEY, titel TEXT, gedruckt TEXT, komponist TEXT, arrangeur TEXT, ordner TEXT, pfad TEXT, art TEXT,
  seiten INTEGER, sammelband INTEGER, sprache TEXT, text TEXT, schwierigkeit INTEGER, suchtext TEXT);
CREATE TABLE lied(id INTEGER PRIMARY KEY, stueck INTEGER, seite INTEGER, titel TEXT, komponist TEXT, arrangeur TEXT, sprache TEXT, text TEXT,
  schwierigkeit INTEGER, suchtext TEXT);
CREATE INDEX lied_stueck ON lied(stueck, seite);
CREATE TABLE anfang(art TEXT, ref INTEGER, stimme INTEGER, toene TEXT, vorzeichen INTEGER, takt TEXT, PRIMARY KEY(art, ref, stimme)) WITHOUT ROWID;
CREATE TABLE schlagwort(art TEXT, ref INTEGER, name TEXT, PRIMARY KEY(name, art, ref)) WITHOUT ROWID;
CREATE INDEX schlagwort_ref ON schlagwort(art, ref);
CREATE TABLE spielbar(stueck INTEGER PRIMARY KEY, seiten INTEGER);
CREATE TABLE aufbereitet(stueck INTEGER PRIMARY KEY);
CREATE TABLE datei(stueck INTEGER, nr INTEGER, pfad TEXT, PRIMARY KEY(stueck, nr)) WITHOUT ROWID;
"""


def suchtext(*t):
    """klein, ohne Akzente und Satzzeichen, mit Leerzeichen am Anfang (Wortanfang suchen: LIKE '% wort%')"""
    import texte
    return " " + " ".join(w for x in t for w in texte.falten(x).split())


AUFBEREITET = K.PROJEKT / "temp" / "aufbereitet"
SPIEL_BREITE = 1800                        # Pixel; reicht fuer Tablets, die volle Aufloesung waere vielfach groesser


HIER = pathlib.Path(__file__).resolve().parent
ZUGABEN = ("akkorde.json", "akkorde.pdf", "*.musicxml", "*.mid")     # neben spiel.json: Akkordvorschlaege und die Dateien zum Herunterladen


def dateiname(titel, sid):
    """Titel als Dateiname, der auch unter Windows und im Nextcloud-Abgleich gilt"""
    n = " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", titel or "").split())
    return n.strip(". ")[:80].rstrip(". ") or str(sid)


def stempel(c, sid, quelle):
    """Alles, wovon Akkorde und Exportdateien abhaengen: gelesene Seiten, Angaben aus der Datenbank, die Rechenregeln"""
    dateien = [p for m in ("neu.pdf", "neu_*.musicxml", "neu_*.webp", "stimmen_*.musicxml", "lage_*.json", "spiel.json", "seiten.json") for p in quelle.glob(m)]
    dateien += [p for m in ("akkord*.py", "export/*.py", "aufbereitung/spieldaten.py", "ausfuhr.py") for p in HIER.glob(m)]
    angaben = c.execute("SELECT s.titel, s.sha1, l.titel, l.komponist, l.arrangeur, l.sprache FROM stueck s LEFT JOIN liedtext l ON l.stueck=s.id"
                        " WHERE s.id=?", (sid,)).fetchone()
    je = sorted((p.name, s.st_mtime_ns, s.st_size) for p in dateien for s in (p.stat(),))
    return hashlib.sha1(json.dumps([list(angaben), je]).encode()).hexdigest()


def pdf_stempel(quelle, akkorde):
    """Vorlage, Vorschlaege und Setzregeln, nach Inhalt: die Aufbereitung schreibt Dateien auch unveraendert neu"""
    vorlage = [quelle / "neu.pdf"] if (quelle / "neu.pdf").is_file() else sorted(quelle.glob("neu_*.webp"))
    h = hashlib.sha1(json.dumps(akkorde, sort_keys=True).encode())
    for p in [HIER / "akkordpdf.py", quelle / "seiten.json", *sorted(quelle.glob("lage_*.json")), *vorlage]:
        h.update(f"{p.name} {hashlib.sha1(p.read_bytes()).hexdigest()} ".encode())
    return h.hexdigest()


def akkord_pdf(quelle, akkorde, arbeit):
    """Noten mit den Vorschlaegen darueber -> Bytes, None wenn kein Symbol Platz hat (dann gaebe es nur die Noten ohne Akkorde)"""
    import akkordpdf
    ergebnis = arbeit / "ausfuhr_akkorde.pdf"                   # eigene Namen: der Download am PC nutzt denselben Ordner
    stand = akkordpdf.erzeuge(akkordpdf.vorlage(quelle, arbeit / "ausfuhr_vorlage.pdf"), akkorde, akkordpdf.lagen_laden(quelle), ergebnis)
    logging.info("Akkord-PDF %s: %s gesetzt, %s ohne Platz", quelle.name, stand["gesetzt"], stand["weggelassen"])
    return ergebnis.read_bytes() if stand["gesetzt"] else None


def zugaben(c, sid, quelle, ort):
    """Akkorde (auch als PDF), MusicXML und MIDI wie am PC nach <ort> -> {Name: Bytes}. Gerechnet wird nur bei neuem Stand, geschrieben nur bei
    anderem Inhalt: jede angefasste Datei wuerde die Nextcloud neu abgleichen."""
    merk = quelle / "zugaben.json"                              # bleibt am PC
    stand = stempel(c, sid, quelle)
    m = {}
    try:
        m = json.loads(merk.read_text("utf-8"))
        if m["stand"] == stand and all((ort / n).stat().st_size == g for n, g in m["dateien"].items()):
            return m["dateien"]
    except (OSError, ValueError, KeyError):
        pass
    neu, ganz, vorschlag, pdf = {}, True, [], None
    try:
        import akkordvorschlag
        daten = akkordvorschlag.fuer_player(c, sid, quelle)
        neu["akkorde.json"] = json.dumps(daten, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        vorschlag = daten["akkorde"]                            # leer, wenn schon Akkorde gedruckt sind
    except Exception:                                           # ein Stueck darf die Ausfuhr nicht anhalten
        logging.exception("Akkorde %s", sid)
        ganz = False
    if vorschlag:
        try:
            pdf = pdf_stempel(quelle, vorschlag)
            inhalt = None
            if m.get("pdf") != pdf:
                inhalt = akkord_pdf(quelle, vorschlag, K.TEMP / "export" / str(sid))
            elif "akkorde.pdf" in m["dateien"]:
                try:
                    inhalt = (ort / "akkorde.pdf").read_bytes()
                except OSError:                                 # in der Cloud geloescht
                    inhalt = None
                if inhalt is None or len(inhalt) != m["dateien"]["akkorde.pdf"]:
                    inhalt = akkord_pdf(quelle, vorschlag, K.TEMP / "export" / str(sid))
            if inhalt:
                neu["akkorde.pdf"] = inhalt
        except Exception:
            logging.exception("Akkord-PDF %s", sid)
            ganz = False
    try:
        from export import __main__ as ausgabe
        arbeit = K.TEMP / "export" / str(sid)                   # derselbe Weg wie der Download am PC
        ausgabe.exportieren(sid, arbeit, quelle=quelle.parent)
        name = dateiname(c.execute("SELECT titel FROM stueck WHERE id=?", (sid,)).fetchone()[0], sid)
        for art in ("musicxml", "mid"):
            neu[f"{name}.{art}"] = (arbeit / f"{sid}.{art}").read_bytes()
    except FileNotFoundError:                                   # keine gelesenen Noten: dann auch nichts zum Herunterladen
        pass
    except Exception:
        logging.exception("Export %s", sid)
        ganz = False
    ort.mkdir(parents=True, exist_ok=True)
    for n, inhalt in list(neu.items()):
        try:
            if (ort / n).read_bytes() == inhalt:
                continue
        except OSError:
            pass
        try:
            (ort / (n + ".teil")).write_bytes(inhalt)
            os.replace(ort / (n + ".teil"), ort / n)
        except OSError:                                         # der Abgleich haelt die Datei gerade offen
            logging.exception("Schreiben %s/%s", sid, n)
            del neu[n]
            ganz = False
    groessen = {n: len(i) for n, i in neu.items()}
    if ganz:                                                    # nach einem Fehler bleibt das Alte stehen, naechstes Mal wieder
        for p in [p for m in ZUGABEN for p in ort.glob(m)]:
            if p.name not in neu:
                p.unlink()
        merk.write_text(json.dumps({"stand": stand, "pdf": pdf, "dateien": groessen}), "utf-8")
    return groessen


def quellen():
    """je Stueck eine spiel.json: aus der Aufbereitung, sonst aus temp/spielbar (digital gesetzt, siehe aufbereitung/spielquelle.py)"""
    alle = {p.parent.name: p for o in (AUFBEREITET.parent / "spielbar", AUFBEREITET) for p in o.glob("*/spiel.json")}   # spaetere gewinnt
    return [alle[n] for n in sorted(alle)]


def abspielbar(c, ziel):
    """Spieldaten und verkleinerte Seiten nach <ziel>/<Stueck>/ -> [(Stueck, Seiten)]; schreibt nur Neues, raeumt nur Eigenes weg"""
    da = {i for i, in c.execute("SELECT id FROM stueck WHERE status NOT IN('fehlt','verschoben')")}
    r = []
    for quelle in quellen():
        if not quelle.parent.name.isdigit() or int(quelle.parent.name) not in da:
            continue
        import cv2
        import numpy as np
        try:
            daten = json.loads(quelle.read_text("utf-8"))
            masse = [(x["b"], x["h"]) for x in json.loads((quelle.parent / "seiten.json").read_text("utf-8"))]
            bilder = [quelle.parent / f"neu_{i}.webp" for i in range(1, len(masse) + 1)]
            stand = int(max(p.stat().st_mtime for p in [quelle, *bilder]))
        except (OSError, ValueError, KeyError):
            continue
        ort = ziel / quelle.parent.name
        try:
            fertig = json.loads((ort / "spiel.json").read_text("utf-8")).get("stand") == stand
        except (OSError, ValueError):
            fertig = False
        if not fertig:
            ort.mkdir(parents=True, exist_ok=True)
            for i, p in enumerate(bilder, 1):
                b = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_GRAYSCALE)
                if b.shape[1] > SPIEL_BREITE:
                    b = cv2.resize(b, (SPIEL_BREITE, round(b.shape[0] * SPIEL_BREITE / b.shape[1])), interpolation=cv2.INTER_AREA)
                cv2.imencode(".webp", b, [cv2.IMWRITE_WEBP_QUALITY, 70])[1].tofile(ort / f"seite_{i}.webp")
            # zuletzt: erst mit dieser Datei gilt der Ordner als fertig
            (ort / "spiel.json").write_text(json.dumps({**daten, "blaetter": masse, "stand": stand}, separators=(",", ":")), "utf-8")
        # eigener Stand: Akkorde und Export aendern sich auch ohne neue Seitenbilder
        groessen = zugaben(c, int(quelle.parent.name), quelle.parent, ort)
        logging.info("Zugaben %s: %s", quelle.parent.name, ", ".join(f"{n} {g} Bytes" for n, g in groessen.items()))
        r.append((int(quelle.parent.name), len(masse)))
    if ziel.is_dir():
        for p in ziel.iterdir():
            if p.name.isdigit() and int(p.name) not in {i for i, _ in r}:
                shutil.rmtree(p, ignore_errors=True)
    return r


def schon_da(ziel):
    """[(Stueck, Seiten)] der letzten vollen Ausfuhr"""
    try:
        with contextlib.closing(sqlite3.connect(ziel.as_uri() + "?mode=ro", uri=True)) as z:
            return z.execute("SELECT stueck,seiten FROM spielbar").fetchall()
    except sqlite3.Error:
        return []


def schreiben(c, ziel, status, schnell=False):
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = K.DB.parent / "ausfuhr.neu"
    tmp.unlink(missing_ok=True)
    z = sqlite3.connect(tmp)
    z.executescript(SCHEMA)
    liste = {}
    da = "s.status NOT IN('fehlt','verschoben')"
    weg = lambda p: p.replace("\\", "/")
    for r in c.execute(f"""SELECT s.*,l.titel gedruckt,l.komponist,l.arrangeur,l.abschrift,l.sprache FROM stueck s
            LEFT JOIN liedtext l ON l.stueck=s.id WHERE {da}""").fetchall():
        tags, schwer = schlagworte.finden(liste, [r["titel"], r["gedruckt"]], r["schluessel"], r["sprache"])
        if r["sammelband"]:
            tags = tags | {"Sammelband"}
        text = " ".join((r["abschrift"] or "").split())[:400]
        z.execute("INSERT INTO stueck VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            r["id"], r["titel"], r["gedruckt"], r["komponist"], r["arrangeur"], weg(r["ordner"] or ""), weg(r["schluessel"]), r["art"], r["seiten"],
            r["sammelband"], r["sprache"], text, schwer, suchtext(r["titel"], r["gedruckt"], r["komponist"], r["arrangeur"], r["ordner"], text)))
        z.executemany("INSERT INTO schlagwort VALUES('s',?,?)", [(r["id"], t) for t in sorted(tags)])
    for r in c.execute(f"""SELECT l.*,s.titel band,s.schluessel FROM lied l JOIN stueck s ON s.id=l.stueck WHERE {da}""").fetchall():
        tags, schwer = schlagworte.finden(liste, [r["titel"]], r["schluessel"], r["sprache"])
        text = " ".join((r["abschrift"] or "").split())[:400]
        z.execute("INSERT INTO lied VALUES(?,?,?,?,?,?,?,?,?,?)", (r["id"], r["stueck"], r["seite"], r["titel"], r["komponist"], r["arrangeur"], r["sprache"],
                                                                  text, schwer, suchtext(r["titel"], r["komponist"], r["arrangeur"], r["band"], text)))
        z.executemany("INSERT INTO schlagwort VALUES('l',?,?)", [(r["id"], t) for t in sorted(tags)])
    z.executemany("INSERT INTO anfang VALUES('s',?,?,?,?,?)", c.execute(f"SELECT a.* FROM anfang a JOIN stueck s ON s.id=a.stueck WHERE {da}"))
    z.executemany("INSERT INTO anfang VALUES('l',?,?,?,?,?)", c.execute(f"SELECT a.* FROM lied_anfang a JOIN lied l ON l.id=a.lied JOIN stueck s ON s.id=l.stueck WHERE {da}"))
    z.executemany("INSERT INTO datei VALUES(?,?,?)", ((s, n, weg(p)) for s, n, p in c.execute(f"SELECT d.stueck,d.nr,d.pfad FROM datei d JOIN stueck s ON s.id=d.stueck WHERE {da}")))
    import tausch
    z.executemany("INSERT INTO aufbereitet VALUES(?)", [(i,) for i in tausch.zeichen(c)])
    z.executemany("INSERT INTO spielbar VALUES(?,?)", schon_da(ziel) if schnell else abspielbar(c, ziel.parent / "abspielen"))
    z.executemany("INSERT INTO info VALUES(?,?)", [("fassung", "1"), ("am", str(int(time.time()))), ("status", json.dumps(status, ensure_ascii=False)),
                                                   ("gruppen", json.dumps(schlagworte.GRUPPEN, ensure_ascii=False))])
    z.commit()
    z.execute("VACUUM")
    z.close()
    neu = ziel.with_suffix(".teil")
    neu.write_bytes(tmp.read_bytes())
    os.replace(neu, ziel)
    tmp.unlink()


def faellig(c):
    return time.time() - db.hole(c, "ausfuhr_am", 0) > K.AUSFUHR_S and db.hole(c, "erstinventur") == "fertig"


def ausfuehren(c, schnell=False):
    """schnell: nur die Datenbank, ohne Spieldaten; nach dem Umbenennen, sonst fehlen die Stuecke so lange in der App"""
    e = lambda q: c.execute(q).fetchone()[0]
    status = dict(einzel=e("SELECT count(*) FROM stueck WHERE sammelband=0 AND status NOT IN('fehlt','verschoben')"),
                  einzel_fertig=e("SELECT count(*) FROM stueck WHERE sammelband=0 AND status IN('gelesen','keine_noten','fehler')"),
                  baende=e("SELECT count(*) FROM stueck WHERE sammelband=1 AND status NOT IN('fehlt','verschoben')"),
                  baende_fertig=e("SELECT count(*) FROM band b JOIN stueck s ON s.id=b.stueck WHERE b.stand='fertig' AND s.sammelband=1"), lieder=e("SELECT count(*) FROM lied"),
                  duplikate=e("SELECT count(*) FROM paar WHERE urteil='duplikat' AND entscheidung IS NULL"),
                  grenzfaelle=e("SELECT count(*) FROM paar WHERE urteil='grenzfall' AND entscheidung IS NULL"))
    schreiben(c, K.AUSFUHR, status, schnell)
    db.setze(c, "pfade_neu", False)
    if not schnell:
        db.setze(c, "ausfuhr_am", time.time())
