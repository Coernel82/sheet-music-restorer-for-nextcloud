"""Von homr erfundene Tonfolge auf Titelblaettern"""
import unittest

import abdruck as A


def ab(*stimmen):
    return dict(st=[[w for t in s for w in (t, 8)] for s in stimmen])


class Erfunden(unittest.TestCase):
    def test_titelblatt(self):
        self.assertTrue(A.erfunden(ab(A.PHANTOM)))
        self.assertTrue(A.erfunden(ab(A.PHANTOM * 4, A.PHANTOM * 3 + (60, 62))))

    def test_mitten_in_der_folge_begonnen(self):
        self.assertTrue(A.erfunden(ab((A.PHANTOM * 3)[4:22])))

    def test_echte_seite_mit_kurzem_rest(self):
        self.assertFalse(A.erfunden(ab(tuple(range(48, 72)) * 2, A.PHANTOM)))

    def test_begleitfigur_bleibt(self):
        self.assertFalse(A.erfunden(ab((60, 64, 67, 64) * 20)))
        self.assertFalse(A.erfunden(ab((64, 60, 67) * 20)))

    def test_leer(self):
        self.assertFalse(A.erfunden(ab()))
        self.assertFalse(A.erfunden(ab(())))


if __name__ == "__main__":
    unittest.main()
