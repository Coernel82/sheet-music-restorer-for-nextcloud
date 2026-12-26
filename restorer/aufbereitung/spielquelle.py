"""Spielquelle fuer Stuecke ohne Aufbereitung (digital gesetzt oder schon sauber): dieselben Eingaben fuer spieldaten.py wie aus der
Aufbereitung, aber die Seite bleibt, wie sie ist. Gemessen werden nur Systeme, Koepfe und Bilder (hier), gelesen wird spaeter vom
Arbeitsprozess mit homr (lese_schritt). Ziel ist temp/spielbar/<Stueck>/, die Tabelle aufbereitung bleibt unberuehrt: es gibt nichts zu entscheiden.

spielquelle.py <Stueck> [Zielwurzel]   misst ein Stueck; liest Datenbank und Noten nur"""
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import time

HIER = pathlib.Path(__file__).resolve().parent
BESTAND = next(q for p in (HIER, *HIER.parents) for q in (p, p / "restorer") if (q / "konfig.py").is_file())
sys.path[:0] = [p for p in (str(BESTAND), str(BESTAND / "aufbereitung")) if p not in sys.path]

import auswahl  # noqa: E402
import konfig as K  # noqa: E402

FASSUNG = 1                        # hochzaehlen, wenn besser gemessen wird: dann wird neu gemessen und neu gelesen
ORDNER = pathlib.Path(os.environ.get("NOTEN_SPIELBAR", K.TEMP / "spielbar"))
DPI = 400                          # wie die Aufbereitung: homr und die Schwellen in spieldaten sind daran gemessen
# andere Gruende fuer "ausgelassen" in auf_lauf: jeder sonst heisst, alle Seiten bleiben, wie sie sind (Farbe oder schon sauberer Druck)
UNBRAUCHBAR = ("nur leere Seiten", "Datei ist beschädigt")

TABELLE = """CREATE TABLE IF NOT EXISTS spielbar_lauf(  -- Player ohne Aufbereitung, siehe aufbereitung/spielquelle.py
  stueck INTEGER PRIMARY KEY, sha1 TEXT, fassung INTEGER,
  stand TEXT,                        -- gemessen (wartet auf homr) | fertig | ausgelassen | fehler
  grund TEXT, am REAL)"""


# ---- Messen ---------------------------------------------------------------
def bild_der_seite(i, n):
    """Seite n ('3', Doppelseite '3a') als Graubild. Digital gesetzt: nur rendern und breite Raender abschneiden, nichts reinigen.
    Scans laufen wie in der Aufbereitung durch vorstufe.seite (Scanraender, Lochung)"""
    import numpy as np
    import putzen
    import vorstufe
    import foto
    c = sqlite3.connect(f"file:{pathlib.Path(K.DB).as_posix()}?mode=ro", uri=True)
    try:
        vektor = c.execute("SELECT vektor FROM stueck WHERE id=?", (i,)).fetchone()[0]
    finally:
        c.close()
    if not vektor or not n.isdigit():
        return vorstufe.seite(i, n, DPI)
    d = foto.aufrecht(foto.dokument(i))
    try:
        s = d[int(n) - 1]
        u = min(vorstufe.blattmass(*s.get_size()), 842 / max(s.get_size()))     # hoechstens A4: groessere Blaetter brauchen ueber 2 GB
        r = lambda z: np.squeeze(s.render(scale=u * z * DPI / 72, grayscale=True).to_numpy()).copy()
        g, z = vorstufe.beschnitt(r, DPI)
        putzen.RASTER = vorstufe.raster(s, u * z * DPI)
        return g
    finally:
        d.close()


def messen(g, merk):
    """Graubild -> (abzulegendes Bild, lage) oder None ohne Notensystem. Entzerrt wie die Aufbereitung (bei geradem Druck ohne Wirkung),
    gezeichnet wird nichts: die Formen dienen nur dazu, die Koepfe zu finden"""
    import numpy as np
    import geometrie
    import putzen
    import spieldaten
    merk = pathlib.Path(merk)
    merk.unlink(missing_ok=True)
    putzen.MERK = str(merk)
    try:
        putzen.putzen(g, DPI, form=False)
        if not merk.is_file():
            return None
        with np.load(merk, allow_pickle=True) as z:
            z = {k: z[k] for k in z.files}
    finally:
        putzen.MERK = None
        merk.unlink(missing_ok=True)
    li = [tuple(x) for x in z["l"]]
    if not li:
        return None
    return z["orig"], spieldaten.lage(z["l"], (*z["b"].shape, koepfe(z, li)), z["orig"].shape[1])


def koepfe(z, li):
    """volle und hohle Koepfe als Umrisse. Nur die Kopfsuche der Aufbereitung, nicht geometrie.glaetten: der Player braucht je Kopf
    bloss die Spalte, das volle Nachzeichnen kostete je Seite ein Vielfaches an Zeit und Speicher"""
    import numpy as np
    import geometrie
    import hohl
    q = float(np.median([x[3] for x in li]))
    k, F = geometrie.koepfe(z["b"], q)
    if not F:
        return []
    k = [c for c in k if any(v[0] - 9 * q < c[1] < v[-1] + 9 * q for _, _, v, _ in li)]      # weit ab von jedem System steht nur Text
    k = [c for c in k if not any(x0 - .5 * q < c[0] < x0 + 2.3 * q and v[0] - .3 * q < c[1] < v[-1] + .3 * q for x0, _, v, _ in li)]   # Schluessel
    se = geometrie.senkrecht(z["b"], q, k, F[0])
    # abseits der Systeme braucht ein voller Kopf einen Hals, sonst ist es ein Buchstabe (Akkordsymbol, Liedtext)
    k = [c for c in k if any(x0 - q < c[0] < x1 + q and v[0] - 1.3 * q < c[1] < v[-1] + 1.3 * q for x0, x1, v, _ in li) or geometrie.am_hals(*c, F[0], q, se)]
    aus = [geometrie.ell(x, y, *F) for x, y in k]
    try:                                         # Halbe und Ganze
        aus += [geometrie.ell(x, y, *P[:3]) for P, ks, _ in hohl.hohle(z["roh"].copy(), q, F, se, li, k) for x, y in ks]
    except Exception as e:                       # dann laeuft der Strich an ihnen gleichmaessig vorbei
        print("hohle Koepfe", type(e).__name__, e, file=sys.stderr)
    return aus


def seiten_liste(c, i, anzahl):
    """wie die Aufbereitung: Doppelseiten geteilt, leere Seiten weg"""
    import db
    import vorstufe
    leer = set(db.befund(c, i, False)["leer"])
    return [n for n in vorstufe.seiten(i, anzahl) if int(n.rstrip("ab")) not in leer]


def stueck(c, i, wurzel=ORDNER, nur=None):
    """Stueck messen und unter <wurzel>/<i>/ ablegen -> (stand, grund); c nur lesend benutzt"""
    import cv2
    s = c.execute("SELECT seiten FROM stueck WHERE id=?", (i,)).fetchone()
    z = pathlib.Path(wurzel) / str(i)
    shutil.rmtree(z, ignore_errors=True)
    z.mkdir(parents=True, exist_ok=True)
    S, ohne = [], []
    for n in nur or seiten_liste(c, i, s[0]):
        m = messen(bild_der_seite(i, n), z / "merk.npz")
        if m is None:                            # Titelblatt, Textseite: nichts zu spielen
            ohne.append(n)
            continue
        bild, lage = m
        k = len(S) + 1
        H, W = bild.shape
        for name, b, q in ((f"neu_{k}", bild, 88), (f"neu_{k}_klein", cv2.resize(bild, (320, round(320 * H / W)), interpolation=cv2.INTER_AREA), 80)):
            if k == 1 or not name.endswith("klein"):
                cv2.imencode(".webp", b, [cv2.IMWRITE_WEBP_QUALITY, q])[1].tofile(z / f"{name}.webp")
        (z / f"lage_{k}.json").write_text(json.dumps(lage), "utf-8")
        S.append(dict(b=W, h=H, funde=[], art="original", grund="ohne Aufbereitung", quelle=n))
    if not S:
        shutil.rmtree(z, ignore_errors=True)
        return "ausgelassen", "keine Notensysteme gefunden"
    (z / "seiten.json").write_text(json.dumps(S), "utf-8")      # zuletzt: erst damit gilt der Ordner als gemessen
    return "gemessen", f"ohne Noten: Seiten {', '.join(ohne)}" if ohne else ""


# ---- Warteschlange --------------------------------------------------------
def naechstes(c):
    """naechstes zu messendes Stueck: ohne Aufbereitung, und digital gesetzt oder von ihr unveraendert gelassen. Neue zuerst.
    Ausgeblendete Raender aendern die Pruefsumme, nicht das Bild"""
    c.execute(TABELLE)
    return c.execute("""SELECT s.* FROM stueck s LEFT JOIN spielbar_lauf l ON l.stueck=s.id AND l.fassung=?
        WHERE s.art IN('pdf','bild') AND s.status='gelesen' AND s.sammelband=0
        AND (s.vektor=1 OR EXISTS(SELECT 1 FROM auf_lauf a WHERE a.stueck=s.id AND a.sha1=s.sha1 AND a.stand='ausgelassen' AND a.grund NOT IN(?,?)))
        AND NOT EXISTS(SELECT 1 FROM aufbereitung f WHERE f.stueck=s.id)
        AND (l.stueck IS NULL OR l.sha1<>s.sha1 AND NOT EXISTS(SELECT 1 FROM zuschnitt z WHERE z.stueck=s.id AND z.sha_alt=l.sha1 AND z.sha_neu=s.sha1))
        ORDER BY s.prio DESC, s.seiten>12, s.titel COLLATE NOCASE, s.id LIMIT 1""", (FASSUNG, *UNBRAUCHBAR)).fetchone()


def merken(c, i, sha1, stand, grund):
    c.execute(TABELLE)
    c.execute("INSERT OR REPLACE INTO spielbar_lauf VALUES(?,?,?,?,?,?)", (i, sha1, FASSUNG, stand, grund, time.time()))
    c.commit()


def naechste_lesung(c):
    """gemessenes Stueck, das noch auf homr wartet; angefangene und kurze zuerst, damit bald etwas spielbar ist"""
    c.execute(TABELLE)
    return c.execute(f"""SELECT l.stueck, l.sha1, s.titel FROM spielbar_lauf l JOIN stueck s ON s.id=l.stueck
        WHERE l.stand='gemessen' AND s.status='gelesen' AND {auswahl.FREI('spiel', 'l.stueck')} ORDER BY s.prio DESC, l.am, l.stueck LIMIT 1""").fetchone()


def ungelesen(ordner):
    """erste Seite ohne gelesene Noten, 0 = alle gelesen"""
    n = len(json.loads((ordner / "seiten.json").read_text("utf-8")))
    return next((k for k in range(1, n + 1) if not (ordner / f"neu_{k}.musicxml").is_file()), 0)


def entfernen(ordner, k):
    """Seite k aus der Ablage nehmen und die folgenden nachruecken"""
    S = json.loads((ordner / "seiten.json").read_text("utf-8"))
    namen = ("neu_{}.webp", "lage_{}.json", "neu_{}.musicxml")
    for m in (*namen, "neu_{}_klein.webp"):
        (ordner / m.format(k)).unlink(missing_ok=True)
    for j in range(k + 1, len(S) + 1):
        for m in namen:
            if (ordner / m.format(j)).is_file():
                (ordner / m.format(j)).replace(ordner / m.format(j - 1))
    del S[k - 1]
    (ordner / "seiten.json").write_text(json.dumps(S), "utf-8")
    if k == 1 and S:                             # Vorschaubild gehoert zur ersten Seite
        import cv2
        import numpy as np
        b = cv2.imdecode(np.fromfile(ordner / "neu_1.webp", np.uint8), cv2.IMREAD_GRAYSCALE)
        b = cv2.resize(b, (320, round(320 * b.shape[0] / b.shape[1])), interpolation=cv2.INTER_AREA)
        cv2.imencode(".webp", b, [cv2.IMWRITE_WEBP_QUALITY, 80])[1].tofile(ordner / "neu_1_klein.webp")


def lese_schritt(c, p, lesen, spielbar=None, wurzel=ORDNER):
    """eine Seite lesen (kleine Schritte, neue Noten kommen dazwischen); nach der letzten spiel.json erzeugen.
    lesen(bild) -> Antwort des Notenlesers, homr schreibt <bild>.musicxml daneben; spielbar(ordner) = notenprobe.spielbar"""
    i = p["stueck"]
    o = pathlib.Path(wurzel) / str(i)
    try:
        k = ungelesen(o)
    except (OSError, ValueError):                # Ordner geloescht: neu messen
        c.execute("DELETE FROM spielbar_lauf WHERE stueck=?", (i,))
        c.commit()
        return
    if k:
        r = lesen(o / f"neu_{k}.webp")
        (o / f"neu_{k}_teaser.png").unlink(missing_ok=True)
        if r["ok"] and (o / f"neu_{k}.musicxml").is_file():
            return
        if r.get("art") != "NoStaffDetectedError":
            merken(c, i, p["sha1"], "fehler", f"Seite {k}: {r.get('art')}: {r.get('fehler')}"[:200])
            return
        entfernen(o, k)                          # homr findet dort keine Noten
        if json.loads((o / "seiten.json").read_text("utf-8")):
            return
        merken(c, i, p["sha1"], "ausgelassen", "keine lesbaren Noten")
        return
    if spielbar is None:
        import notenprobe
        spielbar = notenprobe.spielbar
    t = spielbar(o)
    merken(c, i, p["sha1"], "fertig" if (o / "spiel.json").is_file() else "fehler", t)


def lesend():
    c = sqlite3.connect(f"file:{pathlib.Path(K.DB).as_posix()}?mode=ro", uri=True, timeout=30)
    c.row_factory = sqlite3.Row
    return c


if __name__ == "__main__":
    import cv2
    cv2.setNumThreads(1)
    i = int(sys.argv[1])
    print(json.dumps(stueck(lesend(), i, pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else ORDNER), ensure_ascii=False))
