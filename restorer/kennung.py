"""Gedaechtnis fuer fruehere Dateiinhalte. Jede Fassung, die es von einem Stueck einmal gab (vor dem Beschneiden, vor dem Aufbereiten oder als
schlechtere Doublette aussortiert), bleibt als Pruefsumme gemerkt, 40 Zeichen je Datei. Wird sie noch einmal hochgeladen, ist sofort klar,
zu welchem Stueck sie gehoert, auch wenn das Original laengst geloescht ist."""
import json
import time

import auswahl as A
import db
from sprache import T


def merken(c, sha, stueck, was):
    if sha:
        c.execute("INSERT OR REPLACE INTO kennung VALUES(?,?,?,?)", (sha, stueck, was, time.time()))


def nachtragen(c):
    """was vor Einfuehrung der Tabelle schon beschnitten, getauscht oder aussortiert war"""
    w = [(r["sha_alt"], r["stueck"], "vor dem Beschneiden") for r in c.execute("SELECT * FROM zuschnitt WHERE sha_alt IS NOT NULL")]
    for r in c.execute("SELECT * FROM tausch WHERE stand='im Bestand'"):
        w.append((r["sha_alt"], r["stueck"], "vor dem Aufbereiten"))
        if r["zuschnitt"]:                                              # Zeile aus zuschnitt: stueck, sha_alt, ...
            w.append((json.loads(r["zuschnitt"])[1], r["stueck"], "vor dem Beschneiden"))
    w += [tuple(r) for r in c.execute("""SELECT s.sha1, CASE p.entscheidung WHEN 'a' THEN p.a ELSE p.b END, 'aussortiert' FROM paar p
        JOIN stueck s ON s.id=CASE p.entscheidung WHEN 'a' THEN p.b ELSE p.a END WHERE p.entscheidung IN('a','b') AND s.status='verschoben'""")]
    c.executemany("INSERT OR IGNORE INTO kennung VALUES(?,?,?,?)", [(*x, time.time()) for x in w if x[0]])
    c.commit()


def finden(c, sha, ausser):
    """-> (Stueck, wie die Fassung verschwand) oder None; folgt der Kette, wenn auch das Stueck selbst inzwischen aussortiert ist"""
    was = None
    for _ in range(8):
        r = c.execute("SELECT * FROM kennung WHERE sha1=?", (sha,)).fetchone()
        if not r or r["stueck"] == ausser:
            return None
        was = was or r["was"]
        s = c.execute("SELECT * FROM stueck WHERE id=?", (r["stueck"],)).fetchone()
        if s is None:
            return None
        if s["status"] not in ("fehlt", "verschoben"):
            return s, was
        sha = s["sha1"]
    return None


def zuordnen(c, sid, sha):
    """Neue Datei, die es schon einmal gab: als sicheres Duplikat eintragen, das vorhandene Stueck bleibt -> True, wenn erkannt.
    Aussortiert wird wie jedes andere sichere Paar (komplett.aussortieren), also umkehrbar nach _Duplicates."""
    f = finden(c, sha, sid)
    if not f:
        return False
    s, was = f
    a, b = sorted((sid, s["id"]))
    bleibt, jetzt = "a" if a == s["id"] else "b", time.time()
    fertig = c.execute("SELECT 1 FROM tausch WHERE stueck=? AND stand='im Bestand'", (s["id"],)).fetchone()
    was = {"vor dem Beschneiden": T("version before trimming"), "vor dem Aufbereiten": T("version before restoration"), "vor dem Beschneiden oder Aufbereiten": T("version before trimming or restoration"),
           "aussortiert": T("set aside")}.get(was, was)               # gespeichert bleibt der deutsche Wert
    grund = (T("This file has been here already ({how}). It belongs to “{title}”, which has already been restored.", how=was, title=s["titel"]) if fertig
             else T("This file has been here already ({how}). It belongs to “{title}”.", how=was, title=s["titel"]))
    c.execute("""INSERT INTO paar(a,b,urteil,grund,besser,empfehlung,begruendung,am) VALUES(?,?,'duplikat',?,?,?,?,?) ON CONFLICT(a,b) DO NOTHING""",
              (a, b, grund, s["id"], bleibt, T("The existing version was made from this file or was already judged the better one"), jetzt))
    p = c.execute("SELECT * FROM paar WHERE a=? AND b=?", (a, b)).fetchone()
    if p["entscheidung"] or p["grund"] != grund:
        return False
    c.execute("INSERT OR REPLACE INTO komplett(paar,sha,seiten,text,sicher,gesperrt,am) VALUES(?,?,?,?,1,0,?)",
              (p["id"], f"{sha}|{s['sha1']}{A.VERGLEICH_STAND}", json.dumps(dict(s=[], sperre=None)), grund, jetzt))
    db.ereignis(c, "duplikat", grund)
    return True
