"""kuenstliche Faelle: python -m unittest aus diesem Ordner"""
import io
import pathlib
import sys
import unittest
import xml.etree.ElementTree as X

import cv2
import numpy as np

sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import zeilen as M

Q = 20
LAGE = dict(G=2, F=4)


def blatt(systeme, verbunden=True):
    """systeme = [Zeilenzahl]; verbunden = True oder Menge der Systeme mit Anfangsstrich -> (bild, linien)"""
    b = np.full((sum(systeme) * 8 * Q + len(systeme) * 8 * Q + 200, 1000), 255, np.uint8)
    li, o = [], 100
    for s, m in enumerate(systeme):
        for i in range(m):
            y = [o + i * 7 * Q + k * Q for k in range(5)]
            for v in y:
                cv2.line(b, (100, v), (900, v), 0, 2)
            li.append([100, 900, y, Q])
        if verbunden is True or s in verbunden:
            cv2.line(b, (100, li[-m][2][0]), (100, li[-1][2][4]), 0, 2)
        o += m * 7 * Q + 8 * Q
    return b, li


def datei(teile, systeme):
    """teile = [(name, [Schluessel je Notenzeile des Parts])]; systeme = [(Takte, {(part, zeile): ton})] -> MusicXML als BytesIO"""
    w = X.Element("score-partwise")
    pl = X.SubElement(w, "part-list")
    for p, (name, _) in enumerate(teile):
        X.SubElement(X.SubElement(pl, "score-part", id=f"P{p + 1}"), "part-name").text = name
    for p, (_, schluessel) in enumerate(teile):
        part, stand, nr = X.SubElement(w, "part", id=f"P{p + 1}"), {}, 0
        for s, (takte, zeilen) in enumerate(systeme):
            for i in range(takte):
                nr += 1
                m = X.SubElement(part, "measure", number=str(nr))
                if s and not i:
                    X.SubElement(m, "print", {"new-system": "yes"})
                a = X.SubElement(m, "attributes")
                if nr == 1:
                    X.SubElement(a, "divisions").text = "1"
                for (tp, z), (ton, cl) in zeilen.items():
                    if tp != p:
                        continue
                    if stand.get(z) != cl and not i:
                        stand[z] = cl
                        c = X.SubElement(a, "clef", number=str(z + 1))
                        X.SubElement(c, "sign").text = cl
                    n = X.SubElement(m, "note")
                    h = X.SubElement(n, "pitch")
                    X.SubElement(h, "step").text = ton
                    X.SubElement(h, "octave").text = "4"
                    X.SubElement(n, "duration").text = "4"
                    X.SubElement(n, "voice").text = "1"
                    X.SubElement(n, "staff").text = str(z + 1)
    f = io.BytesIO()
    X.ElementTree(w).write(f)
    f.seek(0)
    return f


TEILE = [("Voice", ["G"]), ("Piano", ["G", "F"])]
VOLL = {(0, 0): ("C", "G"), (1, 0): ("E", "G"), (1, 1): ("G", "F")}
KLAVIER = {(1, 0): ("E", "G"), (1, 1): ("G", "F")}


def richtig():
    return datei(TEILE, [(2, VOLL), (2, VOLL)])


def einzeln(takte, erst=None):
    """jede Zeile als eigenes System gelesen, alles im Klavier-Part, oberes System"""
    kopf = [(erst, {(0, 0): ("E", "G"), (0, 1): ("G", "F")})] if erst else []
    return datei([("Piano", ["G", "F"])], kopf + [(t, {(0, 0): v}) for t, v in zip(takte, [("C", "G"), ("E", "G"), ("G", "F")] * 9)])


def lauf(seite, systeme, verbunden=True):
    b1, l1 = blatt([3, 3])
    b2, l2 = blatt(systeme, verbunden)
    return M.richten([richtig(), seite], [b1, b2], [l1, l2])


def noten(xml):
    """-> je Takt {(Part, Notenzeile): Ton}"""
    r = X.fromstring(xml)
    aus = {}
    for p, part in enumerate(r.findall("part")):
        for i, m in enumerate(part.findall("measure")):
            for n in m.findall("note"):
                aus.setdefault(i, {})[p, n.findtext("staff", "1")] = n.findtext("pitch/step") or "Pause"
    return aus


class Zeilen(unittest.TestCase):
    def test_richtige_seite_bleibt(self):
        self.assertEqual(lauf(richtig(), [3, 3])[1], (None, None, None))

    def test_einzeln_gelesen(self):
        xml, gruppen, meldung = lauf(einzeln([2, 2, 2, 3, 3, 3]), [3, 3])[1]
        self.assertEqual((gruppen, meldung), ([3, 3], None))
        N = noten(xml)
        self.assertEqual(len(N), 5)
        self.assertEqual(N[0], {(0, "1"): "C", (1, "1"): "E", (1, "2"): "G"})
        self.assertEqual(N[4], N[0])

    def test_nur_ein_system_mit_strich_genuegt(self):
        self.assertEqual(lauf(einzeln([2] * 6), [3, 3], {1})[1][1], [3, 3])

    def test_vorspiel_ohne_gesang(self):
        xml, gruppen, _ = lauf(einzeln([2] * 6, erst=3), [2, 3, 3])[1]
        self.assertEqual(gruppen, [2, 3, 3])
        N = noten(xml)
        self.assertEqual(N[0], {(0, "1"): "Pause", (1, "1"): "E", (1, "2"): "G"})
        self.assertEqual(N[3][0, "1"], "C")

    def test_ohne_jeden_strich_nur_melden(self):
        xml, _, meldung = lauf(einzeln([2] * 6), [3, 3], set())[1]
        self.assertIsNone(xml)
        self.assertIn("kein Verbindungsstrich", meldung)

    def test_taktzahlen_passen_nicht(self):
        xml, _, meldung = lauf(einzeln([2, 3, 2, 2, 2, 2]), [3, 3])[1]
        self.assertIsNone(xml)
        self.assertIn("keine passende", meldung)

    def test_zeilenzahl_passt_nicht(self):
        xml, _, meldung = lauf(einzeln([2] * 5), [3, 3])[1]
        self.assertIsNone(xml)
        self.assertIn("5 gelesene, 6 gezeichnete", meldung)

    def test_ohne_vorbild_nichts(self):
        b, li = blatt([3, 3])
        self.assertEqual(M.richten([einzeln([2] * 6)], [b], [li])[0], (None, None, None))


if __name__ == "__main__":
    unittest.main()
