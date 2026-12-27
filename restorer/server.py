"""Lokale Weboberflaeche der Notendatenbank: Status, Duplikat-Pruefung, Suche."""
import json
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, g, render_template, request, redirect, url_for, flash, send_file, abort, jsonify

import auswahl
import db
import fortschritt
import gruende
import ki as kimodul
import konfig as K
import lesevergleich
import notenprobe
import sprache
import tausch
import titelki
import umbenennen
from sprache import T

app = Flask(__name__)
app.jinja_env.globals.update(T=T, SPRACHE=sprache.SPRACHE, zahl=sprache.zahl)


def _geheimnis():
    """Zufaelliger Schluessel je Installation, liegt neben der Datenbank (temp/db/secret.txt)."""
    pfad = K.DB.parent / "secret.txt"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(pfad, "x", encoding="ascii") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return pfad.read_text(encoding="ascii").strip() or secrets.token_hex(32)


app.secret_key = _geheimnis()
app.config["SESSION_COOKIE_SAMESITE"] = "Strict"

GENRES = [
    "Musical", "Oper", "Operette", "Klassik", "Jazz", "Pop", "Rock",
    "Gospel", "Worship", "Kirchenlied", "Chor", "Folk", "Film",
    "Schlager", "Chanson", "Gemischt",
]
INSTRUMENTIERUNGEN = [
    "Klavier", "Klavierauszug", "Orchesterpartitur", "Leadsheet",
    "Chor+Klavier", "Gitarre", "Saxophon", "Trompete", "Violine", "Flöte",
]
PDF_TYPEN = ["native", "scan", "scan_ocr"]
STATI = ["ok", "no_meta", "no_text", "error"]
ROLLEN = ["composer", "arranger", "text_author"]

PER_PAGE = 50


LOKALE_HOSTS = {"127.0.0.1", "localhost"}


def get_db():
    if "db" not in g:
        g.db = db.verbinden()
    return g.db


@app.teardown_appcontext
def close_db(exc):
    c = g.pop("db", None)
    if c is not None:
        c.close()


@app.before_request
def nur_lokal():
    """Schutz gegen DNS-Rebinding (Host) und fremde Webseiten (Origin)."""
    name, _, port = request.host.partition(":")
    if name not in LOKALE_HOSTS or (port and not port.isdigit()):
        abort(403)
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        origin = request.headers.get("Origin")
        if origin is not None and origin != f"{request.scheme}://{request.host}":
            abort(403)


@app.after_request
def kopfzeilen(antwort):
    antwort.headers["X-Content-Type-Options"] = "nosniff"
    antwort.headers["Referrer-Policy"] = "same-origin"
    antwort.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'self'")
    return antwort


@app.route("/sprache.js")
def sprache_js():
    return app.response_class(sprache.javascript(), mimetype="text/javascript")


def ganzzahl(wert, vorgabe):
    try:
        return int(wert)
    except (TypeError, ValueError):
        return vorgabe


def wie(q):
    """LIKE-Muster; % und _ im Suchbegriff gelten woertlich (ESCAPE '!')."""
    return "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def in_noten(pfad):
    """Aufgeloester Pfad, aber nur fuer vorhandene Noten-Dateien unterhalb von K.NOTEN, sonst None."""
    try:
        p = Path(K.NOTEN, pfad).resolve()
        if p.is_relative_to(Path(K.NOTEN).resolve()) and p.is_file() \
                and p.suffix.lower() in K.BILDER | {".pdf"}:
            return p
    except (OSError, ValueError):
        pass
    return None


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

ERLEDIGT = ("gelesen", "keine_noten", "fehler")
HERZSCHLAG_MAX_S = 60


@app.route("/")
def index():
    return render_template("status.html")


def status_daten(c):
    jetzt = time.time()
    lauf = db.hole(c, "lauf") or {}
    herz = lauf.get("herzschlag")

    zahlen = {0: [0, 0, 0], 1: [0, 0, 0]}          # sammelband: [gesamt, erledigt, offen]
    for r in c.execute("SELECT sammelband, status, count(*) n FROM stueck"
                       " WHERE status NOT IN ('fehlt','verschoben') GROUP BY sammelband, status"):
        z = zahlen[1 if r["sammelband"] else 0]
        z[0] += r["n"]
        z[1 if r["status"] in ERLEDIGT else 2] += r["n"]

    gelesen_seit = lambda t: sum(c.execute(f"SELECT count(*) FROM {tab} WHERE am > ? AND sek IS NOT NULL", (t,)).fetchone()[0]
                                 for tab in ("seite", "bandseite"))
    seiten_gesamt, stunde = gelesen_seit(0), gelesen_seit(jetzt - 3600)
    sek = c.execute("SELECT avg(sek) FROM (SELECT sek FROM seite WHERE sek IS NOT NULL"
                    " ORDER BY am DESC LIMIT 200)").fetchone()[0]

    # Gelesen werden nur Anfang und Ende: Restzeit aus den bisher je Stueck gelesenen Seiten schaetzen.
    je_stueck = {}
    for r in c.execute("SELECT s.sammelband sb, count(*) * 1.0 / count(DISTINCT p.stueck) n"
                       " FROM seite p JOIN stueck s ON s.id = p.stueck GROUP BY s.sammelband"):
        je_stueck[1 if r["sb"] else 0] = r["n"]
    rest = None
    if sek and je_stueck:
        mittel = sum(je_stueck.values()) / len(je_stueck)
        rest = sum(zahlen[k][2] * je_stueck.get(k, mittel) for k in (0, 1)) * sek

    u = dict.fromkeys(("dup_offen", "dup_entschieden", "grenz_offen", "grenz_ki", "fassung_offen", "pruefung"), 0)
    for tab, name in (("duplikate", "dup_offen"), ("grenzfaelle", "grenz_offen"), ("fassungen", "fassung_offen")):
        u[name] = c.execute(f"SELECT count(*) {PAAR_VON} WHERE {TABS[tab][1]}").fetchone()[0]
    u["dup_entschieden"] = c.execute(
        "SELECT count(*) FROM paar WHERE urteil='duplikat' AND entscheidung IS NOT NULL").fetchone()[0]
    u["grenz_ki"] = c.execute(f"SELECT count(*) {PAAR_VON} WHERE {TABS['grenzfaelle'][1]}"
                              " AND p.ki_status='wartet'").fetchone()[0]
    u["pruefung"] = c.execute(
        "SELECT count(*) FROM paar WHERE urteil='pruefung' AND entscheidung IS NULL").fetchone()[0]

    fehler_zahl = c.execute("SELECT count(*) FROM stueck WHERE status='fehler'").fetchone()[0]
    fehler = [dict(r) for r in c.execute(
        "SELECT id, titel, ordner, schluessel, fehler FROM stueck WHERE status='fehler'"
        " ORDER BY gelesen DESC, id DESC LIMIT 100")]
    ereignisse = [dict(r) for r in c.execute("SELECT am, art, text FROM ereignis ORDER BY id DESC LIMIT 30")]

    gelesen = c.execute("SELECT count(*) FROM stueck WHERE status='gelesen'").fetchone()[0]
    anfaenge = c.execute("SELECT count(DISTINCT n.stueck) FROM anfang n JOIN stueck s ON s.id = n.stueck"
                         " WHERE s.status='gelesen'").fetchone()[0]
    texte = c.execute("SELECT count(*) FROM liedtext l JOIN stueck s ON s.id = l.stueck"
                      " WHERE s.status='gelesen' AND l.modell <> 'PDF-Text'").fetchone()[0]

    baende = c.execute("SELECT count(*), coalesce(sum(seiten),0) FROM stueck WHERE (sammelband=1 OR seiten>=" + str(K.LIEDER_AB) + ")"
                       " AND status NOT IN ('fehlt','verschoben','fehler')").fetchone()
    bandseiten = c.execute("SELECT count(*) FROM bandseite").fetchone()[0]
    bandsek = c.execute("SELECT avg(sek) FROM (SELECT sek FROM bandseite WHERE sek IS NOT NULL"
                        " ORDER BY am DESC LIMIT 300)").fetchone()[0] or sek
    lieder = {
        "baende": baende[0], "seiten_gesamt": baende[1], "seiten": bandseiten,
        "baende_fertig": c.execute("SELECT count(*) FROM band WHERE stand='fertig'").fetchone()[0],
        "lieder": c.execute("SELECT count(*) FROM lied").fetchone()[0],
        "rest_sek": max(0, baende[1] - bandseiten) * bandsek if bandsek else None,
    }

    ki = db.hole(c, "ki") or {}
    ki.setdefault("limit", K.KI_LIMIT_USD)
    return {
        "jetzt": jetzt,
        "fortschritt": fortschritt.holen(c, AUFBEREITET, SPIELBAR, bool(herz and jetzt - herz <= HERZSCHLAG_MAX_S)),
        "modus": (db.hole(c, "steuerung") or {}).get("modus", "auto"),
        "laeuft": bool(herz and jetzt - herz <= HERZSCHLAG_MAX_S),
        "lauf": lauf,
        "einzel": {"gesamt": zahlen[0][0], "erledigt": zahlen[0][1]},
        "sammel": {"gesamt": zahlen[1][0], "erledigt": zahlen[1][1]},
        "seiten": {"gesamt": seiten_gesamt, "stunde": stunde},
        "aufgenommen": {"anfaenge": anfaenge, "texte": texte, "gelesen": gelesen},
        "lieder": lieder,
        "sek_pro_seite": sek,
        "rest_sek": rest,
        "urteile": u,
        "fehler": {"anzahl": fehler_zahl, "liste": fehler},
        "ereignisse": ereignisse,
        "inventur": db.hole(c, "inventur"),
        "wochenstand": db.hole(c, "wochenstand"),
        "ki": ki,
    }


@app.route("/api/status")
def api_status():
    antwort = jsonify(status_daten(get_db()))
    antwort.headers["Cache-Control"] = "no-store"
    return antwort


@app.route("/api/steuerung", methods=["POST"])
def api_steuerung():
    daten = request.get_json(silent=True)
    modus = (daten if isinstance(daten, dict) else request.form).get("modus")
    if modus not in ("auto", "jetzt", "pause"):
        return jsonify({"fehler": T("Unknown mode.")}), 400
    db.setze(get_db(), "steuerung", {"modus": modus})
    return jsonify({"modus": modus})


_zuletzt_gestartet = 0.0


@app.route("/api/arbeiter_start", methods=["POST"])
def api_arbeiter_start():
    global _zuletzt_gestartet
    herz = (db.hole(get_db(), "lauf") or {}).get("herzschlag")
    if herz and time.time() - herz <= HERZSCHLAG_MAX_S:
        return jsonify({"meldung": T("The worker is already running.")})
    if time.time() - _zuletzt_gestartet < 30:
        return jsonify({"meldung": T("Already starting, please wait a moment.")})
    skript = K.HIER / "arbeiter.py"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not skript.is_file() or not pythonw.is_file():
        return jsonify({"fehler": T("arbeiter.py or pythonw.exe was not found.")}), 500
    try:
        subprocess.Popen([str(pythonw), "arbeiter.py"], cwd=K.HIER, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                         | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    except OSError as e:
        return jsonify({"fehler": T("Could not start: {error}", error=e)}), 500
    _zuletzt_gestartet = time.time()
    return jsonify({"meldung": T("Starting the worker.")})


# ---------------------------------------------------------------------------
# Duplikate prüfen
# ---------------------------------------------------------------------------

PAAR_VON = "FROM paar p JOIN stueck a ON a.id = p.a JOIN stueck b ON b.id = p.b"
_OFFEN = ("p.entscheidung IS NULL AND a.status NOT IN ('fehlt','verschoben')"
          " AND b.status NOT IN ('fehlt','verschoben')")
TABS = {
    "duplikate": (T("Duplicates"), "p.urteil='duplikat' AND " + _OFFEN),
    "grenzfaelle": (T("Borderline cases"), "p.urteil='grenzfall' AND " + _OFFEN),
    "fassungen": (T("Other versions"), "p.urteil='fassung' AND " + _OFFEN),
    "entschieden": (T("Decided"), "p.entscheidung IS NOT NULL"),
}
TAB_ZU_URTEIL = {"duplikat": "duplikate", "grenzfall": "grenzfaelle", "fassung": "fassungen"}
URTEILE = {"duplikat": T("Duplicate"), "grenzfall": T("Borderline case"), "fassung": T("Other version"),
           "pruefung": T("Lyrics still being checked")}
EMPFEHLUNGEN = {"a": T("Keep A"), "b": T("Keep B"), "beide": T("Keep both")}
ENTSCHEIDUNGEN = {"a": T("Keep A"), "b": T("Keep B"), "beide": T("Keep both"),
                  "verschieden": T("Not a duplicate")}
PAARE_JE_SEITE = 20


@app.context_processor
def bezeichnungen():
    return {"URTEILE": URTEILE, "EMPFEHLUNGEN": EMPFEHLUNGEN, "ENTSCHEIDUNGEN": ENTSCHEIDUNGEN}


@app.template_filter("groesse")
def f_groesse(n):
    if n is None:
        return "–"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    mb = f"{n / 1024 / 1024:.1f} MB"
    return mb.replace(".", ",") if sprache.SPRACHE == "de" else mb


@app.template_filter("sprachname")
def f_sprachname(k):
    return SPRACHEN.get(k, k)


@app.template_filter("prozent")
def f_prozent(x):
    return "–" if x is None else T("{n}%", n=f"{x * 100:.0f}")


@app.route("/tonarten")
def tonarten():
    paare = get_db().execute("""SELECT t.*, a.titel titel_a, a.ordner ordner_a, b.titel titel_b, b.ordner ordner_b
        FROM tonart t JOIN stueck a ON a.id=t.a JOIN stueck b ON b.id=t.b
        WHERE a.status NOT IN('fehlt','verschoben') AND b.status NOT IN('fehlt','verschoben') ORDER BY a.titel""").fetchall()
    return render_template("tonarten.html", paare=[dict(p, stellen=json.loads(p["abweichungen"])) for p in paare])


@app.route("/pruefen")
def pruefen():
    c = get_db()
    tab = request.args.get("tab", "duplikate")
    if tab not in TABS:
        tab = "duplikate"
    zahlen = {k: c.execute(f"SELECT count(*) {PAAR_VON} WHERE {w}").fetchone()[0] for k, (_, w) in TABS.items()}
    seiten = max(1, -(-zahlen[tab] // PAARE_JE_SEITE))
    seite = min(max(1, ganzzahl(request.args.get("seite"), 1)), seiten)
    ordnung = "p.entschieden DESC, p.id DESC" if tab == "entschieden" else "p.id"
    paare = c.execute(
        f"SELECT p.*, (SELECT text FROM komplett k WHERE k.paar=p.id) voll, (SELECT auto FROM komplett k WHERE k.paar=p.id) auto, a.titel titel_a, a.ordner ordner_a, b.titel titel_b, b.ordner ordner_b {PAAR_VON}"
        f" WHERE {TABS[tab][1]} ORDER BY {ordnung} LIMIT ? OFFSET ?",
        (PAARE_JE_SEITE, (seite - 1) * PAARE_JE_SEITE)).fetchall()
    return render_template("pruefen.html", tabs=TABS, tab=tab, zahlen=zahlen, paare=paare,
                           seite=seite, seiten=seiten)


def naechstes_paar(c, paar_id, tab):
    """Naechstes offenes Paar derselben Liste (am Ende wieder von vorn), sonst None."""
    r = c.execute(f"SELECT p.id {PAAR_VON} WHERE {TABS[tab][1]} AND p.id != ?"
                  " ORDER BY p.id < ?, p.id LIMIT 1", (paar_id, paar_id)).fetchone()
    return r[0] if r else None


def paar_oder_404(c, paar_id):
    paar = c.execute("SELECT * FROM paar WHERE id=?", (paar_id,)).fetchone()
    if paar is None:
        abort(404)
    return paar


@app.route("/paar/<int:paar_id>")
def paar_ansicht(paar_id):
    c = get_db()
    paar = paar_oder_404(c, paar_id)
    fassungen = []
    for seite_name, sid in (("a", paar["a"]), ("b", paar["b"])):
        st = c.execute("SELECT * FROM stueck WHERE id=?", (sid,)).fetchone()
        if st is None:
            abort(404)
        text = c.execute("SELECT * FROM liedtext WHERE stueck=?", (sid,)).fetchone()
        anfang = " ".join(((text["abschrift"] if text else "") or "").split())
        fassungen.append({
            "k": seite_name, "s": st, "text": text,
            "anfang": anfang[:300] + (" …" if len(anfang) > 300 else ""),
            "tinte": paar["eintrag_" + seite_name],
        })
    import db
    nummern = db.seitenpaare(c, paar["a"], paar["b"])          # alle Seiten; leere uebersprungen
    for f_ in fassungen:
        f_["befund"] = db.befund(c, f_["s"]["id"], False)
    voll = c.execute("SELECT text,auto FROM komplett WHERE paar=?", (paar_id,)).fetchone()
    ki = paar["ki_antwort"]
    if ki:
        try:
            wert = json.loads(ki)
            if isinstance(wert, dict):
                ki = "\n".join(f"{k}: {v}" for k, v in wert.items())
        except ValueError:
            pass
    tab = TAB_ZU_URTEIL.get(paar["urteil"], "duplikate")
    weiter = naechstes_paar(c, paar_id, tab)
    return render_template(
        "paar.html", paar=paar, fassungen=fassungen, nummern=nummern, voll=voll, ki=ki, weiter=weiter, tab=tab,
        start=1,
        veraltet=any(f["s"]["status"] in ("fehlt", "verschoben") for f in fassungen))


@app.route("/paar/<int:paar_id>/lesevergleich.json")
def paar_lesevergleich(paar_id):
    """Wird erst beim Aufklappen geholt. Nur Hinweis, schreibt nichts."""
    c = get_db()
    paar = paar_oder_404(c, paar_id)
    try:
        a, b = (lesevergleich.laden(c, paar[k]) for k in ("a", "b"))
        return jsonify(lesevergleich.anzeige(lesevergleich.vergleiche(a, b)))
    except (KeyError, TypeError, ValueError, IndexError):
        app.logger.exception("Lesevergleich Paar %s", paar_id)
        return jsonify(saetze=[T("The comparison could not be calculated for this pair.")], stellen=[])


@app.route("/paar/<int:paar_id>/entscheiden", methods=["POST"])
def paar_entscheiden(paar_id):
    c = get_db()
    paar = paar_oder_404(c, paar_id)
    wahl = request.form.get("entscheidung")
    if wahl not in ENTSCHEIDUNGEN:
        abort(400)
    if paar["entscheidung"] is not None:
        flash(T("This pair has already been decided."), "warning")
        return redirect(url_for("paar_ansicht", paar_id=paar_id))
    tab = TAB_ZU_URTEIL.get(paar["urteil"], "duplikate")
    try:
        import aktionen
        meldung = aktionen.entscheiden(c, paar_id, wahl)
    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("paar_ansicht", paar_id=paar_id))
    except Exception as e:
        app.logger.exception("entscheiden")
        flash(T("That did not work: {error}", error=e), "danger")
        return redirect(url_for("paar_ansicht", paar_id=paar_id))
    flash(meldung, "success")
    flash(str(paar_id), "rueckgaengig")
    weiter = naechstes_paar(c, paar_id, tab)
    if weiter is None:
        return redirect(url_for("pruefen", tab=tab))
    return redirect(url_for("paar_ansicht", paar_id=weiter))


@app.route("/paar/<int:paar_id>/rueckgaengig", methods=["POST"])
def paar_rueckgaengig(paar_id):
    c = get_db()
    paar_oder_404(c, paar_id)
    try:
        import aktionen
        flash(aktionen.rueckgaengig(c, paar_id), "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception as e:
        app.logger.exception("rueckgaengig")
        flash(T("That did not work: {error}", error=e), "danger")
    return redirect(url_for("paar_ansicht", paar_id=paar_id))


BREITEN = (160, 400, 1400)


PDFIUM = threading.RLock()      # pdfium vertraegt keine gleichzeitigen Aufrufe: sonst stuerzt der ganze Server ab


def bild_senden(funktion, *argumente):
    try:
        import bild
        with PDFIUM:
            pfad = getattr(bild, funktion)(get_db(), *argumente)
        return send_file(pfad, max_age=60)
    except Exception as e:
        app.logger.warning("%s%s: %s", funktion, argumente, e)
        abort(404)


@app.route("/vorschau/<int:stueck_id>/<int:nr>")
def vorschau(stueck_id, nr):
    breite = ganzzahl(request.args.get("b"), 400)
    return bild_senden("vorschau", stueck_id, nr, breite if breite in BREITEN else 400)


@app.route("/unterschied/<int:paar_id>/<int:nr>")
def unterschied(paar_id, nr):
    return bild_senden("unterschied", paar_id, nr)


@app.route("/datei/<int:stueck_id>")
def datei(stueck_id):
    """Original oeffnen; bei Bildserien die Datei zur Seite ?seite=N, nach dem Verschieben aus _Duplicates."""
    c = get_db()
    st = c.execute("SELECT schluessel, art FROM stueck WHERE id=?", (stueck_id,)).fetchone()
    if st is None:
        abort(404)
    pfade = [r[0] for r in c.execute("SELECT pfad FROM datei WHERE stueck=? ORDER BY nr, pfad", (stueck_id,))]
    pfade = pfade or [r[0] for r in c.execute(
        "SELECT nach FROM verschoben WHERE stueck=? AND zurueck IS NULL ORDER BY id", (stueck_id,))]
    ziele = [in_noten(p) for p in pfade or [st["schluessel"]]]
    if not ziele or None in ziele:
        abort(404)
    ziel = ziele[0]
    seite = ganzzahl(request.args.get("seite"), 1)
    if st["art"] == "bild" and seite > 1:
        try:
            import bild                         # mehrseitige TIFF: Seitennummer ist nicht Dateinummer
            seiten = [p for p, _ in bild.bildseiten(ziele)]
        except Exception as e:
            app.logger.warning("bildseiten %s: %s", stueck_id, e)
            seiten = ziele
        ziel = seiten[min(seite, len(seiten)) - 1]
    return send_file(ziel)


# ---------------------------------------------------------------------------
# Aufbereitete Scans: Original und neue Fassung deckungsgleich vergleichen
# ---------------------------------------------------------------------------

AUFBEREITET = Path(os.environ.get("NOTEN_AUFBEREITET", K.TEMP / "aufbereitet"))
AUF_WAHL = {"neu": T("Restoration is good"), "original": T("Keep original")}
AUF_AB, AUF_ALT, AUF_PROBE, AUF_GUT = tausch.AB, tausch.ALT, tausch.PROBE, tausch.GUT
AUF_IM_BESTAND = "EXISTS(SELECT 1 FROM tausch t WHERE t.stueck=f.stueck AND t.stand='im Bestand')"
AUF_TABS = {"gut": (T("Will be applied"), AUF_GUT),
            "offen": (T("Look closer"), f"f.entscheidung IS NULL AND NOT {AUF_ALT} AND {AUF_AB}"),
            "arbeit": (T("Still in progress"), f"f.entscheidung IS NULL AND ({AUF_ALT} OR NOT ({AUF_PROBE} OR {AUF_AB}))"),
            "entschieden": (T("Done"), "f.entscheidung IS NOT NULL")}
AUF_VON = "FROM aufbereitung f JOIN stueck s ON s.id = f.stueck"


def auf_lauf(c):
    """Stand der automatischen Aufbereitung fuer die Kopfzeile der Liste"""
    an, st = db.hole(c, "aufbereiten", False), db.hole(c, "auf_stand") or {}
    fertig = c.execute("SELECT count(*) FROM auf_lauf").fetchone()[0]
    if not an and not fertig:
        return None
    offen = c.execute("SELECT count(*) FROM stueck s LEFT JOIN auf_lauf a ON a.stueck=s.id AND a.sha1=s.sha1 WHERE s.art IN('pdf','bild') AND s.status='gelesen'"
                      " AND s.vektor=0 AND s.sammelband=0 AND instr(s.titel,'(aufbereitet)')=0 AND a.stueck IS NULL").fetchone()[0]
    if not an:
        jetzt = T("Switched off")
    elif time.time() - st.get("am", 0) > 3900:
        jetzt = T("Not running right now")
    elif st.get("warten"):
        jetzt = gruende.zeigen(st["warten"])
    else:
        jetzt = T("Now: {title}, page {page} of {pages}", title=st.get("titel") or "", page=st.get("seite"), pages=st.get("seiten"))
    return dict(fertig=fertig, offen=offen, jetzt=jetzt)


@app.route("/aufbereitung")
def aufbereitungen():
    c = get_db()
    tab = request.args.get("tab", "gut")
    tab = tab if tab in AUF_TABS else "gut"
    zahlen = {k: c.execute(f"SELECT count(*) {AUF_VON} WHERE {w}").fetchone()[0] for k, (_, w) in AUF_TABS.items()}
    stuecke = c.execute(f"SELECT f.*, s.titel, s.ordner, {AUF_AB} abweichend, {AUF_IM_BESTAND} im_bestand {AUF_VON} WHERE {AUF_TABS[tab][1]}"
                        " ORDER BY f.funde DESC, f.stueck LIMIT 200").fetchall()
    return render_template("aufbereitungen.html", tabs=AUF_TABS, tab=tab, zahlen=zahlen, stuecke=stuecke, WAHL=AUF_WAHL, lauf=auf_lauf(c), selbst=db.hole(c, "tauschen", False))


@app.route("/aufbereitung/alle-gut", methods=["POST"])
def aufbereitung_alle_gut():
    """Nimmt genau die Stuecke an, die auf der Seite standen, und nur, wenn ihre Gegenprobe weiter gut ist. Den Austausch macht der Arbeitsprozess."""
    c, jetzt, n = get_db(), time.time(), 0
    for wert in request.form.getlist("stueck"):
        nr, _, am = wert.partition(":")
        try:
            nr, am = int(nr), float(am)
        except ValueError:
            abort(400)
        n += c.execute(f"UPDATE aufbereitung AS f SET entscheidung='neu', entschieden=? WHERE f.stueck=? AND abs(f.am-?)<0.001 AND {AUF_GUT}",
                       (jetzt, nr, am)).rowcount
    c.commit()
    flash(T("{n} piece marked as good.", n=n) if n == 1 else T("{n} pieces marked as good.", n=n), "success")
    return redirect(url_for("aufbereitungen", tab="gut"))


def aufbereitung_oder_404(c, stueck_id):
    s = c.execute(f"SELECT f.*, s.titel, s.ordner, {AUF_IM_BESTAND} im_bestand {AUF_VON} WHERE f.stueck=?", (stueck_id,)).fetchone()
    if s is None:
        abort(404)
    return s


@app.route("/aufbereitung/<int:stueck_id>")
def aufbereitung_ansicht(stueck_id):
    c = get_db()
    s = aufbereitung_oder_404(c, stueck_id)
    try:
        seiten = json.loads((AUFBEREITET / str(stueck_id) / "seiten.json").read_text("utf-8"))
    except (OSError, ValueError):
        abort(404)
    r = c.execute(f"SELECT f.stueck {AUF_VON} WHERE f.entscheidung IS NULL AND f.stueck != ?"
                  " ORDER BY f.funde = 0, f.stueck < ?, f.stueck LIMIT 1", (stueck_id, stueck_id)).fetchone()
    probe = {n["seite"]: n for n in c.execute("SELECT * FROM auf_noten WHERE stueck=? AND stand=? AND seite>0", (stueck_id, s["am"]))}
    for k, p in enumerate(seiten, 1):
        p["grund"] = gruende.zeigen(p.get("grund"))
        if k in probe:
            p["gleich"], p["probe"] = probe[k]["gleich"], probe[k]["text"]
    return render_template("aufbereitung.html", s=s, seiten=seiten, GRENZE=notenprobe.GRENZE, weiter=r[0] if r else None, WAHL=AUF_WAHL,
                           spielbar=(AUFBEREITET / str(stueck_id) / "spiel.json").is_file())


def noten_hinweise(stueck_id, ordner=None):
    """Stellen zum Pruefen; Player und Pruefbereich gehen auch ohne sie"""
    try:
        import pruefhinweise
        return pruefhinweise.holen(stueck_id, ordner or AUFBEREITET / str(stueck_id))
    except Exception:
        app.logger.exception("Notenpruefung %s", stueck_id)
        return dict(seiten=[], hinweise=[])


@app.route("/aufbereitung/<int:stueck_id>/hinweise.json")
def aufbereitung_hinweise(stueck_id):
    """Wird nachgeladen, damit die Seite nicht auf die Pruefung wartet"""
    aufbereitung_oder_404(get_db(), stueck_id)
    return jsonify(noten_hinweise(stueck_id))


# Stuecke ohne Aufbereitung (digital gesetzt oder schon sauber), siehe aufbereitung/spielquelle.py
SPIELBAR = Path(os.environ.get("NOTEN_SPIELBAR") or AUFBEREITET.parent / "spielbar")
NUR_SPIEL = "SELECT id stueck, titel, ordner, seiten, sha1 am FROM stueck WHERE status NOT IN('fehlt','verschoben')"


def spielort(c, stueck_id):
    """(Zeile, Ordner, aufbereitet) eines abspielbaren Stuecks; die aufbereitete Fassung hat Vorrang"""
    s = c.execute(f"SELECT f.*, s.titel, s.ordner {AUF_VON} WHERE f.stueck=?", (stueck_id,)).fetchone()
    if s and (AUFBEREITET / str(stueck_id) / "spiel.json").is_file():
        return s, AUFBEREITET / str(stueck_id), True
    s = c.execute(NUR_SPIEL + " AND id=?", (stueck_id,)).fetchone()
    if s is None or not (SPIELBAR / str(stueck_id) / "spiel.json").is_file():
        abort(404)
    return s, SPIELBAR / str(stueck_id), False


@app.route("/abspielen")
def abspielen():
    """Liste der Stuecke, fuer die Spieldaten vorliegen"""
    c = get_db()
    nummern = lambda o: [int(p.parent.name) for p in o.glob("*/spiel.json") if p.parent.name.isdigit()]
    da = nummern(AUFBEREITET)
    stuecke = c.execute(f"SELECT f.*, s.titel, s.ordner {AUF_VON} WHERE f.stueck IN ({','.join('?' * len(da))})", da).fetchall()
    schon = {s["stueck"] for s in stuecke}
    nur = [i for i in nummern(SPIELBAR) if i not in schon]
    stuecke += c.execute(f"{NUR_SPIEL} AND id IN ({','.join('?' * len(nur))})", nur).fetchall()
    stuecke.sort(key=lambda s: (s["titel"] or "").casefold())
    return render_template("abspielen.html", stuecke=stuecke)


@app.route("/abspielen/<int:stueck_id>")
def player(stueck_id):
    """Noten abspielen, der Strich laeuft ueber die Seiten"""
    s, ordner, aufbereitet = spielort(get_db(), stueck_id)
    try:
        seiten = json.loads((ordner / "seiten.json").read_text("utf-8"))
        stand = int((ordner / "spiel.json").stat().st_mtime)
    except (OSError, ValueError):
        abort(404)
    hinweise = noten_hinweise(stueck_id, ordner)["hinweise"]
    return render_template("player.html", s=s, seiten=seiten, stand=stand, hinweise=hinweise, aufbereitet=aufbereitet)


@app.route("/abspielen/<int:stueck_id>/seite/<int:nr>")
def player_bild(stueck_id, nr):
    _, ordner, _ = spielort(get_db(), stueck_id)
    datei_ = ordner / f"neu_{nr}{'_klein' if request.args.get('klein') else ''}.webp"
    if not datei_.is_file():
        abort(404)
    return send_file(datei_, max_age=3600 if request.args.get("v") else 0)


@app.route("/abspielen/<int:stueck_id>/noten.json")
def player_daten(stueck_id):
    _, ordner, _ = spielort(get_db(), stueck_id)
    return send_file(ordner / "spiel.json", mimetype="application/json")


@app.route("/abspielen/<int:stueck_id>/akkorde.json")
def player_akkorde(stueck_id):
    """Vorgeschlagene Akkordsymbole; beim ersten Mal wird nachgesehen, ob schon welche gedruckt sind (einige Sekunden)"""
    c = get_db()
    _, ordner, _ = spielort(c, stueck_id)
    import akkordvorschlag
    return jsonify(akkordvorschlag.fuer_player(c, stueck_id, ordner))


@app.route("/abspielen/<int:stueck_id>/akkorde.pdf")
def player_akkorde_pdf(stueck_id):
    """Noten mit den vorgeschlagenen Akkorden darueber; nur, wo keine gedruckt sind"""
    c = get_db()
    s, ordner, _ = spielort(c, stueck_id)
    import akkordpdf
    import akkordvorschlag
    akkorde = akkordvorschlag.fuer_player(c, stueck_id, ordner)["akkorde"]
    if not akkorde:
        abort(404)
    ziel = K.TEMP / "export" / str(stueck_id)
    ergebnis = ziel / "akkorde.pdf"
    with PDFIUM:
        stand = akkordpdf.erzeuge(akkordpdf.vorlage(ordner, ziel / "vorlage.pdf"), akkorde, akkordpdf.lagen_laden(ordner), ergebnis)
    app.logger.info("Akkord-PDF %s: %s gesetzt, %s ohne Platz", stueck_id, stand["gesetzt"], stand["weggelassen"])
    return send_file(ergebnis, mimetype="application/pdf", as_attachment=True, download_name=T("{title} (chords).pdf", title=s["titel"]), max_age=0)


@app.route("/abspielen/<int:stueck_id>/export.<art>")
def player_export(stueck_id, art):
    """Gelesene Noten als MusicXML oder MIDI, frisch aus den Seiten zusammengesetzt"""
    if art not in ("musicxml", "mid"):
        abort(404)
    s, ordner, _ = spielort(get_db(), stueck_id)
    import export.__main__ as ausgabe
    ziel = K.TEMP / "export" / str(stueck_id)
    try:
        ausgabe.exportieren(stueck_id, ziel, quelle=ordner.parent)
    except FileNotFoundError:
        abort(404)
    typ = "audio/midi" if art == "mid" else "application/vnd.recordare.musicxml+xml"
    return send_file(ziel / f"{stueck_id}.{art}", mimetype=typ, as_attachment=True, download_name=f"{s['titel']}.{art}", max_age=0)


@app.route("/aufbereitung/<int:stueck_id>/bild/<art>/<int:nr>")
def aufbereitung_bild(stueck_id, art, nr):
    if art not in ("orig", "neu", "farbe"):
        abort(404)
    datei_ = AUFBEREITET / str(stueck_id) / f"{art}_{nr}{'_klein' if request.args.get('klein') else ''}.webp"
    if not datei_.is_file():
        abort(404)
    return send_file(datei_, max_age=3600 if request.args.get("v") else 0)


@app.route("/aufbereitung/<int:stueck_id>/entscheiden", methods=["POST"])
def aufbereitung_entscheiden(stueck_id):
    """Merkt sich die Entscheidung; die neue Fassung setzt der Arbeitsprozess ein, das Original kommt hier sofort zurueck."""
    c = get_db()
    s = aufbereitung_oder_404(c, stueck_id)
    wahl = request.form.get("wahl")
    if s["im_bestand"]:
        if wahl != "original":
            abort(400)
        try:
            with PDFIUM:
                tausch.zurueck(c, stueck_id)
        except ValueError as e:
            flash(str(e), "danger")
        else:
            flash(T("The original is back in the library."), "success")
        return redirect(url_for("aufbereitung_ansicht", stueck_id=stueck_id))
    if wahl == "offen":
        c.execute("UPDATE aufbereitung SET entscheidung=NULL, entschieden=NULL WHERE stueck=?", (stueck_id,))
        c.commit()
        return redirect(url_for("aufbereitung_ansicht", stueck_id=stueck_id))
    if wahl not in AUF_WAHL:
        abort(400)
    c.execute("UPDATE aufbereitung SET entscheidung=?, entschieden=? WHERE stueck=?", (wahl, time.time(), stueck_id))
    c.commit()
    flash(T("Noted. The new version will soon move into the library, the original into the archive.") if wahl == "neu" else T("Noted. The original stays."), "success")
    return redirect(url_for("aufbereitungen"))


# ---------------------------------------------------------------------------
# Dateinamen
# ---------------------------------------------------------------------------

NAMEN_TABS = {"umbenannt": T("Renamed automatically"), "geplant": T("Still to come"), "bleibt": T("Left unchanged"), "ki": T("AI suggestions")}
NAMEN_ERKLAERT = {
    "umbenannt": T("These files have already been renamed automatically. If the new name is right, there is nothing to do. Otherwise restore the old name or enter a different one."),
    "geplant": T("These files still have their old name and will be renamed automatically. The field shows the planned name."),
    "bleibt": T("These files still have their old name, because the program was not sure or because you wanted it that way. You can enter a new name."),
    "ki": T("These files still have their current name. Decide whether it stays, whether the AI suggestion applies or enter your own name.")}


@app.route("/hilfe")
def hilfe():
    return render_template("hilfe.html")


# Schalter: alle ab Werk aus. (Name im Zustand, Titel, was passiert)
SCHALTER = [
    ("aufbereiten", T("Restore poor scans"), T("Cleanly redraws notes, staff lines and text. The result stays inside the program at first; your files are not changed.")),
    ("tauschen", T("Put restored versions into the sheet music folder"), T("Replaces the file when the cross-check is good. The original goes into the archive first and can be brought back.")),
    ("raender_ausblenden", T("Hide white margins"), T("Sets the visible area in PDFs. The content stays complete.")),
    ("inhaltsverzeichnis", T("Add tables of contents"), T("Collections without a table of contents get one listing the songs found.")),
    ("auto_aussortieren", T("Set aside certain duplicates"), T("Moves the weaker version to _Duplicates when all pages are identical. Nothing is deleted.")),
    ("umbenennen", T("Name files consistently"), T("Pattern: title – musical, film or performer – composer [version]. Every rename can be undone.")),
    ("titel_ki", T("Let the AI correct clumsy titles"), T("Needs an API key and consistent file names switched on. Sends file name, folder, printed title and lyrics to Anthropic, in unclear cases also the first page. Only well-supported corrections are applied; the rest appears as a suggestion under File names.")),
]

@app.route("/einstellungen", methods=["GET", "POST"])
def einstellungen():
    c = get_db()
    if request.method == "POST":
        for name, *_ in SCHALTER:
            neu = name in request.form
            if bool(db.hole(c, name, False)) != neu:
                db.setze(c, name, neu)
        c.commit()
        flash(T("Settings saved."), "success")
        wahl = request.form.get("sprache")                             # "" = automatisch; Feld fehlt = nichts aendern
        if wahl in ("", "de", "en") and wahl != K.env_wert("NOTEN_SPRACHE").lower():
            K.env_setze("NOTEN_SPRACHE", wahl)
            flash(T("The language applies after a restart."), "success")
        neu = request.form.get("ki_schluessel", "").strip()            # leer = nichts aendern; der gespeicherte Wert wird nie angezeigt
        if "ki_entfernen" in request.form:
            K.env_setze("ANTHROPIC_API_KEY", "")
        elif re.fullmatch(r"[A-Za-z0-9_-]{20,300}", neu):
            K.env_setze("ANTHROPIC_API_KEY", neu)
            db.setze(c, "ki_sperre", 0)                                # ein neuer Schluessel darf sofort versucht werden
            c.commit()
        elif neu:
            flash(T("This does not look like an API key. Nothing was changed."), "danger")
        return redirect(url_for("einstellungen"))
    return render_template("einstellungen.html", schalter=[(n, t, h, bool(db.hole(c, n, False))) for n, t, h in SCHALTER], ki=kimodul.stand(c),
                           sprache_wahl=K.env_wert("NOTEN_SPRACHE").lower(), ordner=K.NOTEN, da=K.NOTEN.is_dir(), archiv=K.ARCHIV, nextcloud=K.NEXTCLOUD, datei=K.ENV)


def namen_zahlen(c):
    """Eintraege je Reiter. Von Hand Entschiedenes ist erledigt und zaehlt unter "Umbenannt" nicht mehr mit."""
    zahlen = dict(c.execute("SELECT u.stand,count(*) FROM umbenannt u JOIN datei d ON d.stueck=u.stueck"
                            " WHERE NOT(u.stand='umbenannt' AND coalesce(u.sicherheit,'')='Hand') GROUP BY 1").fetchall())
    zahlen["ki"] = c.execute("SELECT count(DISTINCT t.stueck) FROM titelki t JOIN datei d ON d.stueck=t.stueck WHERE t.stand IN('vorschlag','unsicher')").fetchone()[0]
    return {k: zahlen.get(k, 0) for k in NAMEN_TABS}


@app.route("/dateinamen")
def dateinamen():
    c = get_db()
    tab = request.args.get("tab", "umbenannt")
    tab = tab if tab in NAMEN_TABS else "umbenannt"
    q = request.args.get("q", "").strip()[:200]
    zahlen = namen_zahlen(c)
    muster = "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    if tab == "ki":
        zeilen = c.execute("SELECT t.stueck,t.neu,t.grund,min(d.pfad) AS pfad,s.titel,s.art FROM titelki t JOIN datei d ON d.stueck=t.stueck JOIN stueck s ON s.id=t.stueck"
                           " WHERE t.stand IN('vorschlag','unsicher') AND (t.neu LIKE ? ESCAPE '!' OR d.pfad LIKE ? ESCAPE '!') GROUP BY t.stueck ORDER BY pfad COLLATE NOCASE LIMIT 201",
                           (muster, muster)).fetchall()
    else:
        zeilen = c.execute("SELECT u.*,d.pfad FROM umbenannt u JOIN datei d ON d.stueck=u.stueck WHERE u.stand=? AND (u.alt LIKE ? ESCAPE '!' OR d.pfad LIKE ? ESCAPE '!')"
                       " AND (?<>'' OR u.stand<>'umbenannt' OR coalesce(u.sicherheit,'')<>'Hand')"      # Erledigtes nur noch ueber die Suche
                       " ORDER BY d.pfad COLLATE NOCASE LIMIT 201", (tab, muster, muster, q)).fetchall()
    return render_template("dateinamen.html", tabs=NAMEN_TABS, erklaert=NAMEN_ERKLAERT[tab], tab=tab, q=q, zahlen=zahlen, zeilen=zeilen[:200], mehr=len(zeilen) > 200)


@app.route("/dateinamen/<int:stueck_id>", methods=["POST"])
def dateiname_aendern(stueck_id):
    f = request.form
    weiter = ganzzahl(f.get("weiter"), None)                            # in der Liste beim naechsten Stueck weitermachen
    zurueck = url_for("dateinamen", tab=f.get("tab"), q=f.get("q") or None, _anchor=f"s{weiter}" if weiter else None)

    def fertig(text="", ok=True):                                       # das Skript der Seite will JSON, ohne Skript geht es zurueck zur Liste
        if request.accept_mimetypes.best == "application/json":
            return jsonify(ok=ok, text=text, zahlen=namen_zahlen(get_db()))
        if text:
            flash(text, "success" if ok else "danger")
        return redirect(zurueck)

    if "behalten" in f:                                                 # KI-Vorschlag abgelehnt
        get_db().execute("UPDATE titelki SET stand='erledigt' WHERE stueck=?", (stueck_id,))
        get_db().commit()
        return fertig()
    name = (f.get("zurueck") or f.get("name", "")).strip()[:250]
    if "ki" in f:
        r = get_db().execute("SELECT neu FROM titelki WHERE stueck=?", (stueck_id,)).fetchone()
        name = r["neu"] if r else ""
    try:
        if request.form.get("tab") == "ki" and titelki.bild_benennen(get_db(), stueck_id, name):
            return fertig(T("The file is now called: {name}", name=name))
        ziel = umbenennen.von_hand(get_db(), stueck_id, name)
        return fertig(T("The file is now called: {name}", name=os.path.basename(ziel)))
    except ValueError as e:
        zurueck = url_for("dateinamen", tab=f.get("tab"), q=f.get("q") or None, _anchor=f"s{stueck_id}")
        return fertig(str(e), False)


# ---------------------------------------------------------------------------
# Suche
# ---------------------------------------------------------------------------

SPRACHEN = {"de": T("German"), "en": T("English"), "fr": T("French"), "it": T("Italian"), "es": T("Spanish"),
            "la": T("Latin"), "ohne": T("no lyrics"), "unklar": T("unclear")}
VORZEICHEN = [(0, T("none"))] + [(v, f"{v} ♯") for v in range(1, 8)] + [(-v, f"{v} ♭") for v in range(1, 8)]
TREFFER_MAX = 60


def sammelband_treffer(c, q):
    """Stuecke aus den Inhaltsverzeichnissen des alten Index."""
    muster = wie(q)
    return c.execute(
        "SELECT t.id, t.title, t.page, p.path, p.filename, coalesce(t.work, p.work) work,"
        " (SELECT group_concat(name, ', ') FROM song_persons WHERE song_id = t.id AND role='composer') komponist"
        " FROM toc_entries t JOIN pdf_metadata p ON p.path = t.pdf_path"
        " WHERE t.title LIKE ?1 ESCAPE '!' OR t.work LIKE ?1 ESCAPE '!' OR p.work LIKE ?1 ESCAPE '!'"
        " OR EXISTS (SELECT 1 FROM song_persons sp WHERE sp.song_id = t.id AND sp.name LIKE ?1 ESCAPE '!')"
        " ORDER BY t.title COLLATE NOCASE LIMIT ?2", (muster, TREFFER_MAX + 1)).fetchall()


@app.route("/suche")
def suche_seite():
    c = get_db()
    a = request.args
    werte = {k: a.get(k, "").strip()[:200] for k in ("q", "melodie", "takt", "vorzeichen", "sprache")}
    egal = not a.getlist("tonart_egal") or "1" in a.getlist("tonart_egal")   # Standard: an
    vorzeichen = ganzzahl(werte["vorzeichen"], None)
    treffer, hinweis, gesucht = [], None, any(werte.values())
    if gesucht:
        try:
            import suche
            treffer = suche.finden(c, werte["q"], werte["melodie"], werte["takt"], vorzeichen,
                                   werte["sprache"], egal, TREFFER_MAX + 1)
            for t in treffer:
                if t["band"]:
                    t["link"] = url_for("datei", stueck_id=t["id"], seite=t["seite"]) + f"#page={t['seite']}"
        except ValueError as e:
            hinweis = str(e)
    takte = {r[0] for r in c.execute("SELECT takt FROM anfang WHERE takt != '' UNION SELECT takt FROM lied_anfang WHERE takt != ''")}
    takte = sorted(takte | ({werte["takt"]} - {""}),
                   key=lambda t: tuple(ganzzahl(x, 0) for x in reversed(t.split("/"))))
    da = {s for r in c.execute("SELECT sprache FROM liedtext WHERE sprache != '' UNION SELECT sprache FROM lied WHERE sprache != ''")
          for s in r[0].split("+") if s}
    sprachen = [(k, v) for k, v in SPRACHEN.items() if k in da or k == werte["sprache"]]
    alt = sammelband_treffer(c, werte["q"]) if werte["q"] else []
    return render_template(
        "suche.html", aufbereitet=tausch.zeichen(c), w=werte, egal=egal, gesucht=gesucht, hinweis=hinweis,
        treffer=treffer[:TREFFER_MAX], mehr=len(treffer) > TREFFER_MAX,
        alt=alt[:TREFFER_MAX], alt_mehr=len(alt) > TREFFER_MAX,
        takte=takte, sprachen=sprachen, SPRACHEN=SPRACHEN, VORZEICHEN=VORZEICHEN)


# ---------------------------------------------------------------------------
# Alte Suche, PDF-Übersicht, Review
# ---------------------------------------------------------------------------

@app.route("/search")
def search():
    db = get_db()

    q = request.args.get("q", "").strip()
    genre = request.args.get("genre", "")
    language = request.args.get("language", "").strip()
    instrumentation = request.args.get("instrumentation", "")
    key_sig = request.args.get("key_sig", "").strip()
    time_sig = request.args.get("time_sig", "").strip()
    year = request.args.get("year", "").strip()
    pdf_type = request.args.get("pdf_type", "")
    status = request.args.get("status", "")
    page = max(1, ganzzahl(request.args.get("page"), 1))

    # --- Zweig 1: Songs aus Sammlungen (toc_entries vorhanden) ---
    sql_toc = """
        SELECT
            t.id            AS song_id,
            0               AS is_single,
            t.title,
            t.key_sig,
            t.time_sig,
            t.genre         AS song_genre,
            t.language      AS song_language,
            t.year,
            t.page,
            p.path,
            p.filename,
            COALESCE(t.work, p.work) AS work,
            p.genre         AS pdf_genre,
            p.instrumentation,
            p.language      AS pdf_language,
            p.status,
            p.pdf_type,
            p.quality_score
        FROM toc_entries t
        JOIN pdf_metadata p ON t.pdf_path = p.path
        WHERE 1=1
    """
    params_toc = []

    if q:
        like = f"%{q}%"
        sql_toc += """
            AND (
                t.title LIKE ?
                OR t.work LIKE ?
                OR p.work LIKE ?
                OR EXISTS (
                    SELECT 1 FROM song_persons sp
                    WHERE sp.song_id = t.id AND sp.name LIKE ?
                )
            )
        """
        params_toc += [like, like, like, like]

    if genre:
        sql_toc += " AND (t.genre = ? OR (t.genre IS NULL AND p.genre = ?))"
        params_toc += [genre, genre]

    if language:
        like = f"%{language}%"
        sql_toc += " AND (t.language LIKE ? OR (t.language IS NULL AND p.language LIKE ?))"
        params_toc += [like, like]

    if instrumentation:
        sql_toc += " AND p.instrumentation LIKE ?"
        params_toc.append(f"%{instrumentation}%")

    if key_sig:
        sql_toc += " AND t.key_sig LIKE ?"
        params_toc.append(f"%{key_sig}%")

    if time_sig:
        sql_toc += " AND t.time_sig LIKE ?"
        params_toc.append(f"%{time_sig}%")

    if year:
        sql_toc += " AND t.year LIKE ?"
        params_toc.append(f"%{year}%")

    if pdf_type:
        sql_toc += " AND p.pdf_type = ?"
        params_toc.append(pdf_type)

    if status:
        sql_toc += " AND p.status = ?"
        params_toc.append(status)

    # --- Zweig 2: Einzelstücke ohne toc_entries ---
    sql_single = """
        SELECT
            NULL            AS song_id,
            1               AS is_single,
            p.work          AS title,
            NULL            AS key_sig,
            NULL            AS time_sig,
            p.genre         AS song_genre,
            p.language      AS song_language,
            NULL            AS year,
            1               AS page,
            p.path,
            p.filename,
            NULL            AS work,
            p.genre         AS pdf_genre,
            p.instrumentation,
            p.language      AS pdf_language,
            p.status,
            p.pdf_type,
            p.quality_score
        FROM pdf_metadata p
        WHERE p.status = 'ok'
          AND p.work IS NOT NULL AND p.work != ''
          AND NOT EXISTS (SELECT 1 FROM toc_entries t WHERE t.pdf_path = p.path)
    """
    params_single = []

    if q:
        like = f"%{q}%"
        sql_single += " AND p.work LIKE ?"
        params_single.append(like)

    if genre:
        sql_single += " AND p.genre = ?"
        params_single.append(genre)

    if language:
        like = f"%{language}%"
        sql_single += " AND p.language LIKE ?"
        params_single.append(like)

    if instrumentation:
        sql_single += " AND p.instrumentation LIKE ?"
        params_single.append(f"%{instrumentation}%")

    # key_sig / time_sig / year existieren nicht für Einzelstücke — diese Filter
    # schließen Einzelstücke konsequent aus wenn gesetzt
    if key_sig or time_sig or year:
        sql_single += " AND 0"  # kein Ergebnis aus diesem Zweig

    if pdf_type:
        sql_single += " AND p.pdf_type = ?"
        params_single.append(pdf_type)

    if status:
        sql_single += " AND p.status = ?"
        params_single.append(status)

    # --- UNION ---
    sql = f"SELECT * FROM ({sql_toc} UNION ALL {sql_single})"
    params = params_toc + params_single

    count_sql = f"SELECT COUNT(*) FROM ({sql})"
    total = db.execute(count_sql, params).fetchone()[0]
    total_pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, total_pages)

    final_sql = sql + " ORDER BY title COLLATE NOCASE LIMIT ? OFFSET ?"
    rows = db.execute(final_sql, params + [PER_PAGE, (page - 1) * PER_PAGE]).fetchall()

    # Komponisten nur für toc_entries-Zeilen (Einzelstücke haben keine song_persons)
    composers = {}
    for row in rows:
        if row["song_id"] is not None:
            names = db.execute(
                "SELECT name FROM song_persons WHERE song_id = ? AND role = 'composer' LIMIT 3",
                (row["song_id"],),
            ).fetchall()
            composers[row["song_id"]] = ", ".join(n["name"] for n in names)

    # Distinct values for filter dropdowns
    languages = [r[0] for r in db.execute(
        "SELECT DISTINCT language FROM pdf_metadata WHERE language IS NOT NULL ORDER BY language"
    ).fetchall()]
    instrumentierungen = [r[0] for r in db.execute(
        "SELECT DISTINCT instrumentation FROM pdf_metadata"
        " WHERE instrumentation IS NOT NULL ORDER BY instrumentation COLLATE NOCASE"
    ).fetchall()]

    return render_template(
        "search.html",
        rows=rows,
        composers=composers,
        q=q,
        genre=genre,
        language=language,
        instrumentation=instrumentation,
        key_sig=key_sig,
        time_sig=time_sig,
        year=year,
        pdf_type=pdf_type,
        status=status,
        page=page,
        total_pages=total_pages,
        total=total,
        genres=GENRES,
        instrumentierungen=instrumentierungen,
        pdf_typen=PDF_TYPEN,
        stati=STATI,
        languages=languages,
    )


@app.route("/song/<int:song_id>", methods=["GET", "POST"])
def song_detail(song_id):
    db = get_db()

    if request.method == "POST":
        action = request.form.get("action", "")

        if action == "save_song":
            db.execute(
                """UPDATE toc_entries SET title=?, key_sig=?, time_sig=?, genre=?,
                   language=?, year=?, page=? WHERE id=?""",
                (
                    request.form.get("title", "").strip() or None,
                    request.form.get("key_sig", "").strip() or None,
                    request.form.get("time_sig", "").strip() or None,
                    request.form.get("genre", "").strip() or None,
                    request.form.get("language", "").strip() or None,
                    request.form.get("year", "").strip() or None,
                    ganzzahl(request.form.get("page"), 0) or None,
                    song_id,
                ),
            )
            db.commit()
            flash(T("Piece saved."), "success")

        elif action == "add_person":
            role = request.form.get("role", "").strip()
            name = request.form.get("name", "").strip()
            if role and name:
                db.execute(
                    "INSERT INTO song_persons (song_id, role, name) VALUES (?, ?, ?)",
                    (song_id, role, name),
                )
                db.commit()
                flash(T("Person added."), "success")

        elif action == "delete_person":
            person_id = request.form.get("person_id")
            if person_id:
                db.execute("DELETE FROM song_persons WHERE id = ?", (person_id,))
                db.commit()
                flash(T("Person deleted."), "success")

        return redirect(url_for("song_detail", song_id=song_id))

    song = db.execute("SELECT * FROM toc_entries WHERE id = ?", (song_id,)).fetchone()
    if song is None:
        flash(T("Piece not found."), "danger")
        return redirect(url_for("search"))

    pdf = db.execute(
        "SELECT * FROM pdf_metadata WHERE path = ?", (song["pdf_path"],)
    ).fetchone()

    persons = db.execute(
        "SELECT * FROM song_persons WHERE song_id = ? ORDER BY role, name",
        (song_id,),
    ).fetchall()

    # Other toc_entries of same PDF
    siblings = db.execute(
        "SELECT id, title, page FROM toc_entries WHERE pdf_path = ? AND id != ? ORDER BY page",
        (song["pdf_path"], song_id),
    ).fetchall()

    return render_template(
        "song_detail.html",
        song=song,
        pdf=pdf,
        persons=persons,
        siblings=siblings,
        genres=GENRES,
        rollen=ROLLEN,
    )


@app.route("/overview")
def overview():
    db = get_db()

    status = request.args.get("status", "")
    genre = request.args.get("genre", "")
    only_review = request.args.get("only_review", "")

    sql = "SELECT * FROM pdf_metadata WHERE 1=1"
    params = []

    if status:
        sql += " AND status = ?"
        params.append(status)

    if genre:
        sql += " AND genre = ?"
        params.append(genre)

    if only_review:
        sql += " AND needs_review = 1 AND manual_check = 0"

    sql += " ORDER BY filename COLLATE NOCASE"
    pdfs = db.execute(sql, params).fetchall()

    # Count toc_entries per PDF
    counts = {}
    for row in db.execute(
        "SELECT pdf_path, COUNT(*) AS cnt FROM toc_entries GROUP BY pdf_path"
    ).fetchall():
        counts[row["pdf_path"]] = row["cnt"]

    review_count = db.execute(
        "SELECT COUNT(*) FROM pdf_metadata WHERE needs_review = 1 AND manual_check = 0"
    ).fetchone()[0]

    return render_template(
        "overview.html",
        pdfs=pdfs,
        counts=counts,
        status=status,
        genre=genre,
        only_review=only_review,
        review_count=review_count,
        genres=GENRES,
        stati=STATI,
    )


@app.route("/review")
def review_queue():
    db = get_db()

    pdfs = db.execute(
        """SELECT * FROM pdf_metadata
           WHERE needs_review = 1 AND manual_check = 0
           ORDER BY confidence_score ASC"""
    ).fetchall()

    counts = {}
    for row in db.execute(
        "SELECT pdf_path, COUNT(*) AS cnt FROM toc_entries GROUP BY pdf_path"
    ).fetchall():
        counts[row["pdf_path"]] = row["cnt"]

    return render_template(
        "review.html",
        pdfs=pdfs,
        counts=counts,
        review_count=len(pdfs),
    )


@app.route("/api/pdf/manual_check", methods=["PATCH"])
def api_toggle_manual_check():
    daten = request.get_json(silent=True) if request.is_json else request.form
    pdf_path = daten.get("path", "") if hasattr(daten, "get") else ""
    if not pdf_path:
        abort(400)
    db = get_db()
    row = db.execute(
        "SELECT manual_check FROM pdf_metadata WHERE path = ?", (pdf_path,)
    ).fetchone()
    if row is None:
        abort(404)
    new_val = 0 if row["manual_check"] else 1
    db.execute(
        "UPDATE pdf_metadata SET manual_check = ? WHERE path = ?", (new_val, pdf_path)
    )
    db.commit()
    if request.is_json:
        return jsonify({"manual_check": new_val})
    zurueck = urlsplit(request.referrer or "")
    return redirect(request.referrer if zurueck.netloc == request.host else url_for("overview"))


@app.route("/api/review_queue")
def api_review_queue():
    db = get_db()
    rows = db.execute(
        """SELECT path, filename, work, genre, confidence_score, quality_score,
                  pdf_type, status
           FROM pdf_metadata
           WHERE needs_review = 1 AND manual_check = 0
           ORDER BY confidence_score ASC"""
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/pdf_detail", methods=["GET", "POST"])
def pdf_detail():
    """Show all toc_entries for a specific PDF."""
    db = get_db()
    pdf_path = request.args.get("path", "") or request.form.get("path", "")

    if request.method == "POST" and request.form.get("action") == "toggle_manual_check":
        row = db.execute(
            "SELECT manual_check FROM pdf_metadata WHERE path = ?", (pdf_path,)
        ).fetchone()
        if row:
            db.execute(
                "UPDATE pdf_metadata SET manual_check = ? WHERE path = ?",
                (0 if row["manual_check"] else 1, pdf_path),
            )
            db.commit()
        return redirect(url_for("pdf_detail", path=pdf_path))

    pdf = db.execute(
        "SELECT * FROM pdf_metadata WHERE path = ?", (pdf_path,)
    ).fetchone()
    if pdf is None:
        flash(T("PDF not found."), "danger")
        return redirect(url_for("overview"))

    entries = db.execute(
        "SELECT * FROM toc_entries WHERE pdf_path = ? ORDER BY page",
        (pdf_path,),
    ).fetchall()

    composers = {}
    for e in entries:
        names = db.execute(
            "SELECT name FROM song_persons WHERE song_id = ? AND role = 'composer' LIMIT 3",
            (e["id"],),
        ).fetchall()
        composers[e["id"]] = ", ".join(n["name"] for n in names)

    return render_template(
        "pdf_detail.html",
        pdf=pdf,
        entries=entries,
        composers=composers,
    )


@app.route("/open_pdf")
def open_pdf():
    path = request.args.get("path", "")
    ziel = in_noten(path) if path else None
    if path and ziel is None:                                         # der alte Index kennt noch frueheren Ordner und Namen
        p = str(path).replace("/", "\\").removeprefix(str(K.NOTEN) + "\\")
        p = p.split("\\", 1)[1] if p.startswith("von ") and "\\" in p else p
        r = get_db().execute("SELECT d.pfad FROM umbenannt u JOIN datei d ON d.stueck=u.stueck WHERE u.alt=?", (p,)).fetchone()
        ziel = in_noten(r[0] if r else p)
    if ziel is None or ziel.suffix.lower() != ".pdf":
        abort(404)
    return send_file(ziel, mimetype="application/pdf")


def main():
    if sys.stderr is None:                     # pythonw: Ausgaben in eine Logdatei
        K.DB.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(K.DB.parent / "server.log", "a", encoding="utf-8", buffering=1)
    from waitress import serve
    # Eigener Socket mit exklusiver Bindung: SO_REUSEADDR liesse unter Windows zwei Server zu.
    sock = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", K.PORT))
    except OSError:
        sock.close()
        print(f"Auf Port {K.PORT} läuft schon ein Server – nichts zu tun.", file=sys.stderr)
        sys.exit(1)
    db.verbinden().close()
    print(f"Sheet Music Restorer: http://127.0.0.1:{K.PORT}/", file=sys.stderr)
    serve(app, sockets=[sock], threads=8)


if __name__ == "__main__":
    main()
