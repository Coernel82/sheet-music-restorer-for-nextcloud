"""Kuenstliche Faelle fuer zuschnitt.py (Sammelbaende). Aufruf im Ordner: PYTHONUTF8=1 ../temp/venv-gpu/Scripts/python.exe -m unittest test_zuschnitt"""
import unittest

import cv2
import numpy as np

import zuschnitt as Z


def pdf(seiten, dreh=0):
    """kleinste PDF-Datei mit echtem Text; seiten: Befehle je A4-Seite"""
    o = ["<</Type/Catalog/Pages 2 0 R>>", "", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    kinder = []
    for s in seiten:
        kinder.append(f"{len(o) + 1} 0 R")
        o.append(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Rotate {dreh}/Resources<</Font<</F 3 0 R>>>>/Contents {len(o) + 2} 0 R>>")
        o.append(f"<</Length {len(s)}>>stream\n{s}\nendstream")
    o[1] = f"<</Type/Pages/Count {len(seiten)}/Kids[{' '.join(kinder)}]>>"
    r, stellen = b"%PDF-1.4\n", []
    for i, x in enumerate(o, 1):
        stellen.append(len(r))
        r += f"{i} 0 obj\n{x}\nendobj\n".encode()
    t = "".join(f"{p:010} 00000 n \n" for p in stellen)
    return r + f"xref\n0 {len(o) + 1}\n0000000000 65535 f \n{t}trailer\n<</Size {len(o) + 1}/Root 1 0 R>>\nstartxref\n{len(r)}\n%%EOF".encode()


NOTEN = "".join(f"0 G 1 w 150 {y + 6 * j} m 450 {y + 6 * j} l S " for y in range(250, 650, 80) for j in range(5))
BLASS = "BT /F 9 Tf 0.9 g 40 30 Td (Copyright Verlag, alle Rechte vorbehalten) Tj ET"


class Zuschnitt(unittest.TestCase):
    def test_umschlag_bleibt_ganz(self):
        g = np.full((1169, 827), 255, np.uint8)
        g[100:1070, 80:750] = 40                                        # Farbflaeche mit heller Schrift
        cv2.putText(g, "TITEL", (250, 400), 0, 3, 255, 6)
        self.assertIsNone(Z.inhalt(g, 100))

    def test_seitenzahl_bleibt(self):
        g = np.full((1169, 827), 255, np.uint8)
        for y in range(250, 800, 120):
            for j in range(5):
                cv2.line(g, (150, y + 9 * j), (680, y + 9 * j), 0, 2)
        cv2.putText(g, "17", (750, 1120), 0, .7, 0, 2)
        x0, y0, x1, y1 = Z.inhalt(g, 100)
        self.assertGreater(x1 * 827, 765)
        self.assertGreater(y1 * 1169, 1115)

    def test_blasser_drucktext_bleibt(self):
        for dreh in (0, 90, 180, 270):
            aus = Z.messen(pdf([NOTEN + BLASS] * 2, dreh))[0]
            self.assertEqual(len(aus), 2)
            x0, y0, x1, y1 = aus[0]
            # Textanfang (40, 30) in Anteilen der angezeigten Seite
            u, v = 40 / 595, 1 - 33 / 842
            x, y = {0: (u, v), 90: (1 - v, u), 180: (1 - u, 1 - v), 270: (v, 1 - u)}[dreh]
            self.assertTrue(x0 <= x <= x1 and y0 <= y <= y1, (dreh, aus[0], x, y))

    def test_nach_unterbrechung_weiter(self):
        roh, masse, rufe = pdf([NOTEN] * 4), [], []
        alt = Z.inhalt

        def pruefe():
            rufe.append(1)
            if len(rufe) == 3:
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            Z.messen(roh, pruefe=pruefe, masse=masse)
        self.assertEqual(len(masse), 2)
        gemessen = []
        Z.inhalt = lambda g, dpi: (gemessen.append(1), alt(g, dpi))[1]
        try:
            self.assertEqual(Z.messen(roh, masse=masse), Z.messen(roh, masse=list(masse)))
        finally:
            Z.inhalt = alt
        self.assertEqual(len(gemessen), 2)


if __name__ == "__main__":
    unittest.main()
