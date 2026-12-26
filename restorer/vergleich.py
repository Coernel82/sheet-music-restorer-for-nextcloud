"""Urteil ueber zwei Stuecke: gleiche Noten? gleiche Sprache? welche Fassung ist besser?"""
import re
import time
from collections import Counter, defaultdict

import abdruck as A
import bild
import db
import konfig as K
import seitenfolge as SF
import texte
from sprache import T

BESETZUNG = re.compile(r"(?<![A-Za-z])(S{0,3}(?:Mz)?A{0,3}T{0,3}(?:Bar)?B{0,3})(?![A-Za-z])")
DECKUNG, FLECK = .985, .5          # gleiche Druckvorlage: Deckung mind., Zusatztinte in % hoechstens
ANDERER_SATZ = .96                     # darunter und auf beiden Seiten Ueberschuss: gleiche Noten, aber anders gesetzt


class Index:
    """Suche nach Kandidaten: gemeinsame Tonfolgen und aehnliche Seitenbilder"""

    def __init__(self, c):
        self.gramme, self.von, self.bilder, self.sha = defaultdict(set), {}, {}, defaultdict(set)
        for (s,) in c.execute("SELECT id FROM stueck WHERE status IN('gelesen','keine_noten')").fetchall():
            self.rein(c, s)

    def raus(self, s):
        for g in self.von.pop(s, ()):
            self.gramme[g].discard(s)
        self.bilder.pop(s, None)
        for m in self.sha.values():
            m.discard(s)

    def rein(self, c, s):
        self.raus(s)
        g, b = set(), []
        for r in c.execute("SELECT nr,rolle,abdruck,bild FROM seite WHERE stueck=? ORDER BY nr", (s,)):
            if r["abdruck"] and "kopf" in (r["rolle"] or ""):
                x = A.laden(r["abdruck"])
                if not A.erfunden(x):
                    g |= A.ngramme(x)
            if r["bild"] and len(b) < 2:
                b.append(r["bild"])
        self.von[s], self.bilder[s] = g, b
        for x in g:
            self.gramme[x].add(s)
        self.sha[c.execute("SELECT sha1 FROM stueck WHERE id=?", (s,)).fetchone()[0]].add(s)

    def kandidaten(self, c, s):
        z = Counter()
        for g in self.von.get(s, ()):
            for o in self.gramme[g]:
                z[o] += 1
        k = {o for o, n in z.items() if o != s and n >= 5 and n / max(1, min(len(self.von[s]), len(self.von[o]))) >= .10}
        for o, b in self.bilder.items():
            if o != s and b and self.bilder.get(s) and (bild.bildnaehe(b[0], self.bilder[s][0]) or 0) >= .86:
                k.add(o)
        k |= self.sha[c.execute("SELECT sha1 FROM stueck WHERE id=?", (s,)).fetchone()[0]] - {s}
        da = {r[0] for r in c.execute("SELECT id FROM stueck WHERE status IN('gelesen','keine_noten')")}
        return k & da


def _seiten(c, s):
    r = c.execute("SELECT * FROM seite WHERE stueck=? ORDER BY nr", (s,)).fetchall()
    kopf = [(x["nr"], A.laden(x["abdruck"])) for x in r if x["abdruck"] and "kopf" in (x["rolle"] or "")]
    ende = next(((x["nr"], A.laden(x["abdruck"])) for x in r if x["abdruck"] and "ende" in (x["rolle"] or "")), None)
    kopf = [x for x in kopf if not A.erfunden(x[1])]                    # Titelblaetter: homr erfindet dort Noten
    ende = None if ende and A.erfunden(ende[1]) else ende
    return r, kopf, ende


def _kopf(ka, kb):
    """bester Vergleich der Anfaenge -> (ergebnis, hinweis)"""
    if not ka or not kb:
        return None, None
    va = A.zusammen(ka[0][1], ka[1][1] if len(ka) > 1 else None) or ka[0][1]
    vb = A.zusammen(kb[0][1], kb[1][1] if len(kb) > 1 else None) or kb[0][1]
    r = [A.vergleiche(va, vb)]
    if len(ka) > 1 and len(kb) > 1:                                     # seitenweise, falls die Systeme wechseln
        p = [A.vergleiche(ka[i][1], kb[i][1]) for i in (0, 1)]
        if all(p):
            r.append(dict(min=min(x["min"] for x in p), mittel=sum(x["mittel"] for x in p) / 2,
                          noten=sum(x["noten"] for x in p), stimmen=max((x["stimmen"] for x in p), key=lambda t: abs(t[0] - t[1]))))
    r = [x for x in r if x]
    b = max(r, key=lambda x: x["min"]) if r else None
    if b is None or b["min"] < K.GLEICH:                                # fehlt einer Fassung vorn eine Seite?
        for x, y, wer in ((ka, kb, "A"), (kb, ka, "B")):
            if len(y) > 1:
                v = A.vergleiche(x[0][1], y[1][1])
                if v and v["min"] >= K.GLEICH and v["noten"] >= K.MIN_NOTEN:
                    return v, T("Version {v} only starts at the second page of the other one; it is probably missing a page at the front", v=wer)
    return b, None


def _folgen(c, a, b):
    """-> (Folge a, Folge b), wenn eine Datei Doppelseiten hat, sonst None"""
    try:
        f = tuple(SF.gemerkt(bild.dateien(c, x), bild.drehung) for x in (a, b))
    except Exception:                               # nicht lesbar: wie bisher; komplett.py sperrt das Paar
        return None
    return f if SF.geteilt(*f) else None


def _druckbild(c, a, b, ra, rb, gleich_lang, defekt=((), ()), folgen=None, leer=((), ())):
    """beide Fassungen uebereinanderlegen -> (deckung_min, zusatz_a, zusatz_b, zahl_seiten) oder None"""
    na = {x["nr"] for x in ra if x["bild"]}
    nb = {x["nr"] for x in rb if x["bild"]}
    g = lambda n: SF.Blatt(n, "ganz", 0., 1.)
    if folgen:                                                          # Doppelseiten: ueber die Notenseiten zuordnen
        paare = [(x, y) for x, y in SF.paare(*folgen, *leer) if x and y]
        paare = paare if gleich_lang else paare[:1]
    elif gleich_lang:
        paare = [(g(x), g(y)) for x, y in db.seitenpaare(c, a, b) if x in na and y in nb]
    else:
        paare = [(g(x), g(y)) for x, y in list(zip(sorted(na), sorted(nb)))[:1]]
    paare = [(x, y) for x, y in paare if x.nr not in defekt[0] and y.nr not in defekt[1]]
    da, dbb, e = bild.dateien(c, a), bild.dateien(c, b), []
    for x, y in paare[:3]:
        m = bild.mehrtinte(SF.rendern(da, x, 1240, 1754, bild.drehung), SF.rendern(dbb, y, 1240, 1754, bild.drehung))
        if m is None:
            return None
        e.append(m[:3])
    if not e:
        return None
    return min(x[2] for x in e), max(x[0] for x in e), max(x[1] for x in e), len(e)


def besetzung(t):
    r = {m.group(1).upper() for m in BESETZUNG.finditer(t) if len(m.group(1)) >= 3}
    return r


def _besser(a, b, ea, eb, ta=None, tb=None):
    """-> ('a'|'b', Begruendung)"""
    x, y = dict(a), dict(b)
    if bool(x.get("defekt")) != bool(y.get("defekt")):
        kaputt = x if x.get("defekt") else y
        return ("b" if kaputt is x else "a"), T("the other file is damaged ({pages})", pages=_liste(kaputt["defekt"]))
    if x["seiten"] != y["seiten"] and not (ea and eb):
        g = "a" if (x["seiten"] or 0) > (y["seiten"] or 0) else "b"
        return g, T("more pages, so more likely complete")
    if bool(x["vektor"]) != bool(y["vektor"]):
        return ("a" if x["vektor"] else "b"), T("typeset digitally instead of scanned, so sharp at any size")
    if not x["vektor"] and x["dpi"] and y["dpi"] and max(x["dpi"], y["dpi"]) > 1.15 * min(x["dpi"], y["dpi"]):
        g = "a" if x["dpi"] > y["dpi"] else "b"
        return g, T("higher resolution ({high} instead of {low} dpi)", high=max(x["dpi"], y["dpi"]), low=min(x["dpi"], y["dpi"]))
    if x["art"] != y["art"]:
        return ("a" if x["art"] == "pdf" else "b"), T("a PDF instead of separate image files")
    if x["schaerfe"] and y["schaerfe"] and max(x["schaerfe"], y["schaerfe"]) > 1.2 * min(x["schaerfe"], y["schaerfe"]):
        return ("a" if x["schaerfe"] > y["schaerfe"] else "b"), T("sharper print")
    if abs((ta or 0) - (tb or 0)) > FLECK:
        return ("a" if (ta or 0) < (tb or 0) else "b"), T("cleaner, without stains, borders or additions")
    if not x["vektor"] and (x["groesse"] or 0) != (y["groesse"] or 0) and x["sha1"] != y["sha1"]:
        return ("a" if x["groesse"] > y["groesse"] else "b"), T("practically as good, slightly less compressed")
    kurz = "a" if len(x["schluessel"]) <= len(y["schluessel"]) else "b"
    return kurz, T("both equally good, suggesting the one with the shorter path")


def _liste(n):
    liste = ", ".join(map(str, n))
    return T("page {list}", list=liste) if len(n) == 1 else T("pages {list}", list=liste)


def _p(w):
    return "–" if w is None else T("{n}%", n=f"{100 * w:.0f}")


def _sp(code):
    """Sprachkuerzel fuer Saetze; "ohne" und "unklar" sind Woerter"""
    return {"ohne": T("without lyrics"), "unklar": T("unclear")}.get(code, code)


def bewerten(c, a, b):
    """vergleicht zwei Stuecke und speichert das Urteil; -> urteil oder None (kein Zusammenhang)"""
    a, b = sorted((a, b))
    alt = c.execute("SELECT * FROM paar WHERE a=? AND b=?", (a, b)).fetchone()
    if alt and alt["entscheidung"]:
        return alt["urteil"]
    sa, sb = (dict(c.execute("SELECT * FROM stueck WHERE id=?", (x,)).fetchone()) for x in (a, b))
    if any("(aufbereitet)" in (x["titel"] or "") for x in (sa, sb)):        # gehoert zum Original, ist kein Duplikat
        if alt:
            c.execute("DELETE FROM paar WHERE id=?", (alt["id"],))
            c.commit()
        return None
    (ra, ka, ea), (rb, kb, eb) = _seiten(c, a), _seiten(c, b)
    f = dict(kopf=None, ende=None, bild=None, eintrag_a=None, eintrag_b=None)
    gl = sa["seiten"] == sb["seiten"]
    text_noetig, urteil, grund, e_ok = False, None, "", False
    if sa["sha1"] == sb["sha1"]:
        urteil, grund, e_ok = "duplikat", T("The files are identical byte for byte."), True
        f.update(eintrag_a=0, eintrag_b=0)
    else:
        v, hinweis = _kopf(ka, kb)
        w = A.vergleiche(ea[1], eb[1], True) if ea and eb else None
        f["kopf"], f["ende"] = v and v["min"], w and w["min"]
        if v and v["min"] >= K.VERSCHIEDEN:                             # leere Seiten zaehlen nicht, beschaedigte werden nicht verglichen
            for s, x in ((sa, a), (sb, b)):
                m = db.befund(c, x)
                s.update(seiten=(s["seiten"] or 0) - len(m["leer"]), leer=m["leer"], defekt=m["defekt"])
            gl = sa["seiten"] == sb["seiten"]
            if ea and ea[0] in sa["defekt"] or eb and eb[0] in sb["defekt"]:
                w = None
                f["ende"] = None
        folgen = _folgen(c, a, b)
        if folgen:                                  # in Notenseiten zaehlen, sonst gilt der Einzelscan als "vollstaendiger"
            for s, x in zip((sa, sb), folgen):
                s["seiten"] = sum(t.nr not in s.get("leer", ()) for t in x.blaetter)
            gl = sa["seiten"] == sb["seiten"]
        nah = [bild.bildnaehe(x["bild"], y["bild"]) for x, y in zip([r for r in ra if r["bild"]], [r for r in rb if r["bild"]])]
        d = None
        if folgen or (v and v["min"] >= K.VERSCHIEDEN) or (nah and (nah[0] or 0) >= .86):      # Signaturen ganzer Seiten passen nie zu Haelften
            d = _druckbild(c, a, b, ra, rb, gl, (sa.get("defekt", ()), sb.get("defekt", ())), folgen, (sa.get("leer", ()), sb.get("leer", ())))
        if d:
            f.update(bild=d[0], eintrag_a=round(d[1], 2), eintrag_b=round(d[2], 2))
            if d[0] < ANDERER_SATZ and min(d[1], d[2]) > 2 * FLECK:           # beide weichen ab: anders umbrochen, keine Eintragungen
                f.update(eintrag_a=None, eintrag_b=None)
        gedeckt = bool(d and d[0] >= DECKUNG)
        identisch = bool(gedeckt and gl and max(d[1], d[2]) <= FLECK)
        e_ok = w is None or w["min"] >= .85 or w["mittel"] >= .92
        gleich = bool(v and v["min"] >= K.GLEICH and not hinweis)
        if identisch and not (v and v["noten"] >= K.MIN_NOTEN and v["min"] < .5 and d[3] < 2):
            urteil, e_ok = "duplikat", True
            grund = T("Same print original: laid on top of each other, the pages match to {n}%.", n=f"{100 * d[0]:.1f}")
        elif gleich and v["noten"] >= K.MIN_NOTEN and v["stimmen"][0] == v["stimmen"][1] and e_ok:
            urteil, text_noetig = "duplikat", True
            grund = T("Same music: the weakest part matches {start} at the beginning and {end} at the end.", start=_p(v["min"]), end=_p(w and w["min"]))
        elif hinweis:
            urteil, grund = "grenzfall", hinweis + "."
        elif gleich and v["noten"] < K.MIN_NOTEN and not (d and d[0] >= .9 or w and w["noten"] >= K.MIN_NOTEN and w["min"] >= .85
                                                          or _titelnah(sa["titel"], sb["titel"])):
            pass                                                            # Umschlaege: homr liest dort ueberall dieselben paar Phantomnoten
        elif gleich and v["noten"] < K.MIN_NOTEN:
            urteil, grund = "grenzfall", T("The music matches, but only {n} notes were recognised.", n=v["noten"])
        elif gleich and v["stimmen"][0] != v["stimmen"][1]:
            urteil = "grenzfall"
            grund = T("The shared parts are identical, but A has {a} and B {b} staves (different scoring or a reading error).", a=v["stimmen"][0], b=v["stimmen"][1])
        elif gleich:
            urteil = "grenzfall"
            werte = dict(start=_p(v["min"]), end=_p(w["min"]), a=sa["seiten"], b=sb["seiten"])
            grund = (T("The beginning matches ({start}), the end does not ({end}). A has {a} pages, B {b}; one version is probably incomplete or shortened.", **werte) if not gl
                     else T("The beginning matches ({start}), the end does not ({end}). A has {a} pages, B {b}.", **werte))
        elif v and v["min"] >= K.VERSCHIEDEN and v["noten"] >= K.MIN_NOTEN:
            urteil, grund = "grenzfall", T("The music matches only partly: weakest part {low}, average {mean}.", low=_p(v["min"]), mean=_p(v["mittel"]))
        elif d and gl and d[0] >= .975 and max(d[1], d[2]) < 1.5:
            urteil, grund = "grenzfall", T("The page images match to {n}%, but the music could not be read reliably.", n=f"{100 * d[0]:.1f}")
        elif v and v["mittel"] >= .5 and v["noten"] >= K.MIN_NOTEN:
            urteil, grund = "fassung", T("Related music, but a different arrangement: average {mean}, weakest part {low}.", mean=_p(v["mittel"]), low=_p(v["min"]))
        elif v and v["mittel"] >= .35 and v["noten"] >= K.MIN_NOTEN and _titelnah(sa["titel"], sb["titel"]):
            urteil, grund = "fassung", T("Same title, different arrangement: on average {mean} of the music matches.", mean=_p(v["mittel"]))
        if urteil == "duplikat":
            x, y = besetzung(sa["titel"]), besetzung(sb["titel"])
            if x and y and not x & y and not identisch:
                urteil, text_noetig = "grenzfall", False
                grund += " " + T("But the file names state different scorings ({a} and {b}).", a="/".join(sorted(x)), b="/".join(sorted(y)))
    if text_noetig:
        ta, tb = (c.execute("SELECT * FROM liedtext WHERE stueck=?", (x,)).fetchone() for x in (a, b))
        if not ta or not tb:
            urteil, grund = "pruefung", grund + " " + T("The language of the lyrics is still being read.")
        else:
            x, y, n = ta["sprache"], tb["sprache"], texte.aehnlich(ta["abschrift"], tb["abschrift"])
            if x == y and x not in ("unklar",) and (n is None or n >= .25 or x == "ohne"):
                grund += " " + (T("Both have no lyrics.") if x == "ohne" else T("Same language ({language}).", language=x))
            elif n is not None and n >= .6:
                grund += " " + T("The lyrics match ({share} identical words).", share=_p(n))
            elif "ohne" in (x, y) or "unklar" in (x, y):
                urteil, grund = "grenzfall", grund + " " + T("But the lyrics could not be compared reliably (A: {a}, B: {b}).", a=_sp(x), b=_sp(y))
            elif x == y:
                urteil, grund = "grenzfall", grund + " " + T("Both {language}, but the lyrics differ considerably ({share} identical words).", language=x, share=_p(n))
            elif set(x.split("+")) & set(y.split("+")):
                urteil, grund = "grenzfall", grund + " " + T("The languages differ in part (A: {a}, B: {b}).", a=x, b=y)
            else:
                urteil, grund = "fassung", grund + " " + T("But a different language: A {a}, B {b}. Both versions stay.", a=x, b=y)
    if urteil is not None:
        for n, s in (("A", sa), ("B", sb)):
            if s.get("leer"):
                leer_ = ", ".join(map(str, s["leer"]))
                grund += " " + (T("{v} contains a blank page ({pages}), which is not counted.", v=n, pages=leer_) if len(s["leer"]) == 1
                                else T("{v} contains blank pages ({pages}), which are not counted.", v=n, pages=leer_))
            if s.get("defekt"):
                grund += " " + T("{v} is damaged: {pages}.", v=n, pages=_liste(s["defekt"]))
    if urteil is None:
        if alt:
            c.execute("DELETE FROM paar WHERE id=?", (alt["id"],))
            c.commit()
        return None
    if alt and alt["ki_status"] == "fertig" and urteil == "grenzfall":
        return alt["urteil"]                                            # KI hat schon geurteilt, nicht noch einmal bezahlen
    wer, warum = _besser(sa, sb, e_ok and ea, e_ok and eb, f["eintrag_a"], f["eintrag_b"])
    empf = wer if urteil == "duplikat" else "beide"
    if urteil == "duplikat" and max(f["eintrag_a"] or 0, f["eintrag_b"] or 0) > FLECK:
        empf = "beide"
        q = [n for n, e in (("A", f["eintrag_a"]), ("B", f["eintrag_b"])) if (e or 0) > FLECK]
        werte = dict(v=wer.upper(), reason=warum)
        warum = (T("Version {q} contains additions (markings, stamps or stains). Please take a look; without markings {v} would be the better one: {reason}", q=q[0], **werte) if len(q) == 1
                 else T("Versions A and B contain additions (markings, stamps or stains). Please take a look; without markings {v} would be the better one: {reason}", **werte))
    elif urteil == "duplikat" and f["eintrag_a"] is None:
        warum += ". " + T("Handwritten markings could not be checked (different print original), please take a quick look")
    c.execute("""INSERT INTO paar(a,b,urteil,grund,kopf,ende,bild,besser,empfehlung,begruendung,eintrag_a,eintrag_b,ki_status,am)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(a,b) DO UPDATE SET urteil=excluded.urteil,grund=excluded.grund,kopf=excluded.kopf,
        ende=excluded.ende,bild=excluded.bild,besser=excluded.besser,empfehlung=excluded.empfehlung,begruendung=excluded.begruendung,
        eintrag_a=excluded.eintrag_a,eintrag_b=excluded.eintrag_b,ki_status=excluded.ki_status,am=excluded.am""",
              (a, b, urteil, grund, f["kopf"], f["ende"], f["bild"], a if wer == "a" else b, empf, warum, f["eintrag_a"], f["eintrag_b"],
               "wartet" if urteil == "grenzfall" else None, time.time()))
    c.commit()
    if not alt or alt["urteil"] != urteil:
        if urteil in ("duplikat", "grenzfall"):
            db.ereignis(c, urteil, f"{sa['titel']} ↔ {sb['titel']}")
    return urteil


def _titelnah(x, y):
    f = lambda t: {w for w in re.findall(r"\w+", (t or "").lower()) if len(w) > 2 and not w.isdigit()}
    x, y = f(x), f(y)
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= .6
