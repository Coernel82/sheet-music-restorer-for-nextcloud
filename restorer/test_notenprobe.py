import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import pathlib
import tempfile
import unittest
from unittest import mock

from PIL import Image

import notenprobe as N


def seite(*noten):
    return dict(ok=True, abdruck=dict(st=[[x for n in noten for x in n]], takte=4))


class Wertwechsel(unittest.TestCase):
    def pruefe(self, *lesungen):
        with tempfile.TemporaryDirectory() as o, mock.patch.object(N.K, "DB", pathlib.Path(o) / "x.db"):
            b = [pathlib.Path(o) / f"{i}.png" for i in range(2)]
            for p in b:
                Image.new("L", (100, 100), 255).save(p)
            folge = list(lesungen)
            return N.vergleich(b, lambda _: folge.pop(0) if len(folge) > 1 else folge[0])

    viele = [(60 + i % 12, 1) for i in range(120)]

    def test_gleich(self):
        self.assertEqual(self.pruefe(seite(*self.viele), seite(*self.viele))[0], 1)

    def test_halbe_gefuellt(self):
        """4 von 124 Noten: gleichheit() allein liegt bei .97"""
        a, b = seite(*self.viele, *[(50, 2)] * 4), seite(*self.viele, *[(50, 1)] * 4)
        self.assertGreater(N.gleichheit(a["abdruck"], b["abdruck"]), N.GRENZE)
        g, t = self.pruefe(a, b, b, b)
        self.assertLess(g, N.GRENZE)
        self.assertIn("4 Notenwerte", t)

    def test_lesefehler_verschwindet(self):
        a, b = seite(*self.viele, *[(50, 2)] * 4), seite(*self.viele, *[(50, 1)] * 4)
        self.assertEqual(self.pruefe(a, b, a)[0], 1)


    def test_neu_einreihen(self):
        """nach der letzten Seite: die betroffene Seite wird vorgemerkt, das Stueck kommt wieder an die Reihe"""
        import sqlite3
        import db
        c = sqlite3.connect(":memory:")
        c.executescript(db.SCHEMA)
        c.execute("INSERT INTO stueck(id,schluessel,sha1) VALUES(7,'x.pdf','abc')")
        c.execute("INSERT INTO auf_lauf VALUES(7,'abc',14,'fertig','',0)")
        c.execute("INSERT INTO auf_noten VALUES(7,1,1,1,'',0)")
        c.execute("INSERT INTO auf_noten VALUES(7,2,1,.92,?,0)", (f"4 Notenwerte anders gelesen ({N.VERTAUSCHT})",))
        s = [dict(name="1", art="neu"), dict(name="2b", art="neu")]
        self.assertEqual(N.nur_saeubern(c, 7, s), 1)
        self.assertEqual(c.execute("SELECT stueck,sha1,seite FROM auf_sanft").fetchall(), [(7, "abc", "2b")])
        self.assertIsNone(c.execute("SELECT 1 FROM auf_lauf").fetchone())
        s[1]["art"] = "sanft"
        self.assertEqual(N.nur_saeubern(c, 7, s), 0)


unittest.main()
