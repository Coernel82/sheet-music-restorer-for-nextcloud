"""Kuenstliche Faelle fuer akkorde.py. Aufruf: python -m unittest test_akkorde (im Ordner restorer)"""
import re
import unittest

from akkorde import ARTEN, symbol, vorschlag

# Stimme 0 = Melodie (Singstimme), 1 = rechte, 2 = linke Hand
C3, D3, E3, F3, G3, A3, B3, C4, D4, E4, F4, G4, A4, B4, C5, D5, E5, F5, G5 = (48, 50, 52, 53, 55, 57, 59, 60, 62, 64, 65, 67, 69, 71, 72, 74, 76,
                                                                             77, 79)


def reihe(stimme, ab, dauer, toene):
    """nacheinander gespielte Toene; Liste = gleichzeitig"""
    return [(ab + i * dauer, dauer, h, stimme) for i, t in enumerate(toene) if t is not None for h in (t if isinstance(t, list) else [t])]


def lauf(noten, takte, fuenfe=0, melodie=(0,), art="4/4"):
    z, n = map(int, art.split("/"))
    return [(t, int(b), s) for t, b, s, _ in vorschlag(noten, [(i * z * 4 / n, z * 4 / n, art) for i in range(takte)], fuenfe, set(melodie))]


def brechung(takt, g, t, q, stimme=2):
    """Alberti-Bass in Achteln: ein Akkord je Takt"""
    return reihe(stimme, 4 * takt, .5, [g, q, t, q] * 2)


class Akkorde(unittest.TestCase):
    def test_brechung_mit_bewegter_melodie(self):
        N = brechung(0, C3, E3, G3) + brechung(1, F3, A3, C4) + brechung(2, G3, B3, D4) + brechung(3, C3, E3, G3)
        N += reihe(0, 0, .5, [E5, F5, E5, D5, C5, D5, E5, F5]) + reihe(0, 4, .5, [A4, B4, C5, B4, A4, G4, A4, B4])
        N += reihe(0, 8, .5, [D5, E5, D5, C5, B4, C5, D5, B4]) + reihe(0, 12, 1, [C5, D5, E5, C5])
        self.assertEqual(lauf(N, 4), [(1, 1, "C"), (2, 1, "F"), (3, 1, "G"), (4, 1, "C")])

    def test_achtel_mit_wechselnder_melodie(self):
        N = reihe(1, 0, 4, [[E4, G4, C5]]) + reihe(2, 0, 4, [C3])
        N += reihe(0, 0, .5, [C5, D5, E5, F5, G5, F5, D5, B4])
        self.assertEqual(lauf(N, 1), [(1, 1, "C")])

    def test_durchgangsbass(self):
        N = reihe(1, 0, 4, [[E4, G4, C5], [F4, A4, C5]]) + reihe(2, 0, 1, [C3, D3, E3, D3, F3, G3, A3, G3])
        N += reihe(0, 0, 4, [G5, F5])
        self.assertEqual(lauf(N, 2), [(1, 1, "C"), (2, 1, "F")])

    def test_ausgehaltener_vorhalt(self):
        N = reihe(1, 0, 2, [[C4, D4], [B3, D4]]) + reihe(2, 0, 4, [G3]) + reihe(0, 0, 4, [D5])
        self.assertEqual(lauf(N, 1), [(1, 1, "Gsus4"), (1, 3, "G")])

    def test_kurzer_vorhalt_in_der_melodie(self):
        N = reihe(1, 0, 4, [[B3, D4, G4]]) + reihe(2, 0, 4, [G3]) + [(0, .5, C5, 0), (.5, 3.5, B4, 0)]
        self.assertEqual(lauf(N, 1), [(1, 1, "G")])

    def test_dominantseptakkord(self):
        N = reihe(1, 0, 4, [[B3, D4, F4], [C4, E4, G4]]) + reihe(2, 0, 4, [G3, C3]) + reihe(0, 0, 4, [G4, C5])
        self.assertEqual(lauf(N, 2), [(1, 1, "G7"), (2, 1, "C")])

    def test_umkehrung_als_slash(self):
        N = reihe(1, 0, 4, [[C4, E4, G4], [D4, G4, B4], [C4, E4, G4]]) + reihe(2, 0, 4, [C3, B3 - 12, C3])
        N += reihe(0, 0, 4, [E5, D5, C5])
        self.assertEqual(lauf(N, 3), [(1, 1, "C"), (2, 1, "G/B"), (3, 1, "C")])

    def test_halbvermindert(self):
        N = reihe(1, 0, 4, [[D4, F4, A4], [B3, E4, 68], [C4, E4, A4]]) + reihe(2, 0, 4, [B3 - 12, E3, A3 - 12])
        N += reihe(0, 0, 4, [A4, B4, A4])
        self.assertEqual([s for *_, s in lauf(N, 3)], ["Bm7♭5", "E", "Am"])

    def test_rueckung(self):
        N = []
        for i, (g, t, q) in enumerate([(C3, E3, G3), (G3, B3, D4), (C3 + 1, E3 + 1, G3 + 1), (G3 + 1, B3 + 1, D4 + 1)]):
            N += reihe(1, 4 * i, 1, [[g + 12, t + 12, q + 12]] * 4) + reihe(2, 4 * i, 4, [g])
        self.assertEqual([s for _, _, s, _ in vorschlag(N, [(4 * i, 4, "4/4") for i in range(4)], [0, 0, -5, -5])], ["C", "G", "D♭", "A♭"])

    def test_einstimmig_kein_symbol(self):
        self.assertEqual(lauf(reihe(0, 0, 1, [C5, E5, G5, E5, D5, F5, A4, D5]), 2), [])
        self.assertEqual(vorschlag(reihe(0, 0, 1, [C5, E5, G5, C5]), [(0, 4, "4/4")]), [])

    def test_sechsachteltakt(self):
        N = reihe(2, 0, .5, [C3, G3, E4, G3, E4, G3]) + reihe(2, 3, .5, [F3, C4, A4, C4, A4, C4]) + reihe(0, 0, 3, [E5, F5])
        self.assertEqual(lauf(N, 2, art="6/8"), [(1, 1, "C"), (2, 1, "F")])

    def test_langsam_32stel_wechsel_je_achtel(self):
        F = [[C3, E3, G3, C4], [F3, A3, C4, F4], [G3, B3, D4, G4], [C3, E3, G3, C4]]
        N = []
        for i, f in enumerate(F * 2):
            N += reihe(2, .5 * i, .125, f)
        N += reihe(0, 0, 2, [G4, G4])
        V = vorschlag(N, [(0, 4, "4/4")], 0, {0}, tempo=30)
        self.assertEqual([(z, s) for _, z, s, _ in V], [(1, "C"), (1.5, "F"), (2, "G"), (2.5, "C"), (3.5, "F"), (4, "G"), (4.5, "C")])

    def test_schnelle_wechselklaenge_nur_ein_akkord(self):
        N = reihe(1, 0, .5, [[E4, G4, C5], [F4, A4, D5]] * 4 * 2) + reihe(2, 0, 4, [C3, C3])
        self.assertEqual([s for _, _, s, _ in vorschlag(N, [(0, 4, "4/4"), (4, 4, "4/4")], tempo=160)], ["C"])

    def test_figuration_mit_wechselnoten(self):
        N = reihe(2, 0, .5, [C3, E3, G3, A3, G3, F3, E3, D3] * 2) + reihe(1, 0, 4, [[E4, G4], [E4, G4]]) + reihe(0, 0, 4, [C5, C5])
        self.assertEqual(lauf(N, 2), [(1, 1, "C")])

    def test_sechsachtel_wechsel_je_punktierter_viertel(self):
        N = reihe(2, 0, .5, [C3, G3, E4, F3, C4, A4, G3, D4, B4, C3, G3, E4]) + reihe(0, 0, 3, [G4, G4])
        self.assertEqual(lauf(N, 2, art="6/8"), [(1, 1, "C"), (1, 2, "F"), (2, 1, "G"), (2, 2, "C")])

    CHORAL = [[C3, G3, E4, C5], [F3, A3, F4, C5], [G3, B3, D4, B4], [C3, G3, E4, C5], [A3 - 12, A3, E4, C5], [D3, A3, F4, D5], [G3, B3, D4, G4],
              [C3, G3, E4, C5]]

    def test_choral_akkord_je_viertel(self):
        V = lauf(reihe(1, 0, 1, self.CHORAL), 2, melodie=())
        self.assertEqual([s for *_, s in V], ["C", "F", "G", "C", "Am", "Dm", "G", "C"])

    def test_dichte_wechselt_im_stueck(self):
        N = []
        for i, (g, t, q) in enumerate([(C3, E3, G3), (F3, A3, C4), (G3, B3, D4), (C3, E3, G3)]):
            N += brechung(i, g, t, q)
        N += reihe(0, 0, 4, [E5, F5, D5, E5]) + reihe(1, 16, 1, self.CHORAL) + reihe(0, 16, 4, [None])
        self.assertEqual([s for *_, s in lauf(N, 6)], ["C", "F", "G", "C", "F", "G", "C", "Am", "Dm", "G", "C"])

    def test_halbierte_notenwerte_gleiche_folge(self):
        N = brechung(0, C3, E3, G3) + brechung(1, F3, A3, C4) + reihe(1, 8, 1, self.CHORAL) + brechung(4, G3, B3, D4)
        N += reihe(0, 0, .5, [E5, F5, E5, D5, C5, D5, E5, F5]) + reihe(0, 4, .5, [A4, B4, C5, B4, A4, G4, A4, B4])
        normal = vorschlag(N, [(4 * i, 4, "4/4") for i in range(5)], 0, {0})
        halb = vorschlag([(b / 2, d / 2, h, s) for b, d, h, s in N], [(2 * i, 2, "4/8") for i in range(5)], 0, {0})
        self.assertEqual([x[:3] for x in normal], [x[:3] for x in halb])
        self.assertGreater(len(normal), 6)

    def test_grundton_nicht_aus_der_melodie(self):
        N = reihe(1, 0, 4, [[D3, F3 + 1, B3]]) + reihe(2, 0, 4, [D3 - 12]) + reihe(0, 0, 4, [G5])
        self.assertEqual([s for *_, s in lauf(N, 1, 1)], ["Bm/D"])

    def test_schreibweise_nach_tonart(self):
        self.assertEqual(symbol(8, "m", 8, 4), "G♯m")
        self.assertEqual(symbol(8, "", 8, -3), "A♭")
        self.assertEqual(symbol(7, "", 11, -3), "G/B")
        self.assertEqual(symbol(2, "", 6, 2), "D/F♯")

    def test_nur_erlaubte_zeichen(self):
        erlaubt = re.compile(r"[A-G][♯♭]?(maj7|m7♭5|m7|m|7sus4|7|sus4|sus2|dim7|dim|aug)?(/[A-G][♯♭]{0,2})?$")
        for f in range(-7, 8):
            for art in ARTEN:
                for g in range(12):
                    for b in {g, *((g + x) % 12 for x in ARTEN[art][0]), (g + 2) % 12, (g + 10) % 12}:
                        s = symbol(g, art, b, f)
                        self.assertRegex(s, erlaubt)
                        self.assertNotRegex(s, r"[°ø∆Δ△+#○]")


if __name__ == "__main__":
    unittest.main()
