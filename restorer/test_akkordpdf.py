"""Aufruf: python -m unittest test_akkordpdf (im Ordner des Moduls). Kunstseiten, auch gedreht und mit CropBox."""
import json
import pathlib
import tempfile
import unittest

import numpy as np
import pypdfium2 as pdfium
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, NumberObject, RectangleObject

import akkordpdf

BP, HP, DPI = 600, 800, 400 / 72                  # sichtbare Seite in Punkten
SP = 6                                            # Zwischenraum in Punkten
ZEILEN = (150, 350)                               # oberste Linie je System, von oben


def kunstseite(ziel, drehung=0, rand=0, tinte=()):
    """schreibt ein PDF, dessen ANGEZEIGTE Seite BP x HP ist; tinte = [(x, y von oben, b, h)]"""
    kaesten = [(50, z + k * SP, 500, .6) for z in ZEILEN for k in range(5)] + list(tinte)
    ub, uh = (BP, HP) if drehung in (0, 180) else (HP, BP)
    # angezeigt (u, v von oben) -> PDF-Koordinaten des Ausschnitts, je Drehung
    def um(u, v):
        x, y = {0: (u, uh - v), 90: (v, u), 180: (ub - u, v), 270: (ub - v, uh - u)}[drehung]
        return x + rand, y + rand
    befehle = []
    for x, y, b, h in kaesten:
        (a, c), (d, e) = um(x, y), um(x + b, y + h)
        befehle.append(f"{min(a, d):.2f} {min(c, e):.2f} {abs(d - a):.2f} {abs(e - c):.2f} re f")
    w = PdfWriter()
    s = w.add_blank_page(ub + 2 * rand, uh + 2 * rand)
    strom = DecodedStreamObject()
    strom.set_data((" ".join(befehle) + " q 2 0 0 2 7 7 cm").encode())      # absichtlich ohne Q: darf die Symbole nicht verschieben
    s[NameObject("/Contents")] = w._add_object(strom)
    if rand:
        s.cropbox = RectangleObject((rand, rand, rand + ub, rand + uh))
    if drehung:
        s[NameObject("/Rotate")] = NumberObject(drehung)
    with open(ziel, "wb") as f:
        w.write(f)


def lage():
    return dict(b=BP * DPI, h=HP * DPI, koepfe=[],
                linien=[[50 * DPI, 550 * DPI, [(z + k * SP + .3) * DPI for k in range(5)], SP * DPI] for z in ZEILEN])


def akk(x, zeile, text="C", sicher=1.):
    return dict(seite=0, x=x / BP, y=(ZEILEN[zeile] - 3 * SP) / HP, text=text, sicher=sicher)


def grau(pdf):
    d = pdfium.PdfDocument(str(pdf))
    g = np.asarray(d[0].render(scale=2, grayscale=True).to_pil().convert("L")).copy()
    d.close()
    return g


class Setzen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.q, self.z = pathlib.Path(t.name) / "q.pdf", pathlib.Path(t.name) / "z.pdf"

    def lauf(self, akkorde, **seite):
        kunstseite(self.q, **seite)
        vorher = self.q.read_bytes()
        stand = akkordpdf.erzeuge(self.q, akkorde, [lage()], self.z)
        self.assertEqual(vorher, self.q.read_bytes())
        return stand

    def pruefe_pixel(self, stand):
        """neue Tinte nur in den gemeldeten Kaesten, nie auf alter Tinte, in jedem Kasten etwas"""
        a, b = grau(self.q), grau(self.z)
        self.assertEqual(a.shape, b.shape)
        neu = (b < 180) & (a >= 180)
        self.assertTrue(((b < 180) | (a >= 180)).all())
        H, W = a.shape
        erlaubt = np.zeros_like(neu)
        for g in stand["seiten"][0]:
            x0, y0, x1, y1 = g["kasten"]
            k = slice(int(y0 * H) - 1, int(y1 * H) + 2), slice(int(x0 * W) - 1, int(x1 * W) + 2)
            erlaubt[k] = True
            self.assertGreater(neu[k].sum(), 20, g["text"])
            self.assertFalse((a[k][1:-1, 1:-1] < 180).any(), g["text"])
        self.assertFalse((neu & ~erlaubt).any())

    def test_drehungen_und_cropbox(self):
        akkorde = [akk(100, 0, "E♭maj7/G", .9), akk(300, 0, "F♯m7♭5", .2), akk(120, 1, "B♭7")]
        bilder = []
        for drehung in (0, 90, 180, 270):
            for rand in (0, 37):
                with self.subTest(drehung=drehung, rand=rand):
                    s = self.lauf(akkorde, drehung=drehung, rand=rand)
                    self.assertEqual((s["gesetzt"], s["weggelassen"]), (3, 0))
                    self.pruefe_pixel(s)
                    bilder.append(grau(self.z) < 128)
        for b in bilder[1:]:                      # gleich angezeigt, egal wie die Seite gebaut ist
            self.assertLess((b != bilder[0]).mean(), .002)

    def test_gemeinsame_hoehe_und_hindernis(self):
        note = (195, ZEILEN[0] - 30, 30, 28)      # hohe Note unter dem zweiten Symbol
        s = self.lauf([akk(100, 0), akk(200, 0), akk(400, 0)], tinte=[note])
        g = s["seiten"][0]
        self.assertEqual(len(g), 3)
        self.assertEqual(len({x["grund"] for x in g}), 1)
        self.assertLess(g[0]["kasten"][3] * HP, ZEILEN[0] - 3)
        self.pruefe_pixel(s)

    def test_dicht_nicht_uebereinander(self):
        s = self.lauf([akk(100 + 9 * i, 0, "C♯m7") for i in range(6)])
        k = [g["kasten"] for g in s["seiten"][0]]
        self.assertEqual(s["gesetzt"] + s["weggelassen"], 6)
        self.assertGreater(s["weggelassen"], 0)
        for i, a in enumerate(k):
            for b in k[i + 1:]:
                self.assertTrue(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])
        self.pruefe_pixel(s)

    def test_kein_platz(self):
        s = self.lauf([akk(100, 0)], tinte=[(0, 20, BP, ZEILEN[0] - 21)])
        self.assertEqual((s["gesetzt"], s["weggelassen"]), (0, 1))

    def test_klammern_und_fremde_zeichen(self):
        self.assertEqual(akkordpdf.beschriftung(dict(text="C", sicher=False)), "(C)")
        self.assertEqual(akkordpdf.beschriftung(dict(text="C", sicher=.59)), "(C)")
        self.assertEqual(akkordpdf.beschriftung(dict(text="C", sicher=.6)), "C")
        self.assertEqual(akkordpdf.beschriftung(dict(text="F#7", sicher=True)), "F♯7")
        self.assertIsNone(akkordpdf.beschriftung(dict(text="C°", sicher=1)))

    def test_alle_akkordarten_setzbar(self):
        for art in ("", "m", "7", "maj7", "m7", "sus4", "7sus4", "sus2", "dim", "m7♭5", "dim7", "aug", "6", "m6"):
            self.assertIsNotNone(akkordpdf.beschriftung(dict(text=f"B♭{art}/F♯", sicher=0)), art)

    def test_text_lesbar_und_vorlage_geschuetzt(self):
        self.lauf([akk(100, 0, "Dm7")])
        self.assertIn("Dm7", PdfReader(str(self.z)).pages[0].extract_text())
        with self.assertRaises(ValueError):
            akkordpdf.erzeuge(self.q, [akk(1, 0)], [lage()], self.q)

    def test_ohne_aufbereitung_aus_seitenbildern(self):
        o = self.q.parent
        W, H = 1600, 2200
        g = np.full((H, W), 255, np.uint8)
        for k in range(5):
            g[600 + 20 * k: 602 + 20 * k, 100:1500] = 0
        for i in (1, 2):
            Image.fromarray(g).save(o / f"neu_{i}.webp", lossless=True)
            (o / f"lage_{i}.json").write_text(json.dumps(dict(linien=[[100, 1500, [601 + 20 * k for k in range(5)], 20]], koepfe=[])))
        (o / "seiten.json").write_text(json.dumps([dict(b=W, h=H)] * 2))
        q = akkordpdf.vorlage(o, o / "vorlage.pdf")
        akkorde = [dict(seite=i, x=.2, y=(601 - 60) / H, text="F♯m", sicher=1) for i in (0, 1)]
        s = akkordpdf.erzeuge(q, akkorde, akkordpdf.lagen_laden(o), self.z)
        self.assertEqual((s["gesetzt"], s["weggelassen"]), (2, 0))
        self.assertEqual(len(PdfReader(str(self.z)).pages), 2)
        self.assertLess(s["seiten"][1][0]["kasten"][3], 601 / H)


if __name__ == "__main__":
    unittest.main()
