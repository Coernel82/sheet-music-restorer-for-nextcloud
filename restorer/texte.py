"""Liedtext: abschreiben (PDF-Textebene oder Ollama), Sprache fest bestimmen, zwei Texte vergleichen."""
import base64
import http.client
import json
import re
import threading
import unicodedata
import urllib.parse

import cv2
import pypdfium2 as pdfium

import bild
import konfig as K
from sprache import T

W = {
    "de": "und der die das ich du nicht ist mein dein wir ein eine mir dir mich dich auf mit für von wenn dann doch so nur wie was sie er es im am zu den dem noch kein keine immer wird bin bist hast hab sein sind uns euch nun schon aus bei auch war mal",
    "en": "the and you i my me your is are of to in it that we love a for be with all when what this can will not don't i'm it's oh was have on just but she he they there so if know no as from one out like up now our never",
    "fr": "le la les et je tu il elle nous vous un une des du est dans pour pas que qui mon ma ton ta sur avec ce mais ne se au moi toi c'est j'ai sans tout comme quand",
    "it": "il lo la gli e io tu che non un una di mi ti si per con amor amore mio mia tuo cuore del della nel sono sei ma come più se ho quando",
    "es": "el la los las y yo tú que no un una de mi me te se por con amor mío tu corazón del en es soy eres pero como más si cuando para",
    "la": "et in deo dei gloria domine deus pax sanctus agnus qui tollis peccata mundi miserere nobis excelsis terra kyrie eleison christe dominus benedictus venit nomine ave maria gratia plena amen jubilate cantate alleluia hosanna sabaoth pleni sunt caeli tua dona pacem requiem aeternam jesu te laudamus",
}
W = {k: set(v.split()) for k, v in W.items()}
MUSIK = set("soprano alto tenor bass baritone piano voice solo all copyright rights reserved arr arranged music words by used permission international secured moderato andante allegro rit ped mf mp cresc dim tempo verse chorus refrain strophe klavier sopran alt chor".split())


def woerter(t):
    t = re.sub(r"\s*[-\u00ad–_]+\s+", "", " " + (t or "").lower().replace("’", "'") + " ")     # ge - träumt -> geträumt
    return [w.strip("'") for w in re.findall(r"[a-zäöüßàâçéèêëîïôûùæœìòóíúñ']+", t) if w.strip("'")]


def falten(t):
    """klein, ohne Akzente (ä -> a, ß -> ss) und Satzzeichen; gleiche Regel wie in der Nextcloud-App"""
    t = unicodedata.normalize("NFKD", (t or "").replace("ß", "ss").replace("ẞ", "ss")).lower()
    return " ".join(re.findall(r"[^\W_]+", "".join(z for z in t if not unicodedata.combining(z))))


def sprache(t):
    """-> 'de' | 'en' | 'de+en' | ... | 'ohne' (kein Liedtext) | 'unklar'"""
    ws = [w for w in woerter(t) if w not in MUSIK]
    if len(ws) < 4:
        return "ohne"
    # Woerter, die in mehreren Listen stehen, zaehlen anteilig
    p = {k: 0.0 for k in W}
    for w in ws:
        l = [k for k in W if w in W[k]]
        for k in l:
            p[k] += 1 / len(l)
    r = sorted(p, key=p.get, reverse=True)
    if p[r[0]] < max(1.5, .08 * len(ws)):
        return "unklar"
    d = [k for k in r if p[k] >= max(4, .35 * p[r[0]], .08 * len(ws))] or [r[0]]
    return "+".join(sorted(set(d) | {r[0]}))


def aehnlich(a, b):
    """Anteil gemeinsamer Woerter bezogen auf den kuerzeren Text; None, wenn zu kurz"""
    x, y = (set(w for w in woerter(t) if len(w) > 2 and w not in MUSIK) for t in (a, b))
    if min(len(x), len(y)) < 6:
        return None
    return len(x & y) / min(len(x), len(y))


def aus_pdf(pfade, seiten):
    """Textebene digital gesetzter PDFs; None, wenn sie nichts taugt"""
    if pfade[0].suffix.lower() != ".pdf":
        return None
    d = pdfium.PdfDocument(pfade[0])
    try:
        t = "\n".join(d[n - 1].get_textpage().get_text_bounded() for n in seiten)
    finally:
        d.close()
    s = sprache(t)
    # nur bei eindeutigem Befund; "ohne" kann auch heissen, dass der Liedtext als Grafik im PDF steckt
    return None if s in ("ohne", "unklar") or len(woerter(t)) < 25 else (t[:4000], s)


FORM = dict(type="object", properties={k: dict(type="string") for k in ("titel", "komponist", "arrangeur", "liedtext")},
            required=["titel", "komponist", "arrangeur", "liedtext"])
AUFTRAG = ("Dies ist eine Notenseite. Schreibe genau ab, was dasteht; nichts übersetzen, nichts aus dem Gedächtnis ergänzen, "
           "Fehlendes leer lassen. titel: Titel des Stücks. komponist, arrangeur: gedruckte Namen. "
           "liedtext: die ersten etwa 25 Wörter JEDER Textzeile unter den Noten, auch handschriftlich eingetragene "
           "und auch zweite Zeilen in anderer Sprache. Ohne Gesangstext leer lassen.")


def lesen(antwort, form=FORM):
    """Antwort des Modells; bricht sie mitten im Text ab (langer Chorsatz, Wiederholungsschleife), bleibt das bis dahin Gelesene erhalten"""
    try:
        return json.loads(antwort)
    except json.JSONDecodeError:
        felder = {}
        for k in form["properties"]:
            m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)' % k, antwort, re.S)
            t = re.sub(r"\\u[0-9a-fA-F]{0,3}(?![0-9a-fA-F])", "", m[1]) if m else ""
            t = re.sub(r"\\(?![nrtbfu\"\\/])", "", t).replace("\r", "").replace("\n", "\\n").replace("\t", " ")
            felder[k] = re.sub(r"(.{2,80}?)\1{3,}", r"\1", json.loads('"' + t + '"'), flags=re.S).strip()
        if len(woerter(felder.get("liedtext", ""))) < 4:
            raise
        return felder


class Abfrage:
    """Ollama-Anfrage im Hintergrund, jederzeit abbrechbar (Verbindung zu = Ollama hoert auf zu rechnen)"""

    def __init__(self, modell, bilder, versuch=0, auftrag=AUFTRAG, form=FORM):
        self.ergebnis = self.fehler = None
        self.teil = False                                                 # nur der Anfang, danach hing das Modell in einer Schleife
        self.form = form
        self.verbunden = False                                            # Ollama hat geantwortet: Fehler liegt an der Seite, nicht am Dienst
        self.verb = http.client.HTTPConnection(urllib.parse.urlparse(K.OLLAMA).netloc, timeout=600)
        self.last = json.dumps(dict(model=modell, stream=True, think=False, format=form, keep_alive="3m",
                                    options=dict(temperature=.3 * versuch, num_ctx=8192, num_predict=700, repeat_penalty=1.0 + .2 * versuch),
                                    messages=[dict(role="user", content=auftrag, images=bilder)]))
        self.t = threading.Thread(target=self._lauf, daemon=True)
        self.t.start()

    def _lauf(self):
        try:
            self.verb.request("POST", "/api/chat", self.last, {"Content-Type": "application/json"})
            antwort = self.verb.getresponse()
            text, abbruch, fertig = "", None, False
            for zeile in antwort:                                         # stueckweise: bricht Ollama eine Wiederholungsschleife ab, ist der Anfang schon da
                if not zeile.strip():
                    continue
                r = json.loads(zeile)
                abbruch = abbruch or r.get("error")
                text += (r.get("message") or {}).get("content", "")
                fertig = fertig or bool(r.get("done"))
            self.verbunden = "repeat" in str(abbruch) or antwort.status == 200 and not abbruch and fertig
            if abbruch and not ("repeat" in abbruch and text):
                raise RuntimeError(abbruch)
            if not abbruch and not fertig:
                raise RuntimeError(T("Incomplete answer"))
            self.teil = bool(abbruch)
            try:
                self.ergebnis = lesen(text, self.form)
            except Exception:
                if abbruch:
                    raise RuntimeError(abbruch)
                raise
        except Exception as e:
            self.fehler = f"{type(e).__name__}: {e}"[:300]

    def abbrechen(self):
        try:
            self.verb.sock.shutdown(2)
        except Exception:
            pass
        self.t.join(10)


def als_bild(pfade, nr):
    g = bild.rendern(pfade, nr, 1400, 1980)
    return base64.b64encode(cv2.imencode(".png", g)[1].tobytes()).decode()


def entladen(modell):
    try:
        v = http.client.HTTPConnection(urllib.parse.urlparse(K.OLLAMA).netloc, timeout=20)
        v.request("POST", "/api/generate", json.dumps(dict(model=modell, keep_alive=0)))
        v.getresponse().read()
    except Exception:
        pass


def modelle():
    try:
        v = http.client.HTTPConnection(urllib.parse.urlparse(K.OLLAMA).netloc, timeout=5)
        v.request("GET", "/api/tags")
        return {m["name"] for m in json.loads(v.getresponse().read())["models"]}
    except Exception:
        return set()
