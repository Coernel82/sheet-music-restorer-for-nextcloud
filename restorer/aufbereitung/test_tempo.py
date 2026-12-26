"""Notenwert vor dem "=" und Tempo-Zeilen. Aufruf aus dem Projektordner: python temp/agenten/tempo/test_tempo.py [Ordner mit spieldaten.py]"""
import pathlib
import sys
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(pathlib.Path(sys.argv.pop(1)).resolve()) if len(sys.argv) > 1 else str(P / "restorer/aufbereitung"), str(P / "restorer/aufbereitung"), str(P / "restorer")]
import spieldaten as S

Q = 25
NOTE = {2: "\uECA3", 1: "\uECA5", .5: "\uECA7"}       # SMuFL: Halbe, Viertel, Achtel fuer Metronomangaben


def zeichne(wert, punkt, schrift, hoehe=2.3):
    """-> (Seite, x0, x1 des Gleichheitszeichens, y)"""
    pfad = str(P / "restorer/aufbereitung/schriften" / schrift)
    f = ImageFont.truetype(pfad, 100)
    k = f.getbbox(NOTE[1])
    f = ImageFont.truetype(pfad, int(round(100 * hoehe * Q / (k[3] - k[1]))))
    t = ImageFont.truetype(r"C:\Windows\Fonts\timesbd.ttf", int(1.7 * Q))
    b = Image.new("L", (600, 300), 255)
    d = ImageDraw.Draw(b)
    grund = 180
    d.text((100, grund), NOTE[wert], font=f, fill=0, anchor="ls")
    x = 100 + f.getlength(NOTE[wert]) + .2 * Q
    if punkt:
        d.text((x, grund), "\uECB7", font=f, fill=0, anchor="ls")
        x += f.getlength("\uECB7")
    x += .4 * Q
    d.text((x, grund), "= 96", font=t, fill=0, anchor="ls")
    k = d.textbbox((x, grund), "=", font=t, anchor="ls")
    return np.array(b), k[0], x + d.textlength("= 96", font=t), (k[1] + k[3]) / 2


class Notenwert(unittest.TestCase):
    def test_werte(self):
        for schrift in ("Bravura.otf", "Leland.otf"):        # MScore hat die Zeichen nicht
            for wert in NOTE:
                for punkt in (False, True):
                    for hoehe in (1.8, 2.3, 3.):
                        with self.subTest(schrift=schrift, wert=wert, punkt=punkt, hoehe=hoehe):
                            b, x0, x1, y = zeichne(wert, punkt, schrift, hoehe)
                            self.assertEqual(S.notenwert(b, x0, x1, y, Q), wert * (1.5 if punkt else 1))

    def test_ohne_note(self):
        b = np.full((300, 600), 255, np.uint8)
        cv2.putText(b, "Tempo = 96", (100, 180), cv2.FONT_HERSHEY_COMPLEX, 1.2, 0, 2)
        self.assertIsNone(S.notenwert(b, 100, 420, 170, Q))


class Zeilen(unittest.TestCase):
    def test_zahl_schlaegt_wort(self):
        z = [(0, 100, [(10, 60, "slow"), (70, 80, "J."), (90, 100, "="), (110, 140, "54")]), (0, 110, [(10, 90, "Moderately")])]
        self.assertEqual([(a[2], a[3]) for a in S.tempi(z, "6/8")], [(81, True)])

    def test_woerter(self):
        for wort, v in (("Lentamente", 62), ("Moderatamente", 100), ("Moderately", 100)):
            self.assertEqual(S.tempi([(0, 0, [(0, 50, wort)])], "4/4")[0][2:], (v, False))


if __name__ == "__main__":
    unittest.main()
