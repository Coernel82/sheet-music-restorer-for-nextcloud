"""Musikalische Faelle fuer akkorde3. Aufruf im Ordner temp/agenten/akkorde3: python -m unittest test_akkorde3"""
import re
import unittest

from akkorde import einheitlich, platz, symbol, umdeuten, vorschlag

# Toene als MIDI: n("F#3"), Akkorde als Liste
STUFE = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def n(t):
    return 12 * (int(t[-1]) + 1) + STUFE[t[0]] + t[1:-1].count("#") - t[1:-1].count("b")


def satz(takte, fuenfe=0, **kw):
    """je Takt "Bass Ton Ton Ton": Bass als ganze Note, der Akkord in Vierteln darueber, oben eine ruhige Melodie"""
    noten = []
    for i, t in enumerate(takte):
        bass, *rest = [n(x) for x in t.split()]
        noten.append((4 * i, 4, bass, 2))
        noten += [(4 * i + k, 1, h, 1) for k in range(4) for h in rest]
        noten.append((4 * i, 4, max(rest) + 12, 0))
    return [s for _, _, s, _ in vorschlag(noten, [(4 * i, 4, "4/4") for i in range(len(takte))], fuenfe, {0}, **kw)]


class Schreibweise(unittest.TestCase):
    def test_zwei_fuenf_eins_in_b_tonart(self):
        self.assertEqual(satz(["F2 Ab3 C4 Eb4", "Bb2 Ab3 D4 F4", "Eb2 G3 Bb3 Eb4"], -3), ["Fm7", "B♭7", "E♭"])

    def test_zwei_fuenf_eins_in_kreuz_tonart(self):
        self.assertEqual(satz(["C#3 E3 G#3 B3", "F#2 E3 A#3 C#4", "B2 D#3 F#3 B3"], 5), ["C♯m7", "F♯7", "B"])

    def test_moll_mit_leitton(self):
        self.assertEqual(satz(["A2 C4 E4 A4", "G#2 B3 E4 G#4", "A2 C4 E4 A4"]), ["Am", "E/G♯", "Am"])

    def test_zwischendominante_in_b_tonart(self):
        self.assertEqual(satz(["F2 A3 C4 F4", "F#2 A3 C4 D4", "G2 Bb3 D4 G4", "C2 Bb3 E4 G4", "F2 A3 C4 F4"], -1),
                         ["F", "D7/F♯", "Gm", "C7", "F"])

    def test_zwischendominante_weit_in_den_b(self):
        self.assertEqual(satz(["Db2 F3 Ab3 Db4", "F2 A3 C4 Eb4", "Bb2 Db4 F4 Bb4", "Ab2 C4 Eb4 Gb4", "Db2 F3 Ab3 Db4"], -5),
                         ["D♭", "F7", "B♭m", "A♭7", "D♭"])

    def test_tiefe_sechste_stufe(self):
        self.assertEqual(satz(["C3 E3 G3 C4", "Ab2 C4 Eb4 Ab4", "G2 B3 D4 G4", "C3 E3 G3 C4"]), ["C", "A♭", "G", "C"])

    def test_tonartwechsel_ohne_neue_vorzeichen(self):
        C = ["C3 E3 G3 C4", "F2 F3 A3 C4", "G2 G3 B3 D4", "C3 E3 G3 C4"]
        E = ["B2 A3 D#4 F#4", "E2 G#3 B3 E4", "A2 A3 C#4 E4", "B2 A3 D#4 F#4", "E2 G#3 B3 E4", "C#3 G#3 C#4 E4", "B2 A3 D#4 F#4",
             "E2 G#3 B3 E4"]
        self.assertEqual(satz(C + E)[4:], ["B7", "E", "A", "B7", "E", "C♯m", "B7", "E"])

    def test_tonartwechsel_mit_vorzeichen(self):
        V = satz(["C3 E3 G3 C4", "G2 G3 B3 D4", "Db3 F3 Ab3 Db4", "Ab2 Ab3 C4 Eb4"], [0, 0, -5, -5])
        self.assertEqual(V, ["C", "G", "D♭", "A♭"])

    def test_funktion_bestimmt_den_grundton(self):
        C, a = (0, 0), (0, 1)
        self.assertEqual(platz(6, "dim7", C, (7, 1))[0], 6)             # F#dim7 vor G
        self.assertEqual(platz(3, "dim7", C, (2, 2))[0], -3)            # Ebdim7 vor Dm
        self.assertEqual(platz(4, "7", a, (9, 3))[0], 4)                # E7 vor Am, nie Fb
        self.assertEqual(platz(1, "7", C, (0, 0))[0], -5)               # Tritonusersatz Db7 vor C
        self.assertEqual(platz(10, "", C, None)[0], -2)                 # bVII als b
        self.assertEqual(platz(8, "7", a, (1, 7))[0], 8)                # G#7 vor C#m
        self.assertEqual(platz(8, "", (-3, 0), None)[0], -4)

    def test_eine_schreibweise_je_tonart(self):
        k = einheitlich([((0, 8, False), -4, False), ((0, 8, False), 8, True), ((0, 8, False), -4, False), ((1, 8, False), -4, False)])
        self.assertEqual(k, [8, 8, 8, -4])

    def test_verminderte_septime_als_bass(self):
        self.assertEqual(symbol(8, "dim7", 5, 0, 8), "G♯dim7/F")


class Umdeuten(unittest.TestCase):
    def test_sext_oder_mollsept(self):
        C = (0, 0)
        self.assertEqual(umdeuten(9, "m7", 0, None, C), (0, "6"))       # Schluss C E G A
        self.assertEqual(umdeuten(9, "m7", 0, 2, C), (9, "m7"))         # Am7/C vor D: ii - V
        self.assertEqual(umdeuten(9, "m7", 9, 2, C), (9, "m7"))
        self.assertEqual(umdeuten(9, "m7♭5", 0, None, C), (0, "m6"))
        self.assertEqual(umdeuten(9, "m7♭5", 0, 2, (-2, 1)), (9, "m7♭5"))

    def test_sext_am_schluss(self):
        self.assertEqual(satz(["C3 E3 G3 C4", "G2 G3 B3 D4", "C3 E3 G3 A3"]), ["C", "G", "C6"])

    def test_mollsept_vor_der_dominante(self):
        self.assertEqual(satz(["A2 C4 E4 G4", "D2 C4 F#4 A4", "G2 B3 D4 G4"], 1), ["Am7", "D7", "G"])

    def test_sus(self):
        self.assertEqual(umdeuten(0, "sus2", 7, None, (0, 0)), (7, "sus4"))
        self.assertEqual(umdeuten(7, "sus4", 0, None, (0, 0)), (0, "sus2"))

    def test_verminderte_septime_auf_und_ab(self):
        self.assertEqual(satz(["C3 E3 G3 C4", "C#3 E3 G3 Bb3", "D3 F3 A3 D4", "G2 F3 B3 D4", "C3 E3 G3 C4"]),
                         ["C", "C♯dim7", "Dm", "G7", "C"])
        self.assertEqual(satz(["E3 G3 B3 E4", "Eb3 Gb3 A3 C4", "D3 F3 A3 D4", "G2 F3 B3 D4", "C3 E3 G3 C4"]),
                         ["Em", "E♭dim7", "Dm", "G7", "C"])

    def test_uebermaessig(self):
        self.assertEqual(umdeuten(0, "aug", 0, 9, (0, 1)), (4, "aug"))  # E+ vor Am, nicht C+


class Feinheiten(unittest.TestCase):
    def test_grosse_septime_in_der_begleitung(self):
        self.assertEqual(satz(["C3 E3 G3 B3", "F2 F3 A3 C4"]), ["Cmaj7", "F"])

    def test_leitton_nur_im_durchgang(self):
        N = [(0, 4, n("C3"), 2)] + [(k, 1, h, 1) for k in range(4) for h in (n("E3"), n("G3"))]
        N += [(0, 1, n("C5"), 0), (1, .5, n("B4"), 0), (1.5, 2.5, n("C5"), 0)]
        self.assertEqual([s for _, _, s, _ in vorschlag(N, [(0, 4, "4/4")], 0, {0})], ["C"])

    def test_septime_im_bass_als_slash(self):
        self.assertEqual(satz(["G2 G3 B3 D4", "F#2 G3 B3 D4", "E2 G3 B3 E4"], 1), ["G", "G/F♯", "Em"])

    def test_vorgezogener_akkord_steht_auf_der_eins(self):
        N = [(0, 3.5, h, 1) for h in (n("C4"), n("E4"), n("G4"))] + [(0, 3.5, n("C3"), 2)]
        N += [(3.5, 4.5, h, 1) for h in (n("C4"), n("F4"), n("A4"))] + [(3.5, 4.5, n("F2"), 2)]
        V = vorschlag(N, [(0, 4, "4/4"), (4, 4, "4/4")])
        self.assertEqual([(t, z, s) for t, z, s, _ in V], [(1, 1, "C"), (2, 1, "F")])

    def test_nur_buchstaben_zahlen_kreuz_b_slash(self):
        erlaubt = re.compile(r"[A-G][♯♭]?(maj7|m7♭5|m7|m6|m|7sus4|7|6|sus4|sus2|dim7|dim|aug)?(/[A-G][♯♭]{0,2})?$")
        for f in range(-7, 8):
            for art in ("", "m", "6", "m6", "maj7", "m7♭5", "dim7", "aug"):
                for g in range(12):
                    self.assertRegex(symbol(g, art, (g + 7) % 12, f), erlaubt)


if __name__ == "__main__":
    unittest.main()
