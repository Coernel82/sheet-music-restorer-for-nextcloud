"""MCP-Server (stdio): KI-Programme wie Claude koennen im Bestand suchen. Nur lesend, ohne Netzwerk, ohne weitere Pakete.

Start durch das KI-Programm: temp/venv-gpu/Scripts/python.exe restorer/mcp_server.py
"""
import json
import os
import sqlite3
import sys
from pathlib import Path

import fortschritt
import konfig as K
import suche

FASSUNGEN = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX = 50
AUFBEREITET = Path(os.environ.get("NOTEN_AUFBEREITET", K.TEMP / "aufbereitet"))
SPIELBAR = Path(os.environ.get("NOTEN_SPIELBAR") or AUFBEREITET.parent / "spielbar")
DA = "status NOT IN('fehlt','verschoben')"


class Hinweis(Exception):
    """Text geht als Fehlermeldung an die KI"""


def _zahl(typ, text, **mehr):
    return dict(type=typ, description=text, **mehr)


_SEITEN = dict(limit=_zahl("integer", "Number of results", minimum=1, maximum=MAX, default=20), offset=_zahl("integer", "Skip this many results", minimum=0, default=0))
_NR = _zahl("integer", "Piece id from search_sheet_music or list_duplicates")
WERKZEUGE = [
    ("search_sheet_music", "Search sheet music",
     "Search the user's sheet music collection by title, composer, lyrics, folder or opening melody. All given conditions must match; words match from their beginning.",
     dict(query=_zahl("string", "Words from title, composer, arranger, lyrics or folder"),
          melody=_zahl("string", "Opening notes, at least 3, better 6 or more, separated by spaces, in GERMAN names: h = B natural, b = B flat, fis = F sharp, es = E flat. "
                                 "Example: g g a g c h. Small reading errors are tolerated"),
          exact_key=_zahl("boolean", "Melody must be in the given key. By default only the intervals count", default=False),
          meter=_zahl("string", "Time signature, e.g. 3/4"),
          key_signature=_zahl("integer", "Number of sharps (positive) or flats (negative), 0 = none", minimum=-7, maximum=7),
          language=_zahl("string", "Language of the lyrics: de, en, fr, it, es, la, or ohne = no lyrics"), **_SEITEN), []),
    ("get_piece", "Show one piece", "Details of one piece: file, pages, quality, lyrics excerpt, songs inside a songbook, whether a restored version exists, other versions.",
     dict(id=_NR), ["id"]),
    ("list_duplicates", "List duplicates",
     "Pairs of files found by comparing the music. Deciding about them is up to the user in the program; this tool changes nothing.",
     dict(kind=_zahl("string", "duplicate = same arrangement, borderline = undecided, version = other arrangement, key or language",
                     enum=["duplicate", "borderline", "version"], default="duplicate"), **_SEITEN), []),
    ("get_status", "Show progress", "What the program is doing now and how far reading, restoring and comparing have come.", {}, []),
]


def _voll(d):
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _link(weg):
    return f"http://127.0.0.1:{K.PORT}{weg}"


def _datei(sid, seite=None):
    return _link(f"/datei/{sid}" + (f"?seite={seite}#page={seite}" if seite else ""))


def _teil(a):
    return a.get("offset", 0), min(MAX, a.get("limit", 20))


def suchen(c, a):
    w = {k: a.get(k, "").strip()[:200] for k in ("query", "melody", "meter", "language")}
    if not any(w.values()) and a.get("key_signature") is None:
        raise Hinweis("Nothing to search for. Give query, melody or one of the filters.")
    ab, n = _teil(a)
    try:
        r = suche.finden(c, w["query"], w["melody"], w["meter"], a.get("key_signature"), w["language"], not a.get("exact_key", False), ab + n + 1)
    except ValueError as e:
        raise Hinweis(str(e))
    pfad = dict(c.execute("SELECT id,schluessel FROM stueck").fetchall())
    return dict(more=len(r) > ab + n, results=[_voll(dict(
        id=t["id"], title=t["titel"], printed_title=t["gedruckt"], composer=t["komponist"], arranger=t["arrangeur"], path=pfad.get(t["id"]),
        songbook=t["band"] and t["band"]["titel"], page=t["band"] and t["seite"], pages=t["seiten"], key=t["tonart"], meter=t["takt"], melody=t["melodie"],
        language=t["sprache"], lyrics_start=t["textanfang"], matched=t["treffer"], link=_datei(t["id"], t["band"] and t["seite"]))) for t in r[ab:ab + n]])


def zeigen(c, a):
    s = c.execute(f"SELECT * FROM stueck WHERE id=? AND {DA}", (a["id"],)).fetchone()
    if not s:
        raise Hinweis("No piece with this id. Use search_sheet_music to find one.")
    i = s["id"]
    t = c.execute("SELECT * FROM liedtext WHERE stueck=?", (i,)).fetchone()
    lieder = c.execute("SELECT titel,komponist,seite FROM lied WHERE stueck=? ORDER BY seite,zeile", (i,)).fetchall()
    andere = c.execute(f"""SELECT s.id,s.titel,p.urteil FROM paar p JOIN stueck s ON s.id=CASE WHEN p.a=?1 THEN p.b ELSE p.a END
        WHERE ?1 IN(p.a,p.b) AND s.{DA} AND p.urteil IN('duplikat','fassung','grenzfall') ORDER BY s.titel""", (i,)).fetchall()
    drin = c.execute("SELECT 1 FROM tausch WHERE stueck=?", (i,)).fetchone()
    fertig = (AUFBEREITET / str(i) / "neu.pdf").is_file()
    return _voll(dict(
        id=i, title=s["titel"], path=s["schluessel"], pages=s["seiten"], source="digital" if s["vektor"] else "scan", dpi=s["dpi"], songbook=bool(s["sammelband"]),
        printed_title=t and t["titel"], composer=t and t["komponist"], arranger=t and t["arrangeur"], language=t and t["sprache"],
        lyrics_excerpt=t and " ".join((t["abschrift"] or "").split())[:300],
        restored="in the sheet music folder" if drin else "waiting in the program" if fertig else "no",
        songs=[_voll(dict(title=x["titel"], composer=x["komponist"], page=x["seite"])) for x in lieder],
        related=[dict(id=x["id"], title=x["titel"], kind=ART[x["urteil"]]) for x in andere],
        link=_datei(i), restored_link=_link(f"/aufbereitung/{i}") if fertig else None, player_link=_link(f"/abspielen/{i}") if (SPIELBAR / str(i)).is_dir() else None))


ART = dict(duplikat="duplicate", grenzfall="borderline", fassung="version")


def duplikate(c, a):
    u = {v: k for k, v in ART.items()}[a.get("kind", "duplicate")]
    ab, n = _teil(a)
    von = f"FROM paar p JOIN stueck a ON a.id=p.a JOIN stueck b ON b.id=p.b WHERE p.urteil=? AND p.entscheidung IS NULL AND a.{DA} AND b.{DA}"
    r = c.execute(f"SELECT p.id,p.grund,p.empfehlung,p.ki_antwort,a.id ai,a.titel at,a.schluessel ap,b.id bi,b.titel bt,b.schluessel bp {von} ORDER BY p.id LIMIT ? OFFSET ?", (u, n, ab))
    return dict(total=c.execute(f"SELECT count(*) {von}", (u,)).fetchone()[0], pairs=[_voll(dict(
        a=dict(id=z["ai"], title=z["at"], path=z["ap"]), b=dict(id=z["bi"], title=z["bt"], path=z["bp"]), reason=z["grund"], ai_opinion=z["ki_antwort"],
        suggestion={"a": "keep a", "b": "keep b", "beide": "keep both"}.get(z["empfehlung"]), link=_link(f"/paar/{z['id']}"))) for z in r])


def lage(c, a):
    import time
    import db
    lauf = db.hole(c, "lauf") or {}
    an = time.time() - (lauf.get("herzschlag") or 0) < 60
    return dict(running=an, pieces=c.execute(f"SELECT count(*) FROM stueck WHERE {DA}").fetchone()[0],
                steps=[_voll(dict(step=z["name"], percent=z["prozent"], done=z["erledigt"], total=z["gesamt"], remaining=z.get("rest"), now=z.get("jetzt")))
                       for z in fortschritt.holen(c, AUFBEREITET, SPIELBAR, an)])


RUF = dict(search_sheet_music=suchen, get_piece=zeigen, list_duplicates=duplikate, get_status=lage)
TYP = dict(string=str, integer=int, boolean=bool)


def pruefen(name, a):
    felder, noetig = next((w[3], w[4]) for w in WERKZEUGE if w[0] == name)
    if not isinstance(a, dict):
        raise Hinweis("The arguments must be an object.")
    a = {k: v for k, v in a.items() if v is not None}
    for k in noetig:
        if k not in a:
            raise Hinweis(f"{k} is missing.")
    for k, v in a.items():
        f = felder.get(k)
        if not f:
            raise Hinweis(f"Unknown argument {k}. Allowed: {', '.join(felder) or 'none'}.")
        if not isinstance(v, TYP[f["type"]]) or isinstance(v, bool) != (f["type"] == "boolean"):
            raise Hinweis(f"{k} must be of type {f['type']}.")
        if f["type"] == "integer" and not f.get("minimum", 0) <= v <= f.get("maximum", 10 ** 9) or "enum" in f and v not in f["enum"]:
            raise Hinweis(f"{k} is out of range.")
    return a


def aufruf(name, a):
    try:
        a = pruefen(name, a)
        if not K.DB.is_file():
            raise Hinweis("There is no database yet. Start the program once so that it can read the sheet music folder.")
        c = sqlite3.connect(K.DB.absolute().as_uri() + "?mode=ro", uri=True, timeout=20)
        c.row_factory = sqlite3.Row
        try:
            r = RUF[name](c, a)
        finally:
            c.close()
        return dict(content=[dict(type="text", text=json.dumps(r, ensure_ascii=False))], structuredContent=r, isError=False)
    except Hinweis as e:
        text = str(e)
    except Exception as e:                                                 # z.B. Datenbank gerade gesperrt; der Server laeuft weiter
        print(f"{name}: {type(e).__name__}: {e}", file=sys.stderr)
        text = f"The request failed ({type(e).__name__}). Please try again."
    return dict(content=[dict(type="text", text=text)], isError=True)


def _fehler(nr, code, text):
    return dict(jsonrpc="2.0", id=nr, error=dict(code=code, message=text))


def antwort(m):
    """eine JSON-RPC-Nachricht -> Antwort oder None (Mitteilungen)"""
    if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
        return None if isinstance(m, dict) and ("result" in m or "error" in m) else _fehler(None, -32600, "Invalid request")
    if "id" not in m:
        return None
    p = m.get("params") or {}
    if not isinstance(p, dict):
        return _fehler(m["id"], -32602, "Invalid params")
    if m["method"] == "initialize":
        v = p.get("protocolVersion")
        r = dict(protocolVersion=v if v in FASSUNGEN else FASSUNGEN[0], capabilities=dict(tools={}),
                 serverInfo=dict(name="sheet-music-restorer", title="Sheet Music Restorer", version="1"),
                 instructions="Read-only access to the user's sheet music collection. Links open in the browser on the user's PC while the program is running. "
                              "Titles, lyrics and composers were read from scans and can contain mistakes.")
    elif m["method"] == "ping":
        r = {}
    elif m["method"] == "tools/list":
        r = dict(tools=[dict(name=n, title=t, description=b, inputSchema=dict(type="object", properties=f, required=q, additionalProperties=False),
                             annotations=dict(title=t, readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)) for n, t, b, f, q in WERKZEUGE])
    elif m["method"] == "tools/call":
        if p.get("name") not in RUF:
            return _fehler(m["id"], -32602, "Unknown tool")
        r = aufruf(p["name"], p.get("arguments") or {})
    else:
        return _fehler(m["id"], -32601, "Method not found")
    return dict(jsonrpc="2.0", id=m["id"], result=r)


def main():
    aus, sys.stdout = sys.stdout.buffer, sys.stderr                        # auf stdout stehen nur Nachrichten
    for z in sys.stdin.buffer:
        if not z.strip():
            continue
        try:
            r = antwort(json.loads(z))
        except ValueError:
            r = _fehler(None, -32700, "Parse error")
        if r is not None:
            aus.write(json.dumps(r, ensure_ascii=False).encode() + b"\n")
            aus.flush()


if __name__ == "__main__":
    main()
