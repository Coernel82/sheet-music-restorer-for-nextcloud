"""Einzelne Lieder in Sammelbaenden finden: moegliche Anfaenge aus Zeilenlage, Taktangabe und Schlussstrich,
bestaetigt durch die gelesene Ueberschrift (Gemma) oder ein Lesezeichen im PDF."""
import base64
import difflib
import json
import re
import statistics
import time
import zlib
from collections import Counter

import cv2
import pypdfium2 as pdfium

import bestand
import bild
import texte

AUFTRAG = ("Dies ist ein Ausschnitt aus einem Notenband. Beginnt hier ein neues Stück, steht also ÜBER den Noten eine eigene, "
           "groß oder fett gedruckte Überschrift mit dem Titel eines Liedes oder einer Musiknummer? "
           "KEINE Überschrift sind: kleine Kopfzeilen neben der Seitenzahl, Rollennamen, gesprochener Text, Regieanweisungen, "
           "Tempoangaben, Akkorde, einzelne Buchstaben in Kästchen. "
           "Schreibe genau ab, nichts übersetzen, nichts aus dem Gedächtnis ergänzen, Fehlendes leer lassen. "
           "titel: der Titel, ohne neues Stück leer. komponist, arrangeur: gedruckte Namen. "
           "liedtext: die ersten etwa 25 Wörter jeder Textzeile unter den Noten, ohne Gesangstext leer.")
FORM = dict(type="object", properties=dict(neues_stueck=dict(type="boolean"), **texte.FORM["properties"]),
            required=["neues_stueck"] + texte.FORM["required"])


def packen(ab):
    return zlib.compress(json.dumps(ab, separators=(",", ":")).encode(), 6) if ab else None


def auspacken(b):
    return json.loads(zlib.decompress(b)) if b else None


def norm(t):
    return re.sub(r"[\W_]+", "", (t or "").lower())


def _aehnlich(a, b):
    a, b = norm(a), norm(b)
    return a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() > .6


def lesezeichen(pfad, seiten):
    """-> {seite: titel}; nur, wenn die Lesezeichen Lieder benennen und nicht bloss jede gescannte Seite"""
    d = pdfium.PdfDocument(pfad)
    try:
        roh = []
        for b in d.get_toc():
            z = b.get_dest()
            if z is not None and z.get_index() is not None:
                roh.append((z.get_index() + 1, (b.get_title() or "").strip()))
    except Exception:
        return {}
    finally:
        d.close()
    r, davor = {}, None
    for nr, t in roh:
        t = re.sub(r"\.(pdf|tiff?|png|jpe?g|bmp|gif|mus|sib)$", "", t, flags=re.I)
        grund = bestand.serie(t)[0]                                       # "Die Another Day 2" ist nur Seite 2
        name = re.sub(r"^\W*(no\.?\s*)?\d{1,3}([a-z]?(/\w{1,3})?[.):]|\s|_|-)[\s._)\-]*", "", grund, flags=re.I).strip(" -_.")
        if len(re.findall(r"[^\W\d_]", name)) < 3 or re.search(r"(?i)\b(page|seite|scan|ccf|img)\w*\d*$|^(page|seite|scan|ccf|img|(front|back)?\s*cover|front|back|title|titel\w*|index|(table of )?contents?|inhalt\w*|cast|characters|synopsis|dedication|credits|original (cast|production)|about the|musical (numbers|program\w*)|instrumentation)\b", name):
            davor = None
            continue
        if norm(name) != davor:
            r.setdefault(nr, name)
        davor = norm(name)
    haeufig = Counter(norm(t) for t in r.values())
    r = {n: t for n, t in r.items() if haeufig[norm(t)] <= 2}
    return r if 3 <= len(r) <= .5 * seiten else {}


def kandidaten(seiten, marken=()):
    """seiten: [(nr, zeilen oder None)] in Folge -> [(nr, zeile)] moeglicher Liedanfaenge.
    zeile = [oben, unten, links, systeme, taktart, schlussstrich] (abdruck.zeilen)"""
    mit = [z for _, z in seiten if z]
    if not mit:
        return []
    oben = statistics.median(z[0][0] for z in mit)
    luecken = [b[0] - a[1] for z in mit for a, b in zip(z, z[1:])]
    luecke = statistics.median(luecken) if luecken else .06
    r, davor = [], True                                                   # davor = Seite davor ohne Noten oder mit Schlussstrich
    for nr, z in seiten:
        if not z:
            davor = True
            continue
        if davor or nr in marken or z[0][4] or z[0][0] > oben + .04:
            r.append((nr, 0))
        for k in range(1, len(z)):
            d = z[k][0] - z[k - 1][1]
            if z[k - 1][5] or d > luecke + .09 or z[k][4] and d > luecke + .03:
                r.append((nr, k))
        davor = z[-1][5]
    return r


def ausschnitt(pfade, nr, zeilen, k):
    """Bild ab dem Ende der vorigen Zeile bis zur uebernaechsten: Ueberschrift und erster Liedtext"""
    g = bild.rendern(pfade, nr, 1400, 1980)
    h = g.shape[0]
    y0 = int(h * (zeilen[k - 1][1] + .004)) if k else 0
    ende = zeilen[min(k + 1, len(zeilen) - 1)]
    y1 = min(h, int(h * (ende[1] + .03)))
    if k + 2 < len(zeilen):
        y1 = min(y1, int(h * zeilen[k + 2][0]))
    return base64.b64encode(cv2.imencode(".png", g[y0:max(y1, y0 + 60)])[1].tobytes()).decode()


def auswahl(antworten, marken, zeilen, band=""):
    """antworten: {(nr, zeile): dict der Ueberschrift oder None} -> [(nr, zeile, dict)] der echten Liedanfaenge"""
    seiten = sorted(zeilen)
    vorher = {n: m for m, n in zip(seiten, seiten[1:])}

    def ende_davor(nr, k):
        if k:
            return zeilen[nr][k - 1][5]
        z = zeilen.get(vorher.get(nr))
        return not z or z[-1][5]
    roh = []
    for (nr, k), e in sorted(antworten.items()):
        t = (e or {}).get("titel", "").strip()
        if e and e.get("neues_stueck") and len(re.findall(r"[^\W\d_]", t)) >= 2 and len(t) <= 120:
            roh.append((nr, k, e))
    haeufig, r, letzter = Counter(norm(e["titel"]) for _, _, e in roh), [], None
    for nr, k, e in roh:
        n = norm(e["titel"])
        if haeufig[n] > 3 and not ende_davor(nr, k):                      # laufende Kopfzeile, z. B. Name des Musicals
            continue
        if n == letzter and not ende_davor(nr, k):                        # Kopfzeile des laufenden Liedes
            continue
        if haeufig[n] > 3 and n == letzter:
            continue
        if n == letzter and r and r[-1][:2] == (nr, k - 1):               # Coda neben der letzten Zeile zaehlt als eigene Zeile: die untere gilt
            r.pop()
        letzter = n
        r.append((nr, k, e))
    # Lesezeichen ohne gelesene Ueberschrift: gelten auf ihrer oder der naechsten Notenseite
    da = {nr for nr, _, _ in r}
    folge = sorted(marken)
    for m, t in sorted(marken.items()):
        bis = next((x for x in folge if x > m), m + 3)                    # Titelblatt: die Noten folgen erst danach
        nr = next((n for n in seiten if m <= n < min(bis, m + 3) and zeilen[n]), None)
        if nr is None or nr in da or any(abs(n - nr) == 1 and _aehnlich(x["titel"], t) for n, _, x in r):
            continue                                                      # schon gefunden, auch wenn das Lesezeichen eine Seite daneben liegt
        e = dict(antworten.get((nr, 0)) or dict(komponist="", arrangeur="", liedtext=""))
        e["titel"] = t
        r.append((nr, 0, e))
        da.add(nr)
    return sorted(r, key=lambda x: x[:2])


def nur_mehrere(liste, zeilen, marken=()):
    """Kuerzere Dateien sind meist ein einziges Stueck: weitere Lieder zaehlen nur nach einem Schlussstrich, einer Seite ohne Noten
    oder an einem Lesezeichen. -> [] bei weniger als zwei verschiedenen Liedern"""
    r = []
    for nr, k, e in liste:
        davor = zeilen[nr][k - 1] if k else (zeilen.get(nr - 1) or [None])[-1]
        if not r or davor is None or davor[5] or nr in marken:
            r.append((nr, k, e))
    return r if len({norm(e["titel"]) for _, _, e in r}) >= 2 else []


def speichern(c, sid, liste, abdruecke, modell):
    """ersetzt die Lieder eines Sammelbands"""
    loeschen(c, sid)
    for nr, k, e in liste:
        ab = abdruecke[nr]
        a = ab if k == 0 else next((n for n in ab.get("neu", ()) if n["z"] == k), None) or dict(mel=[], vorz=None, takt=None)
        f = {x: (e.get(x) or "").strip() for x in ("titel", "komponist", "arrangeur", "liedtext")}
        lid = c.execute("""INSERT INTO lied(stueck,seite,zeile,titel,komponist,arrangeur,abschrift,sprache,modell,am)
            VALUES(?,?,?,?,?,?,?,?,?,?)""", (sid, nr, k, f["titel"][:200], f["komponist"][:200], f["arrangeur"][:200], f["liedtext"][:2000],
                                             texte.sprache(f["liedtext"]), modell, time.time())).lastrowid
        for i, m in enumerate(a["mel"], 1):
            if len(m) >= 4:
                c.execute("INSERT INTO lied_anfang VALUES(?,?,?,?,?)", (lid, i, " ".join(map(str, m)), a["vorz"], a["takt"]))


def loeschen(c, sid):
    c.execute("DELETE FROM lied_anfang WHERE lied IN(SELECT id FROM lied WHERE stueck=?)", (sid,))
    c.execute("DELETE FROM lied WHERE stueck=?", (sid,))


def verwerfen(c, sid):
    """Band geaendert: alles neu"""
    loeschen(c, sid)
    c.execute("DELETE FROM bandseite WHERE stueck=?", (sid,))
    c.execute("DELETE FROM band WHERE stueck=?", (sid,))
