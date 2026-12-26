"""Tests ohne Texterkennung, mit selbst gebauter Mini-Seite. Aufruf:  python -m unittest test_liedtext"""
import tempfile
import unittest
import xml.etree.ElementTree as X

try:
    from export import liedtext
except ImportError:
    import liedtext


def woerter(*w, sicher=96):
    """(Mitte, Text) -> Tesseract-Woerter"""
    return [(x - 8, x + 8, 10, t, sicher) for x, t in w]


def silben(*w, gleich=True, sicher=96):
    S = liedtext.silben(woerter(*w, sicher=sicher))
    for s in S:
        s.update(gleich=gleich, y=150)
    return S


# q = 10: Linien 50..90 (Gesang) und 200..240 (Klavier); eine Tonstufe = 5
LAGE = dict(linien=[[0, 1000, [50, 60, 70, 80, 90], 10], [0, 1000, [200, 210, 220, 230, 240], 10]], koepfe=[])
X_ = [100, 200, 300, 400]
SPIEL = dict(takte=[dict(system=0, o=(50 - 30) / 300, punkte=[(i, x / 1000) for i, x in enumerate(X_)] + [(4, .5)])])


def seite(stufen="EFGA"):
    noten = "".join(f"<note><pitch><step>{s}</step><octave>4</octave></pitch><duration>1</duration></note>" for s in stufen)
    return X.fromstring(f"<score-partwise><part id='P1'><measure number='1'><attributes><divisions>1</divisions></attributes>{noten}</measure></part></score-partwise>")


def koepfe(*y):
    return dict(LAGE, koepfe=[[x, v] for x, v in zip(X_, y)])


def texte(w):
    return [(n.findtext("pitch/step"), l.get("number"), l.findtext("syllabic"), l.findtext("text")) for n in w.iter("note") for l in n.findall("lyric")]


GEDRUCKT = koepfe(90, 85, 80, 75)          # E F G A im Violinschluessel


class Silben(unittest.TestCase):
    def test_trennstriche_und_reste(self):
        S = liedtext.silben(woerter((10, "Be"), (20, "-"), (30, "fore"), (50, "mf"), (60, "you,___"), (90, "ev-ry")))
        self.assertEqual([(s["text"], s["vor"], s["nach"]) for s in S],
                         [("Be", False, True), ("fore", True, False), ("you,", False, False), ("ev", False, True), ("ry", True, False)])

    def test_bestaetigen(self):
        S = liedtext.silben(woerter((10, "Kind."), (40, "xq"), (70, "of")))
        liedtext.bestaetigen(S, "kind. of")
        self.assertEqual([(s["text"], s["gleich"]) for s in S], [("kind.", True), ("xq", False), ("of", True)])

    def test_melisma_und_ferne_silbe(self):
        S = liedtext.silben(woerter((100, "a"), (300, "b"), (900, "c")))
        self.assertEqual([j for j, _ in liedtext.ausrichten(S, X_, 10)], [0, 2, None])

    def test_zeilen(self):
        z = liedtext.zeilen([(50, 60, 30, "b", 9), (0, 9, 10, "a", 9), (20, 30, 12, "c", 9)], 10)
        self.assertEqual([[w[3] for w in a] for a in z], [["a", "c"], ["b"]])


class Setzen(unittest.TestCase):
    def setzen(self, zeilen, lage=GEDRUCKT, stufen="EFGA"):
        w = seite(stufen)
        liedtext.setzen(w, [(0, zeilen)], lage, SPIEL, (300, 1000))
        return texte(w)

    def test_strophen(self):
        t = self.setzen([silben((100, "eins"), (200, "zwei")), silben((100, "drei"))])
        self.assertEqual(t, [("E", "1", "single", "eins"), ("E", "2", "single", "drei"), ("F", "1", "single", "zwei")])

    def test_unsicheres_bleibt_weg(self):
        S = silben((100, "gut"), (200, "xy"))
        S[1].update(gleich=False, sicher=60)
        self.assertEqual(self.setzen([S]), [("E", "1", "single", "gut")])

    def test_rest_ohne_setzbares_zaehlt_nicht_als_strophe(self):
        t = self.setzen([silben((100, "zz"), gleich=False, sicher=40), silben((100, "ja"))])
        self.assertEqual(t, [("E", "1", "single", "ja")])

    def test_zeile_ohne_noten_darueber(self):
        self.assertEqual(self.setzen([silben((600, "alle"), (700, "Rechte"), (800, "vorbehalten"))]), [])

    def test_schluessel_falsch_gelesen(self):
        t = self.setzen([silben((100, "a"), (200, "bb"), (300, "cc"), (400, "dd"))], stufen="CDEF")     # alle gleich versetzt
        self.assertEqual(len(t), 4)

    def test_einzelne_note_passt_nicht_zum_druck(self):
        t = self.setzen([silben((100, "aa"), (200, "bb"), (300, "cc"), (400, "dd"))], stufen="EFCA")
        self.assertEqual([x[3] for x in t], ["aa", "bb", "dd"])

    def test_seite_ohne_gezeichnete_koepfe(self):
        self.assertEqual(self.setzen([silben((100, "a"), (200, "bb"))], lage=LAGE), [])

    def test_taktzahl_ungleich(self):
        self.assertEqual(liedtext.setzen(seite(), [], GEDRUCKT, dict(takte=[]), (300, 1000)), [])

    def test_ohne_spiel(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(liedtext.eintragen(d, [seite()], [1], "en"), ([], "kein spiel.json"))


if __name__ == "__main__":
    unittest.main()
