"""Aufbereitete Fassungen in den Bestand uebernehmen: gleicher Ort, gleicher Name. Das Original liegt vorher geprueft im Archiv
(konfig.ARCHIV, ausserhalb der Nextcloud) und laesst sich jederzeit zurueckholen. Geloescht wird nichts.
Von selbst nur bei guter Gegenprobe (notenprobe.py); sonst erst, wenn der Mensch "Aufbereitung ist gut" gewaehlt hat."""
import hashlib
import json
import logging
import os
import shutil
import time
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium

import abgleich
import auswahl
import db
import kennung
import konfig as K
import notenprobe
import zuschnitt
from sprache import T

log = logging.getLogger("tausch")
AUFBEREITET = Path(os.environ.get("NOTEN_AUFBEREITET", K.TEMP / "aufbereitet"))
TAUSCHORT = Path(os.environ.get("NOTEN_TAUSCHORT", K.TEMP / "tausch"))   # gleiches Laufwerk wie die Noten, wird nicht abgeglichen

# Einteilung der aufbereiteten Stuecke; f = aufbereitung. Die Liste im Browser nutzt dieselben Bedingungen.
AB = f"EXISTS(SELECT 1 FROM auf_noten n WHERE n.stueck=f.stueck AND n.stand=f.am AND (n.gleich<{notenprobe.GRENZE} OR (n.seite>0 AND n.gleich IS NULL AND n.text<>'')))"   # Noten weichen ab
ALT = f"NOT EXISTS(SELECT 1 FROM auf_lauf l WHERE l.stueck=f.stueck AND l.fassung>={auswahl.GILT_AB})"     # wird noch neu gezeichnet
PROBE = "EXISTS(SELECT 1 FROM auf_noten n WHERE n.stueck=f.stueck AND n.stand=f.am AND n.seite=0)"     # Zeile 0 kommt erst nach der letzten Seite
GUT = f"f.entscheidung IS NULL AND NOT {ALT} AND {PROBE} AND NOT {AB}"


def _sha(b):
    return hashlib.sha1(b).hexdigest()


def naechstes(c):
    if not db.hole(c, "tauschen", False) or time.time() < db.hole(c, "tausch_sperre", 0) or not zuschnitt.abgleich_laeuft():
        return None
    if (c.execute("SELECT sum(bytes) FROM zuschnitt WHERE am>?", (time.time() - 86400,)).fetchone()[0] or 0) > zuschnitt.TAG_BYTES:
        return None
    # nie eine Datei aendern, deren neuer Name noch nicht auf dem Server ist, siehe abgleich.py
    return abgleich.erstes(c, c.execute(f"""SELECT s.* FROM aufbereitung f JOIN stueck s ON s.id=f.stueck JOIN auf_lauf a ON a.stueck=s.id AND a.sha1=s.sha1
        WHERE s.art='pdf' AND s.status IN('gelesen','keine_noten') AND s.ordner NOT LIKE 'Eingang%' AND s.ordner NOT LIKE 'Inbox%'
        AND (SELECT count(*) FROM datei d WHERE d.stueck=s.id)=1 AND a.stand='fertig'
        AND s.id NOT IN(SELECT stueck FROM tausch WHERE stand IN('im Bestand','schreibt') OR stand='geht nicht' AND f.am=tausch.auf_am)
        AND {auswahl.FREI('tausch', 's.id')} AND ({GUT} OR f.entscheidung='neu' AND NOT {ALT}) ORDER BY s.id LIMIT 20""").fetchall())


def _klein(g):
    return cv2.GaussianBlur(cv2.resize(g, (300, 400), interpolation=cv2.INTER_AREA), (0, 0), 3).astype(float)


def pruefen(neu, ort, seiten):
    """Passt das PDF Seite fuer Seite zu den geprueften Bildern?"""
    d = pdfium.PdfDocument(neu)
    try:
        if len(d) != len(seiten) or not len(d):
            raise ValueError("Seitenzahl uneins")
        for k in range(1, len(d) + 1):
            b = cv2.imdecode(np.fromfile(ort / f"neu_{k}.webp", np.uint8), 0)
            if b is None:
                raise ValueError(f"Bild {k} fehlt")
            if seiten[k - 1].get("art") == "original":                  # farbige Seite: das Bild ist nur eine Graufassung
                continue
            # in voller Groesse rendern: klein gerendert werden duenne Linien dicker
            g = d[k - 1].render(scale=b.shape[1] / d[k - 1].get_size()[0], grayscale=True).to_numpy()
            if np.abs(_klein(b) - _klein(g.reshape(g.shape[:2]))).mean() > 6:
                raise ValueError(f"Seite {k} sieht anders aus als geprüft")
    finally:
        d.close()


def _lesezeichen(roh, namen):
    """Lesezeichen des Originals auf die Seiten der neuen Fassung uebertragen (leere Seiten fehlen, Doppelseiten sind geteilt)"""
    wo = {}
    for k, n in enumerate(namen, 1):
        wo.setdefault(int(n.rstrip("ab")), k)
    d = pdfium.PdfDocument(roh)
    try:
        r = [(t, wo[n]) for t, n in zuschnitt._marken(d) if t and n in wo]
    finally:
        d.close()
    return r, wo


def _inhalt(c, s, p, roh, ort):
    """-> (Bytes der neuen Datei, Bytes ohne Anhang, Gewinn, Text, unveraenderte Seitenfolge)"""
    seiten = json.loads((ort / "seiten.json").read_text("utf-8"))
    basis = (ort / "neu.pdf").read_bytes()
    pruefen(basis, ort, seiten)
    namen = [x["name"] for x in seiten]
    liste, wo = _lesezeichen(roh, namen)
    if not liste and db.hole(c, "inhaltsverzeichnis", False):
        liste = [(t, wo[n]) for t, n in zuschnitt.verzeichnis(c, s, p) if n in wo]
    aus, gewinn = zuschnitt.messen(basis) if db.hole(c, "raender_ausblenden", False) else ([None] * len(seiten), 1.)
    raender = gewinn >= zuschnitt.LOHNT
    neu = basis
    if raender or liste:
        try:
            neu = zuschnitt.anhaengen(basis, aus if raender else [None] * len(seiten), liste)
        except Exception as e:                                          # Schoenheit: ohne Rand und Verzeichnis geht es auch
            if liste:
                raise ValueError(f"Inhaltsverzeichnis: {e}") from e
            log.warning("Ränder %s: %s", s["id"], e)
            raender = False
    text = " + ".join(["ausgeblendet"] * raender + ["Inhaltsverzeichnis"] * bool(liste)) or "Ränder sind schon schmal"
    return neu, basis, gewinn, text, namen == [str(k) for k in range(1, (s["seiten"] or 0) + 1)]


def erstellt_am(p, wann):
    """Erstellungsdatum setzen (Windows). Ohne das hielte die Inventur die Datei 30 Sekunden lang fuer noch im Schreiben."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW(str(p), 0x100, 7, None, 3, 0x80, None)            # FILE_WRITE_ATTRIBUTES, OPEN_EXISTING
    if h in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        z = int((wann + 11644473600) * 10_000_000)
        if not k.SetFileTime(h, ctypes.byref(wintypes.FILETIME(z & 0xFFFFFFFF, z >> 32)), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k.CloseHandle(h)


def _ersetzen(p, inhalt, sha_erwartet, mtime):
    """in einem Schritt austauschen; vorher noch einmal sehen, ob die Datei die erwartete ist"""
    TAUSCHORT.mkdir(parents=True, exist_ok=True)
    t = TAUSCHORT / f"{os.getpid()}.pdf"
    with open(t, "wb") as f:
        f.write(inhalt)
        f.flush()
        os.fsync(f.fileno())
    os.utime(t, (mtime, mtime))
    erstellt_am(t, p.stat().st_ctime)
    if _sha(t.read_bytes()) != _sha(inhalt) or _sha(p.read_bytes()) != sha_erwartet:
        raise OSError(T("the file has changed in the meantime"))
    os.replace(t, p)


def _archivieren(p, pfad, roh):
    ziel = K.ARCHIV / pfad
    n = 1
    while ziel.exists() and _sha(ziel.read_bytes()) != _sha(roh):
        n += 1
        ziel = (K.ARCHIV / pfad).with_name(f"{Path(pfad).stem} ({n}){Path(pfad).suffix}")
    if not ziel.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, ziel)
    if _sha(ziel.read_bytes()) != _sha(roh):
        raise OSError("Kopie im Archiv stimmt nicht")
    return ziel


def _nachfuehren(c, sid, pfad, alt, neu, p, gleich):
    n = p.stat()
    if gleich:
        zuschnitt._db_nachfuehren(c, sid, pfad, alt, neu, n.st_size, n.st_mtime)
    else:                                                               # andere Seitenfolge: die Inventur liest das Stueck neu
        kennung.merken(c, alt, sid, "vor dem Aufbereiten")
        c.execute("UPDATE auf_lauf SET sha1=? WHERE stueck=? AND sha1=?", (neu, sid, alt))
        c.execute("UPDATE datei SET mtime=0 WHERE pfad=?", (pfad,))


def tauschen(c, s):
    """-> Text; bei jedem Fehler bleibt die Datei, wie sie war"""
    sid = s["id"]
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchone()
    am = c.execute("SELECT am FROM aufbereitung WHERE stueck=?", (sid,)).fetchone()[0]
    p = K.NOTEN / d["pfad"]
    try:
        roh, st = p.read_bytes(), p.stat()
        if _sha(roh) != d["sha1"]:
            raise OSError("gerade geändert, erst nach der nächsten Inventur")
        neu, basis, gewinn, text, gleich = _inhalt(c, s, p, roh, AUFBEREITET / str(sid))
        archiv = _archivieren(p, d["pfad"], roh)
        z = c.execute("SELECT * FROM zuschnitt WHERE stueck=?", (sid,)).fetchone()
        # erst merken, dann schreiben: nach einem Absturz entscheidet aufraeumen()
        c.execute("INSERT OR REPLACE INTO tausch VALUES(?,?,?,?,?,?,?,?,?,?)", (
            sid, str(archiv.relative_to(K.ARCHIV)), _sha(roh), _sha(neu), json.dumps(list(z)) if z else None, int(gleich),
            json.dumps([_sha(basis), len(basis), gewinn, text, len(neu)]), am, "schreibt", time.time()))
        c.commit()
        try:
            _ersetzen(p, neu, _sha(roh), st.st_mtime + 2)               # Datum bleibt, der Abgleich merkt die Aenderung trotzdem
        except OSError:
            c.execute("DELETE FROM tausch WHERE stueck=?", (sid,))
            c.commit()
            raise
    except OSError as e:                                                # offen oder gesperrt: spaeter noch einmal
        db.setze(c, "tausch_sperre", time.time() + 600)
        return f"nicht möglich, Datei ist wie vorher: {e}"
    except (ValueError, KeyError, TypeError, pdfium.PdfiumError, MemoryError) as e:
        c.execute("INSERT OR REPLACE INTO tausch VALUES(?,NULL,?,NULL,NULL,1,?,?,'geht nicht',?)", (sid, d["sha1"], f"{type(e).__name__} {e}"[:200], am, time.time()))
        c.commit()
        return f"unverändert gelassen: {e}"
    _abschliessen(c, sid)
    return "neue Fassung im Bestand, " + text


def _abschliessen(c, sid):
    """Datenbank nach dem Schreiben nachziehen"""
    t = c.execute("SELECT * FROM tausch WHERE stueck=?", (sid,)).fetchone()
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchone()
    basis, laenge, gewinn, text, bytes_ = json.loads(t["angaben"])
    _nachfuehren(c, sid, d["pfad"], t["sha_alt"], t["sha_neu"], K.NOTEN / d["pfad"], t["gleich"])
    zuschnitt._merke(c, sid, text, gewinn, *((basis, laenge, t["sha_neu"]) if basis != t["sha_neu"] else (None, None, None)), bytes_)
    c.execute("UPDATE aufbereitung SET entscheidung='neu',entschieden=coalesce(entschieden,?) WHERE stueck=?", (time.time(), sid))
    c.execute("UPDATE tausch SET stand='im Bestand',am=? WHERE stueck=?", (time.time(), sid))
    c.commit()
    zuschnitt._jetzt_vorschau_weg(sid)


def aufraeumen(c):
    """nach einem Absturz mitten im Tausch: die Datei ist entweder ganz alt oder ganz neu"""
    for t in c.execute("SELECT * FROM tausch WHERE stand='schreibt'").fetchall():
        d = c.execute("SELECT * FROM datei WHERE stueck=?", (t["stueck"],)).fetchone()
        p = d and K.NOTEN / d["pfad"]
        if p and p.is_file() and _sha(p.read_bytes()) == t["sha_neu"]:
            _abschliessen(c, t["stueck"])
        else:
            c.execute("DELETE FROM tausch WHERE stueck=?", (t["stueck"],))
            c.commit()


def zurueck(c, sid):
    """Original wieder in den Bestand; danach gilt "Original behalten" """
    t = c.execute("SELECT * FROM tausch WHERE stueck=? AND stand='im Bestand'", (sid,)).fetchone()
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchone()
    if not t or not d:
        raise ValueError(T("Nothing was replaced for this piece."))
    p, a = K.NOTEN / d["pfad"], K.ARCHIV / t["archiv"]
    try:
        roh = a.read_bytes()
        if _sha(roh) != t["sha_alt"]:
            raise ValueError(T("The original in the archive is damaged. Nothing was changed."))
        jetzt = _sha(p.read_bytes())
        if jetzt not in (t["sha_neu"], json.loads(t["angaben"])[0]):    # oder Raender wieder eingeblendet
            raise ValueError(T("The file has been changed otherwise in the meantime. Nothing was changed."))
        _ersetzen(p, roh, jetzt, p.stat().st_mtime + 2)
    except OSError as e:
        raise ValueError(T("Restoring failed, everything is as before: {error}", error=e)) from e
    _nachfuehren(c, sid, d["pfad"], jetzt, t["sha_alt"], p, t["gleich"])
    c.execute("DELETE FROM zuschnitt WHERE stueck=?", (sid,))
    if t["zuschnitt"]:
        c.execute("INSERT INTO zuschnitt VALUES(?,?,?,?,?,?,?,?)", json.loads(t["zuschnitt"]))
    c.execute("UPDATE aufbereitung SET entscheidung='original',entschieden=? WHERE stueck=?", (time.time(), sid))
    c.execute("UPDATE tausch SET stand='zurück',am=? WHERE stueck=?", (time.time(), sid))
    c.commit()
    zuschnitt._jetzt_vorschau_weg(sid)


def zeichen(c):
    """Stuecke, die in den Listen das Zeichen "Aufbereitet" bekommen. Sind 99 % der Scans erledigt, sagt es nichts mehr: dann keins.
    Erledigt ist auch, was der Mensch im Original behaelt oder was sich nicht aufbereiten laesst; was noch auf ihn wartet, ist offen."""
    alle, offen = c.execute(f"""SELECT count(*), coalesce(sum(NOT EXISTS(SELECT 1 FROM tausch t WHERE t.stueck=s.id AND t.stand IN('im Bestand','geht nicht'))
            AND coalesce(f.entscheidung,'')<>'original' AND (a.stueck IS NULL OR a.stand='fertig' AND s.art='pdf')),0)
        {auswahl.AUFBEREITUNG_VON} WHERE {auswahl.SCAN}""", (auswahl.GILT_AB,)).fetchone()
    if offen <= .01 * alle:
        return set()
    return {r[0] for r in c.execute("SELECT t.stueck FROM tausch t JOIN stueck s ON s.id=t.stueck WHERE t.stand='im Bestand' AND s.status NOT IN('fehlt','verschoben')")}
