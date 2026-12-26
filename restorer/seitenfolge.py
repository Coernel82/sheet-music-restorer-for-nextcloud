"""Logische Notenseiten einer Datei: eine PDF-Seite mit zwei Buchseiten wird zu 'links' und 'rechts'.
Nur lesend; es wird bloss ausgeschnitten, kein Pixel veraendert (der Tintenvergleich braucht jeden)."""
from collections import namedtuple
from functools import lru_cache

import numpy as np
import pypdfium2 as pdfium

import bild
from aufbereitung import doppelseite
from sprache import T

Blatt = namedtuple("Blatt", "nr teil x0 x1")       # PDF-Seite ab 1; x0, x1 = Bruchteil der sichtbaren, richtig gedrehten Seite
Folge = namedtuple("Folge", "blaetter sicher grund")
QUER = 1.2                                          # wie in doppelseite.trennstelle: schmaler ist keine Doppelseite
SCHMAL = .35                                        # beide Buchseiten sind gleich breit; auch beschnitten bleibt jeder gut ein Drittel


def _spanne(k, rot):
    """Kasten (links, unten, rechts, oben) -> Ausdehnung entlang der sichtbaren Waagrechten"""
    l, b, r, t = k
    return {0: (l, r), 90: (b, t), 180: (-r, -l), 270: (-t, -b)}[rot]


def _grau(s, z):
    return np.array(s.render(scale=z, grayscale=True).to_pil().convert("L"))


def _seite(s, rot):
    """-> (quer, Trennstelle als Bruchteil der sichtbaren Breite oder None).
    Gesucht wird auf dem ganzen Blatt (MediaBox): nach zuschnitt.py liegt der Falz nicht mehr in der Mitte,
    und ein beschnittenes Hochformatblatt darf nicht als Querformat gelten"""
    s.set_rotation(rot)
    sicht = s.get_bbox()
    ganz = s.get_mediabox(fallback_ok=False) or sicht               # geerbte MediaBox: dann nur der sichtbare Teil
    s.set_cropbox(*ganz)
    w, h = s.get_size()
    t = None
    if w > QUER * h:
        g = _grau(s, 1400 / w)
        t = doppelseite.trennstelle(g)
    s.set_cropbox(*sicht)                                           # nur im Speicher, die Datei wird nie geschrieben
    if t is None:
        return w > QUER * h, None
    (v0, v1), (u0, u1) = _spanne(ganz, rot), _spanne(sicht, rot)
    f = (v0 + t / g.shape[1] * (v1 - v0) - u0) / (u1 - u0)
    return True, f if SCHMAL < f < 1 - SCHMAL else None


def _liegt_quer(s):
    """gespeichert schon quer (sichtbar oder ganzes Blatt)? Nur dann lohnt die teure Drehpruefung: in 397 Zufallsseiten
    wurde keine erst durch Drehen quer"""
    w, h = s.get_size()
    l, b, r, t = s.get_mediabox(fallback_ok=False) or s.get_bbox()
    mw, mh = (t - b, r - l) if s.get_rotation() % 180 else (r - l, t - b)
    return w > QUER * h or mw > QUER * mh


def entscheiden(seiten):
    """seiten: [(quer, f)] je PDF-Seite -> Folge. Erst das ganze Dokument entscheidet: ein Heftscan ist durchweg quer und teilbar"""
    ganz = [Blatt(i, "ganz", 0., 1.) for i in range(1, len(seiten) + 1)]
    quer = [i for i, (q, _) in enumerate(seiten) if q]
    teilbar = [i for i in quer if seiten[i][1] is not None]
    if not teilbar:
        return Folge(ganz, True, T("no double pages"))
    if 2 * len(quer) <= len(seiten):
        return Folge(ganz, False, T("only a few pages are landscape"))
    if 2 * len(teilbar) <= len(quer):
        return Folge(ganz, False, T("only a few landscape pages have a fold"))
    aus = []
    for i, (_, f) in enumerate(seiten):
        aus += [ganz[i]] if f is None else [Blatt(i + 1, "links", 0., f), Blatt(i + 1, "rechts", f, 1.)]
    if len(teilbar) < len(quer):
        return Folge(aus, False, T("not every landscape page could be split"))
    return Folge(aus, True, T("all landscape pages split"))


def seitenfolge(pfade, drehen=None, hoechstens=None):
    """pfade wie in bild.dateien; drehen = bild.drehung (schreibt seinen Merkspeicher drehung.db), None = wie gespeichert.
    Bildserien bleiben ganz."""
    if pfade[0].suffix.lower() != ".pdf":
        return entscheiden([(False, None)] * len(bild.bildseiten(pfade)))
    d = pdfium.PdfDocument(pfade[0])
    try:
        aus, fehler = [], False
        for i in range(min(len(d), hoechstens or len(d))):
            try:
                s = d[i]
                if not _liegt_quer(s):
                    aus.append((False, None))
                    continue
                grad = drehen(pfade, i + 1) if drehen else 0
                aus.append(_seite(s, (s.get_rotation() - grad) % 360))     # pdfium dreht im Uhrzeigersinn, drehung() dagegen
            except Exception:            # kaputte Seite, Speicher knapp, drehung.db belegt: bleibt ganz, gilt aber nicht als geprueft
                aus.append((False, None))
                fehler = True
        f = entscheiden(aus)
        return Folge(f.blaetter, False, T("one page could not be checked")) if fehler else f
    finally:
        d.close()


@lru_cache(maxsize=512)
def _gemerkt(pfade, stand, drehen):
    return seitenfolge(list(pfade), drehen)


def gemerkt(pfade, drehen=None):
    """wie seitenfolge; ein Stueck steckt in mehreren Paaren, die Falzsuche soll nicht jedesmal neu laufen"""
    return _gemerkt(tuple(pfade), max(p.stat().st_mtime_ns for p in pfade), drehen)


def geteilt(fa, fb):
    return any(b.teil != "ganz" for f in (fa, fb) for b in f.blaetter)


def rendern(pfade, blatt, breite, hoehe, drehen=None):
    """wie bild.rendern; eine halbe Seite fuellt selbst breite x hoehe, sonst gingen feine Eintragungen unter den Pixelschwellen durch"""
    if blatt.teil == "ganz":                                               # unveraendert derselbe Aufruf wie bisher
        return (bild.rendern if drehen else bild._rendern)(pfade, blatt.nr, breite, hoehe)
    grad = drehen(pfade, blatt.nr) if drehen else 0
    d = pdfium.PdfDocument(pfade[0])
    try:
        s = d[blatt.nr - 1]
        s.set_rotation((s.get_rotation() - grad) % 360)
        w, h = s.get_size()
        g = _grau(s, min(breite / (w * (blatt.x1 - blatt.x0)), hoehe / h))
        return np.ascontiguousarray(g[:, int(round(blatt.x0 * g.shape[1])):int(round(blatt.x1 * g.shape[1]))])
    finally:
        d.close()


def paare(fa, fb, leer_a=(), leer_b=()):
    """wie db.seitenpaare, aber ueber logische Seiten -> [(Blatt oder None, Blatt oder None)]. leer_*: PDF-Seitennummern"""
    from itertools import zip_longest
    voll = lambda f, leer: [x for x in f.blaetter if x.nr not in set(leer)] or f.blaetter[:1]
    return list(zip_longest(voll(fa, leer_a), voll(fb, leer_b)))


def sperre(fa, fb):
    """Grund, warum nie ohne Nachfrage aussortiert werden darf, sonst None. Am Schnitt laesst mehrtinte 3 % Rand aus:
    eine Eintragung im Falz faende niemand, deshalb sperrt jede Teilung"""
    f = (fa, fb)
    if not all(x.sicher for x in f):
        return T("Double pages not reliably detected ({reasons}). Please take a look.", reasons=", ".join(x.grund for x in f if not x.sicher))
    if geteilt(fa, fb):
        return T("Double pages were split for the comparison. Please take a look.")
    return None
