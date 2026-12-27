"""Dateien nach der Regel aus namen.py umbenennen: Titel – Musical, Film oder Interpret – Komponist [Fassung].pdf
Nur der Dateiname, nie der Ordner; jedes Stueck hoechstens einmal von selbst; jederzeit zurueck (Seite "Dateinamen").
Was unsicher ist, behaelt seinen Namen und steht dort mit Vorschlag."""
import hashlib
import logging
import os
import re
import time

import abgleich
import bestand
import db
import konfig as K
import namen
import zuschnitt
from sprache import T

log = logging.getLogger("umbenennen")
SCHWUNG = 200                                                           # so viele auf einmal, dann wartet er auf den Abgleich
UNKLAR = (namen.GEWOHNHEIT, namen.UNKLAR_TEIL)   # Reihenfolge geraten: lieber den alten Namen lassen


ABGLEICH = T("The file is still being synchronised with Nextcloud. Please try again in a few minutes.")
GESPERRT = T("The file cannot be renamed right now: {error}")


def planen(c, pruefe=lambda: None):
    """Vorschlaege fuer alle gelesenen Stuecke, ueber die noch nicht entschieden ist -> Anzahl"""
    war = {r["stueck"]: r["alt"] for r in c.execute("SELECT stueck,alt FROM umbenannt WHERE stand='umbenannt'")}
    schon = {r[0] for r in c.execute("SELECT stueck FROM umbenannt")}
    dran = {r[0] for r in c.execute("SELECT id FROM stueck WHERE art='pdf' AND status IN('gelesen','keine_noten') AND ordner NOT LIKE 'Eingang%' AND ordner NOT LIKE 'Inbox%'"
                                    " AND instr(titel,'(aufbereitet)')=0")} - schon
    if not dran:
        return 0
    stuecke = namen.lesen(K.DB)
    for s in stuecke:                                                   # die Gewohnheiten der Ordner stehen in den alten Namen
        if s["id"] in war:
            s["datei"] = os.path.basename(war[s["id"]])
    pruefe()
    for z in namen.alle(stuecke, str(K.NOTEN)):
        i = z["s"]["id"]
        if i not in dran:
            continue
        r = namen.zeile(z)
        raten = [g for g in z["p"]["grund"] if g.startswith(UNKLAR)]
        if r["neu"].count("(") != r["neu"].count(")") or re.search(r"\(\s|\s\)|\(\)", r["neu"]):
            raten.append(T("Broken bracket"))
        gut = r["sicherheit"] != "niedrig" and not raten and not r["konflikt"]
        stand = "passt" if r["aendert"] == "nein" else "geplant" if gut else "bleibt"
        c.execute("INSERT INTO umbenannt VALUES(?,?,?,?,?,?,?)", (
            i, os.path.join(z["ordner"], z["alt"]), z["neu"], r["sicherheit"], r["konflikt"] or r["grund"], stand, time.time()))
    c.commit()
    return len(dran)


def bildtitel(c):
    """Stuecke aus einzelnen Seitenbildern heissen in den Listen nach derselben Regel wie PDFs; die Bilddateien behalten ihre Namen.
    Vorher zaehlte nur der Name des ersten Bildes, und der nennt oft bloss das Musical ("Elisabeth - _0031.jpg"). -> Anzahl geaenderter Titel"""
    stand = lambda: hashlib.sha1(repr([tuple(r) for r in c.execute(
        "SELECT s.id,s.schluessel,s.titel,l.titel,l.komponist FROM stueck s LEFT JOIN liedtext l ON l.stueck=s.id"
        " WHERE s.art='bild' AND s.status NOT IN('fehlt','verschoben') ORDER BY s.id")]).encode()).hexdigest()
    if db.hole(c, "bildtitel") == stand():
        return 0
    war = {r[0]: r[1] for r in c.execute("SELECT id,titel FROM stueck WHERE art='bild'")}
    n, ki = 0, dict(c.execute("SELECT stueck,neu FROM titelki WHERE stand='aendern'").fetchall())
    for z in namen.alle(namen.lesen(K.DB), str(K.NOTEN)):
        i, p = z["s"]["id"], z["p"]
        if i not in war or i not in ki and (p["sicherheit"] < 1 or z["konflikt"]):
            continue
        neu = ki.get(i) or namen.zusammen(p["titel"], p["neben"], p["komp"], p["klammer"], "", namen.MAX_BYTES)
        if neu and neu != war[i]:
            c.execute("UPDATE stueck SET titel=? WHERE id=?", (neu, i))
            n += 1
    c.commit()
    db.setze(c, "bildtitel", stand())
    if n:
        db.setze(c, "pfade_neu", True)                                   # die App soll die neuen Titel kennen
    return n


def aendern(c, sid, neu):
    """Datei und Datenbank zusammen; neu ist der Dateiname ohne Ordner. ValueError mit Grund, dann ist alles wie vorher"""
    d = c.execute("SELECT * FROM datei WHERE stueck=?", (sid,)).fetchall()
    if len(d) != 1:
        raise ValueError(T("This piece is gone or consists of several images."))
    alt = d[0]["pfad"]
    ordner, name = os.path.split(alt)
    endung = os.path.splitext(name)[1]
    stamm = namen.sauber(neu[:-len(endung)] if neu.lower().endswith(endung.lower()) else neu).strip(" .")
    if not stamm or stamm.startswith(("~", ".")) or stamm.split(".")[0].casefold() in namen.RESERVIERT or bestand.KEINE_NOTEN.match(stamm):
        raise ValueError(T("This name is not possible."))
    neu = stamm + endung.lower()
    ziel = os.path.join(ordner, neu)
    if ziel == alt:
        return alt
    von, nach = K.NOTEN / alt, K.NOTEN / ziel
    if len(neu.encode()) > namen.MAX_BYTES or len(str(nach)) > namen.MAX_PFAD:
        raise ValueError(T("The name is too long."))
    if not von.is_file():
        raise ValueError(T("The file is not there."))
    if nach.exists() and not os.path.samefile(von, nach):               # nur Gross- und Kleinschreibung anders ist erlaubt
        raise ValueError(T("This name already exists in the folder."))
    if not zuschnitt.abgleich_laeuft() or not abgleich.angekommen(alt):
        raise ValueError(ABGLEICH)
    try:
        c.execute("UPDATE datei SET pfad=? WHERE pfad=?", (ziel, alt))
        c.execute("UPDATE stueck SET schluessel=?,titel=? WHERE id=?", (ziel, bestand.titel_aus([ziel]), sid))
        os.rename(von, nach)
    except OSError as e:
        c.rollback()
        raise ValueError(GESPERRT.replace("{error}", str(e.strerror))) from e
    except Exception:
        c.rollback()
        raise
    c.commit()
    return ziel


def von_hand(c, sid, neu):
    """aus der Oberflaeche; danach fasst die Automatik das Stueck nicht mehr an"""
    r = c.execute("SELECT * FROM umbenannt WHERE stueck=?", (sid,)).fetchone()
    d = c.execute("SELECT pfad FROM datei WHERE stueck=?", (sid,)).fetchone()
    if not d:
        raise ValueError(T("This piece is gone."))
    alt = r["alt"] if r else d[0]
    ziel = aendern(c, sid, neu)
    zurueck = os.path.basename(ziel) == os.path.basename(alt)
    c.execute("INSERT OR REPLACE INTO umbenannt VALUES(?,?,?,?,?,?,?)", (sid, alt, r["neu"] if zurueck and r else os.path.basename(ziel), "Hand", T("by you"),
                                                                        "bleibt" if zurueck else "umbenannt", time.time()))
    c.execute("UPDATE titelki SET stand='erledigt' WHERE stueck=?", (sid,))
    c.commit()
    db.setze(c, "pfade_neu", True)                                       # die App soll den neuen Pfad kennen
    return ziel


def schritt(c, pruefe=lambda: None):
    """-> Text, wenn etwas zu tun war, sonst None"""
    if not db.hole(c, "umbenennen", False) or time.time() < db.hole(c, "namen_sperre", 0) or not zuschnitt.abgleich_laeuft():
        return None
    geplant = c.execute("SELECT * FROM umbenannt WHERE stand='geplant' ORDER BY sicherheit='hoch' DESC, stueck LIMIT ?", (SCHWUNG,)).fetchall()
    if not geplant:
        db.setze(c, "namen_sperre", time.time() + 3600)
        n = planen(c, pruefe)
        if n and c.execute("SELECT 1 FROM umbenannt WHERE stand='geplant' LIMIT 1").fetchone():
            db.setze(c, "namen_sperre", 0)
        return f"{n} Namen geprüft" if n else None
    # erst wenn der letzte Schwung auf dem Server ist
    letzte = [r[0] for r in c.execute("SELECT d.pfad FROM umbenannt u JOIN datei d ON d.stueck=u.stueck WHERE u.stand='umbenannt' ORDER BY u.am DESC LIMIT ?", (SCHWUNG,))]
    if not all(abgleich.angekommen(p) for p in letzte if (K.NOTEN / p).is_file()):
        db.setze(c, "namen_sperre", time.time() + 180)
        return None
    n = 0
    for g in geplant:
        pruefe()
        try:
            ziel = aendern(c, g["stueck"], g["neu"])
        except ValueError as e:
            if str(e) == ABGLEICH or str(e).startswith(GESPERRT.split("{error}")[0]):     # spaeter wieder
                continue
            jetzt = c.execute("SELECT pfad FROM datei WHERE stueck=?", (g["stueck"],)).fetchone()
            schon = bool(jetzt) and os.path.basename(jetzt[0]) != os.path.basename(g["alt"])     # frueher schon umbenannt: das bleibt so stehen
            c.execute("UPDATE umbenannt SET stand=?,grund=?,am=? WHERE stueck=?", ("umbenannt" if schon else "bleibt", str(e), time.time(), g["stueck"]))
            c.execute("UPDATE titelki SET stand='vorschlag',grund=? WHERE stueck=? AND stand='aendern'", (str(e), g["stueck"]))
        else:
            n += 1
            c.execute("UPDATE umbenannt SET stand='umbenannt',neu=?,am=? WHERE stueck=?", (os.path.basename(ziel), time.time(), g["stueck"]))
            log.info("Umbenannt: %s -> %s", g["alt"], os.path.basename(ziel))
        c.commit()
    if n:
        db.ereignis(c, "umbenannt", T("{n} file renamed following the naming pattern", n=n) if n == 1 else T("{n} files renamed following the naming pattern", n=n))
        db.setze(c, "pfade_neu", True)
    db.setze(c, "namen_sperre", time.time() + (300 if n else 900))
    return f"{n} Dateien umbenannt"
