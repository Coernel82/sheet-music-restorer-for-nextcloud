"""kleine Noten der zweiten Stimme duerfen nicht als Buchstabe gedruckt werden"""
import unittest

import schrift

L = [(250., 3236., [3721., 3747., 3773., 3799., 3826.], 26.)]


def w(t, x, y, b, h, s=95.):
    return (t, x, y, b, h, s, ("1", "1", "1"))


class KleineNoten(unittest.TestCase):
    def namen(self, W):
        return [a[0] for a in schrift.ohne_kleine_noten(W, 26., L)]

    def test_note_unter_dem_system(self):
        self.assertEqual(self.namen([w("r", 717, 3846, 31, 63), w("lence,", 640, 3925, 170, 40)]), ["lence,"])

    def test_note_mit_gelesenem_punkt(self):
        self.assertEqual(self.namen([w("r.", 717, 3846, 45, 63)]), [])

    def test_wort_aus_einem_buchstaben_im_liedtext(self):
        W = [w("as", 400, 3932, 40, 24), w("a", 600, 3932, 21, 24), w("I", 900, 3920, 15, 36), w("think", 1000, 3920, 90, 36)]
        self.assertEqual(self.namen(W), ["as", "a", "I", "think"])

    def test_akkord_und_ziffer_bleiben(self):
        self.assertEqual(self.namen([w("F", 500, 3650, 30, 36), w("3", 900, 3670, 16, 30)]), ["F", "3"])

    def test_plus_hinter_akkord(self):
        self.assertEqual(self.namen([w("A", 1900, 3650, 30, 36), w("t", 1950, 3655, 14, 28), w("F#m7", 2500, 3650, 80, 36)]), ["A", "F#m7"])

    def test_weit_weg_vom_system(self):
        self.assertEqual(self.namen([w("x", 500, 4500, 20, 24)]), ["x"])


if __name__ == "__main__":
    unittest.main()
