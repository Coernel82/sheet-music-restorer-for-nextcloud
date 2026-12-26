"""Vollstaendigkeit der Uebersetzung: jeder T("…")-Text hat eine deutsche Fassung mit denselben Platzhaltern, und umgekehrt."""
import ast
import json
import re
import unittest
from pathlib import Path

import gruende

HIER = Path(__file__).resolve().parent
DE = {}
for p in sorted((HIER / "sprachen/de").glob("*.json")):
    DE.update(json.loads(p.read_text("utf-8")))
RUF = re.compile(r"""(?<![\w.])T\(\s*("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')""")


def benutzt():
    r = {}
    for t in [*gruende.FEST.values()]:
        r[t] = "gruende.py"
    for p in [*HIER.glob("*.py"), *HIER.glob("export/*.py")]:
        if p.name.startswith("test_") or p.name == "sprache.py":
            continue
        for k in ast.walk(ast.parse(p.read_text("utf-8"))):
            if isinstance(k, ast.Call) and getattr(k.func, "id", getattr(k.func, "attr", "")) in ("T", "N", "text_") and k.args and isinstance(k.args[0], ast.Constant) and isinstance(k.args[0].value, str):
                r.setdefault(k.args[0].value, p.name)
    for p in [*HIER.glob("templates/*.html"), *HIER.glob("static/*.js")]:
        for m in RUF.finditer(p.read_text("utf-8")):
            r.setdefault(ast.literal_eval(m[1]), p.name)
    return r


class Sprache(unittest.TestCase):
    def test_vollstaendig(self):
        b = benutzt()
        self.assertEqual({}, {t: p for t, p in b.items() if t not in DE})
        self.assertEqual([], [t for t in DE if t not in b])

    def test_platzhalter(self):
        f = lambda t: sorted(re.findall(r"\{\w+\}", t))
        self.assertEqual([], [t for t, d in DE.items() if f(t) != f(d)])


if __name__ == "__main__":
    unittest.main()
