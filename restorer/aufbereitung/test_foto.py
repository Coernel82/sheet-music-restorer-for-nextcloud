"""Kuenstliche Faelle fuer foto.py. Aufruf: python -m unittest test_foto (im Ordner restorer/aufbereitung)"""
import pathlib
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image

import foto

ABSTAND = 10                                      # Notenlinienabstand der Testseite (150 dpi)


def seite():
    """A4 bei 150 dpi mit Notensystemen und Noten bis dicht an die Raender"""
    g = np.full((1754, 1240), 240, np.uint8)
    for y in range(120, 1650, 190):
        for j in range(5):
            cv2.line(g, (60, y + j * ABSTAND), (1180, y + j * ABSTAND), 30, 1)
        for x in range(100, 1180, 90):
            cv2.ellipse(g, (x, y + 25), (7, 5), -20, 0, 360, 20, -1)
    for p in ((14, 14), (1225, 14), (1225, 1739), (14, 1739)):      # Zeichen ganz am Blattrand
        cv2.circle(g, p, 6, 0, -1)
    return g


def foto_von(g, ecken, groesse=(1700, 2200), grund=55, verlauf=True):
    """Blatt perspektivisch auf dunklen Tisch legen, Licht von links oben"""
    h, w = g.shape
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(ecken))
    a = cv2.warpPerspective(g, M, groesse, flags=cv2.INTER_LINEAR, borderValue=grund)
    if verlauf:
        y, x = np.mgrid[:groesse[1], :groesse[0]]
        a = (a * (1.02 - .3 * (x / groesse[0] + y / groesse[1]) / 2)).clip(0, 255).astype(np.uint8)
    return a


def kamera(breite, hoehe, kipp, dreh, brennweite=1900., groesse=(1700, 2200)):
    """Ecken eines Blatts, das eine Lochkamera gekippt und gedreht sieht (fuer das Seitenverhaeltnis)"""
    a, b = np.radians(kipp), np.radians(dreh)
    P = np.array([[-breite, -hoehe, 0], [breite, -hoehe, 0], [breite, hoehe, 0], [-breite, hoehe, 0]]) / 2.
    Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    P = P @ (Ry @ Rx).T + (0, 0, brennweite * 1.05)
    return P[:, :2] / P[:, 2:] * brennweite + (groesse[0] / 2, groesse[1] / 2)


ECKEN = [(190, 160), (1520, 230), (1600, 2050), (110, 1980)]


class Foto(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)

    def laden(self, g, name="a.png", **kw):
        p = pathlib.Path(self.ordner.name) / name
        Image.fromarray(g).convert(kw.pop("modus", "L")).save(p, **kw)
        return foto.Bildseite(p)

    def unveraendert(self, g, **kw):
        s = self.laden(g, **kw)
        self.assertIsNone(s.ecken)
        a = s.render(200 / 72, grayscale=True).to_numpy()
        f = s.pt * 200 / 72
        soll = cv2.resize(s.quelle, (round(g.shape[1] * f), round(g.shape[0] * f)), interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
        np.testing.assert_array_equal(a[:soll.shape[0], :soll.shape[1]], soll[:a.shape[0], :a.shape[1]])
        np.testing.assert_array_equal(s.quelle, g)

    def test_perspektive_wird_zurueckgerechnet(self):
        for ecken in (ECKEN, [(300, 200), (1400, 200), (1630, 2000), (80, 2000)]):
            q = foto.viereck(foto_von(seite(), ecken))
            self.assertIsNotNone(q)
            self.assertLess(np.linalg.norm(q - ecken, axis=1).max(), .6 * ABSTAND)

    def test_entzerrte_seite_deckt_sich_und_nichts_fehlt(self):
        g = seite()
        s = self.laden(foto_von(g, ECKEN))
        a = s.render(1240 / s.breite, grayscale=True).to_numpy()
        self.assertEqual(a.shape[1], 1240)
        h, w = a.shape                                                # wohin die Testseite im Ergebnis gehoert
        hin = cv2.getPerspectiveTransform(np.float32([[0, 0], [1240, 0], [1240, 1754], [0, 1754]]), np.float32(ECKEN))
        zurueck = cv2.getPerspectiveTransform(s.q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
        g = cv2.warpPerspective(g, zurueck @ hin, (w, h), borderValue=240)
        for p in ((14, 14), (1225, 14), (1225, 1739), (14, 1739)):   # auch die Zeichen am Blattrand sind noch da
            x, y = cv2.perspectiveTransform(np.float32([[p]]), zurueck @ hin)[0, 0].astype(int)
            self.assertLess(a[max(0, y - 6):y + 7, max(0, x - 6):x + 7].min(), 90, p)
        for x, y in ((a, g), (g, a)):                                  # Tinte liegt, wo sie hingehoert, und keine ist verschwunden
            nah = cv2.dilate((y < 160).astype(np.uint8), np.ones((11, 11))) > 0
            self.assertGreater(nah[x < 110].mean(), .97)
        hell = [np.median(a[y:y + 60, x:x + 60]) for x in (20, w // 2, w - 80) for y in (20, h // 2, h - 80)]
        self.assertGreater(min(hell), 232)                             # Lichtverlauf ist weg
        self.assertLess(max(hell) - min(hell), 15)

    def test_seitenverhaeltnis_bei_starker_kippung(self):
        for kipp, dreh in ((30, 0), (25, 18), (0, 28)):
            ecken = kamera(1240, 1754, kipp, dreh)
            s = self.laden(foto_von(seite(), ecken, verlauf=False))
            self.assertIsNotNone(s.ecken, (kipp, dreh))
            self.assertAlmostEqual(s.hoehe / s.breite, 1754 / 1240, delta=.05, msg=(kipp, dreh))

    def test_massstaebe_passen_zueinander(self):
        s = self.laden(foto_von(seite(), ECKEN))
        a, b = (s.render(z, grayscale=True).to_numpy() for z in (1., 2.))
        d = np.abs(cv2.resize(b, a.shape[::-1], interpolation=cv2.INTER_AREA).astype(int) - a)
        self.assertLess(d.mean(), 6)

    def test_scan_bleibt(self):
        self.unveraendert(seite())

    def test_schwarzweiss_bleibt(self):
        s = self.laden(seite(), "a.tif", modus="1", dpi=(150, 150))
        self.assertTrue(s.einbit)
        self.assertIsNone(s.ecken)
        self.assertAlmostEqual(s.hoehe, 842, delta=1)

    def geweisst(self, g, ohne):
        """dunkler Rand verschwindet, alle Tinte bleibt Punkt fuer Punkt"""
        s = self.laden(g)
        self.assertIsNone(s.ecken)
        self.assertEqual(s.quelle.shape, g.shape)                    # kein Zuschnitt
        tinte = (ohne < 130) & (cv2.erode((g == ohne).astype(np.uint8), np.ones((5, 5))) > 0)
        np.testing.assert_array_equal(s.quelle[tinte], g[tinte])
        self.assertGreater((s.quelle > 200).mean(), (ohne > 200).mean() - .01)

    def test_scanrand_wird_weiss(self):
        g = seite()
        r = g.copy()
        r[:, :50] = 0
        r[-60:] = 10
        g[:, :58] = 240                                              # was unter dem Rand liegt, ist ohnehin verdeckt
        g[-68:] = 240
        self.geweisst(r, g)

    def test_zeichen_am_scanrand_bleiben(self):
        g = seite()
        g[:, :58] = 240
        r = g.copy()
        r[:, :50] = 0
        r[500:560, 50:75] = 0                                        # Zeichen, das in den Streifen hineinragt
        s = self.laden(r)
        self.assertEqual(int(s.quelle[505:555, 62:75].max()), 0)
        self.assertGreater(int(s.quelle[:, 5:40].min()), 200)

    def test_gedruckter_balken_am_rand_bleibt(self):
        g = seite()
        g[:80] = 245
        g[10:70, 300:900] = 0                                        # Titelbalken mit heller Schrift, ohne Ecke
        cv2.putText(g, "TITEL IM BALKEN", (320, 55), 0, 1.5, 245, 3)
        self.unveraendert(g)

    def test_dunkler_grund_um_schiefes_blatt_wird_weiss(self):
        M = cv2.getRotationMatrix2D((620, 877), 3, .93)
        g = cv2.warpAffine(seite(), M, (1240, 1754), borderValue=240)
        self.geweisst(cv2.warpAffine(seite(), M, (1240, 1754), borderValue=30), g)

    def test_gedruckter_kasten_bleibt(self):
        g = np.full((1754, 1240), 245, np.uint8)
        cv2.fillConvexPoly(g, np.int32([(150, 200), (1100, 240), (1150, 1500), (100, 1450)]), 200)
        self.unveraendert(g)

    def test_dunkler_umschlag_mit_schrift_bleibt(self):
        g = foto_von(seite(), [(300, 500), (1300, 540), (1350, 1800), (260, 1750)], grund=25, verlauf=False)
        for y in (150, 280, 400, 2000, 2120):
            cv2.putText(g, "SONGBOOK TANZ DER VAMPIRE", (150, y), 0, 3, 235, 8)
        self.unveraendert(g)

    def test_masse_ohne_dpi(self):
        self.assertAlmostEqual(self.laden(seite(), dpi=(72, 72)).hoehe, 841.9, delta=.1)
        quer = self.laden(np.full((1000, 1400), 250, np.uint8), "q.png")
        self.assertAlmostEqual(quer.breite, 1190.6, delta=.1)
        streifen = self.laden(np.full((360, 926), 250, np.uint8), "s.png")
        self.assertAlmostEqual(streifen.breite, 595.3, delta=.1)
        a = streifen.render(2, grayscale=True).to_numpy()
        self.assertEqual(a.shape, (round(streifen.hoehe * 2), round(streifen.breite * 2)))
        self.assertEqual(a[-1].min(), 255)


if __name__ == "__main__":
    unittest.main()
