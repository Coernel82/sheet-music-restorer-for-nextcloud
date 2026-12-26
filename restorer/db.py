"""Datenbank: die Tabellen des alten Indexers (pdf_metadata, toc_entries, song_persons) plus der Duplikat-Abgleich."""
import json
import shutil
import sqlite3
import time

import konfig as K

SCHEMA = """
CREATE TABLE IF NOT EXISTS stueck(
  id INTEGER PRIMARY KEY,
  schluessel TEXT UNIQUE NOT NULL,   -- relativer Pfad (bei Bildserien: der ersten Datei)
  titel TEXT, ordner TEXT,           -- Anzeigename, relativer Ordner
  art TEXT,                          -- pdf | bild (auch Serie aus mehreren Bildern)
  seiten INTEGER, groesse INTEGER, sha1 TEXT,
  vektor INTEGER, dpi INTEGER, schaerfe REAL,
  sammelband INTEGER DEFAULT 0,
  status TEXT DEFAULT 'offen',       -- offen | gelesen | keine_noten | fehler | fehlt | verschoben
  prio INTEGER DEFAULT 0,            -- 2 = neu hochgeladen, 1 = normal, 0 = Sammelband
  fehler TEXT, erfasst REAL, gelesen REAL, signatur TEXT);
CREATE TABLE IF NOT EXISTS datei(
  pfad TEXT PRIMARY KEY, stueck INTEGER, nr INTEGER, groesse INTEGER, mtime REAL, sha1 TEXT);
CREATE INDEX IF NOT EXISTS datei_stueck ON datei(stueck);
CREATE TABLE IF NOT EXISTS seite(
  stueck INTEGER, nr INTEGER,        -- Seitennummer ab 1
  rolle TEXT,                        -- kopf | ende | kopf+ende
  status TEXT,                       -- fertig | keine_noten | fehler
  stimmen INTEGER, takte INTEGER, noten INTEGER,
  abdruck TEXT, bild BLOB, sek REAL, am REAL,
  PRIMARY KEY(stueck, nr));
CREATE INDEX IF NOT EXISTS i_seite_zeit ON seite(am, sek);
CREATE TABLE IF NOT EXISTS liedtext(
  stueck INTEGER PRIMARY KEY, titel TEXT, komponist TEXT, arrangeur TEXT,
  abschrift TEXT, sprache TEXT,      -- z.B. de | en | de+en | ohne | unklar
  modell TEXT, am REAL);
CREATE TABLE IF NOT EXISTS anfang(    -- Stueckanfang je Notensystem, fuer die Melodiesuche
  stueck INTEGER, stimme INTEGER,    -- 1 = oberstes System
  toene TEXT,                        -- MIDI-Tonhoehen der ersten bis zu 40 Melodietoene, mit Leerzeichen getrennt
  vorzeichen INTEGER,                -- Quintenzirkel: 2 = zwei Kreuze, -3 = drei B
  takt TEXT, PRIMARY KEY(stueck, stimme));
CREATE TABLE IF NOT EXISTS band(       -- Sammelbaende, deren Lieder einzeln erfasst werden
  stueck INTEGER PRIMARY KEY, stand TEXT,   -- liest | titel | fertig
  am REAL);
CREATE TABLE IF NOT EXISTS bandseite(
  stueck INTEGER, nr INTEGER, status TEXT,  -- fertig | keine_noten | fehler
  abdruck BLOB,                        -- zlib(JSON) wie seite.abdruck, dazu zeilen und neu
  titel TEXT,                          -- JSON {zeile: gelesene Ueberschrift}
  sek REAL, am REAL, PRIMARY KEY(stueck, nr));
CREATE INDEX IF NOT EXISTS i_bandseite_zeit ON bandseite(am, sek);
CREATE TABLE IF NOT EXISTS lied(
  id INTEGER PRIMARY KEY, stueck INTEGER, seite INTEGER, zeile INTEGER,
  titel TEXT, komponist TEXT, arrangeur TEXT, abschrift TEXT, sprache TEXT, modell TEXT, am REAL,
  UNIQUE(stueck, seite, zeile));
CREATE TABLE IF NOT EXISTS lied_anfang(
  lied INTEGER, stimme INTEGER, toene TEXT, vorzeichen INTEGER, takt TEXT, PRIMARY KEY(lied, stimme));
CREATE TABLE IF NOT EXISTS paar(
  id INTEGER PRIMARY KEY, a INTEGER, b INTEGER,
  urteil TEXT,                       -- duplikat | grenzfall | fassung | pruefung (Liedtext steht noch aus)
  grund TEXT,                        -- deutscher Klartext
  kopf REAL, ende REAL, bild REAL,   -- 0..1, NULL = nicht verglichen
  besser INTEGER,                    -- stueck.id der empfohlenen Fassung
  empfehlung TEXT,                   -- a | b | beide
  begruendung TEXT,                  -- warum diese Fassung
  eintrag_a REAL, eintrag_b REAL,    -- zusaetzliche Tinte in % (Hinweis auf Eintragungen)
  ki_status TEXT,                    -- NULL | wartet | fertig | fehler
  ki_antwort TEXT,
  entscheidung TEXT,                 -- NULL | a | b | beide | verschieden (vom Menschen)
  entschieden REAL, am REAL, UNIQUE(a, b));
CREATE TABLE IF NOT EXISTS aufbereitung(  -- aufbereitete Scans; Bilder unter temp/aufbereitet/<stueck>
  stueck INTEGER PRIMARY KEY, seiten INTEGER, funde INTEGER,
  entscheidung TEXT,                 -- NULL | neu | original (vom Menschen)
  entschieden REAL, am REAL);
CREATE TABLE IF NOT EXISTS befund(      -- leere und beschaedigte Seiten, siehe schaden.py
  stueck INTEGER PRIMARY KEY, sha1 TEXT, leer TEXT, defekt TEXT,   -- JSON-Listen von Seitennummern
  breite REAL, am REAL);             -- Anteil der Seitenbreite, den die Noten einnehmen
CREATE TABLE IF NOT EXISTS komplett(    -- Vergleich aller Seiten, siehe komplett.py
  paar INTEGER PRIMARY KEY, sha TEXT, seiten TEXT,   -- JSON [[nr_a, nr_b, Messwerte]]
  text TEXT, sicher INTEGER,         -- 1 = darf automatisch aussortiert werden
  gesperrt INTEGER DEFAULT 0,        -- 1 = vom Menschen zurueckgenommen, nie wieder automatisch
  auto INTEGER DEFAULT 0, am REAL);
CREATE TABLE IF NOT EXISTS zuschnitt(   -- ausgeblendete weisse Raender, siehe zuschnitt.py; zuruecknehmen = Datei auf groesse_alt kuerzen
  stueck INTEGER PRIMARY KEY, sha_alt TEXT, groesse_alt INTEGER, sha_neu TEXT, gewinn REAL, text TEXT, bytes INTEGER, am REAL);
CREATE TABLE IF NOT EXISTS tausch(      -- aufbereitete Fassung im Bestand, Original im Archiv, siehe tausch.py
  stueck INTEGER PRIMARY KEY, archiv TEXT, sha_alt TEXT, sha_neu TEXT, zuschnitt TEXT,  -- zuschnitt: alte Zeile als JSON
  gleich INTEGER,                    -- 1 = Seitenfolge wie im Original
  angaben TEXT, auf_am REAL, stand TEXT, am REAL);   -- stand: schreibt, im Bestand, zurück, geht nicht
CREATE TABLE IF NOT EXISTS umbenannt(   -- Dateinamen nach der Regel, siehe umbenennen.py; eine Zeile je geprueftem Stueck
  stueck INTEGER PRIMARY KEY, alt TEXT, neu TEXT,     -- alt mit Ordner, neu nur der Name
  sicherheit TEXT, grund TEXT, stand TEXT, am REAL);  -- stand: geplant, umbenannt, bleibt, passt
CREATE TABLE IF NOT EXISTS titelki(     -- Titel von der KI geprueft, siehe titelki.py
  stueck INTEGER PRIMARY KEY, kennung TEXT,           -- wofuer das Urteil gilt: Name, Ordner, gedruckter Titel
  stand TEXT, neu TEXT, grund TEXT, modell TEXT, am REAL);  -- stand: ok, aendern, vorschlag, unsicher, erledigt
CREATE TABLE IF NOT EXISTS auf_lauf(     -- welche Stuecke die automatische Aufbereitung schon hatte, siehe aufbereitung/aufbereiter.py
  stueck INTEGER PRIMARY KEY, sha1 TEXT, fassung INTEGER,
  stand TEXT,                        -- fertig, ausgelassen, fehler
  grund TEXT, am REAL);
CREATE TABLE IF NOT EXISTS auf_noten(    -- Notenprobe je neu gezeichneter Seite, siehe notenprobe.py; seite 0 = Stueck ist durch
  stueck INTEGER, seite INTEGER, stand REAL,       -- stand = aufbereitung.am, zu dem die Probe gehoert
  gleich REAL, text TEXT, am REAL, PRIMARY KEY(stueck, seite));
CREATE TABLE IF NOT EXISTS auf_sanft(    -- Seiten, auf denen das Nachzeichnen Halbe und Viertel vertauscht hat: beim naechsten Mal nur saeubern
  stueck INTEGER, sha1 TEXT, seite TEXT, am REAL, PRIMARY KEY(stueck, seite));
CREATE TABLE IF NOT EXISTS verschoben(
  id INTEGER PRIMARY KEY, paar INTEGER, stueck INTEGER, von TEXT, nach TEXT, am REAL, zurueck REAL);
CREATE TABLE IF NOT EXISTS kennung(      -- fruehere Fassungen je Stueck, siehe kennung.py
  sha1 TEXT PRIMARY KEY, stueck INTEGER, was TEXT, am REAL);
CREATE TABLE IF NOT EXISTS tonart(          -- gleiches Stueck in anderer Tonart (fassungen.py), nur Anzeige
  a INTEGER, b INTEGER, abstand INTEGER, grund TEXT, abweichungen TEXT, am REAL, PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS ausgesetzt(     -- woran der Arbeiter mehrmals hintereinander gescheitert ist: ruht bis dahin, alles andere geht weiter
  art TEXT, id INTEGER, bis REAL, grund TEXT, PRIMARY KEY(art, id));
CREATE TABLE IF NOT EXISTS zustand(name TEXT PRIMARY KEY, wert TEXT, am REAL);
CREATE TABLE IF NOT EXISTS ereignis(id INTEGER PRIMARY KEY, am REAL, art TEXT, text TEXT);
-- Tabellen des alten Indexers, bei neuen Nutzern leer
CREATE TABLE IF NOT EXISTS pdf_metadata(
  path TEXT PRIMARY KEY, filename TEXT, hash TEXT, work TEXT, language TEXT, instrumentation TEXT,
  genre TEXT, status TEXT, ts TEXT, pdf_type TEXT, quality_score INTEGER,
  confidence_score INTEGER DEFAULT 100, needs_review INTEGER DEFAULT 0, manual_check INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS toc_entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT, pdf_path TEXT NOT NULL, title TEXT NOT NULL, key_sig TEXT,
  time_sig TEXT, genre TEXT, language TEXT, year TEXT, page INTEGER, work TEXT,
  work_uncertain INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS song_persons(
  id INTEGER PRIMARY KEY AUTOINCREMENT, song_id INTEGER NOT NULL, role TEXT NOT NULL, name TEXT NOT NULL);
"""


def verbinden():
    K.DB.parent.mkdir(parents=True, exist_ok=True)
    alt = K.TEMP / "alt" / "pdf_metadata.db"
    if not K.DB.exists() and alt.exists():
        shutil.copy2(alt, K.DB)
    c = sqlite3.connect(K.DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.executescript(SCHEMA)
    return c


def setze(c, name, wert):
    c.execute("INSERT OR REPLACE INTO zustand VALUES(?,?,?)", (name, json.dumps(wert, ensure_ascii=False), time.time()))
    c.commit()


def hole(c, name, vorgabe=None):
    r = c.execute("SELECT wert FROM zustand WHERE name=?", (name,)).fetchone()
    return json.loads(r[0]) if r else vorgabe


BEFUND = 2                                      # Stand der Pruefung; hochzaehlen, wenn schaden.py mehr erkennt


def befund(c, stueck, rechnen=True):
    """-> dict(leer, defekt, breite), einmal je Dateiinhalt gemessen"""
    s = c.execute("SELECT sha1 FROM stueck WHERE id=?", (stueck,)).fetchone()
    r = c.execute("SELECT * FROM befund WHERE stueck=? AND sha1=?", (stueck, s and f"{s[0]}:{BEFUND}")).fetchone()
    if r:
        return dict(leer=json.loads(r["leer"]), defekt=json.loads(r["defekt"]), breite=r["breite"])
    if not rechnen:
        return dict(leer=[], defekt=[], breite=None)
    import bild
    import schaden
    b = schaden.pruefen(bild.dateien(c, stueck))
    c.execute("INSERT OR REPLACE INTO befund VALUES(?,?,?,?,?,?)", (stueck, f"{s[0]}:{BEFUND}", json.dumps(b["leer"]), json.dumps(b["defekt"]), b["breite"], time.time()))
    c.commit()
    return b


def seitenpaare(c, a, b):
    """Seiten zweier Fassungen einander zuordnen, leere Seiten zaehlen nicht -> [(nr_a oder None, nr_b oder None)]"""
    from itertools import zip_longest
    def voll(x):
        n = c.execute("SELECT seiten FROM stueck WHERE id=?", (x,)).fetchone()[0] or 1
        l = set(befund(c, x, False)["leer"])
        return [i for i in range(1, n + 1) if i not in l] or [1]
    return list(zip_longest(voll(a), voll(b)))


def ereignis(c, art, text):
    c.execute("INSERT INTO ereignis(am,art,text) VALUES(?,?,?)", (time.time(), art, text))
    c.execute("DELETE FROM ereignis WHERE id < (SELECT max(id) FROM ereignis) - 5000")
    c.commit()
