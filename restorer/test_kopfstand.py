"""Kuenstliche Faelle fuer kopfstand.py. Aufruf: python -m unittest test_kopfstand (im Ordner restorer)"""
import pathlib
import unittest

import cv2
import numpy as np

import kopfstand

Q = 10                                             # Linienabstand bei 150 dpi


def seite():
    """A4 bei 150 dpi: Klammer, Violinschluessel, Noten, Schlussstrich und Liedtext je Zeile"""
    g = np.full((1754, 1240), 255, np.uint8)
    for y in range(150, 1600, 180):
        for j in range(5):
            cv2.line(g, (130, y + j * Q), (1130, y + j * Q), 0, 1)
        cv2.line(g, (130, y), (130, y + 4 * Q), 0, 2)
        cv2.line(g, (1130, y), (1130, y + 4 * Q), 0, 2)
        cv2.line(g, (112, y - 8), (112, y + 4 * Q + 8), 0, 5)
        G, x0, y0 = kopfstand.schluessel.glyph("Bravura", 0xE050, Q)
        oben, links = y + 3 * Q - int(y0), 140
        teil = g[oben:oben + G.shape[0], links:links + G.shape[1]]
        teil[:] = np.minimum(teil, (255 * (1 - G)).astype(np.uint8))
        for x in range(260, 1100, 70):
            cv2.ellipse(g, (x, y + 25), (7, 5), -20, 0, 360, 0, -1)
            cv2.line(g, (x + 6, y + 25), (x + 6, y - 8), 0, 2)
        cv2.putText(g, "hold the old and bold bird behind the hill til dark", (170, y + 90), cv2.FONT_HERSHEY_COMPLEX, .8, 0, 1, cv2.LINE_AA)
    return g


class Kopfstand(unittest.TestCase):
    def pruefe(self, k):
        """Bild um k Viertel gegen den Uhrzeiger verdreht -> drehung dreht zurueck"""
        grad, sicher = kopfstand.drehung(np.ascontiguousarray(np.rot90(seite(), k)), 150)
        self.assertEqual(grad, (-90 * k) % 360)
        self.assertGreaterEqual(sicher, kopfstand.SICHER)

    def test_aufrecht(self):
        self.pruefe(0)
        self.assertFalse(kopfstand.kopfstand(seite(), 150)[0])

    def test_kopf(self):
        self.pruefe(2)
        kopf, sicher = kopfstand.kopfstand(seite()[::-1, ::-1].copy(), 150)
        self.assertTrue(kopf)
        self.assertGreaterEqual(sicher, kopfstand.SICHER)

    def test_quer_beide_richtungen(self):
        self.pruefe(1)
        self.pruefe(3)

    @unittest.skipUnless(pathlib.Path(kopfstand.TESS).is_file(), "Tesseract fehlt")
    def test_liedtext_entscheidet(self):
        """nur Woerter, keine Schluessel: die Notenschrift allein bleibt unsicher"""
        g = np.full((1754, 1240), 255, np.uint8)
        for j, t in enumerate(("walking down the road tonight", "every morning when the sun", "nobody knows where they are")):
            cv2.putText(g, t, (120, 300 + 300 * j), cv2.FONT_HERSHEY_COMPLEX, 1.2, 0, 2, cv2.LINE_AA)
        self.assertEqual(kopfstand.drehung(g, 150), (0, .95))
        self.assertEqual(kopfstand.drehung(g[::-1, ::-1].copy(), 150), (180, .95))

    def test_ohne_noten_nie_sicher(self):
        for g in (np.full((1754, 1240), 255, np.uint8), np.zeros((80, 80), np.uint8), np.random.default_rng(1).integers(0, 255, (900, 700)).astype(np.uint8)):
            self.assertLess(kopfstand.drehung(g, 150)[1], kopfstand.SICHER)


if __name__ == "__main__":
    unittest.main()
