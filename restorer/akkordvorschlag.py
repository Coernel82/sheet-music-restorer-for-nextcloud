"""Akkordvorschlaege fuer den Player: nur fuer Stuecke, in denen noch keine Akkordsymbole gedruckt sind.
Ob welche gedruckt sind, sagt akkorddruck.py (einmal je Stueck, gemerkt neben den Spieldaten), die Vorschlaege rechnet akkorde.py aus den gelesenen Noten."""
import json

import akkorde
import bild
from sprache import T


def gedruckt(c, sid, ordner):
    """'ja' | 'nein' | 'unsicher'"""
    merk = ordner / "akkorddruck.json"
    sha = c.execute("SELECT sha1, seiten FROM stueck WHERE id=?", (sid,)).fetchone()
    try:
        d = json.loads(merk.read_text("utf-8"))
        if d["sha1"] == sha[0]:
            return d["akkorde"]
    except (OSError, ValueError, KeyError):
        pass
    import akkorddruck
    u = akkorddruck.stueck(bild.dateien(c, sid), sha[1])["akkorde"]
    merk.write_text(json.dumps({"sha1": sha[0], "akkorde": u}), "utf-8")
    return u


def stelle(takt, zeit):
    """waagerechte Lage einer Zaehlzeit (Viertel ab Taktanfang) im Takt, 0 bis 1 der Seitenbreite"""
    p = takt["punkte"]
    for (v0, x0), (v1, x1) in zip(p, p[1:]):
        if zeit <= v1:
            return x0 + (x1 - x0) * max(0., zeit - v0) / (v1 - v0) if v1 > v0 else x0
    return p[-1][1]


def fuer_player(c, sid, ordner):
    """-> dict(gedruckt, akkorde=[dict(seite ab 0, x, y, text, sicher)]); x und y als Anteil der Seite"""
    u = gedruckt(c, sid, ordner)
    if u == "ja":
        return dict(gedruckt=u, akkorde=[])
    dateien = sorted(ordner.glob("neu_*.musicxml"), key=lambda p: int(p.stem.split("_")[1]))
    dateien = [g if (g := p.with_name(p.name.replace("neu_", "stimmen_"))).is_file() else p for p in dateien]      # richtig zugeordnete Zeilen, wie im Export
    spiel = json.loads((ordner / "spiel.json").read_text("utf-8"))
    orte = [(k, t) for k, s in enumerate(spiel["seiten"]) for t in s["takte"]]
    ein = akkorde.aus_musicxml(dateien) if dateien else None
    if not ein or len(ein["takte"]) != len(orte):              # Taktzaehlung passt nicht zur Lage: lieber nichts als falsche Stellen
        return dict(gedruckt=u, akkorde=[], fehler=T("Bars and pages do not match"))
    aus = []
    for takt, zeit, text, sicher in akkorde.vorschlag(**ein):
        k, t = orte[takt - 1]
        z, n = map(int, ein["takte"][takt - 1][2].split("/"))
        schlag = (3 if n >= 8 and z % 3 == 0 and z > 3 else 1) * 4 / n     # wie akkorde.raster: 6/8 zaehlt punktierte Viertel
        aus.append(dict(seite=k, x=round(stelle(t, (zeit - 1) * schlag), 4), y=t["o"], text=text, sicher=sicher))
    return dict(gedruckt=u, akkorde=aus)
