"""Inventur: findet neue, geaenderte, verschobene und entfernte Noten. Liest nur, schreibt nie in den Noten-Ordner."""
import hashlib
import json
import os
import re
import time
from collections import defaultdict

import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image

import bild
import db
import kennung
import lieder
import konfig as K
from sprache import T

KEINE_NOTEN = re.compile(r"^(folder|albumart.*|cover|thumbs.*|screenshot.*)$", re.I)
VON = re.compile(r"(\d{1,3})\s*(?:von|of)\s*\d{1,3}", re.I)
MITTE = re.compile(r"(?<=\s-\s)(\d{1,3})(?=\s-\s)")
ENDE = re.compile(r"^(.*?)[\s_\-]*(?:\b(?:seite|page|pg|s)\.?)?[\s_\-]*\(?(\d{1,4})\)?$", re.I)


def serie(stamm):
    """-> (Grundname, Seitennummer oder None)"""
    stamm = re.sub(r"\.(jpe?g|tiff?|gif|png|bmp)$", "", stamm, flags=re.I)   # doppelte Endung .jpeg.jpeg
    for r in (VON, MITTE):
        m = r.search(stamm)
        if m:
            return re.sub(r"[\s_\-]+", " ", stamm[:m.start()] + " " + stamm[m.end():]).strip(), int(m.group(1))
    m = re.match(r"^(.*\D)(\d{1,2})_(\d{1,2})$", stamm)                 # simpsons_2_5 = Seite 2 von 5
    if m and 0 < int(m.group(2)) <= int(m.group(3)) and not re.search(r"\d$", m.group(1)):
        return m.group(1).strip(" _-"), int(m.group(2))
    if re.match(r"^s(eite)?[.\s]*\d{1,3}$", stamm, re.I):
        return "Seite", int(re.search(r"\d+", stamm).group())
    m = ENDE.match(stamm)
    if m and m.group(1).strip(" _-"):
        return re.sub(r"[\s_\-]+", " ", m.group(1)).strip(), int(m.group(2))
    return re.sub(r"[\s_\-]+", " ", stamm).strip(), None


def durchgehen():
    """-> {relativer Pfad: (groesse, mtime)} aller fertigen Notendateien"""
    r, jetzt = {}, time.time()
    for ordner, unter, namen in os.walk(K.NOTEN):
        unter[:] = [u for u in unter if not u.startswith(".") and u not in (K.DUPLIKATE, K.AUSFUHR.parent.name)]
        for n in namen:
            stamm, e = os.path.splitext(n)
            if e.lower() != ".pdf" and e.lower() not in K.BILDER:
                continue
            if n.startswith((".", "~")) or KEINE_NOTEN.match(stamm):
                continue
            p = os.path.join(ordner, n)
            try:
                s = os.stat(p)
            except OSError:
                continue
            # gerade erst angelegt: vielleicht wird noch geschrieben, naechste Inventur nimmt sie mit
            if s.st_size == 0 or jetzt - max(s.st_mtime, s.st_ctime) < 30:
                continue
            r[os.path.relpath(p, K.NOTEN)] = (s.st_size, s.st_mtime)
    return r


def gruppieren(pfade):
    """-> {schluessel: [pfade in Seitenfolge]}; PDFs einzeln, Bilder als Serie"""
    g, bilder = {}, defaultdict(list)
    for p in pfade:
        o, n = os.path.split(p)
        s, e = os.path.splitext(n)
        if e.lower() == ".pdf":
            g[p] = [p]
        else:
            grund, nr = serie(s)
            bilder[(o.lower(), grund.lower(), e.lower().replace("jpeg", "jpg").replace("tiff", "tif"))].append((nr if nr is not None else 0, n.lower(), p))
    for l in bilder.values():
        l.sort()
        g[l[0][2]] = [p for _, _, p in l]
    return g


def sha1(pfad):
    h = hashlib.sha1()
    with open(pfad, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def pdf_daten(pfad):
    """-> (seiten, vektor, dpi)"""
    d = pdfium.PdfDocument(pfad)
    try:
        dpi, scan = [], 0
        proben = range(min(len(d), 3))
        for i in proben:
            s = d[i]
            w, h = s.get_size()
            gross = None
            for o in s.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
                x0, y0, x1, y1 = o.get_bounds()
                if (x1 - x0) * (y1 - y0) > .4 * w * h:
                    gross = o.get_px_size()[0] / max(1, (x1 - x0) / 72)
            if gross:
                scan += 1
                dpi.append(gross)
        vektor = scan * 2 < len(proben)
        return len(d), int(vektor), None if vektor or not dpi else int(sum(dpi) / len(dpi))
    finally:
        d.close()


def bild_daten(pfade):
    with Image.open(pfade[0]) as im:
        w, h = im.size
    return len(bild.bildseiten(pfade)), 0, int(min(w, h) / 8.27)      # dpi, als waere es A4


def titel_aus(pfade):
    s = os.path.splitext(os.path.basename(pfade[0]))[0]
    return (serie(s)[0] if len(pfade) > 1 else s).strip(" -_") or s


def _ueberschrieben(c, sid, sha):
    """Jemand hat eine aufbereitete Datei durch eine andere ersetzt: von vorn, sonst bliebe sie fuer immer als aufbereitet vermerkt"""
    t = c.execute("SELECT * FROM tausch WHERE stueck=? AND stand='im Bestand'", (sid,)).fetchone()
    if t and sha not in (t["sha_neu"], json.loads(t["angaben"])[0]):
        c.execute("DELETE FROM tausch WHERE stueck=?", (sid,))
        c.execute("DELETE FROM zuschnitt WHERE stueck=?", (sid,))
        c.execute("UPDATE aufbereitung SET entscheidung=NULL,entschieden=NULL WHERE stueck=?", (sid,))


def inventur(c, melde=lambda t: None, abbruch=lambda: False):
    """Abgleich Ordner <-> Datenbank; -> Zahl neuer oder geaenderter Stuecke"""
    erste = c.execute("SELECT count(*) FROM stueck").fetchone()[0] == 0 or db.hole(c, "erstinventur") != "fertig"
    if not K.NOTEN.is_dir():
        raise RuntimeError(T("Sheet music folder not reachable: {path}", path=K.NOTEN))
    ist = durchgehen()
    war = {r["pfad"]: r for r in c.execute("SELECT * FROM datei")}
    # Schutz: Laufwerk halb eingebunden oder Synchronisation gestoert -> nichts als entfernt markieren
    if war and len(ist) < len(war) * .5:
        raise RuntimeError(T("Only {found} of {known} files found, inventory skipped", found=len(ist), known=len(war)))
    gruppen = gruppieren(ist)
    bekannt = {r["schluessel"]: r for r in c.execute("SELECT * FROM stueck")}
    dateien_je = defaultdict(list)
    for r in c.execute("SELECT * FROM datei ORDER BY nr"):
        dateien_je[r["stueck"]].append(r["pfad"])
    neu, pruefen = 0, []
    for k, pf in gruppen.items():
        b = bekannt.get(k)
        gleich = b and b["status"] not in ("fehlt", "verschoben") and dateien_je[b["id"]] == pf and all(
            p in war and war[p]["groesse"] == ist[p][0] and abs(war[p]["mtime"] - ist[p][1]) < 2 for p in pf)
        if not gleich:
            pruefen.append((k, pf, b))
    weg = [b for k, b in bekannt.items() if k not in gruppen and b["status"] not in ("fehlt", "verschoben")]
    weg_sha = defaultdict(list)                                       # bytegleiche Stuecke: mehrere je Pruefsumme
    for b in weg:
        if b["sha1"]:
            weg_sha[b["sha1"]].append(b)
    for i, (k, pf, b) in enumerate(pruefen):
        if abbruch():
            break
        if i % 25 == 0:
            melde(T("{i} of {n} new or changed pieces recorded", i=i, n=len(pruefen)))
        try:
            hs = [sha1(K.NOTEN / p) for p in pf]
        except OSError:
            continue                                                  # gesperrt oder gerade verschwunden: naechstes Mal
        ges = hs[0] if len(hs) == 1 else hashlib.sha1("".join(hs).encode()).hexdigest()
        o, titel = os.path.dirname(k), titel_aus(pf)
        kandidaten = weg_sha[ges] if b is None else []
        alt = next((x for x in kandidaten if os.path.basename(x["schluessel"]) == os.path.basename(k)), kandidaten[0] if kandidaten else None)
        if alt is not None:                                           # nur verschoben/umbenannt: Ergebnis behalten
            kandidaten.remove(alt)
            sid = alt["id"]
            weg.remove(alt)
            c.execute("UPDATE stueck SET schluessel=?,titel=?,ordner=? WHERE id=?", (k, titel, o, sid))
            db.ereignis(c, "umbenannt", f"{alt['schluessel']} → {k}")
        elif b is not None and b["sha1"] == ges:                      # nur Zeitstempel neu oder Datei wieder da
            sid = b["id"]
            if b["status"] in ("fehlt", "verschoben"):
                fertig = c.execute("SELECT count(*) FROM seite WHERE stueck=?", (sid,)).fetchone()[0]
                c.execute("UPDATE stueck SET status=? WHERE id=?", ("gelesen" if fertig and b["gelesen"] else "offen", sid))
        else:
            fehler, n, v, dpi = None, None, None, None
            try:
                voll = [K.NOTEN / p for p in pf]
                n, v, dpi = pdf_daten(voll[0]) if k.lower().endswith(".pdf") else bild_daten(voll)
            except Exception as e:
                fehler = T("File not readable: {error}", error=e)[:200]
            sb = int((n or 0) >= K.SAMMELBAND_AB)
            prio = 0 if sb else 1 if erste else 2
            if b is None:
                sid = c.execute("INSERT INTO stueck(schluessel) VALUES(?)", (k,)).lastrowid
            else:
                sid = b["id"]
                _ueberschrieben(c, sid, ges)
                c.execute("DELETE FROM seite WHERE stueck=?", (sid,))
                c.execute("DELETE FROM liedtext WHERE stueck=?", (sid,))
                c.execute("DELETE FROM anfang WHERE stueck=?", (sid,))
                lieder.verwerfen(c, sid)
                c.execute("DELETE FROM paar WHERE (a=? OR b=?) AND entscheidung IS NULL", (sid, sid))
            c.execute("""UPDATE stueck SET titel=?,ordner=?,art=?,seiten=?,groesse=?,sha1=?,vektor=?,dpi=?,sammelband=?,
                status=?,prio=?,fehler=?,erfasst=?,gelesen=NULL,signatur=? WHERE id=?""",
                      (titel, o, "pdf" if k.lower().endswith(".pdf") else "bild", n, sum(ist[p][0] for p in pf), ges, v, dpi, sb,
                       "fehler" if fehler else "offen", prio, fehler, time.time(), ges, sid))
            neu += 1
            if not erste:
                db.ereignis(c, "neu", T("New: {path}", path=k) if b is None else T("Changed: {path}", path=k))
        c.execute("DELETE FROM datei WHERE stueck=?", (sid,))
        for nr, (p, h) in enumerate(zip(pf, hs), 1):
            c.execute("INSERT OR REPLACE INTO datei VALUES(?,?,?,?,?,?)", (p, sid, nr, ist[p][0], ist[p][1], h))
        if b is None and alt is None:
            kennung.zuordnen(c, sid, ges)
        c.commit()
    else:
        for b in weg:                                                 # erst am Schluss: vorher koennte es umbenannt sein
            c.execute("UPDATE stueck SET status='fehlt' WHERE id=? AND status<>'verschoben'", (b["id"],))
            c.execute("DELETE FROM datei WHERE stueck=?", (b["id"],))
            c.execute("DELETE FROM paar WHERE (a=? OR b=?) AND entscheidung IS NULL", (b["id"], b["id"]))
            db.ereignis(c, "entfernt", b["schluessel"])
        db.setze(c, "erstinventur", "fertig")
        db.setze(c, "inventur", dict(am=time.time(), dateien=len(ist), stuecke=len(gruppen), neu=neu))
    c.commit()
    return neu
