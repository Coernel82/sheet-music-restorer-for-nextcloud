"""kuenstliche Faelle: python -m unittest aus diesem Ordner"""
import io
import unittest
import xml.etree.ElementTree as X

import cv2
import numpy as np

import stimmen as M

Q = 20


def blatt(systeme, m, klammer="akkolade"):
    """gezeichnete Seite -> (bild, linien); Klammer am untersten Paar jedes Systems"""
    b = np.full((systeme * m * 8 * Q + 200, 1000), 255, np.uint8)
    li = []
    for s in range(systeme):
        oben = 100 + s * m * 8 * Q
        for i in range(m):
            y = [oben + i * 7 * Q + k * Q for k in range(5)]
            for v in y:
                cv2.line(b, (100, v), (900, v), 0, 2)
            li.append([100, 900, y, Q])
        o, u = li[-2][2][0], li[-1][2][4]
        cv2.line(b, (100, li[-m][2][0]), (100, u), 0, 2)
        t = np.linspace(0, 1, 200)
        if klammer == "akkolade":
            pts = np.c_[75 + 12 * np.abs(np.sin(2 * np.pi * t)) + 6 * (np.abs(t - .5) > .1), o + t * (u - o)]
            cv2.polylines(b, [pts.astype(np.int32)], False, 0, 4)
        elif klammer == "balken":
            cv2.rectangle(b, (70, o), (80, u), 0, -1)
    return b, li


def seite(teile, takte, systeme):
    """teile = [(name, schluessel je System)]; jede Zeile bekommt je Takt eine ganze Note"""
    w = X.Element("score-partwise")
    pl = X.SubElement(w, "part-list")
    for p, (name, _) in enumerate(teile):
        sp = X.SubElement(pl, "score-part", id=f"P{p}")
        X.SubElement(sp, "part-name").text = name
    ton = 0
    for p, (_, cl) in enumerate(teile):
        part = X.SubElement(w, "part", id=f"P{p}")
        for i in range(takte):
            m = X.SubElement(part, "measure", number=str(i + 1))
            if systeme > 1 and i and not i % (takte // systeme):
                X.SubElement(m, "print", {"new-system": "yes"})
            if not i:
                a = X.SubElement(m, "attributes")
                M._zahl(a, "divisions", 1)
                for s, c in enumerate(cl):
                    k = X.SubElement(a, "clef", number=str(s + 1))
                    M._zahl(k, "sign", c)
            for s, _c in enumerate(cl):
                if s:
                    M._zahl(X.SubElement(m, "backup"), "duration", 4)
                n = X.SubElement(m, "note")
                h = X.SubElement(n, "pitch")
                M._zahl(h, "step", "CDEFGAB"[(p + s) % 7])
                M._zahl(h, "octave", 3 + i % 3)
                M._zahl(n, "duration", 4)
                M._zahl(n, "voice", 1)
                M._zahl(n, "staff", s + 1)
    return io.BytesIO(X.tostring(w))


LIED = [("Voice", "G"), ("Piano", "GF")]
DREI = [("Voice", "G"), ("Voice", "G"), ("Voice", "F")]


def lauf(*seiten):
    """seiten = [(xml, (bild, linien))]"""
    return M.richten([s[0] for s in seiten], [s[1][0] for s in seiten], [s[1][1] for s in seiten])


def zeilen(daten):
    return [(z["name"], z["schluessel"], z["takte"]) for z in M.lesen(io.BytesIO(daten))[1]]


def toene(d):
    return [n.findtext("pitch/step") + n.findtext("pitch/octave") for n in X.parse(d).getroot().iter("note")]


class Faelle(unittest.TestCase):
    def test_klavier_als_voice(self):
        d = seite(DREI, 8, 2)
        r = lauf((seite(LIED, 8, 2), blatt(2, 3)), (d, blatt(2, 3)))
        self.assertIsNone(r[0])
        self.assertEqual(zeilen(r[1]), [("Voice", "G", 8), ("Piano", "G", 8), ("Piano", "F", 8)])
        d.seek(0)
        self.assertEqual(sorted(toene(d)), sorted(toene(io.BytesIO(r[1]))))

    def test_ohne_akkolade_bleibt(self):
        for art in ("balken", None):
            r = lauf((seite(LIED, 8, 2), blatt(2, 3)), (seite(DREI, 8, 2), blatt(2, 3, art)))
            self.assertEqual(r, [None, None])

    def test_falsche_systemzahl_bleibt(self):
        r = lauf((seite(LIED, 8, 2), blatt(2, 3)), (seite(DREI, 8, 4), blatt(2, 3)))
        self.assertIsNone(r[1])

    def test_vorspiel_und_klavierstueck(self):
        zwei = [("Voice", "G"), ("Voice", "F")]
        r = lauf((seite(zwei, 4, 2), blatt(2, 2)), (seite(LIED, 8, 2), blatt(2, 3)))
        self.assertEqual([z[0] for z in zeilen(r[0])], ["Piano", "Piano"])
        r = lauf((seite(zwei, 4, 2), blatt(2, 2)))
        self.assertEqual([z[0] for z in zeilen(r[0])], ["Piano", "Piano"])

    def test_chor_bleibt(self):
        gg = [("Voice", "G"), ("Voice", "G")]
        self.assertEqual(lauf((seite(gg, 4, 2), blatt(2, 2))), [None])
        self.assertEqual(lauf((seite([("Voice", "G"), ("Voice", "F")], 4, 2), blatt(2, 2, "balken"))), [None])

    def test_gestapelte_systeme(self):
        viele = [("Voice", "G"), ("Voice", "G"), ("Voice", "F")] * 4
        d = seite(viele, 3, 1)
        r = lauf((seite(LIED, 8, 2), blatt(2, 3)), (d, blatt(4, 3, None)))
        self.assertEqual(zeilen(r[1]), [("Voice", "G", 12), ("Piano", "G", 12), ("Piano", "F", 12)])
        self.assertEqual(M.lesen(io.BytesIO(r[1]))[2], 4)
        d.seek(0)
        self.assertEqual(sorted(toene(d)), sorted(toene(io.BytesIO(r[1]))))

    def test_chorsatz_ohne_raster_bleibt(self):
        chor = [("Voice", "G")] * 4 + [("Voice", "F")] * 2
        r = lauf((seite(LIED, 8, 2), blatt(2, 3)), (seite(chor, 3, 1), blatt(2, 3, None)))
        self.assertIsNone(r[1])


if __name__ == "__main__":
    unittest.main()
