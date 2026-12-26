"""Alle Seiten zweier Fassungen vergleichen und sichere Duplikate automatisch aussortieren (nur verschieben, siehe aktionen.py).
Sicher heisst: gleiche Druckvorlage auf JEDER Seite, keine Datei beschaedigt und die Fassung, die geht, enthaelt nichts, was die andere nicht hat."""
import json
import time

import cv2
import numpy as np

import aktionen
import auswahl as A
import bild
import db
import seitenfolge as SF
from sprache import T

STAND = A.VERGLEICH_STAND
GLEICH, FLECK = .985, .5          # wie in vergleich.py: Deckung, Zusatztinte in %
STRENG = .03                      # so viel darf die Fassung, die geht, hoechstens mehr haben (Druckkoernung); ein Bleistiftzeichen ist mehr


def _blass(weg, bleibt):
    """zusammenhaengende blasse Zusaetze (Bleistift) in 'weg', die in 'bleibt' fehlen -> Flaeche in % der Tinte"""
    f = lambda g, s: (cv2.GaussianBlur(g, (0, 0), 25).astype(int) - cv2.GaussianBlur(g, (0, 0), 1.2).astype(int) > s).astype(np.uint8)
    h, w = weg.shape
    m = f(weg, 14) & (1 - cv2.dilate(f(bleibt, 9), np.ones((11, 11), np.uint8)))
    m[:int(.03 * h)] = m[int(.97 * h):] = 0
    m[:, :int(.03 * w)] = m[:, int(.97 * w):] = 0
    _, _, st, _ = cv2.connectedComponentsWithStats(m)
    a = st[1:, 4]
    return 100. * float(a[a >= 60].sum()) / max(1, int(f(weg, 40).sum()))


def seite(ga, gb):
    """-> dict(d=Deckung, a=, b= Zusatztinte, ba=, bb= blasse Zusaetze) oder None (laesst sich nicht uebereinanderlegen)"""
    m = bild.mehrtinte(ga, gb)
    if m is None:
        return None
    return dict(d=round(m[2], 4), a=round(float(m[0]), 3), b=round(float(m[1]), 3), ba=round(_blass(ga, m[5]), 3), bb=round(_blass(m[5], ga), 3))


def ablage(pfad):
    """gleichwertige Fassungen: die besser eingeordnete bleibt (klein = besser)"""
    p = pfad.replace("\\", "/").lower()
    return 0 if p.startswith("gekaufte noten/") else 3 if p.startswith("einzelne noten/") else 2 if "notensammlung pop/" in p else 1


def verdreht(c, a, b, S):
    """steht eine Seite der einen Fassung gegenueber der anderen auf dem Kopf? Welche richtig steht, entscheidet der Mensch"""
    da, dbb = bild.dateien(c, a), bild.dateien(c, b)
    f = lambda d, n: 255 - cv2.GaussianBlur(cv2.resize(bild.rendern(d, n, 600, 850), (300, 420), interpolation=cv2.INTER_AREA), (0, 0), 2.5).astype(np.float32)
    for x, y, e in S:
        if not (x and y) or not e or "d" not in e:
            continue
        u, v = f(da, x), f(dbb, y)
        k = lambda w: float(cv2.matchTemplate(cv2.copyMakeBorder(u, 30, 30, 30, 30, cv2.BORDER_CONSTANT), w, cv2.TM_CCOEFF_NORMED).max())
        if k(cv2.rotate(v, cv2.ROTATE_180)) > k(v) + .15:
            return x
    return None


def _folgen(c, p, ma, mb):
    """-> (Dateien a, b, Seitenpaare als Blaetter, Sperrgrund)"""
    da, dbb = bild.dateien(c, p["a"]), bild.dateien(c, p["b"])
    g = lambda n: n and SF.Blatt(n, "ganz", 0., 1.)
    bisher = lambda: [(g(x), g(y)) for x, y in db.seitenpaare(c, p["a"], p["b"])]
    try:
        fa, fb = SF.gemerkt(da, bild.drehung), SF.gemerkt(dbb, bild.drehung)
    except Exception:                               # Datei laesst sich nicht oeffnen: wie bisher, aber nie automatisch
        return da, dbb, bisher(), T("The page order could not be determined.")
    P = SF.paare(fa, fb, ma["leer"], mb["leer"]) if SF.geteilt(fa, fb) else bisher()      # ohne Teilung zaehlt wie bisher der Bestand
    return da, dbb, P, SF.sperre(fa, fb)


def _seiten(c, p, pruefe, ma, mb):
    """-> (sha, [[nr_a, nr_b, Messwerte]], Sperrgrund); nr = PDF-Seite, bei Doppelseiten steht sie zweimal da"""
    alt = c.execute("SELECT * FROM komplett WHERE paar=?", (p["id"],)).fetchone()
    sha = "|".join(c.execute("SELECT sha1 FROM stueck WHERE id=?", (x,)).fetchone()[0] or "" for x in (p["a"], p["b"]))
    if len(set(sha.split("|"))) == 1:
        return sha, [[1, 1, dict(d=1., a=0., b=0., ba=0., bb=0.)]], None
    if alt and alt["sha"] == sha + STAND:
        w = json.loads(alt["seiten"])
        return sha, w["s"], w["sperre"]
    da, dbb, P, sperrt = _folgen(c, p, ma, mb)
    aus = []
    for x, y in P:
        pruefe()
        e = None
        if x and y:
            try:
                e = seite(SF.rendern(da, x, 1240, 1754, bild.drehung), SF.rendern(dbb, y, 1240, 1754, bild.drehung))
            except Exception as f:                                       # Seite laesst sich nicht oeffnen
                e = dict(fehler=str(f)[:80])
        aus.append([x and x.nr, y and y.nr, e])      # weiter PDF-Seitennummern: defekt, leer und verdreht() bleiben
    return sha, aus, sperrt


def pruefen(c, paar, pruefe=lambda: None):
    """Ergebnis merken, Empfehlung anpassen -> True, wenn das Paar ohne Nachfrage aussortiert werden darf"""
    p = c.execute("SELECT * FROM paar WHERE id=?", (paar,)).fetchone()
    ma, mb = db.befund(c, p["a"]), db.befund(c, p["b"])
    sha, S, sperrt = _seiten(c, p, pruefe, ma, mb)
    bytegleich = len(set(sha.split("|"))) == 1
    weg = {"a": "b", "b": "a"}.get(p["empfehlung"])
    fehlt = [(x, y) for x, y, _ in S if not (x and y)]
    kaputt = [("A", n) for n in ma["defekt"]] + [("B", n) for n in mb["defekt"]]
    gut = lambda e: bool(e and "d" in e and e["d"] >= GLEICH and max(e["a"], e["b"]) <= FLECK)
    k = {("A", n) for n in ma["defekt"]} | {("B", n) for n in mb["defekt"]}
    anders = [x for x, y, e in S if x and y and not gut(e) and not (("A", x) in k or ("B", y) in k)]
    anders = list(dict.fromkeys(anders))                                   # zwei Haelften = eine Seitennummer
    zusatz = [x if weg == "a" else y for x, y, e in S if gut(e) and weg and max(e[weg], e["b" + weg]) > STRENG]
    liste = lambda n: ", ".join(map(str, dict.fromkeys(n)))
    alle = T("{n} page compared", n=len(S)) if len(S) == 1 else T("All {n} pages compared", n=len(S))
    sicher = False
    if bytegleich:
        text, sicher = T("Both files are identical byte for byte."), True
    elif not S or fehlt:
        text = T("The versions have different numbers of pages.")
    elif anders:
        if len(anders) == 1:
            text = T("{compared}: page {pages} differs (different print, markings or different music). Please take a look.", compared=alle, pages=liste(anders))
        else:
            text = T("{compared}: pages {pages} differ (different print, markings or different music). Please take a look.", compared=alle, pages=liste(anders))
    elif zusatz:
        if len(set(zusatz)) == 1:
            text = T("{compared}, same print original. On page {pages}, version {v} has small additions, possibly markings. Please take a look.", compared=alle, pages=liste(zusatz), v=weg.upper())
        else:
            text = T("{compared}, same print original. On pages {pages}, version {v} has small additions, possibly markings. Please take a look.", compared=alle, pages=liste(zusatz), v=weg.upper())
    elif kaputt:
        text = T("All undamaged pages are identical, but one file is damaged. Please decide yourself.")
    else:
        kopf = None if sperrt else verdreht(c, p["a"], p["b"], S)           # ganze Seite gegen Haelfte sagt nichts
        if kopf:
            text = T("{compared}: same music, but one version is upside down (page {page}). Please choose yourself.", compared=alle, page=kopf)
        else:
            text, sicher = T("{compared}: identical throughout, no additions.", compared=alle), bool(weg)
    if sperrt and not bytegleich:                                      # geteilt oder unsicher: nur der Mensch
        sicher, text = False, f"{sperrt} {text}"
    if sicher:                                                         # beide gleich gut: die besser eingeordnete Datei behalten
        x, y = (c.execute("SELECT * FROM stueck WHERE id=?", (i,)).fetchone() for i in (p["a"], p["b"]))
        gleichwertig = bytegleich or (abs((x["dpi"] or 0) - (y["dpi"] or 0)) <= .05 * max(x["dpi"] or 0, y["dpi"] or 0) and
                                      .85 < (x["groesse"] or 1) / max(1, y["groesse"] or 1) < 1.18 and
                                      all(max(e["a"], e["b"], e["ba"], e["bb"]) <= STRENG for _, _, e in S))
        ra, rb = ablage(x["schluessel"]), ablage(y["schluessel"])
        neu = "a" if ra < rb else "b" if rb < ra else p["empfehlung"]
        if gleichwertig and neu != p["empfehlung"] and neu in ("a", "b"):
            c.execute("UPDATE paar SET empfehlung=?,besser=?,begruendung=? WHERE id=?",
                      (neu, p["a"] if neu == "a" else p["b"], T("Both are equally good; {v} is in the more suitable folder", v=neu.upper()), paar))
    if (fehlt or anders) and weg and not bytegleich and not kaputt and p["bild"] and p["bild"] >= GLEICH:      # sonst gleicher Druck, aber eine Seite nicht
        c.execute("UPDATE paar SET empfehlung='beide' WHERE id=?", (paar,))
    c.execute("""INSERT INTO komplett(paar,sha,seiten,text,sicher,gesperrt,am) VALUES(?,?,?,?,?,0,?) ON CONFLICT(paar) DO UPDATE SET
        sha=excluded.sha,seiten=excluded.seiten,text=excluded.text,sicher=excluded.sicher,am=excluded.am""",
              (paar, sha + STAND, json.dumps(dict(s=S, sperre=sperrt)), text, int(sicher), time.time()))
    c.commit()
    return sicher and p["urteil"] == "duplikat"


def naechstes(c):
    r = c.execute(f"SELECT p.id FROM paar p LEFT JOIN komplett k ON k.paar=p.id WHERE {A.PAAR_ZU_PRUEFEN} AND {A.FREI('paar', 'p.id')} ORDER BY p.id LIMIT 1",
                  ("%" + STAND,)).fetchone()
    return r and r[0]


def aussortieren(c):
    """ein sicheres Paar entscheiden, wenn eingeschaltet -> Meldung oder None"""
    if not db.hole(c, "auto_aussortieren", False):
        return None
    r = c.execute(f"SELECT p.id,p.a,p.b,p.empfehlung,p.besser FROM paar p JOIN komplett k ON k.paar=p.id WHERE {A.PAAR_SICHER} ORDER BY p.id LIMIT 1",
                  ("%" + STAND,)).fetchone()
    if not r:
        return None
    was = r["empfehlung"] if r["empfehlung"] in ("a", "b") else ("a" if r["besser"] == r["a"] else "b")
    try:
        t = aktionen.entscheiden(c, r["id"], was)
    except ValueError as e:
        t = f"Paar {r['id']} nicht aussortiert: {e}"
        c.execute("UPDATE komplett SET gesperrt=1 WHERE paar=?", (r["id"],))
    else:
        c.execute("UPDATE komplett SET auto=1 WHERE paar=?", (r["id"],))
    c.commit()
    return t
