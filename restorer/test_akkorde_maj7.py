"""Grosse Septime gegen Dominante ueber liegendem Bass. Aufruf im Ordner restorer: python -m unittest test_akkorde_maj7"""
import unittest

import numpy as np

from akkorde import feinheit
from test_akkorde3 import n, satz


def anteile(**toene):
    """Tonklassen -> Anteil, z. B. anteile(C=1, B=1)"""
    a = np.zeros(12)
    for t, x in toene.items():
        a["C.D.EF.G.A.B".index(t)] = x
    return a


class Quarte(unittest.TestCase):
    DIA = np.array([x != "." for x in "C.D.EF.G.A.B"])

    def art(self, quarte):
        A = anteile(C=1, E=1, G=1, B=1)
        return feinheit(0, "maj7", A, A, anteile(C=1, E=1, G=1, B=1, F=quarte), self.DIA)

    def test_quarte_lang_ist_kein_maj7(self):
        self.assertEqual(self.art(.5), "")

    def test_quarte_kurz_stoert_nicht(self):
        self.assertEqual(self.art(.25), "maj7")

    def test_dominante_ueber_tonikabass(self):
        """G7-Toene ueber C im Bass: trotz H in der Begleitung kein Cmaj7"""
        self.assertNotIn("Cmaj7", satz(["C3 B3 D4 F4", "C3 C4 E4 G4"]))

    def test_maj7_bleibt(self):
        self.assertEqual(satz(["C3 E3 G3 B3", "F2 F3 A3 C4"]), ["Cmaj7", "F"])


if __name__ == "__main__":
    unittest.main()
