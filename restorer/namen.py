"""Einheitliche Dateinamen VORSCHLAGEN: 'Titel – Werk oder Interpret – Komponist [Fassung].pdf'.

Dieses Programm aendert keine Datei und keine Datenbank; es schreibt nur eine CSV mit alt/neu zum Ansehen.
Der Dateiname ist von Hand vergeben und liefert den Wortlaut. Das von der Seite Gelesene (liedtext) ist fehlerhaft
und dient nur zum Bestaetigen, zum Reparieren der Schreibweise (gleiche Buchstaben) und als Notbehelf.

Aufruf:  python namen.py <bestand.db> <vorschlag.csv>"""
import csv
import difflib
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from sprache import SPRACHE as OBERFLAECHE, T

TRENNER = " – "
MAX_BYTES = 255       # Dateiname unter Linux (ext4) in UTF-8-Bytes
MAX_PFAD = 259        # Windows ohne lange Pfade (MAX_PATH 260 samt Nullzeichen)
EINIG = .8            # Anteil gleichlautender Angaben, ab dem ein Werk einen (einzigen) Komponisten hat
BILD = r"(?:jpe?g|tiff?|gif|png|bmp|xif)"

# Stimmbezeichnungen in der Reihenfolge S Mz A T Bar B; Grossschreibung, sonst waeren 'sat' oder 'as' Besetzungen
BESETZUNG = re.compile(r"(?<![A-Za-z])((?=(?:Mz|Bar|[SATB]){3})S{0,4}(?:Mz)?A{0,4}T{0,3}(?:Bar)?B{0,3}[pz]?|satb|ssab|ssaa|ttbb)(?![A-Za-z])")
# (Muster, Ersatz in der Klammer); Laengeres zuerst, Wortlaut des Ordnungsbegriffs bleibt
FASSUNG = [(r"piano[\s\-]*conductor(?:'?s)?(?:\s*score)?|pc\s*score", "Piano Conductor Score"), (r"(?:complete\s+)?conductor(?:'?s)?(?:\s*score)?", "Conductor Score"),
           (r"piano[\s/\-]*vocal\s*score", "Piano Vocal Score"), (r"piano[\s/\-]+vocal", "Piano Vocal"), (r"(?:broadway\s+)?vocal\s*score", "Vocal Score"), (r"vocal\s*sele(?:ct|to)i?ons?(?:\s*part\s*\d)?", "Vocal Selections"),
           (r"vocal\s*book", "Vocal Book"), (r"complete\s+score", "Complete Score"), (r"full\s+(?:broadway\s+)?score", "Full Score"), (r"song[\s\-]?book", "Songbook"),
           (r"klavierauszug", "Klavierauszug"), (r"piano\s+solo(?:'?s)?", "Piano Solo"), (r"selections", "Selections"), (r"\(?part\s*\d\)?$", None), (r"easy\s+piano", "Easy Piano"), (r"partitur", "Partitur"), (r"auszug$", "Auszug"), (r"teaser$", "Teaser"),
           (r"pvg$", "PVG"), (r"act\s*(?:[1-3]|i{1,3})(?![a-z])", None), (r"(?<=- )a4$", "A4"), (r"the\s+score$", "Score"), (r"\(solo\)", "Solo"), (r"mit\s+akkorden(?:\s+ohne\s+rand)?", None), (r"\[score\]|\(score\)|(?<=\s)score$", "Score"), (r"\(noten\)", ""), (r"\((?:complete|komplett)\)", None)]
SAMMEL = r"\((?:book|va)\)|(?<![A-Za-z])book\)?$"
SPRACHE = [(r"\(?\b(?:deutsch|dt\.|german)\)?(?=\s*$)|\((?:deutsch|dt\.?)\)", "Deutsch"), (r"\(?\b(?:englisch|english)\)?(?=\s*$)", "Englisch")]
TON = re.compile(r"\(([A-H](?:is|es|s)?)[\s\-]?(dur|moll)?\)|(?<![A-Za-z])([A-H](?:is|es|s)?)[\s\-]?(Dur|Moll|dur|moll)(?![a-z])|(?<![A-Za-z])([A-G])[\s\-]?([Ff]lat)$")
RESERVIERT = {"con", "prn", "aux", "nul", *(f"{x}{i}" for x in ("com", "lpt") for i in range(10))}
KEINE_PERSON = re.compile(r"\d|http|www\.|[@<>=]|\b(?:music|written|composed|composer|verlag|edition|verlage|publishing|arr|trad|traditional|traditionell|words|tekst|muziek)\b", re.I)


# ---- Sprache der Namen ------------------------------------------------------
# Intern heissen die Angaben in der Klammer immer deutsch; erst beim Bauen des Namens werden sie uebersetzt.
# Beim Lesen wird die vom Programm geschriebene Klammer in beiden Sprachen verstanden.
ENGLISCH = OBERFLAECHE == "en"
WORT_EN = {"Sammelband": "Collection", "Klavierauszug": "Vocal Score", "Partitur": "Full Score", "Auszug": "Excerpt", "Klavier": "Piano",
           "Deutsch": "German", "Englisch": "English", "Französisch": "French", "Italienisch": "Italian", "Spanisch": "Spanish", "Latein": "Latin",
           "ohne Vorzeichen": "no key signature"}
# was sich nicht eindeutig zurueckuebersetzen laesst ("Vocal Score", "Full Score"), bleibt beim Lesen englisch
WORT_DE = {e: d for d, e in WORT_EN.items() if d not in ("Klavierauszug", "Partitur")}
SPRACHNAMEN = ("Deutsch", "Englisch", "Französisch", "Italienisch", "Spanisch", "Latein")
TONART_DE = re.compile(r"([A-H](?:is|es|s)?)(?:-(Dur|Moll))?")
TONART_EN = re.compile(r"([A-G])([♭♯]?)(?: (major|minor)|( natural))?")


def ton_en(t):
    """'Es-Dur' -> 'E♭ major', 'H' -> 'B natural' (ein blosses 'B' hiesse beim naechsten Lesen wieder deutsch b)"""
    m = TONART_DE.fullmatch(t)
    if not m:
        return None
    n, art = m.groups()
    stufe, z = n[0], n[1:]
    zeichen = "♯" if z == "is" else "♭" if z else ""
    if n == "B":
        stufe, zeichen = "B", "♭"
    elif stufe == "H":
        stufe = "B"
    if art:
        return f"{stufe}{zeichen} {'major' if art == 'Dur' else 'minor'}"
    return "B natural" if n == "H" else stufe + zeichen


def ton_de(t):
    """Umkehrung von ton_en; None, wenn es keine englisch geschriebene Tonart ist"""
    m = TONART_EN.fullmatch(t)
    if not m or not (m.group(2) or m.group(3) or m.group(4)):
        return None
    stufe, z, art, natur = m.groups()
    n = "H" if stufe == "B" else stufe
    if z == "♭":
        n = "B" if stufe == "B" else stufe + ("s" if stufe in "AE" else "es")
    elif z == "♯":
        n += "is"
    return f"{n}-{'Dur' if art == 'major' else 'Moll'}" if art else n


def anzeige_wort(w):
    """Angabe in der Klammer in der Sprache der Installation"""
    if not ENGLISCH:
        return w
    if m := re.fullmatch(r"(\d)-stimmig", w):
        return f"{m.group(1)}-part"
    if m := re.fullmatch(r"(\d+) S\.", w):
        return f"{m.group(1)} p."
    return WORT_EN.get(w) or ton_en(w) or w


def klammerwort(w):
    """ein Eintrag aus [...] -> (art, deutsche Form) oder None"""
    if m := re.fullmatch(r"(\d)-(?:part|stimmig)", w):
        return "besetzung", f"{m.group(1)}-stimmig"
    if m := re.fullmatch(r"(\d+) (?:S|p)\.", w):
        return "zusatz", f"{m.group(1)} S."
    if re.fullmatch(r"\d[#b]", w) or w in ("ohne Vorzeichen", "no key signature"):
        return "zusatz", "ohne Vorzeichen" if w[0] in "on" else w
    if t := ton_de(w):
        return "tonart", t
    d = WORT_DE.get(w, w)
    if d in SPRACHNAMEN:
        return "sprache", d
    if d == "Klavier" or BESETZUNG.fullmatch(d):
        return "besetzung", d
    if d in ("Sammelband", "Vocal Score", "Full Score"):
        return "art", d
    if TONART_DE.fullmatch(d):
        return "tonart", d
    for muster, wert in FASSUNG:
        if wert != "" and re.fullmatch(muster, d, re.I):
            return "art", wert or d
    return None


def falten(t):
    """Vergleichsform: ohne Akzente, Satzzeichen, fuehrende Artikel; 'ae' = 'ä', '&' = 'and'"""
    t = unicodedata.normalize("NFC", t or "").casefold()
    t = t.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = "".join(x for x in unicodedata.normalize("NFKD", t) if not unicodedata.combining(x))
    t = re.sub(r"\s*&\s*|\bund\b|\band\b", "and", t)
    return re.sub(r"[\W_]+", "", t)


def schluessel(t):
    """falten ohne Artikel, fuer Werk- und Personennamen ('Mission, The' = 'The Mission')"""
    t = re.sub(r"^(?:the|der|die|das)\s+|,\s*(?:the|der|die|das)\b", "", (t or "").strip(), flags=re.I)
    return falten(t)


def aehnlich(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def umstellen(t):
    """'Mission, The' -> 'The Mission', 'Bach, Johann Sebastian' -> 'Johann Sebastian Bach'"""
    m = re.match(r"^([^,]+),\s*([^,(]+)$", t.strip())
    return f"{m.group(2).strip()} {m.group(1).strip()}" if m else t.strip()


def schreibung(t):
    """Nur durchgehend gross oder klein Geschriebenes anfassen; gemischte Schreibung ('McCartney', 'EsDur') bleibt."""
    b = [x for x in t if x.isalpha()]
    if not b:
        return t
    if all(x.isupper() for x in b) and len(b) > 4 or all(x.islower() for x in b):
        # deutsche Kleinschreibung nicht raten: bei deutschen Funktionswoertern nur der erste Buchstabe
        if t.islower() and re.search(r"\b(?:der|die|das|ich|du|ein|eine|und|nicht|mich|dich|sich|wir|ist)\b", t):
            return t[0].upper() + t[1:]
        t = re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)*", lambda m: m.group()[0].upper() + m.group()[1:].lower(), t)
    return t[0].upper() + t[1:]


def putzen_stamm(name, serie=False, nummern=False):
    """Dateiname ohne Endung und Ballast -> (stamm, [(entfernt, grund)])"""
    weg = []
    s = unicodedata.normalize("NFC", name)
    if "Ã" in s:                                               # UTF-8 als Latin-1 gespeichert ('GrÃ¶nemeyer')
        try:
            s = s.encode("latin-1").decode("utf-8")
            weg.append((name, "Zeichensalat repariert"))
        except UnicodeError:
            pass

    def ab(muster, grund, ersatz="", fl=re.I):
        nonlocal s
        for m in re.finditer(muster, s, fl):
            weg.append((m.group(), grund))
        s = re.sub(muster, ersatz, s, flags=fl)

    ab(rf"(?:\.(?:pdf|{BILD}))+$", "Endung")
    if serie:
        ab(rf"(?:[\s_\-]*(?:\b(?:seite|page|pg|s)\.?)?[\s_\-]*\d{{1,4}}|\s+\d+\s*(?:von|of)\s*\d+)$", "Seitenzaehler der Bildserie")
    if re.search(r"(?i)sheetzbox\.\w+$", name):                # Muster dieser Quelle: 'Werk-Titel-Sheetzbox'
        s = re.sub(r"\s*-\s*", " - ", s)
    ab(r"[\s_\-]*sheetzbox$", "Quellenangabe")
    ab(r"^\d+_PDFsam_", "Werkzeug-Vorsatz")
    ab(r"\[\d\]$", "Kopiezaehler des Downloads")
    ab(r"_0{2,}\d+$", "Scanzaehler")
    # laufende Nummern: eindeutige Formen immer, blosses '12 Titel' nur, wenn die Nachbarn im Ordner auch nummeriert sind
    ab(r"^\d{1,4}\s+-\s+(?=\D)", "laufende Nummer")
    ab(r"^0\d\s+", "laufende Nummer")
    ab(r"^\d{1,3}\.\s*(?=[^\d\s])", "laufende Nummer")
    if nummern:
        ab(r"^\d{1,4}\s+(?=\D)", "laufende Nummer")
    ab(r"(?<=\s-\s)\d{1,3}\s+-\s+(?=\D)", "Tracknummer")
    s = s.replace("_", " ")
    if " " not in name:                                        # Netz-Dateinamen: 'a+b+c' und 'a-b-c-d' stehen fuer Leerzeichen
        if s.count("+") >= 2:
            s = s.replace("+", " ")
        if s.count("-") >= 3 and not re.search(r"\d-\d", s):
            s = s.replace("-", " ")
    s = re.sub(r"\s*--+\s*", " - ", s)
    s = re.sub(r"\s+-(?=\S)|(?<=[^\s\-])-\s+", " - ", s)
    return re.sub(r"\s+", " ", s).strip(" -"), weg


def angaben(stamm, ordner=""):
    """Besetzung, Fassung, Tonart, Sprache aus dem Namen loesen -> (rest, {art: [werte]}, weg)"""
    f, weg, s = defaultdict(list), [], stamm
    # die eigene Klammer am Ende zuerst: nur, wenn jeder Eintrag bekannt ist
    if (m := re.search(r"\s*\[([^\[\]]+)\]\s*$", s)) and m.start() > 0:
        eintraege = [x.strip() for x in m.group(1).split(",")]
        bekannt = [klammerwort(x) for x in eintraege]
        if all(bekannt):
            for x, (art, wert) in zip(eintraege, bekannt):
                if wert not in f[art]:
                    f[art].append(wert)
                weg.append((x, art))
            s = s[:m.start()]

    def nimm(m, art, wert, grund):
        nonlocal s
        if wert not in f[art]:
            f[art].append(wert)
        weg.append((m.group(), grund))
        s = s[:m.start()] + " " + s[m.end():]
        s = re.sub(r"\(\s*\)|\[\s*\]|-\s*\.?\s*-", " ", s)
        s = re.sub(r"\s+", " ", s).strip(" -+.,")

    for muster, wert in FASSUNG:
        m = re.search(r"(?<![A-Za-z])(?:" + muster + ")", s, re.I)
        # 'Sister Act 2' ist kein zweiter Akt: was zum Ordnernamen gehoert, bleibt
        if m and ordner and falten(s[:m.end()].split(" - ")[-1][-12:]) in falten(ordner):
            m = None
        if m and (m.start() > 0 or wert in ("Conductor Score", "Songbook")):
            if wert == "":
                weg.append((m.group(), "Fuellwort"))
                s = (s[:m.start()] + s[m.end():]).strip()
            else:
                nimm(m, "art", wert or m.group().strip("()"), "Fassung")
    while m := BESETZUNG.search(s):
        nimm(m, "besetzung", m.group(1).upper() if m.group(1).islower() else m.group(1), "Besetzung")
    if m := re.search(r"\+\s*(?:pno|piano|klavier)\b", s, re.I):
        nimm(m, "besetzung", "Klavier", "Besetzung")
    if m := re.search(r"\b([2-8])[\s\-]*(?:part|stimmig)\b", s, re.I):
        nimm(m, "besetzung", f"{m.group(1)}-stimmig", "Besetzung")
    for muster, wert in SPRACHE:
        while (m := re.search(muster, s, re.I)) and m.start() > 0:
            nimm(m, "sprache", wert, "Sprache")
    if (m := TON.search(s)) and m.start() > 0:
        ton, g = m.group(1) or m.group(3) or m.group(5), (m.group(2) or m.group(4) or "")
        if m.group(6):
            ton = {"D": "Des", "E": "Es", "G": "Ges", "A": "As", "B": "B", "C": "Ces", "F": "Fes"}[ton]
        nimm(m, "tonart", f"{ton}-{g.capitalize()}" if g else ton, "Tonart")
    if m := re.search(SAMMEL, s, re.I):
        nimm(m, "art", "Sammelband", "Sammelband")
    return re.sub(r"\s+", " ", s).strip(" -+,"), f, weg


def segmente(rest, kompakt, bekannt=None):
    """Teile zwischen ' - ' (bei leerzeichenlosen Namen zuvor CamelCase trennen)"""
    seg = [x.strip(" -") for x in re.split(r"\s+-\s+(?!\()", rest) if x.strip(" -")]      # '- (Zusatz)' bleibt beim Titel
    if len(seg) == 1 and seg[0].count("-") == 1 and " " in seg[0]:
        # 'Frozen-Let it go' trennen, das Kompositum 'Nicht-Verstehen' nicht: beide Seiten mehrwortig oder eine als Werk/Interpret bekannt
        h = [x.strip() for x in seg[0].split("-")]
        if all(" " in x for x in h) or bekannt and any(len(x) >= 4 and bekannt(x) for x in h):
            seg = h
    if kompakt:
        seg = [re.sub(r"(?<=[a-zäöü])(?=[A-ZÄÖÜ])", " ", x) if len(x) > 7 and not re.search(r"Ma?c[A-Z]", x) else x for x in seg]
    return seg


ETIKETT = re.compile(r"(?i)\b(?:(?P<beides>written\s*and\s*music|words\s*(?:and|&|\+)\s*music|music\s*(?:and|&|\+)\s*(?:lyrics|words)|(?:text|musik|worte)\s*(?:und|&|\+)\s*(?:text|musik|weise)|m\s*[.&/+]\s*t(?![a-z])\.?)"
                     r"|(?P<musik>composed|composer|music|musik|melodie|weise)|(?P<text>(?:original\s+)?(?:lyrics?|words|text)|worte))(?![a-z])\s*(?:by|von)?\s*[:.]?")


def rollen(text):
    """Angabe an den Etiketten teilen -> [(rolle, stueck)]; ohne Etikett gilt alles als Musik"""
    t = (text or "").replace("\n", " ")
    m = list(ETIKETT.finditer(t))
    if not m:
        return [("offen", t)]
    r = [("offen", t[:m[0].start()])]
    for a, b in zip(m, [*m[1:], None]):
        r.append((a.lastgroup, t[a.end():b.start() if b else len(t)]))
    return r


def personen(text, rolle=("offen", "musik", "beides")):
    return [p for r, t in rollen(text) if r in rolle for p in namen_in(t)]


def namen_in(text):
    """Gelesene Komponistenangabe -> Liste einzelner Namen ('Words and Music by A & B' -> [A, B])"""
    t = (text or "").replace("\n", " ")
    t = re.sub(r"(?i)\b(?:arr|arrangement|arranged by|transk\w*|bearb\w*|satz|beat)\b\s*\.?\s*:?\s*", "", t)
    t = re.sub(r"(?i)^\s*(?:m\s*[&:]\s*t\s*:?|words\s+and\s+music\s+by|words\s*&\s*music\s+by|(?:text|musik|music|by|von)\s*:?\s)\s*", "", t)
    r = [x.strip(" .,:;-()") for x in re.split(r"\s*(?:,|;|&|/|\+|\s-\s|\bund\b|\band\b)\s*", t, flags=re.I)]
    return [x for x in r if len(x) >= 3 and not KEINE_PERSON.search(x) and len(x.split()) <= 4]


def namensschreibung(n):
    """'GALT MacDERMOTT' -> 'Galt MacDermott'"""
    return re.sub(r"(Ma?c)?([A-ZÄÖÜ]{3,})", lambda m: (m.group(1) or "") + m.group(2).capitalize(), n)


def ordnerwerk(ordner):
    """Musical\\<Werk>, Filmmusik\\<Film>, Interpreten\\<Name>, Klassik\\<Komponist> -> (name, art, {schluessel})"""
    t = ordner.split("\\")
    if len(t) < 2 or t[0] not in ("Musical", "Filmmusik", "Interpreten", "Klassik"):
        return None
    art = {"Interpreten": "interpret", "Klassik": "komponist"}.get(t[0], "werk")
    roh = t[1].split(" bzw. ")[0]
    haupt, *neben = [x.strip(" )") for x in roh.split("(")]
    name = umstellen(haupt)
    return name, art, {schluessel(x) for x in (name, *neben) if len(schluessel(x)) > 2}


class Kontext:
    """Was der ganze Bestand weiss: Werke und Interpreten, Personen, Namensgewohnheit je Ordner."""

    def __init__(self, stuecke):
        self.werke, self.schreib = {}, defaultdict(Counter)      # schluessel -> art; Schreibweisen
        self.nummern, self.haeufig, self.wer = {}, defaultdict(set), defaultdict(set)
        self.ordner = {s["id"]: s["ordner"] for s in stuecke}
        ordner = defaultdict(list)
        for s in stuecke:
            ordner[s["ordner"]].append(s)
            if o := ordnerwerk(s["ordner"]):
                if o[1] == "komponist":
                    self.werke[schluessel(o[0].split()[-1])] = o[1]
                for k in o[2]:
                    self.werke[k] = o[1]
                self.schreib[schluessel(o[0])][o[0]] += 5       # Ordnername ist die verlaesslichste Schreibung
        for o, l in ordner.items():
            n = [bool(re.match(r"\d{1,4}[\s.\-_]", s["datei"])) for s in l]
            self.nummern[o] = len(l) >= 5 and sum(n) > len(n) / 2
        # Lesefehler buendeln: aehnliche Schreibungen sind eine Person, die haeufigste gilt
        roh = Counter(falten(p) for s in stuecke for p in personen(s.get("komponist")))
        self.gleich, kopf = {}, []
        beide = roh + Counter(falten(p) for s in stuecke for p in personen(s.get("arrangeur")))
        for n, _ in sorted(beide.items(), key=lambda x: (-x[1], x[0])):
            self.gleich[n] = next((h for h in kopf if aehnlich(n, h) >= .9), n)
            if self.gleich[n] == n:
                kopf.append(n)
        arr = Counter(self.person(p) for s in stuecke for p in personen(s.get("arrangeur")))
        komp = Counter(self.person(p) for s in stuecke for p in personen(s.get("komponist")))
        # wer weit oefter als Bearbeiter denn als Komponist gelesen wird, gehoert nicht an die Komponistenstelle
        self.arrangeure = {n for n, z in arr.items() if z >= 5 and z > 2 * komp[n]}
        musik = Counter(self.person(p) for s in stuecke for p in personen(s.get("komponist"), ("musik",)))
        text = Counter(self.person(p) for s in stuecke for p in personen(s.get("komponist"), ("text",)))
        self.texter = {n for n, z in text.items() if z >= 2 and z > musik[n]}
        self.pfade = " ".join(falten(s["ordner"] + " " + s["datei"]) for s in stuecke)
        for s in stuecke:
            stamm = angaben(putzen_stamm(s["datei"], s["anzahl"] > 1, self.nummern[s["ordner"]])[0])[0]
            seg = segmente(stamm, False)
            if len(seg) > 1:
                for i, x in enumerate((seg[0], seg[-1])):
                    self.haeufig[schluessel(x)].add(s["id"])
                    self.schreib[schluessel(x)][x] += 1
            if m := re.search(r"\baus\s+['‘\"](.+?)['’\"]", stamm):
                self.werke.setdefault(schluessel(m.group(1)), "werk")
            for p in personen(s.get("komponist")):
                n = self.person(p)
                self.wer[n].add(s["id"])
                self.schreib["p:" + n][namensschreibung(p)] += 1
        # Gewohnheit je Ordner: steht das Bekannte vorn oder hinten?
        self.stellung = {}
        ebenen = defaultdict(Counter)
        for o, l in ordner.items():
            for s in l:
                seg = segmente(angaben(putzen_stamm(s["datei"], s["anzahl"] > 1, self.nummern[o])[0])[0], False)
                if len(seg) == 2:
                    a, b = (self.bekannt(x, s["id"]) for x in seg)
                    if a != b:
                        teil = o.split("\\")
                        for i in range(1, len(teil) + 1):
                            ebenen["\\".join(teil[:i])]["vorn" if a else "hinten"] += 1
        for o in ordner:                                       # tiefster Ordner mit mindestens drei Belegen entscheidet
            teil = o.split("\\")
            for i in range(len(teil), 0, -1):
                z = ebenen["\\".join(teil[:i])]
                if sum(z.values()) >= 3:
                    p, n = z.most_common(1)[0]
                    if n >= .75 * sum(z.values()):
                        self.stellung[o] = p
                    break
        nach = Counter()
        for n, l in self.wer.items():
            if len(l) >= 2 and self.name(n):
                nach[falten(self.name(n).split()[-1])] += len(l)
        self.nachnamen = set(nach)
        # volle Namen je Nachname, um Halbnamen und zusammengezogene Initialen ('Lcohen') aufzuloesen
        self.voll = defaultdict(Counter)
        for n, l in self.wer.items():
            w = self.name(n).split()
            if len(l) >= 2 and len(w) >= 2 and len(w[0].rstrip(".")) > 1:
                self.voll[falten(w[-1])][n] += len(l)
        # Komponist je Werk: nur wenn zwei Stuecke desselben Werks denselben Namen liefern
        je = defaultdict(Counter)
        for s in stuecke:
            if (o := ordnerwerk(s["ordner"])) and o[1] == "werk":
                if (g := frozenset(self.person(p) for p in personen(s.get("komponist"))) - self.texter) and not g & self.arrangeure:
                    je[schluessel(o[0])][g] += 1
        # nur ein einheitliches Werk vererbt seinen Komponisten; Musicals aus fremden Liedern (mehrere Gruppen) nicht
        self.werkkomp = {}
        for w, z in je.items():
            g, n = max(z.items(), key=lambda x: (x[1], len(x[0])))
            if n >= 3 and n >= EINIG * sum(z.values()):   # zwei Fassungen desselben Lieds sind noch kein Werk
                self.werkkomp[w] = g

    def person(self, p):
        n = falten(p)
        return self.gleich.get(n, n)

    def name(self, n, sonst=""):
        z = self.schreib.get("p:" + n)
        # ein Nachname, den ein Mensch in einen Pfad getippt hat, schlaegt jede Lesung
        if not z:
            return sonst
        # jede Schreibung nur einmal gelesen und keine im Pfad: welche stimmt, ist offen
        if len({falten(t) for t in z}) > 1 and max(z.values()) < 2 and not any(falten(t.split()[-1]) in self.pfade for t in z):
            return ""
        return max(z, key=lambda t: (not (t.isupper() or t.islower()), z[t], falten(t.split()[-1]) in self.pfade, t))

    def ganz(self, t):
        """Halbname -> der eine volle Name des Bestands; None, wenn er sich nicht aufloesen laesst"""
        if not t:
            return None
        if len(t.split()) > 1:
            return t
        f = falten(t)
        z = self.voll.get(f)
        if not z:                                              # 'Lcohen' = Initiale + Nachname
            z = self.voll.get(f[1:])
            z = Counter({n: v for n, v in (z or {}).items() if falten(self.name(n))[:1] == f[:1]})
        if not z:
            return None
        n, v = z.most_common(1)[0]
        return self.name(n) if v >= EINIG * sum(z.values()) else None

    def bekannt(self, x, ich=None):
        """Ist der Namensteil ein Werk, Interpret oder eine Person (kein Titel)?"""
        k = schluessel(x)
        if k == "traditional" or re.match(r"aus\s+['‘\"]", x) or k in self.werke:
            return True
        namen = [self.person(p) for p in personen(x)]
        if namen and all(len(self.wer.get(n, set()) - {ich}) >= 2 for n in namen):
            return True
        return len(self.haeufig.get(k, set()) - {ich}) >= 2

    def schreibweise(self, x):
        z = self.schreib.get(schluessel(x))
        if not z:
            return x
        gut = [(not t.isascii(), n, t) for t, n in z.items() if not (t.isupper() or t.islower())]
        return max(gut)[2] if gut else x


def ist_person(x, s, k):
    """Sieht der Teil nach einer Person aus: 'A. Nachname' oder Nachname laut eigener Lesung"""
    if re.fullmatch(r"(?:[A-ZÄÖÜ]\.\s*)+[A-ZÄÖÜ][\w'-]+", x.strip()):
        return True
    f = falten(x)
    # nur echte Namen als Zeuge: gross geschriebene Woerter ('Album for the Young' ist keiner)
    echt = [p for p in personen(s.get("komponist")) if len(p.split()) <= 3 and all(w[0].isupper() or w in ("van", "von", "de", "du") for w in p.split())]
    return any(len(q := falten(p.split()[-1])) >= 4 and f.endswith(q) and len(x.split()) <= 4 for p in echt)


def teile_rollen(seg, s, k):
    """-> (titelteile, werk/interpret oder None, herkunft, sicher: 2 belegt, 1 Gewohnheit, 0 geraten)"""
    gelesen = falten(s.get("titel"))
    for i, x in enumerate(seg):
        if m := re.match(r"aus\s+['‘\"](.+?)['’\"]?$", x):
            return seg[:i] + seg[i + 1:], m.group(1), "datei", 2
    if len(seg) == 1:
        # 'Titel (Interpret)'
        if (m := re.match(r"^(.+?)\s*\(([^()]+)\)$", seg[0])) and k.bekannt(m.group(2), s["id"]):
            return [m.group(1)], m.group(2), "datei", 2
        if m and k.bekannt(m.group(1), s["id"]) and aehnlich(falten(m.group(2)), gelesen) >= .6:
            return [m.group(2)], m.group(1), "datei+gelesen", 1
        # 'Interpret Titel' ohne Trennzeichen: nur, wenn der Rest genau der gelesene Titel ist
        w = seg[0].split()
        for i in range(1, len(w)):
            for wer, rest in ((w[:i], w[i:]), (w[i:], w[:i])):
                x = " ".join(wer)
                if len(gelesen) >= 4 and falten(" ".join(rest)) == gelesen and len(falten(x)) >= 4 and k.bekannt(x, s["id"]):
                    return [" ".join(rest)], x, "datei+gelesen", 1
        return seg, None, "", 2
    if len(seg) >= 3:
        bek = [i for i, x in enumerate(seg) if k.bekannt(x, s["id"])]
        if 0 < len(bek) < len(seg):
            werk = sorted(bek, key=lambda i: schluessel(seg[i]) not in k.werke)
            return [x for i, x in enumerate(seg) if i not in bek], TRENNER.join(seg[i] for i in werk), "datei+bestand", 1
    a, b = seg[0], seg[-1]
    ta, tb = (bool(gelesen) and len(gelesen) >= 4 and aehnlich(falten(x), gelesen) >= .85 for x in (a, b))
    if ta != tb:
        t_ = a if ta else b
        if ist_person(t_, s, k) or k.werke.get(schluessel(t_)) == "interpret":
            ta = tb = False
    if ta != tb:
        return (seg[:-1], b, "datei+gelesen", 2) if ta else (seg[1:], a, "datei+gelesen", 2)
    if len(seg) == 2:
        pa, pb = ist_person(a, s, k), ist_person(b, s, k)
        if pa != pb:
            return ([b], a, "datei+gelesen", 1) if pa else ([a], b, "datei+gelesen", 1)
        ta, tb = (len(gelesen) >= 4 and falten(x).startswith(gelesen) for x in (a, b))
        if ta != tb:
            return ([a], b, "datei+gelesen", 1) if ta else ([b], a, "datei+gelesen", 1)
        for x, y in ((a, b), (b, a)):                          # 'Person - Werk': das Werk ist der Titel
            if schluessel(y) in k.werke and schluessel(x) not in k.werke and len(x.split()) <= 3 and (k.wer.get(k.person(x)) or falten(x) in k.nachnamen):
                return [y], x, "datei+bestand", 1
    ka, kb = k.bekannt(a, s["id"]), k.bekannt(b, s["id"])
    if ka != kb:
        return (seg[1:], a, "datei+bestand", 2) if ka else (seg[:-1], b, "datei+bestand", 2)
    if ka and kb:
        # Werkordner und 'Traditional' entscheiden vor bloss haeufig
        wa, wb = schluessel(a) in k.werke, schluessel(b) in k.werke
        if wa != wb:
            return (seg[1:], a, "datei+bestand", 1) if wa else (seg[:-1], b, "datei+bestand", 1)
    p = k.stellung.get(s["ordner"])
    if p:
        return (seg[1:], a, "datei+ordnergewohnheit", 1) if p == "vorn" else (seg[:-1], b, "datei+ordnergewohnheit", 1)
    return seg, None, "datei (Rollen unklar)", 0


GEWOHNHEIT = T("Title/performer only from the habit in this folder")
UNKLAR_TEIL = T("unclear which part is the title; order kept")


def kryptisch(t):
    """Kein lesbarer Titel: Kuerzel mit Ziffern, sehr kurz oder ein zusammengeschriebenes Wort"""
    wort = [w for w in re.findall(r"(?<![\w])[^\W\d_]{3,}(?![\w])", t) if re.search(r"(?i)[aeiouyäöü]", w)]
    return (len(falten(t)) < 3 or not wort and bool(re.search(r"[A-Za-z]\d|\d[A-Za-z]", t)) or bool(re.search(r"^(?:teil|track|scan|img)\W*\d*$", t, re.I))
            or len(t) >= 16 and " " not in t and "-" not in t and t.islower())


def vorschlag(s, k):
    """s: id, ordner, datei, anzahl, seiten, titel, komponist, abschrift, sprache -> dict"""
    stamm, weg = putzen_stamm(s["datei"], s["anzahl"] > 1, k.nummern.get(s["ordner"], False))
    blatt = s["ordner"].rpartition("\\")[2]
    aus_ordner = False
    if s["anzahl"] > 1 and s["ordner"].count("\\"):
        # Seitenbilder heissen oft nur nach dem Werk oder als Kuerzel; dann nennt der eigene Unterordner das Stueck
        b, st = falten(blatt), falten(stamm)
        kurz = "".join(x[0] for x in re.findall(r"\w+", re.sub(r"\(.*?\)", "", blatt))).casefold()
        if len(st) <= 1 or len(b) > len(st) and (st in b or st == kurz or len(st) <= 4 and b.startswith(st)):
            weg.append((stamm, "Kuerzel durch den Ordnernamen ersetzt"))
            stamm, aus_ordner = blatt, True
    seite = None
    if re.search(rf"\.{BILD}$", s["datei"], re.I) and s["anzahl"] == 1 and (m := re.search(r"(?<=[^\W\d])\s+0(\d)$", stamm)):
        seite = int(m.group(1))
        weg.append((m.group(), "Seitenzahl im Bildnamen"))
        stamm = stamm[:m.start()]
    rest_token = None
    # Kuerzel wie 'wbw1': ohne Vokal, mindestens drei Mitlaute, dann Ziffern, hinter echten Woertern
    if m := re.search(r"(?i)(?<=\w\w\w)\s+([b-df-hj-np-tv-xz]{3,5}\d{1,2})$", stamm):
        rest_token = m.group(1)
        weg.append((rest_token, "Kuerzel am Ende"))
        stamm = stamm[:m.start()]
    rest, f, w = angaben(stamm, s["ordner"])
    weg += w
    grund, stufe = [], 2                                        # 2 hoch, 1 mittel, 0 niedrig
    herk = dict(titel="ordner" if aus_ordner else "datei", werk="", komponist="", fassung="datei" if any(f.values()) else "")

    def runter(n, warum):
        nonlocal stufe
        stufe = min(stufe, n)
        grund.append(warum)

    o = ordnerwerk(s["ordner"])
    seg = segmente(rest, " " not in s["datei"], lambda x: k.bekannt(x, s["id"])) or ([o[0]] if o else [stamm])
    seg = [x for x in seg if not re.fullmatch(r"noten", x, re.I)] or seg
    seg = [re.sub(r"\s+noten$", "", x, flags=re.I) for x in seg]
    weg += [("Noten", "Fuellwort")] if re.search(r"(?i)\bnoten$", rest) else []
    if any(x.startswith("aus ") for x in seg):
        weg.append(("aus", "Fuellwort, das Werk steht an zweiter Stelle"))
    if re.match(r"(?i)noten\s+\S", seg[0]):
        seg[0] = seg[0].split(None, 1)[1]
        weg.append(("Noten", "Fuellwort"))
    for i in range(len(seg) - 1, 0, -1):                       # 'Werk - The Musical' und 'Titel - Reprise' gehoeren zusammen
        if re.fullmatch(r"(?:the\s+|das\s+)?musical|reprise\b.*", seg[i], re.I):
            seg[i - 1:i + 1] = [f"{seg[i - 1]} - {seg[i]}"]
    band = s["seiten"] >= 8 and (s["seiten"] >= 51 or bool(set(f["art"]) & {"Songbook", "Sammelband", "Vocal Selections"}))
    titelteile, neben, h, sicher = teile_rollen(seg, s, k)
    komp = None
    # Rahmen aus dem Ordner: 'Werk - Titel' mit Werk = Ordner auch dann erkennen, wenn die Vergleiche oben anders entschieden
    if o:
        treffer = [i for i, x in enumerate(seg) if len(seg) > 1 and (schluessel(x) in o[2] or aehnlich(schluessel(x), schluessel(o[0])) >= .85)]
        if treffer:
            i = treffer[0] if len(treffer) == 1 else treffer[-1]
            titelteile, neben, h, sicher = seg[:i] + seg[i + 1:], seg[i], "datei+ordner", 2
    if rest_token:
        runter(0, T("Abbreviation {token} left out", token=rest_token))
    if sicher == 0:
        runter(0, UNKLAR_TEIL)
    elif sicher == 1:
        runter(1, GEWOHNHEIT)
    herk["werk"] = h if neben else ""
    titel = " - ".join(schreibung(x) for x in titelteile)
    # 'Titel (Interpret)' neben 'Interpret' nicht doppelt
    if neben and (m := re.match(r"^(.+?)\s*\(([^()]+)\)$", titel)) and aehnlich(schluessel(m.group(2)), schluessel(neben)) >= .85:
        titel = m.group(1)
        weg.append((m.group(2), "Wiederholung"))
    if neben and o and len(personen(neben)) == 1 and schluessel(neben) not in o[2]:
        nach = falten(o[0].split()[-1])
        if o[1] == "komponist" and falten(neben).endswith(nach):          # 'Titel - Franck' im Ordner Franck
            weg.append((neben, "Komponist laut Ordner ausgeschrieben"))
            neben = None
        elif o[1] == "werk" and schluessel(neben) not in k.werke and k.wer.get(k.person(neben)):
            komp, neben, herk["komponist"] = neben, o[0], "datei"          # 'Komponist - Titel' im Werkordner
            herk["werk"] = "ordner"
    # Ordner nennt Werk/Interpret/Komponist, wenn der Name das nicht schon sagt
    if o:
        name, art, keys = o
        schon = any(x and (schluessel(x) in keys or any(len(q) >= 5 and q in falten(x) for q in keys)) for x in (titel, neben))
        if art == "komponist":
            nach = falten(name.split()[-1])
            if not komp and not any(nach in falten(x or "") for x in (titel, neben)):
                komp, herk["komponist"] = name, "ordner"
        elif not schon and not neben:
            neben, herk["werk"] = name, "ordner"
        elif not schon and art == "werk" and neben and schluessel(neben) not in k.werke:
            runter(1, T("folder says {folder}, file name says {file}", folder=name, file=neben))
    if neben:
        x = k.schreibweise(neben)
        neben = schreibung(umstellen(x) if re.search(r",\s*(?:The|Der|Die|Das)$", x, re.I) else x)

    # Titel gegen das Gelesene pruefen; bei Baenden steht dort nur das erste Lied
    t, g = falten(titel), falten(s.get("titel"))
    ganzes = bool(o and t in o[2]) or schluessel(titel) in k.werke
    if kryptisch(titel):
        if g and not band and len(g) >= 4 and not kryptisch(s["titel"]):
            weg.append((titel, "Kuerzel durch gelesenen Titel ersetzt"))
            titel, herk["titel"] = schreibung(s["titel"].split("\n")[0].strip()), "gelesen"
            runter(0, T("file name without a readable title; title only read from the page"))
        else:
            runter(0, T("file name without a readable title"))
    elif band:
        runter(1, T("collection or complete work, title only from the file name"))
    elif g:
        anders = re.sub(r"^\d+\s*[.:]?\s+|\s*\(.*\)\s*$", "", s["titel"].split("\n")[0].strip()) or s["titel"]
        g = falten(anders)
        if g == t:
            herk["titel"] = "datei+gelesen"
            gut = not (anders.isupper() or anders.islower())
            if gut and len(re.findall(r"['’ ]", anders)) >= len(re.findall(r"['’ ]", titel)) and anders != titel:
                titel = anders
        elif (min(len(g), len(t)) >= .6 * max(len(g), len(t)) and (g in t or t in g)) or aehnlich(g, t) >= .85:
            runter(1, T("title read from the page is only similar: {title}", title=anders))
        elif min(len(g), len(t)) >= 5 and (g in t or t in g):
            runter(1, T("only part of it or more was read: {title}", title=anders))
        elif len(t) >= 8 and t in falten(s.get("abschrift")):
            herk["titel"] = "datei+liedtext"
        elif ganzes or neben and aehnlich(schluessel(neben), schluessel(anders)) >= .85:
            runter(1, T("only the name of the work or performer was read"))
        else:
            runter(0, T("title read from the page contradicts: {title}", title=anders))
    else:
        runter(1, T("title not confirmed by reading"))

    # Komponist: gelesen nur mit zweiter Quelle; Texter und Bearbeiter nie; im Zweifel weglassen
    unsicher = ""
    if not komp:
        pfad = falten(s["ordner"] + " " + s["datei"])
        nein = k.arrangeure | k.texter
        gelesen = list({k.person(p): p for p in personen(s.get("komponist")) if k.person(p) not in nein}.items())
        andere = lambda n: k.wer.get(n, set()) - {s["id"]}
        im_pfad = lambda n, p: falten(p.split()[-1]) in pfad or n in s.get("alt_komp", ())
        stuetze = lambda n, p: im_pfad(n, p) or len(andere(n)) >= 2
        if gelesen and len(gelesen) <= 3 and not band and all(stuetze(n, p) for n, p in gelesen):
            namen = [k.ganz(k.name(n, p)) for n, p in gelesen]
            if all(namen):
                komp, herk["komponist"] = " & ".join(dict.fromkeys(schreibung(x) for x in namen)), "gelesen+bestand"
                # derselbe Leser im selben Ordner ist keine unabhaengige Bestaetigung
                if not all(im_pfad(n, p) or len({k.ordner[i] for i in andere(n)} - {s["ordner"]}) >= 2 for n, p in gelesen):
                    unsicher = T("composer only supported by readings from the same surroundings")
        elif (o and o[1] == "werk" and (wk := k.werkkomp.get(schluessel(o[0]))) and len(wk) <= 3
              # eine eigene Lesung, die jemand anderen nennt, verbietet die Uebernahme
              and all(any(falten(p.split()[-1]) == falten(k.name(n).split()[-1]) for n in wk if k.name(n)) for _, p in gelesen)):
            namen = [k.ganz(k.name(n)) if k.name(n) else None for n in sorted(wk) if n not in nein]
            if namen and all(namen):
                komp, herk["komponist"] = " & ".join(namen), "gleiches Werk"
                unsicher = T("composer only taken over from the work")
    # steht schon ein Komponisten-Nachname da ('... - Schumann'), keinen zweiten daneben setzen
    if komp and neben and k.werke.get(schluessel(neben)) == "komponist" and falten(neben) not in falten(komp):
        komp, herk["komponist"] = None, ""
    # Komponist, der schon dasteht, nicht wiederholen
    if komp and (any(falten(komp.split(" & ")[0].split()[-1]) in falten(x or "") for x in (titel, neben))
                 or neben and aehnlich(falten(komp), falten(neben)) >= .85):
        komp, herk["komponist"] = None, ""

    # Komponist nur bei Musical, Film und Klassik; bei Popsongs reicht der Interpret. Was schon im Dateinamen steht, bleibt.
    if komp and herk["komponist"] not in ("datei", "ordner") and s["ordner"].split("\\")[0] not in ("Musical", "Filmmusik", "Klassik") \
            and not (neben and k.werke.get(schluessel(neben)) == "werk"):
        komp, herk["komponist"], unsicher = None, "", ""
    if komp and unsicher:
        runter(1, unsicher)
    # Werk oder Interpret im Namen muss ausserhalb dieses Namens belegt sein, sonst nicht 'hoch'
    if neben and herk["werk"] != "ordner" and not (k.bekannt(neben, s["id"]) or ist_person(neben, s, k)):
        runter(1, T("work/performer only from this file name"))
    if s["seiten"] >= 51 and s["ordner"].split("\\")[0] in ("Interpreten", "Sampler Songbooks") and not set(f["art"]) & {"Songbook", "Sammelband", "Vocal Selections"}:
        f["art"].append("Sammelband")
        herk["fassung"] = "seitenzahl+ordner"
    if neben and schluessel(neben) == schluessel(titel):
        neben, herk["werk"] = None, ""
    klammer = [*f["besetzung"], *f["art"], *f["tonart"], *f["sprache"], *f["zusatz"]]
    return dict(titel=titel, neben=neben, komp=komp, klammer=klammer, sicherheit=stufe, grund=grund, herkunft=herk, weg=weg, seite=seite)


def sauber(t):
    """Zeichen, die Windows, Linux oder Nextcloud ablehnen"""
    t = re.sub(r"\s*:\s*", " - ", t.replace("\n", " "))
    t = re.sub(r"\s*[/\\|]\s*", "-", t).replace('"', "'")
    t = re.sub(r'[<>?*\x00-\x1f\x7f]', "", t)
    return re.sub(r"\s+", " ", t).strip()


def zusammen(titel, neben, komp, klammer, endung, platz=MAX_PFAD):
    """Name bauen; ist er zu lang, erst Komponist, dann Werk weglassen, zuletzt den Titel kuerzen"""
    klam = f" [{sauber(', '.join(map(anzeige_wort, klammer)))}]" if klammer else ""
    titel = sauber(titel).rstrip(" .") or T("untitled")
    teile = [titel] + [sauber(x) for x in (neben, komp) if x]
    while True:
        n = TRENNER.join(teile) + klam + endung
        if len(n.encode()) <= MAX_BYTES and len(n) <= platz:
            break
        if len(teile) > 1:
            teile.pop()
        elif len(teile[0]) > 10:
            teile[0] = teile[0][:-1].rstrip(" .,-")
        else:
            break
    if n.split(".")[0].casefold() in RESERVIERT:
        n = "_" + n
    return n.lstrip(" ")


def verloren(alt, neu, weg):
    """Woerter des alten Namens, die weder im neuen stehen noch begruendet entfernt wurden"""
    ziel = falten(neu)
    frei = falten(" ".join(x for x, _ in weg))
    stamm = re.sub(rf"(?:\.(?:pdf|{BILD}))+$", "", unicodedata.normalize("NFC", alt), flags=re.I)
    r = []
    for w in re.split(r"[\s_\-+.,()\[\]]+", stamm):
        f = falten(w)
        if any(g == "Seitenzaehler der Bildserie" for _, g in weg):
            f = f.rstrip("0123456789")
        if f and f not in ziel and f not in frei and schluessel(w) and f not in ("the", "der", "die", "das"):
            # CamelCase und 'Jekyll_&' sind schon durch falten abgedeckt
            r.append(w)
    return r


AUFGELOEST = {"Sprache laut Liedtext": T("Identical names told apart by the language of the lyrics"),
              "Vorzeichen laut Notenlesen": T("Identical names told apart by the key signature read from the music"),
              "Seitenzahl": T("Identical names told apart by the page count")}


def eindeutig(zeilen):
    """Gleiche Namen im selben Ordner durch unterscheidende Angaben trennen, sonst Konflikt"""
    def gruppen():
        g = defaultdict(list)
        for z in zeilen:
            g[(z["ordner"].casefold(), unicodedata.normalize("NFC", z["neu"]).casefold())].append(z)
        return [l for l in g.values() if len(l) > 1]

    def vorz(z):
        v = z["s"].get("vorzeichen")
        return None if v is None else f"{abs(v)}{'#' if v > 0 else 'b'}" if v else "ohne Vorzeichen"
    sprachen = dict(de="Deutsch", en="Englisch", fr="Französisch", it="Italienisch", es="Spanisch", la="Latein")
    for woher, wert in (("Sprache laut Liedtext", lambda z: sprachen.get(z["s"].get("sprache"))), ("Vorzeichen laut Notenlesen", vorz),
                        ("Seitenzahl", lambda z: f"{z['s']['seiten']} S." if z["s"]["seiten"] else None)):
        for l in gruppen():
            werte = [wert(z) for z in l]
            if None in werte or len(set(werte)) < len(l) or len({z["s"]["sha1"] for z in l}) == 1:
                continue
            for z, v in zip(l, werte):
                z["p"]["klammer"] = z["p"]["klammer"] + [v]
                z["p"]["herkunft"]["fassung"] = woher
                z["neu"] = zusammen(z["p"]["titel"], z["p"]["neben"], z["p"]["komp"], z["p"]["klammer"], z["endung"], z["platz"])
                z["p"]["sicherheit"] = min(z["p"]["sicherheit"], 1)
                z["p"]["grund"].append(AUFGELOEST[woher])
    for l in gruppen():
        gleich = len({z["s"]["sha1"] for z in l}) == 1
        for z in l:
            andere = next(x for x in l if x is not z)
            z["konflikt"] = T("identical file as {name}", name=andere["alt"]) if gleich else T("same name as {name}", name=andere["alt"])
            z["p"]["sicherheit"] = 0


def lesen(db):
    """Stuecke aus der Datenbank (nur lesend) -> [dict]"""
    c = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    dateien = Counter(r[0] for r in c.execute("SELECT stueck FROM datei"))
    vorz = {r[0]: r[1] for r in c.execute("SELECT stueck,vorzeichen FROM anfang WHERE stimme=1")}
    alt = defaultdict(set)                                     # Komponisten aus dem alten Index, nur als Stuetze
    for r in c.execute("SELECT m.hash,p.name FROM song_persons p JOIN toc_entries t ON t.id=p.song_id JOIN pdf_metadata m ON m.path=t.pdf_path WHERE p.role='composer'"):
        alt[r[0]].add(falten(r[1]))
    r = []
    for x in c.execute("SELECT s.id,s.schluessel,s.seiten,s.sha1,l.titel,l.komponist,l.arrangeur,l.abschrift,l.sprache FROM stueck s LEFT JOIN liedtext l ON l.stueck=s.id "
                       "WHERE s.status NOT IN('verschoben','fehlt') ORDER BY s.id"):
        ordner, _, datei = x["schluessel"].rpartition("\\")
        r.append(dict(id=x["id"], ordner=ordner, datei=datei, anzahl=max(1, dateien[x["id"]]), seiten=x["seiten"] or 0, sha1=x["sha1"] or x["id"],
                      titel=x["titel"], komponist=x["komponist"], arrangeur=x["arrangeur"], abschrift=x["abschrift"], sprache=x["sprache"], vorzeichen=vorz.get(x["id"]), alt_komp=alt.get(x["sha1"], set())))
    c.close()
    return r


def alle(stuecke, wurzel=None):
    """-> Zeilen mit alt, neu, sicherheit, grund, herkunft, konflikt"""
    if wurzel is None:
        import konfig
        wurzel = str(konfig.NOTEN)
    k = Kontext(stuecke)
    zeilen = []
    for s in stuecke:
        p = vorschlag(s, k)
        endung = re.search(r"\.[A-Za-z0-9]{2,4}$", s["datei"])
        endung = endung.group().lower() if endung else ""
        if s["anzahl"] > 1:                                    # Serie: Seitenzaehler muss bleiben, sonst zerfaellt sie
            endung = " " + T("page {n}", n=1) + endung
            p["grund"].append(T("Image series of {n} files, the name applies to all with consecutive page numbers", n=s["anzahl"]))
        elif p["seite"]:
            endung = " " + T("page {n}", n=p["seite"]) + endung
        platz = MAX_PFAD - len(wurzel) - len(s["ordner"]) - 2
        z = dict(s=s, p=p, ordner=s["ordner"], alt=s["datei"], endung=endung, platz=platz, konflikt="",
                 neu=zusammen(p["titel"], p["neben"], p["komp"], p["klammer"], endung, platz))
        zeilen.append(z)
    eindeutig(zeilen)
    for z in zeilen:
        # uebersetzte Angaben in der Klammer sind nicht verloren: sie stehen deutsch in klammer
        z["verloren"] = verloren(z["alt"], z["neu"] + " " + " ".join(z["p"]["klammer"]), z["p"]["weg"])
        if z["verloren"]:
            z["p"]["sicherheit"] = 0
            z["p"]["grund"].append(T("Words from the old name are missing: {words}", words=" ".join(z["verloren"])))
    return zeilen


SPALTEN = ["id", "ordner", "alt", "neu", "sicherheit", "aendert", "grund", "titel_aus", "werk_aus", "komponist_aus", "fassung_aus", "entfernt", "konflikt"]
STUFEN = ["niedrig", "mittel", "hoch"]


def zeile(z):
    p = z["p"]
    return dict(id=z["s"]["id"], ordner=z["ordner"], alt=z["alt"], neu=z["neu"], sicherheit=STUFEN[p["sicherheit"]], aendert="ja" if z["alt"] != z["neu"] else "nein",
                grund="; ".join(p["grund"]) or T("title confirmed, structure unambiguous"), titel_aus=p["herkunft"]["titel"], werk_aus=p["herkunft"]["werk"] if p["neben"] else "",
                komponist_aus=p["herkunft"]["komponist"] if p["komp"] else "", fassung_aus=p["herkunft"]["fassung"] if p["klammer"] else "",
                entfernt="; ".join(f"{a.strip()} ({b})" for a, b in p["weg"] if a.strip()), konflikt=z["konflikt"])


def statistik(zeilen):
    r = [zeile(z) for z in zeilen]
    return dict(stuecke=len(r), aendert=sum(x["aendert"] == "ja" for x in r), sicherheit=dict(Counter(x["sicherheit"] for x in r)),
                konflikt=sum(bool(x["konflikt"]) for x in r), identisch=sum(x["konflikt"].startswith(T("identical file as {name}").split("{name}")[0]) for x in r),
                mit_werk=sum(bool(z["p"]["neben"]) for z in zeilen), mit_komponist=sum(bool(z["p"]["komp"]) for z in zeilen),
                mit_klammer=sum(bool(z["p"]["klammer"]) for z in zeilen), woerter_verloren=sum(bool(z["verloren"]) for z in zeilen))


def main(argv):
    if len(argv) != 2 or not argv[1].lower().endswith(".csv"):
        raise SystemExit(__doc__)
    zeilen = alle(lesen(argv[0]))
    with open(argv[1], "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, SPALTEN, delimiter=";")
        w.writeheader()
        w.writerows(sorted((zeile(z) for z in zeilen), key=lambda x: (x["ordner"].casefold(), x["alt"].casefold())))
    print(json.dumps(statistik(zeilen), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
