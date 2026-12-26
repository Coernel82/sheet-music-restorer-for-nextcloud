"""Notenprobe der Aufbereitung: homr liest jede neu gezeichnete Seite vorher und nachher. Weicht das Ergebnis ab, wird die Seite im
Pruefbereich gemeldet. Das ist nur ein Hinweis: Abweichen kann auch die Notenerkennung selbst, nicht nur die Zeichnung."""
import collections
import difflib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from PIL import Image

import auswahl
import konfig as K
from sprache import T

ORDNER = pathlib.Path(os.environ.get("NOTEN_AUFBEREITET", K.TEMP / "aufbereitet"))
WECHSEL = 3                                               # so oft muss dieselbe Dauer zu derselben anderen werden, damit es kein Lesefehler ist
VERTAUSCHT = T("half and quarter notes swapped")
GRENZE = 0.93                                             # darunter wird die Seite gemeldet


def gleichheit(a, b):
    """Anteil gleicher Noten (Hoehe und Dauer) zweier Abdruecke derselben Seite, 0 bis 1"""
    paare = lambda ab: [list(zip(s[::2], s[1::2])) for s in ab["st"]]
    x, y = paare(a), paare(b)
    if len(x) != len(y):                                  # Zahl der Systeme verschieden gelesen: alles hintereinander vergleichen
        x, y = [sum(x, [])], [sum(y, [])]
    n = sum(len(p) + len(q) for p, q in zip(x, y))
    return sum(2 * sum(m.size for m in difflib.SequenceMatcher(None, p, q, False).get_matching_blocks()) for p, q in zip(x, y)) / n if n else 1.0


def wertwechsel(a, b):
    """Gleiche Tonhoehe, andere Dauer: Counter {(vorher, nachher): Anzahl}. Wird ein Notenkopf falsch gefuellt, wechselt immer dieselbe Dauer,
    und das faellt in gleichheit() auf einer vollen Seite nicht auf"""
    paare = lambda ab: [list(zip(s[::2], s[1::2])) for s in ab["st"]]
    x, y = paare(a), paare(b)
    if len(x) != len(y):
        x, y = [sum(x, [])], [sum(y, [])]
    z = collections.Counter()
    for p, q in zip(x, y):
        for m in difflib.SequenceMatcher(None, [h for h, _ in p], [h for h, _ in q], False).get_matching_blocks():
            z.update((p[m.a + i][1], q[m.b + i][1]) for i in range(m.size) if p[m.a + i][1] != q[m.b + i][1])
    return z


def noetig(k):
    """Halbe und Viertel unterscheidet nur die Fuellung des Kopfes: da genuegen zwei"""
    return 2 if set(k) == {2, 4} else WECHSEL


def urteil(vor, nach):
    """zwei Antworten des Notenlesers -> (gleich oder None, text)"""
    if not vor["ok"]:
        return None, T("Original not readable")
    if not nach["ok"]:
        return 0.0, T("Restored page not readable")
    a, b = vor["abdruck"], nach["abdruck"]
    t = "" if a["takte"] == b["takte"] else T("Original {before}, restored {after} bars", before=a["takte"], after=b["takte"])
    return round(gleichheit(a, b), 4), t


def vergleich(bilder, lesen):
    """Weicht die Seite ab, wird sie in leicht anderer Groesse nochmals gelesen: ein Lesefehler verschwindet dabei meist, ein Zeichenfehler nicht"""
    vor = lesen(bilder[0])
    nach = lesen(bilder[1])
    g, t = urteil(vor, nach)
    if g is None:
        return g, t
    w = {k: n for k, n in wertwechsel(vor["abdruck"], nach["abdruck"]).items() if n >= noetig(k)} if nach["ok"] else {}
    for f in (.93, 1.07):
        if g >= GRENZE and not w:
            break
        q = K.DB.parent / "notenprobe.png"
        with Image.open(bilder[1]) as b:
            b.convert("L").resize((round(b.width * f), round(b.height * f)), Image.LANCZOS).save(q)
        nach = lesen(q)
        g2, t2 = urteil(vor, nach)
        q.unlink(missing_ok=True)
        if nach["ok"]:                                    # nur was in jeder Groesse wechselt, steht so im Bild
            z = wertwechsel(vor["abdruck"], nach["abdruck"])
            w = {k: min(n, z[k]) for k, n in w.items() if z[k] >= noetig(k)}
        if g2 > g:
            g, t = g2, t2
    if w:
        g, t = min(g, GRENZE - .01), "; ".join(filter(None, (t, (T("{n} note value read differently", n=sum(w.values())) if sum(w.values()) == 1 else T("{n} note values read differently", n=sum(w.values())))
                                                  + (f" ({VERTAUSCHT})" if any(set(k) == {2, 4} for k in w) else ""))))
    return g, t


def angaben(datei):
    """Takt- und Tonartangaben einer gelesenen Seite -> (Menge der Taktarten, Menge der Tonarten)"""
    w = ET.parse(datei).getroot()
    return ({f"{t.findtext('beats')}/{t.findtext('beat-type')}" for t in w.iter("time")}, {k.findtext("fifths") for k in w.iter("key")})


def angabenvergleich(bilder):
    """neu aufgetauchte Taktarten oder Tonarten: der Notenvergleich allein uebersieht, wenn aus 3/4 ein 8/4 wird"""
    try:
        (ta, ka), (tn, kn) = (angaben(b.with_suffix(".musicxml")) for b in bilder)
    except (OSError, ET.ParseError):
        return ""
    t = []
    if tn - ta:
        t.append(T("Time signature newly read: {signatures}", signatures=", ".join(sorted(tn - ta))))
    if kn - ka:
        t.append(T("different key read"))
    return "; ".join(t)


def naechstes(c):
    return c.execute(f"""SELECT f.stueck, f.am, s.titel FROM aufbereitung f JOIN stueck s ON s.id=f.stueck LEFT JOIN auf_noten n ON n.stueck=f.stueck AND n.seite=0
        WHERE f.entscheidung IS NULL AND (n.stand IS NULL OR n.stand<>f.am) AND {auswahl.FREI('noten', 'f.stueck')} ORDER BY f.am LIMIT 1""").fetchone()


def spielbar(ort):
    """alle Seiten gelesen: Daten fuer den Player erzeugen -> Vermerk"""
    try:
        r = subprocess.run([sys.executable.replace("pythonw", "python"), str(K.HIER / "aufbereitung" / "spieldaten.py"), str(ort)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600, creationflags=0x08000000 | 0x40, env={**os.environ, "PYTHONUTF8": "1"})
    except subprocess.TimeoutExpired:
        return T("Player: takes too long")
    zeile = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or ["?"])[-1]
    if r.returncode:                                      # Fundstelle mit nennen, sonst laesst sich der Fehler spaeter nicht finden
        orte = re.findall(r'File "[^"]*?(\w+)\.py", line (\d+)', r.stderr)
        zeile = (r.stderr.strip().splitlines() or ["?"])[-1] + "".join(f" ({m}:{z})" for m, z in orte[-2:])
    return "Player: " + zeile.replace(str(ort), "").strip()[:200]


def nur_saeubern(c, sid, seiten):
    """Seiten mit vertauschten Halben und Vierteln nicht nachzeichnen, sondern nur saeubern: vormerken und das Stueck neu einreihen -> Anzahl"""
    k = [r[0] for r in c.execute("SELECT seite FROM auf_noten WHERE stueck=? AND seite>0 AND instr(text, ?)+instr(text, 'Halbe und Viertel vertauscht')>0", (sid, VERTAUSCHT))]
    namen = [seiten[j - 1]["name"] for j in k if j <= len(seiten) and seiten[j - 1].get("name") and seiten[j - 1].get("art") == "neu"]
    if namen:
        sha = c.execute("SELECT sha1 FROM stueck WHERE id=?", (sid,)).fetchone()[0]
        c.executemany("INSERT OR REPLACE INTO auf_sanft VALUES(?,?,?,?)", [(sid, sha, n, time.time()) for n in namen])
        c.execute("DELETE FROM auf_lauf WHERE stueck=?", (sid,))
    return len(namen)


def pruefen(c, p, lesen):
    """eine Seite des Stuecks; lesen(pfad) -> Antwort des Notenlesers"""
    sid, stand = p["stueck"], p["am"]
    c.execute("DELETE FROM auf_noten WHERE stueck=? AND stand<>?", (sid, stand))
    c.commit()
    try:
        seiten = json.loads((ORDNER / str(sid) / "seiten.json").read_text("utf-8"))
    except (OSError, ValueError):
        seiten = []
    da = {r[0] for r in c.execute("SELECT seite FROM auf_noten WHERE stueck=?", (sid,))}
    nr = next((k for k, s in enumerate(seiten, 1) if s.get("art", "neu") == "neu" and k not in da), 0)
    g, t = None, ""
    if nr:
        bilder = [ORDNER / str(sid) / f"{a}_{nr}.webp" for a in ("orig", "neu")]
        g, t = vergleich(bilder, lesen) if all(b.is_file() for b in bilder) else (None, T("Image missing"))
        x = angabenvergleich(bilder) if g is not None else ""
        if x:
            g, t = min(g, GRENZE - .01), "; ".join(filter(None, (t, x)))
    else:                                                 # nur gesaeuberte Seiten: einmal lesen, damit das Stueck abspielbar wird
        ort = ORDNER / str(sid)
        nr = next((k for k, s in enumerate(seiten, 1) if k not in da and s.get("art", "neu") != "neu" and (ort / f"lage_{k}.json").is_file()), 0)
        if nr:
            lesen(ort / f"neu_{nr}.webp")
        elif seiten and nur_saeubern(c, sid, seiten):
            t = T("will be restored again: {reason}", reason=VERTAUSCHT)
        elif seiten:
            t = spielbar(ort)
    c.execute("INSERT OR REPLACE INTO auf_noten VALUES(?,?,?,?,?,?)", (sid, nr, stand, g, t, time.time()))
    c.commit()
    return nr, g, t
