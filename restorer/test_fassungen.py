"""Tests zu fassungen.py mit kuenstlichen Stuecken:  python -m unittest test_fassungen"""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import random
import unittest

import fassungen as F


def melodie(seed, n=80, start=67):
    """Schritte und kleine Spruenge in gleichmaessigem Rhythmus, wie bei echten Liedern schwer zu unterscheiden"""
    z = random.Random(seed)
    h, r = start, []
    for _ in range(n):
        h = min(start + 9, max(start - 9, h + z.choice([-4, -3, -2, -2, -1, 0, 1, 2, 2, 3, 4])))
        r += [h, z.choice([4, 4, 8, 8, 8, 2])]
    return r


def satz(*stimmen, vorz=0):
    return dict(st=[list(s) for s in stimmen], sl=["G2:0"] * len(stimmen), vorz=vorz, takte=20, schluss=True)


def hoeher(s, d, vorz=None):
    q = (7 * d + 5) % 12 - 5
    return satz(*[[x + d if i % 2 == 0 else x for i, x in enumerate(st)] for st in s["st"]],
                vorz=s["vorz"] + q if vorz is None else vorz)


LIED = satz(melodie(1), melodie(2, start=55), melodie(3, start=45))


class Fassungen(unittest.TestCase):
    def urteil(self, a, b):
        return F.art(a, b)[0]

    def test_identisch(self):
        self.assertEqual(self.urteil(LIED, LIED), "gleiche Tonart")
        self.assertEqual(F.abstand(LIED, LIED)["abstand"], 0)
        self.assertEqual(F.abweichungen(LIED, LIED), [])

    def test_ganzton_hoeher(self):
        b = hoeher(LIED, 2)
        e = F.abstand(LIED, b)
        self.assertEqual((self.urteil(LIED, b), e["abstand"]), ("andere Tonart", 2))
        self.assertGreater(e["anteil"], .99)
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_rueckung_in_der_mitte(self):
        b = satz(*[[x + 1 if i % 2 == 0 and i >= 80 else x for i, x in enumerate(st)] for st in LIED["st"]])
        e = F.abstand(LIED, b)
        ab = [(x["abstand"], x["von"]) for x in e["abschnitte"] if x["stimme_a"] == 1]
        self.assertEqual([x for x, _ in ab], [0, 1])
        self.assertEqual(ab[1][1], 41)
        self.assertIn("Rückung", F.art(LIED, b)[1])
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_rueckung_nur_am_schluss(self):
        schluss = satz(melodie(7), melodie(8, start=55))
        a = dict(kopf=LIED, ende=schluss)
        b = dict(kopf=LIED, ende=hoeher(schluss, 2))
        u, grund = F.art(a, b)
        self.assertEqual(u, "gleiche Tonart")
        self.assertIn("Rückung", grund)

    def test_schluss_weicht_ab(self):
        a = dict(kopf=LIED, ende=satz(melodie(7), melodie(8, start=55)), seiten=4)
        b = dict(kopf=LIED, ende=satz(melodie(41), melodie(42, start=55)), seiten=5)
        self.assertEqual(self.urteil(a, b), "gleiche Tonart")
        self.assertEqual(self.urteil(a, dict(b, seiten=38)), "unklar")       # Liederheft, das mit dem Lied beginnt

    def test_gemeinsame_heftseite_ist_nicht_dasselbe_stueck(self):
        vorher = [melodie(51), melodie(52, start=55), melodie(53, start=45)]
        a = dict(kopf=satz(*[v + s for v, s in zip(vorher, LIED["st"])]), ende=LIED, seiten=2)
        b = dict(kopf=LIED, ende=satz(melodie(41), melodie(42, start=55)), seiten=2)
        self.assertEqual(self.urteil(a, b), "unklar")

    def test_ein_falscher_halbton_transponiert(self):
        b = hoeher(LIED, 2)
        b["st"][0][60] += 1
        self.assertEqual(self.urteil(LIED, b), "andere Tonart")
        f = F.abweichungen(LIED, b)
        self.assertEqual([(x["stimme_a"], x["note_a"], x["ton_b"] - x["erwartet_b"]) for x in f], [(1, 31, 1)])

    def test_oktavversatz(self):
        b = satz([x - 12 if i % 2 == 0 else x for i, x in enumerate(LIED["st"][0])], *LIED["st"][1:])
        self.assertEqual(self.urteil(LIED, b), "gleiche Tonart")
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_anderer_seitenumbruch(self):
        b = satz(*[hoeher(LIED, 3)["st"][i][:100] for i in range(3)], vorz=-3)
        self.assertEqual(self.urteil(LIED, b), "andere Tonart")

    def test_verschiedene_stuecke(self):
        b = satz(melodie(11), melodie(12, start=55), melodie(13, start=45))
        self.assertEqual(self.urteil(LIED, b), "anderes Stück")
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_gleiche_melodie_andere_begleitung(self):
        b = satz(LIED["st"][0], melodie(21, start=55), melodie(22, start=45))
        self.assertEqual(self.urteil(LIED, b), "anderes Arrangement")
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_melodie_allein_gegen_satz(self):
        allein = satz(LIED["st"][0])
        for d in (0, 2):
            b = hoeher(LIED, d)
            self.assertEqual(self.urteil(allein, b), "anderes Arrangement")
            self.assertEqual(self.urteil(b, allein), "anderes Arrangement")

    def test_oktave_ist_kein_lesefehler(self):
        b = hoeher(LIED, 0)
        b["st"][0][60] += 12
        self.assertEqual(F.abweichungen(LIED, b), [])

    def test_tonwiederholungen_beweisen_nichts(self):
        a = satz([67, 8] * 60, [60, 8] * 60)
        self.assertEqual(self.urteil(a, hoeher(a, 2)), "unklar")

    def test_zu_wenige_noten(self):
        a = satz(melodie(1, n=14))
        self.assertEqual(self.urteil(a, a), "unklar")

    def test_vorzeichen_widersprechen(self):
        self.assertEqual(self.urteil(LIED, hoeher(LIED, 2, vorz=0)), "unklar")

    def test_vorauswahl_tonartunabhaengig(self):
        m = {1: LIED, 2: hoeher(LIED, 5), 3: satz(melodie(31), melodie(32))}
        self.assertEqual(F.paare_suchen({n: F.merkmale(s) for n, s in m.items()}), {(1, 2)})


if __name__ == "__main__":
    unittest.main()
