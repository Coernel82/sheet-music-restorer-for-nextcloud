"""Zweisprachige Texte. Im Quelltext stehen die Texte englisch: T("Read {n} pages", n=3); Deutsch steht in sprachen/de/*.json.

Die Sprache gilt je Installation: NOTEN_SPRACHE=de|en in .env, sonst die Sprache von Windows (deutsch -> de, alles andere -> en).
In Vorlagen {{ T("…") }}, in JavaScript T("…", {n: 3}) (Texte kommen ueber /sprache.js).
"""
import ctypes
import json
import re
from pathlib import Path

import konfig as K

ORDNER = Path(__file__).resolve().parent / "sprachen"


def _windows():
    try:
        return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 7 else "en"
    except (AttributeError, OSError):
        return "en"


def _laden(sprache):
    k = {}
    for p in sorted((ORDNER / sprache).glob("*.json")):
        for a, b in json.loads(p.read_text("utf-8")).items():
            assert k.setdefault(a, b) == b, f"{p.name}: zwei Uebersetzungen fuer {a!r}"
    return k


SPRACHE = K._E.get("NOTEN_SPRACHE", "").strip().lower()[:2]
if SPRACHE not in ("de", "en"):
    SPRACHE = _windows()
TEXTE = _laden(SPRACHE)


# Tonnamen, wie der Server sie in Saetzen nennt; intern bleibt alles deutsch
TONNAMEN = (["C", "Cis", "D", "Es", "E", "F", "Fis", "G", "As", "A", "B", "H"] if SPRACHE == "de"
            else ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"])


def T(text, **werte):
    t = TEXTE.get(text, text)
    return re.sub(r"\{(\w+)\}", lambda m: str(werte.get(m[1], m[0])), t) if werte else t


def zahl(x, stellen=0):
    """1234.5 -> de 1.234,5 / en 1,234.5"""
    s = f"{x:,.{stellen}f}"
    return s.translate(str.maketrans(",.", ".,")) if SPRACHE == "de" else s


def javascript():
    return ("window.SPRACHE=" + json.dumps(SPRACHE) + ";window.TEXTE=" + json.dumps(TEXTE, ensure_ascii=False).replace("</", "<\\/")
            + ";window.T=(s,w)=>{const t=window.TEXTE[s]??s;return w?t.replace(/\\{(\\w+)\\}/g,(m,k)=>k in w?w[k]:m):t};")
