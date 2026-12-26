"""Kuenstliche Faelle fuer seitenfolge.py. Aufruf im Ordner: PYTHONUTF8=1 ../../venv-gpu/Scripts/python.exe -m unittest test_seitenfolge"""
import sys
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent
KERN = HIER / "restorer"
sys.path[:0] = [str(KERN), str(KERN / "aufbereitung")]

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image

import seitenfolge as S

TMP = HIER / "tmp"


def buchseite(marke, breit=827, hoch=1169):
    """eine Notenseite mit 7 Systemen; marke = Zahl schwarzer Kaestchen oben, damit links und rechts unterscheidbar sind"""
    g = np.full((hoch, breit), 255, np.uint8)
    for k in range(marke):
        cv2.rectangle(g, (90 + 60 * k, 60), (130 + 60 * k, 100), 0, -1)
    for y in range(170, hoch - 100, 140):
        for j in range(5):
            cv2.line(g, (80, y + 10 * j), (breit - 80, y + 10 * j), 0, 2)
        for x in range(150, breit - 90, 60):
            cv2.ellipse(g, (x, y + 25), (8, 6), -20, 0, 360, 0, -1)
            cv2.line(g, (x + 7, y + 25), (x + 7, y - 15), 0, 2)
    return g


def noten(saat):
    """Notenseite mit zufaelligen Tonhoehen: fuer den Bildabgleich braucht jede Stelle ein eigenes Aussehen"""
    z = np.random.default_rng(saat)
    g = np.full((1169, 827), 255, np.uint8)
    for y in range(170, 1070, 140):
        for j in range(5):
            cv2.line(g, (80, y + 10 * j), (747, y + 10 * j), 0, 2)
        for x in range(120, 720, 45):
            h = y + 5 * int(z.integers(0, 9))
            cv2.ellipse(g, (x, h), (8, 6), -20, 0, 360, 0, -1)
            cv2.line(g, (x + 7, h), (x + 7, h - 38), 0, 2)
        cv2.putText(g, "".join(z.choice(list("abdeghklmnoprstu "), 40)), (90, y + 80), cv2.FONT_HERSHEY_COMPLEX, .7, 0, 1, cv2.LINE_AA)
    return g


def doppel():
    return np.hstack([buchseite(1), buchseite(3)])


def quernoten():
    return buchseite(2, 1654, 1169)


def pdf(name, bilder, rot=0, crop=None):
    """bilder = sichtbare Seiten; rot = /Rotate; crop = (links, oben, rechts, unten) als sichtbare Bruchteile"""
    TMP.mkdir(exist_ok=True)
    roh = [Image.fromarray(np.ascontiguousarray(np.rot90(b, rot // 90))) for b in bilder]     # gegen den Uhrzeiger gespeichert
    p = TMP / f"{name}.pdf"
    roh[0].save(p, save_all=True, append_images=roh[1:], resolution=100)
    if rot or crop:
        d = pdfium.PdfDocument(p.read_bytes())
        for i in range(len(d)):
            s = d[i]
            s.set_rotation(rot)
            if crop:
                l, o, r, u = crop
                _, _, W, H = s.get_mediabox()
                k = {0: (l * W, (1 - u) * H, r * W, (1 - o) * H),       # sichtbare Bruchteile -> Seitenkoordinaten
                     90: (o * W, l * H, u * W, r * H),
                     180: ((1 - r) * W, o * H, (1 - l) * W, u * H),
                     270: ((1 - u) * W, (1 - r) * H, (1 - o) * W, (1 - l) * H)}[rot]
                s.set_cropbox(*k)
        d.save(p)
        d.close()
    return [p]


def teile(f):
    return [b.teil for b in f.blaetter]


class Teilen(unittest.TestCase):
    def kaestchen(self, h):
        return cv2.connectedComponents((h[:int(.09 * len(h))] < 100).astype(np.uint8))[0] - 1

    def pruefe_haelften(self, pfade, sicht):
        """jede Haelfte muss pixelgleich (bis auf Rundung) der erwartete Ausschnitt des sichtbaren Bildes sein"""
        f = S.seitenfolge(pfade)
        self.assertEqual(teile(f), ["links", "rechts"])
        self.assertTrue(f.sicher)
        self.assertEqual([self.kaestchen(S.rendern(pfade, b, 1240, 1754)) for b in f.blaetter], [1, 3])      # nicht vertauscht
        for b in f.blaetter:
            h = S.rendern(pfade, b, 1240, 1754)
            soll = sicht[:, int(b.x0 * sicht.shape[1]):int(b.x1 * sicht.shape[1])]
            soll = cv2.resize(soll, (h.shape[1], h.shape[0]), interpolation=cv2.INTER_AREA)
            a, c = (cv2.GaussianBlur(x, (0, 0), 3).astype(float) for x in (h, soll))
            self.assertLess(np.abs(a - c).mean(), 6, b)
            self.assertTrue(h.shape[0] >= 1750 or h.shape[1] >= 1236, h.shape)          # Haelfte fuellt selbst die Zielgroesse

    def test_doppelseite_in_jeder_drehung(self):
        g = doppel()
        for rot in (0, 90, 180, 270):
            with self.subTest(rot=rot):
                self.pruefe_haelften(pdf(f"d{rot}", [g], rot), g)

    def test_zugeschnitten_falz_nicht_mittig(self):
        g = doppel()
        H, W = g.shape
        crop = (.02, .03, .88, .96)          # stark ungleich: eine gespiegelte Umrechnung laege um .12 daneben
        l, o, r, u = crop
        sicht = g[int(o * H):int(u * H), int(l * W):int(r * W)]
        for rot in (0, 90, 180, 270):
            with self.subTest(rot=rot):
                pfade = pdf(f"c{rot}", [g], rot, crop)
                self.pruefe_haelften(pfade, sicht)
                self.assertAlmostEqual(S.seitenfolge(pfade).blaetter[0].x1, (.5 - l) / (r - l), delta=.01)

    def test_drehen_wird_beruecksichtigt(self):
        g = doppel()
        pfade = pdf("kopf", [np.ascontiguousarray(np.rot90(g, 2))])
        f = S.seitenfolge(pfade, drehen=lambda p, n: 180)
        h = S.rendern(pfade, f.blaetter[0], 1240, 1754, drehen=lambda p, n: 180)
        oben = h[:int(.09 * len(h))]
        n = cv2.connectedComponents((oben < 100).astype(np.uint8))[0] - 1
        self.assertEqual(n, 1)                                      # links steht die Seite mit einem Kaestchen

    def test_hochformat_wird_nicht_auf_drehung_geprueft(self):
        S.seitenfolge(pdf("ohne", [buchseite(1)] * 2), drehen=lambda p, n: self.fail("drehen aufgerufen"))

    def test_haelften_decken_sich_mit_einzelscan(self):
        """die Schleife des Patches: Doppelscan gegen leicht schief und kleiner gescannte Einzelseiten"""
        def scan(g):
            M = cv2.getRotationMatrix2D((g.shape[1] / 2, g.shape[0] / 2), .6, .96)
            return cv2.warpAffine(g, M, (g.shape[1], g.shape[0]), borderValue=255)
        links, rechts = noten(1), noten(2)
        a, b = pdf("doppel", [np.hstack([links, rechts])]), pdf("einzel", [scan(links), scan(rechts)])
        fa, fb = S.seitenfolge(a), S.seitenfolge(b)
        bilder = lambda p, f: [S.rendern(p, x, 1240, 1754) for x in f.blaetter]
        A, B = bilder(a, fa), bilder(b, fb)
        self.assertEqual(len(S.paare(fa, fb)), 2)
        for i in (0, 1):
            na, nb, deck = S.bild.mehrtinte(A[i], B[i])[:3]
            self.assertGreaterEqual(deck, .985)
            self.assertLess(max(na, nb), .5)
            falsch = S.bild.mehrtinte(A[i], B[1 - i])                # vertauschte Reihenfolge muss auffallen
            self.assertTrue(falsch is None or falsch[2] < .985 or max(falsch[:2]) > .5)

    def test_quer_gedruckt_bleibt_ganz(self):
        f = S.seitenfolge(pdf("quer", [quernoten()] * 3))
        self.assertEqual((teile(f), f.sicher), (["ganz"] * 3, True))

    def test_hochformat_bleibt_ganz(self):
        f = S.seitenfolge(pdf("hoch", [buchseite(1)] * 2))
        self.assertEqual((teile(f), f.sicher), (["ganz"] * 2, True))

    def test_hochformatblatt_quer_beschnitten_bleibt_ganz(self):
        f = S.seitenfolge(pdf("streifen", [buchseite(1)], crop=(0, 0, 1, .5)))
        self.assertEqual((teile(f), f.sicher), (["ganz"], True))

    def test_nachbarseite_ausgeblendet(self):
        f = S.seitenfolge(pdf("halb", [doppel()], crop=(0, 0, .5, 1)))
        self.assertEqual(teile(f), ["ganz"])

    def test_leere_haelfte_ist_unsicher(self):
        leer = np.hstack([buchseite(1), np.full((1169, 827), 255, np.uint8)])
        f = S.seitenfolge(pdf("leer", [doppel(), doppel(), leer]))
        self.assertEqual(teile(f), ["links", "rechts"] * 2 + ["ganz"])
        self.assertFalse(f.sicher)

    def test_ganz_ist_derselbe_renderaufruf(self):
        pfade = pdf("gleich", [buchseite(1)])
        a = S.rendern(pfade, S.seitenfolge(pfade).blaetter[0], 1240, 1754)
        self.assertTrue(np.array_equal(a, S.bild._rendern(pfade, 1, 1240, 1754)))


class Regeln(unittest.TestCase):
    Q, N, T = (True, None), (False, None), (True, .5)

    def test_dokument(self):
        e = S.entscheiden
        self.assertEqual((len(e([self.T]).blaetter), e([self.T]).sicher), (2, True))
        self.assertEqual((len(e([self.T] * 3 + [self.N]).blaetter), e([self.T] * 3 + [self.N]).sicher), (7, True))
        for seiten in ([self.T, self.N], [self.T, self.N, self.N], [self.T, self.Q, self.Q]):   # einzelne Treffer: ganz und unsicher
            f = e(seiten)
            self.assertEqual((len(f.blaetter), f.sicher), (len(seiten), False), seiten)

    def test_sperre(self):
        ganz, geteilt, unsicher = (S.entscheiden(x) for x in ([self.N], [self.T], [self.T, self.N]))
        self.assertIsNone(S.sperre(ganz, ganz))
        for a, b in ((geteilt, geteilt), (geteilt, ganz), (ganz, unsicher), (unsicher, unsicher)):
            self.assertTrue(S.sperre(a, b))

    def test_paare_ohne_teilung_wie_bisher(self):
        a, b = S.entscheiden([self.N] * 3), S.entscheiden([self.N] * 2)
        p = [(x and x.nr, y and y.nr) for x, y in S.paare(a, b, leer_a=[2])]
        self.assertEqual(p, [(1, 1), (3, 2)])                        # wie db.seitenpaare

    def test_paare_doppel_gegen_einzeln(self):
        a, b = S.entscheiden([self.T] * 2), S.entscheiden([self.N] * 4)
        p = [(x.nr, x.teil, y.nr) for x, y in S.paare(a, b)]
        self.assertEqual(p, [(1, "links", 1), (1, "rechts", 2), (2, "links", 3), (2, "rechts", 4)])


if __name__ == "__main__":
    unittest.main()
