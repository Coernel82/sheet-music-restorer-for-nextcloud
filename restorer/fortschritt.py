"""Uebersicht oben auf der Statusseite: je Vorgang erledigt/gesamt, was gerade passiert und eine grobe Restdauer. Liest nur."""
import json
import os
import statistics
import time
import urllib.request

import auswahl as A
import db
import gruende
import konfig as K
import sprache
from sprache import T
from aufbereitung.spielquelle import UNBRAUCHBAR

MERKEN_S = 10           # die Seite fragt alle 3 s: Zahlen so lange aufheben
_merk = {}


def dauer_text(sek):
    """grob: eine Stelle mehr waere vorgetaeuschte Genauigkeit"""
    for ab, je, eins, viele in ((172800, 86400, T("about {n} day"), T("about {n} days")), (5400, 3600, T("about {n} hour"), T("about {n} hours")),
                                (0, 60, T("about {n} minute"), T("about {n} minutes"))):
        if sek >= ab:
            n = max(1, round(sek / je))
            return (eins if n == 1 else viele).replace("{n}", str(n))


def restdauer(zeiten, offen, jetzt):
    """zeiten: Zeitpunkte der zuletzt fertigen Stuecke. None, wenn zu wenig oder zu alt. Luecken ueber dem Fuenffachen des
    mittleren Abstands sind Pausen (PC aus, anderer Vorgang) und zaehlen nicht: geschaetzt wird reine Arbeitszeit"""
    z = sorted(zeiten, reverse=True)
    if not offen or not z or jetzt - z[0] > 86400:
        return None
    ab = [x - y for x, y in zip(z, z[1:])]
    if len(ab) < 9:
        return None
    grenze = 5 * statistics.median(ab)
    ab = [x for x in ab if x <= grenze]
    if len(ab) < 8 or not sum(ab):
        return None
    return dauer_text(sum(ab) / len(ab) * offen)


def zeile(kennung, name, erledigt, gesamt, einheit, offen_zeiten=None, hinweise=(), jetzt=0):
    return dict(id=kennung, name=name, erledigt=erledigt, gesamt=gesamt, einheit=einheit,
                prozent=100 * erledigt // gesamt if gesamt else 0,
                rest=restdauer(offen_zeiten, gesamt - erledigt, jetzt) if offen_zeiten else None,
                hinweis=" · ".join(hinweise), jetzt="")


def _zahl(n):
    return sprache.zahl(n)


def spielbare(c, aufbereitet, spielbar):
    """Nummern mit Spieldaten; die aus der Aufbereitung nur, wenn der Player sie auch zeigt (siehe server.spielort)"""
    def ordner(o):
        try:
            with os.scandir(o) as d:
                return {int(e.name) for e in d if e.name.isdigit() and os.path.isfile(os.path.join(e.path, "spiel.json"))}
        except OSError:
            return set()
    return (ordner(aufbereitet) & {r[0] for r in c.execute("SELECT stueck FROM aufbereitung")}) | ordner(spielbar)


def zaehlen(c, aufbereitet, spielbar, jetzt):
    """-> Zeilen ohne 'jetzt'. Fehlende und verschobene Stuecke zaehlen nirgends"""
    eins = lambda sql, *p: c.execute(sql, p).fetchone()[0] or 0
    spalte = lambda sql, *p: [r[0] for r in c.execute(sql, p) if r[0]]
    aus = []

    # Noten lesen: Stuecke ohne Noten zaehlen nicht, ein Lesefehler ist abgeschlossen
    for kennung, name, sb in (("einzel", T("Reading music: single pieces"), 0), ("sammel", T("Reading music: collections"), 1)):
        st = dict(c.execute("SELECT status,count(*) FROM stueck WHERE sammelband=? GROUP BY status", (sb,)).fetchall())
        fertig = st.get("gelesen", 0) + st.get("fehler", 0)
        h = [T("{n} with a read error", n=_zahl(st.get("fehler", 0)))] * bool(st.get("fehler"))
        h += [T("{n} without music not counted", n=_zahl(st.get("keine_noten", 0)))] * bool(st.get("keine_noten"))
        aus.append(zeile(kennung, name, fertig, fertig + st.get("offen", 0), T("pieces"),
                         spalte("SELECT gelesen FROM stueck WHERE sammelband=? AND status IN('gelesen','fehler')"
                                " ORDER BY gelesen DESC LIMIT 40", sb), h, jetzt))

    # Liedtexte und Titel
    n, fertig = c.execute(f"SELECT count(*), coalesce(sum(s.status='gelesen' AND NOT {A.TEXT_FEHLT}),0) FROM stueck s"
                          " LEFT JOIN liedtext l ON l.stueck=s.id WHERE s.status IN('offen','gelesen')").fetchone()
    aus.append(zeile("texte", T("Titles and lyrics"), fertig, n, T("pieces"),
                     spalte("SELECT am FROM liedtext WHERE modell<>'PDF-Text' ORDER BY am DESC LIMIT 40"), jetzt=jetzt))

    # Lieder in Sammelbaenden und langen Dateien: nach Seiten, Baende sind sehr verschieden dick
    r = c.execute(f"""SELECT count(*), coalesce(sum(s.seiten),0), coalesce(sum(CASE WHEN b.stand='fertig' THEN s.seiten
        ELSE min(s.seiten,(SELECT count(*) FROM bandseite x WHERE x.stueck=s.id)) END),0), coalesce(sum(b.stand='fertig'),0)
        FROM stueck s LEFT JOIN band b ON b.stueck=s.id WHERE {A.BAND} AND s.status IN('offen','gelesen','keine_noten')""").fetchone()
    lieder = eins("SELECT count(*) FROM lied")
    aus.append(zeile("lieder", T("Finding songs in collections"), r[2], r[1], T("pages"),
                     spalte("SELECT am FROM bandseite WHERE sek IS NOT NULL ORDER BY am DESC LIMIT 40"),
                     [T("{done} of {total} files done, {songs} songs found", done=_zahl(r[3]), total=_zahl(r[0]), songs=_zahl(lieder))], jetzt))

    # Aufbereitung: erledigt = vom jetzigen Stand behandelt oder schon von dir entschieden; wartende Duplikate nicht im Nenner
    r = c.execute(f"""SELECT coalesce(sum(NOT ({A.AUFBEREITUNG_OFFEN})),0) fertig,
        coalesce(sum({A.AUFBEREITUNG_OFFEN} AND {A.OHNE_OFFENES_DUPLIKAT}),0) offen,
        coalesce(sum({A.AUFBEREITUNG_OFFEN} AND NOT {A.OHNE_OFFENES_DUPLIKAT}),0) wartet,
        coalesce(sum(a.stand='fertig'),0) neu, coalesce(sum(a.stand='ausgelassen'),0) gleich, coalesce(sum(a.stand='fehler'),0) fehler,
        coalesce(sum({A.AUFBEREITUNG_OFFEN} AND EXISTS(SELECT 1 FROM auf_lauf x WHERE x.stueck=s.id)),0) alt
        {A.AUFBEREITUNG_VON} WHERE {A.SCAN}""", (A.GILT_AB,)).fetchone()
    h = [T("{n} redrawn", n=_zahl(r["neu"]))] * bool(r["neu"]) + [T("{n} left unchanged", n=_zahl(r["gleich"]))] * bool(r["gleich"])
    h += [T("{n} with errors", n=_zahl(r["fehler"]))] * bool(r["fehler"])
    h += [T("{n} earlier ones will be redone with the improved method", n=_zahl(r["alt"]))] * bool(r["alt"])
    h += [T("{n} more are waiting for your duplicate decision", n=_zahl(r["wartet"]))] * bool(r["wartet"])
    aus.append(zeile("aufbereitung", T("Restoring sheet music (scans)"), r["fertig"], r["fertig"] + r["offen"], T("pieces"),
                     spalte("SELECT am FROM auf_lauf WHERE fassung>=? ORDER BY am DESC LIMIT 40", A.GILT_AB), h, jetzt))

    # weisse Raender: auch Stuecke ohne Noten haben Seiten mit Raendern, deshalb zaehlen sie hier mit
    da = "(z.stueck IS NOT NULL AND z.text<>'schreibt')"
    r = c.execute(f"""SELECT coalesce(sum({da}),0) fertig, coalesce(sum(NOT {da} AND {A.OHNE_OFFENES_DUPLIKAT}),0) offen,
        coalesce(sum(NOT {da} AND NOT {A.OHNE_OFFENES_DUPLIKAT}),0) wartet,
        coalesce(sum(z.stueck IS NULL AND s.status<>'offen' AND {A.RAENDER_LIEDER_DA} AND {A.OHNE_OFFENES_DUPLIKAT}),0) bereit,
        coalesce(sum(z.text LIKE 'ausgeblendet%'),0) beschnitten, coalesce(sum(z.text='Ränder sind schon schmal'),0) schmal,
        coalesce(sum(z.text='Datei ist geschützt'),0) geschuetzt
        {A.RAENDER_VON} WHERE {A.RAENDER_ART} AND s.status IN('offen','gelesen','keine_noten')""").fetchone()
    h = [T("{n} trimmed", n=_zahl(r["beschnitten"])), T("{n} already had narrow margins", n=_zahl(r["schmal"]))]
    h += [T("{n} protected and unchanged", n=_zahl(r["geschuetzt"]))] * bool(r["geschuetzt"])
    spaeter = r["offen"] - r["bereit"]
    h += [T("{n} will follow after reading and the song search", n=_zahl(spaeter))] * bool(spaeter)
    h += [T("{n} more are waiting for your duplicate decision", n=_zahl(r["wartet"]))] * bool(r["wartet"])
    aus.append(zeile("raender", T("White margin trimming"), r["fertig"], r["fertig"] + r["offen"], T("files"),
                     # haengt der groessere Teil an einem anderen Vorgang, sagt das eigene Tempo nichts
                     spalte("SELECT am FROM zuschnitt ORDER BY am DESC LIMIT 40") if r["bereit"] >= spaeter else None, h, jetzt))

    # Duplikate: entschiedene Paare und offene, deren beide Dateien noch da sind
    da = "a.status NOT IN('fehlt','verschoben') AND b.status NOT IN('fehlt','verschoben')"
    paare = ("FROM paar p JOIN stueck a ON a.id=p.a JOIN stueck b ON b.id=p.b LEFT JOIN komplett k ON k.paar=p.id")
    entschieden = eins("SELECT count(*) FROM paar WHERE urteil='duplikat' AND entscheidung IS NOT NULL")
    offen = eins(f"SELECT count(*) {paare} WHERE p.urteil='duplikat' AND p.entscheidung IS NULL AND {da}")
    pruefen = eins(f"SELECT count(*) {paare} WHERE {A.PAAR_ZU_PRUEFEN} AND {da}", "%" + A.VERGLEICH_STAND)
    gleich = eins(f"SELECT count(*) {paare} WHERE {A.PAAR_SICHER} AND {da}", "%" + A.VERGLEICH_STAND) if db.hole(c, "auto_aussortieren", False) else 0
    weg = eins("SELECT count(DISTINCT stueck) FROM verschoben WHERE zurueck IS NULL")
    selbst = eins("SELECT count(*) FROM paar p JOIN komplett k ON k.paar=p.id WHERE k.auto=1 AND p.entscheidung IS NOT NULL")
    grenz = eins(f"SELECT count(*) {paare} WHERE p.urteil='grenzfall' AND p.entscheidung IS NULL AND {da}")
    h = [T("{n} files set aside ({pairs} pairs automatically)", n=_zahl(weg), pairs=_zahl(selbst)),
         T("{n} pairs are waiting for you", n=_zahl(max(0, offen - pruefen - gleich)))]
    h += [T("plus {n} unclear cases to look at", n=_zahl(grenz))] * bool(grenz)
    aus.append(zeile("duplikate", T("Reviewing duplicates"), entschieden + offen - pruefen, entschieden + offen, T("pairs"), hinweise=h))

    # Player: alle gelesenen Einzelstuecke ausser denen, bei denen feststeht, dass es nichts zu spielen gibt
    hat_lauf = eins("SELECT count(*) FROM sqlite_master WHERE name='spielbar_lauf'")
    nichts = f" AND NOT EXISTS(SELECT 1 FROM auf_lauf a WHERE a.stueck=s.id AND a.sha1=s.sha1 AND a.grund IN({','.join('?' * len(UNBRAUCHBAR))}))"
    if hat_lauf:
        nichts += " AND NOT EXISTS(SELECT 1 FROM spielbar_lauf l WHERE l.stueck=s.id AND l.stand='ausgelassen')"
    alle = {r[0] for r in c.execute(f"SELECT s.id FROM stueck s WHERE s.status='gelesen' AND s.sammelband=0 AND {A.NICHT_AUFBEREITET}{nichts}", UNBRAUCHBAR)}
    gut = alle & spielbare(c, aufbereitet, spielbar)
    h = []
    if hat_lauf:
        st = dict(c.execute("SELECT stand,count(*) FROM spielbar_lauf GROUP BY stand").fetchall())
        h += [T("{n} prepared, music still being read", n=_zahl(st.get("gemessen", 0)))] * bool(st.get("gemessen"))
        h += [T("{n} with errors", n=_zahl(st.get("fehler", 0)))] * bool(st.get("fehler"))
    aus.append(zeile("player", T("Preparing for the player"), len(gut), len(alle), T("pieces"), hinweise=h))
    return aus


def melden(c, url):
    """Stand der Aufbereitung an eine eigene Adresse schicken (NOTEN_MELDUNG_URL), z. B. einen Webhook von Home Assistant"""
    z = next(z for z in zaehlen(c, K.TEMP / "aufbereitet", K.TEMP / "spielbar", time.time()) if z["id"] == "aufbereitung")
    text = json.dumps({k: z[k] for k in ("prozent", "erledigt", "gesamt", "rest")}).encode()
    urllib.request.urlopen(urllib.request.Request(url, text, {"Content-Type": "application/json"}), timeout=10).close()


def taetigkeit(c, jetzt, laeuft, ruht=None):
    """-> {Zeile: was gerade passiert}, aus den Meldungen von Arbeitsprozess und Aufbereitung; in die Menge ruht kommen Zeilen, die nur warten"""
    ruht = set() if ruht is None else ruht
    aus = {}
    stueck = lambda i: c.execute("SELECT titel,seiten,sammelband,vektor FROM stueck WHERE id=?", (i,)).fetchone()
    name = lambda t: (t or "").replace("_", " ")
    lauf = db.hole(c, "lauf") or {}
    phase = lauf.get("phase")
    if laeuft and phase in ("liest", "liedtext", "lieder", "vergleicht", "raender", "probe"):
        s = stueck(lauf.get("stueck")) if lauf.get("stueck") else None
        t = name(lauf.get("titel"))
        if phase == "liest":
            aus["sammel" if s and s["sammelband"] else "einzel"] = (T("{title}, page {page} of {pages}", title=t, page=lauf.get("seite"), pages=s["seiten"]) if s else t)
        elif phase == "liedtext":
            aus["texte"] = t
        elif phase == "raender":
            aus["raender"] = t
        else:
            kennung = {"lieder": "lieder", "vergleicht": "duplikate", "probe": "player"}[phase]
            aus[kennung] = ", ".join(x for x in (t, lauf.get("grund")) if x)

    st = db.hole(c, "auf_stand") or {}
    if not db.hole(c, "aufbereiten", False):
        aus["aufbereitung"] = T("Switched off")
        ruht.add("aufbereitung")
    elif jetzt - st.get("am", 0) > 3900:            # laengste Zeit ohne Meldung, wie auf der Seite Aufbereitung
        aus["aufbereitung"] = T("Not running right now")
        ruht.add("aufbereitung")
    elif st.get("warten"):
        ruht.add("aufbereitung")
        aus["aufbereitung"] = gruende.zeigen(st["warten"]) if st["warten"].startswith("Alles") else T("Waiting: {reason}", reason=gruende.zeigen(st["warten"]))
    elif st.get("stueck"):
        # derselbe Prozess misst zwischendurch Stuecke fuer den Player; seine Seitenzahlen gelten dann noch dem vorigen Stueck
        dran = c.execute(f"SELECT 1 {A.AUFBEREITUNG_VON} WHERE s.id=? AND {A.SCAN} AND {A.AUFBEREITUNG_OFFEN}",
                         (A.GILT_AB, st["stueck"])).fetchone()
        if dran:
            aus["aufbereitung"] = (T("{title}, page {page} of {pages}", title=name(st.get("titel")), page=st["seite"], pages=st.get("seiten")) if st.get("seite") else name(st.get("titel")))
        else:
            s = stueck(st["stueck"])
            gemessen = s and (s["vektor"] or c.execute("SELECT 1 FROM auf_lauf WHERE stueck=? AND stand='ausgelassen'", (st["stueck"],)).fetchone())
            if gemessen:
                aus.setdefault("player", T("{title}, being measured", title=name(st.get("titel"))))
    if not db.hole(c, "raender_ausblenden", False) and not db.hole(c, "inhaltsverzeichnis", False) and "raender" not in aus:
        aus["raender"] = T("Switched off")
        ruht.add("raender")
    return aus


def holen(c, aufbereitet, spielbar, laeuft):
    jetzt = time.time()
    schluessel = (str(K.DB), str(aufbereitet), str(spielbar))
    alt = _merk.get(schluessel)
    if not alt or jetzt - alt[0] > MERKEN_S:
        alt = _merk[schluessel] = (jetzt, zaehlen(c, aufbereitet, spielbar, jetzt))
    ruht = set()
    was = taetigkeit(c, jetzt, laeuft, ruht)
    aus = []
    for z in alt[1]:
        if not z["gesamt"]:
            continue
        t = was.get(z["id"])
        aktiv = bool(t) and z["id"] not in ruht
        if not t:
            t = T("Finished") if z["erledigt"] >= z["gesamt"] else T("Not its turn right now") if laeuft else T("Stopped")
        aus.append(dict(z, jetzt=t, aktiv=aktiv))
    return aus
