"""Tests fuer akkorddruck.py, ohne den Notenordner: Wortlisten und eine gezeichnete Seite."""
import importlib.util
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import akkorddruck as A

SCHRIFT = Path("C:/Windows/Fonts/arial.ttf")


def wort(t, x, y=100, system=0, griff=False, links=False, guete=.95):
    return dict(text=t, guete=guete, x=x, y=y, w=30, h=25, system=system, griff=griff, links=links)


def urteil(worte, gelesen=20, griffbilder=0):
    return A.urteil(A.werten(worte, 25), gelesen, griffbilder)


class Zeichen(unittest.TestCase):
    def test_symbole(self):
        for t in "Dm7 F#m7b5 Bb/D Gsus4 Am C#madd9 Db(add9) F#(add4) G7sus4 Cmaj7 H7 B♭ F♯m/A Dmin AMaj Cdim C6/9 E7#9".split():
            self.assertEqual(A.akkord(t), "stark", t)

    def test_deutsch_und_einzeln(self):
        for t in "C H B (G)".split():
            self.assertEqual(A.akkord(t), "schwach", t)

    def test_tonnamen(self):
        self.assertEqual([A.akkord(t) for t in "Es As Bes Fis Esm7 D/Fis".split()], ["schwach", "schwach"] + ["stark"] * 4)

    def test_keine_symbole(self):
        for t in "Be Add Das Dear mf p f D.C. D.S. dim. Fine Ah Do Chorus Coda Gott E-lo 76 S.A. a".split():
            self.assertIsNone(A.akkord(t), t)


class Zeilen(unittest.TestCase):
    def test_akkordzeile(self):
        self.assertEqual(urteil([wort(t, 100 * i) for i, t in enumerate("Am F C G7 Am".split())]), "ja")

    def test_liedtext_mit_am(self):
        t = "Am I the one A day Be still Am here".split()
        self.assertNotEqual(urteil([wort(s, 100 * i) for i, s in enumerate(t)]), "ja")

    def test_probenbuchstaben(self):
        self.assertEqual(urteil([wort(t, 100, y=300 * i, system=i) for i, t in enumerate("A B".split())]), "nein")

    def test_stimmbezeichnungen(self):
        self.assertEqual(urteil([wort("A", 10, y=300 * i, system=i, links=True) for i in range(6)]), "nein")

    def test_nur_einzelbuchstaben_reichen_nicht(self):
        # Notenreste lesen sich als E, F, H
        self.assertEqual(urteil([wort(t, 100 * i) for i, t in enumerate("E E F H E E F F".split())]), "unsicher")

    def test_griffbilder(self):
        self.assertEqual(urteil([wort("C", 100, griff=True), wort("G", 400, griff=True)], griffbilder=2), "ja")

    def test_nichts_lesbar(self):
        self.assertEqual(urteil([], gelesen=0), "unsicher")

    def test_einzelner_fund_ist_unsicher(self):
        self.assertEqual(urteil([wort("Am", 100), wort("Dm", 400)]), "unsicher")


@unittest.skipUnless(importlib.util.find_spec("rapidocr") and SCHRIFT.is_file(), "RapidOCR oder Schrift fehlt")
class Seite(unittest.TestCase):
    def zeichne(self, symbole):
        q, b = 24, Image.new("L", (2480, 3508), 255)
        d = ImageDraw.Draw(b)
        f = ImageFont.truetype(str(SCHRIFT), int(2.2 * q))
        for s in range(5):
            y = 500 + 500 * s
            for i in range(5):
                d.line((200, y + i * q, 2280, y + i * q), fill=0, width=3)
            for i, t in enumerate(symbole):
                d.text((300 + 450 * i, y - 4 * q), t, font=f, fill=0)
            d.text((300, y + 6 * q), "Morning light is falling over silent water", font=f, fill=0)
        return np.array(b)

    def test_mit_akkorden(self):
        e = A.seite(self.zeichne(["Am", "F#m7", "Bb/D", "Gsus4"]))
        self.assertAlmostEqual(e["q"], 24, delta=1)
        self.assertEqual(A.urteil(e["funde"], e["gelesen"], e["griffbilder"]), "ja")
        oben = sorted((f for f in e["funde"] if f["system"] == 0 and f["sicher"] >= .5), key=lambda f: f["x"])
        self.assertEqual([f["text"] for f in oben], ["Am", "F#m7", "Bb/D", "Gsus4"])
        self.assertAlmostEqual(oben[1]["x"], 750, delta=30)

    def test_ohne_akkorde(self):
        e = A.seite(self.zeichne([]))
        self.assertEqual(A.urteil(e["funde"], e["gelesen"], e["griffbilder"]), "nein")


if __name__ == "__main__":
    unittest.main()
