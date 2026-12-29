"""Noten und Linienreste direkt am Blattrand duerfen das Nachzeichnen nicht abbrechen"""
import unittest
import numpy as np
import blasse
import linienrest

Q = 25.


class Blattrand(unittest.TestCase):
    def test_linienstummel(self):
        x = np.zeros((400, 300), np.float32)
        ys = [150 + i * Q for i in range(5)]
        aus, zahl = linienrest.entfernen(x, [(297, 299, ys, Q)], 3., Q)
        self.assertEqual((aus.shape, zahl), (x.shape, 0))

    def test_kopf_am_rand(self):
        r = np.random.default_rng(1)
        for cx in (3, 297):
            O = np.zeros((400, 300), np.float32)
            ys = [150 + i * Q for i in range(5)]
            for y in ys:
                O[int(y) - 1:int(y) + 2] = .9
            for x in (cx - 15, cx + 15):                     # Haelse, einer davon ausserhalb
                if 1 <= x < 298:
                    O[100:200, x - 1:x + 2] = .9
            O += r.random(O.shape).astype(np.float32) * .02
            for se in ([], [(cx + 15, 120, cx + 15, 190, 3.)], [(cx - 15, 190, cx - 15, 260, 3.)]):
                blasse.haelse(O, Q, [(cx, 190)], 15., se, [(0, 299, ys, Q)], np.ones(O.shape, bool), 3.)


if __name__ == "__main__":
    unittest.main()
