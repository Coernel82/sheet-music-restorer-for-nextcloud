"""Grenzfaelle mit bezahlter KI klaeren. Ohne Schluessel in restorer/.env passiert hier nichts, die Faelle warten."""
import base64
import json
import time
from typing import Literal

import cv2

import bild
import db
import konfig as K
from sprache import SPRACHE, T


def schluessel():
    try:
        for z in K.ENV.read_text(encoding="utf-8-sig").splitlines():
            n, _, w = z.partition("=")
            if n.strip() == "ANTHROPIC_API_KEY" and w.strip().strip("\"'"):
                return w.strip().strip("\"'")
    except OSError:
        pass
    return None


def stand(c):
    return dict(schluessel=bool(schluessel()), kosten=round(db.hole(c, "ki_kosten", 0.0), 4), limit=K.KI_LIMIT_USD)


def naechster(c):
    if not schluessel() or db.hole(c, "ki_kosten", 0.0) >= K.KI_LIMIT_USD or time.time() < db.hole(c, "ki_sperre", 0):
        return None
    r = c.execute("SELECT id FROM paar WHERE ki_status='wartet' AND entscheidung IS NULL ORDER BY id LIMIT 1").fetchone()
    return r and r[0]


def _bild(c, s, nr):
    g = bild.rendern(bild.dateien(c, s), nr, 1240, 1754)
    d = base64.standard_b64encode(cv2.imencode(".png", g)[1].tobytes()).decode()
    return dict(type="image", source=dict(type="base64", media_type="image/png", data=d))


def _antwortform():
    from pydantic import BaseModel

    class Antwort(BaseModel):
        begruendung: str
        gleiches_arrangement: Literal["ja", "nein", "unsicher"]
        gleiche_liedtextsprache: Literal["ja", "nein", "unsicher"]
        handschriftliche_eintragungen_a: bool
        handschriftliche_eintragungen_b: bool
        unvollstaendig: Literal["keine", "a", "b", "beide", "unsicher"]
    return Antwort


def klaeren(c, paar, client=None):
    """fragt die KI zu einem Paar und traegt das Ergebnis ein. client nur fuer Tests."""
    import anthropic
    p = c.execute("SELECT * FROM paar WHERE id=?", (paar,)).fetchone()
    inhalt = []
    for n, s in (("A", p["a"]), ("B", p["b"])):
        st = c.execute("SELECT * FROM stueck WHERE id=?", (s,)).fetchone()
        seiten = [r[0] for r in c.execute("SELECT nr FROM seite WHERE stueck=? AND rolle<>'' ORDER BY nr", (s,))][:3] or [1]
        for nr in seiten:
            inhalt += [dict(type="text", text=f"Fassung {n}, Seite {nr} von {st['seiten']} (Dateiname: {st['titel']}):"), _bild(c, s, nr)]
    inhalt.append(dict(type="text", text=(
        "Sind Fassung A und Fassung B dasselbe Arrangement desselben Stücks? Dasselbe heißt: gleiche Tonart, gleiche Besetzung und "
        "Stimmenzahl, gleiche Noten in jeder Stimme. Anderer Seitenumbruch, anderes Schriftbild, Scanqualität oder Stempel sind egal. "
        "Vergleiche einzelne Takte aus mehreren Stimmen, bevor du urteilst. Ist auch die Sprache des Liedtexts gleich "
        "(ohne Liedtext in beiden = ja)? Welche Fassung hat handschriftliche Eintragungen, fehlt einer etwas? "
        f"Automatischer Befund bisher: {p['grund']} Antworte bei Zweifel mit unsicher. Begründung auf {'Deutsch' if SPRACHE == 'de' else 'Englisch'}, höchstens drei Sätze.")))
    client = client or anthropic.Anthropic(api_key=schluessel())
    try:
        r = client.messages.parse(model=K.KI_MODELL, max_tokens=8000, messages=[dict(role="user", content=inhalt)], output_format=_antwortform())
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        db.setze(c, "ki_sperre", time.time() + 86400)                   # Schluessel abgelehnt: nicht weiter probieren
        db.ereignis(c, "fehler", T("The AI key was rejected, next attempt tomorrow at the earliest: {error}", error=type(e).__name__))
        return None
    except anthropic.BadRequestError as e:
        db.setze(c, "ki_sperre", time.time() + 86400)                   # z.B. Guthaben leer; nicht jeden Fall einzeln verbrennen
        db.ereignis(c, "fehler", T("AI request rejected, pausing until tomorrow: {error}", error=str(e)[:200]))
        return None
    except anthropic.APIError as e:
        db.setze(c, "ki_sperre", time.time() + 1800)
        db.ereignis(c, "fehler", T("AI not reachable, pausing for 30 minutes: {error}", error=type(e).__name__))
        return None
    u = r.usage
    db.setze(c, "ki_kosten", db.hole(c, "ki_kosten", 0.0) + (u.input_tokens * K.KI_PREIS[0] + u.output_tokens * K.KI_PREIS[1]) / 1e6)
    a = r.parsed_output if r.stop_reason == "end_turn" else None
    if a is None:
        c.execute("UPDATE paar SET ki_status='fehler',ki_antwort=? WHERE id=?", (T("No answer received ({reason})", reason=r.stop_reason), paar))
        c.commit()
        return None
    urteil, empf = p["urteil"], p["empfehlung"]
    if a.gleiches_arrangement == "nein" or a.gleiche_liedtextsprache == "nein":
        urteil, empf = "fassung", "beide"
    elif a.gleiches_arrangement == a.gleiche_liedtextsprache == "ja":
        urteil = "duplikat"
        wer = "a" if p["besser"] == p["a"] else "b"
        if a.unvollstaendig in ("a", "b"):
            wer = "b" if a.unvollstaendig == "a" else "a"
        empf = "beide" if a.handschriftliche_eintragungen_a or a.handschriftliche_eintragungen_b or a.unvollstaendig in ("beide", "unsicher") else wer
    wort = {"ja": T("yes"), "nein": T("no"), "unsicher": T("unsure"), "a": "a", "b": "b", "beide": T("both")}
    extra = [t for t, w in ((T("markings in A"), a.handschriftliche_eintragungen_a), (T("markings in B"), a.handschriftliche_eintragungen_b),
                            (T("incomplete: {which}", which=wort.get(a.unvollstaendig, a.unvollstaendig)), a.unvollstaendig != "keine")) if w]
    text = a.begruendung + " [" + T("same arrangement: {arrangement}, same language: {language}", arrangement=wort[a.gleiches_arrangement],
                                    language=wort[a.gleiche_liedtextsprache]) + "".join(", " + e for e in extra) + "]"
    c.execute("UPDATE paar SET urteil=?,empfehlung=?,ki_status='fertig',ki_antwort=? WHERE id=? AND entscheidung IS NULL", (urteil, empf, text, paar))
    c.commit()
    db.ereignis(c, "ki", T("Borderline case {pair} resolved: {verdict}", pair=paar, verdict={"duplikat": T("duplicate"), "fassung": T("other version"), "grenzfall": T("borderline case")}.get(urteil, urteil)))
    return urteil
