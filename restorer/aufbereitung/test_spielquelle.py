"""python test_spielquelle.py : kuenstliche, gesetzte Seite messen, mit kuenstlicher Lesung bis spiel.json und die Warteschlange; ohne homr"""
import json
import pathlib
import sqlite3
import tempfile
import unittest

import spielquelle as S

import cv2
import numpy as np

import db
import spieldaten

Q = 40                                   # Linienabstand in Bildpunkten bei 400 dpi (Notenzeile rund 10 mm)
W, H = 3307, 4677                        # A4
LINKS, RECHTS, TAKTE = 300, 3000, 4
SYSTEME = [500, 1300, 2100, 2900]        # oberste Linie; je System eine Notenzeile
XK = [LINKS + 220 + i * 160 for i in range(16)]          # je Takt 4 Viertel
STRICH = [LINKS + round((RECHTS - LINKS) * k / TAKTE) for k in range(1, TAKTE + 1)]
XK = [a + 130 + j * ((b - a - 200) // 4) for a, b in zip([LINKS + 100, *STRICH], STRICH) for j in range(4)]


def seite():
    g = np.full((H, W), 255, np.uint8)
    for o in SYSTEME:
        for i in range(5):
            cv2.line(g, (LINKS, o + i * Q), (RECHTS, o + i * Q), 0, 4)
        for x in (LINKS, *STRICH):
            cv2.line(g, (x, o), (x, o + 4 * Q), 0, 5)
        for j, x in enumerate(XK):
            y = o + 2 * Q + (j % 3 - 1) * Q // 2
            cv2.ellipse(g, (x, y), (26, 19), -20, 0, 360, 0, -1, cv2.LINE_AA)
            cv2.line(g, (x + 23, y - 4), (x + 23, y - int(3.4 * Q)), 0, 5)
    return g


def musicxml(koepfe):
    """wie homr: ein System je <print new-system>, die x-Lage als Kommentar imgpos"""
    takte = []
    for s, o in enumerate(SYSTEME):
        for t in range(TAKTE):
            kopf = '<print new-system="yes"/>' if s and not t else ""
            if not s and not t:
                kopf = "<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>"
            noten = "".join(f"<note><!--imgpos: {x},{o}--><pitch><step>G</step><octave>4</octave></pitch><duration>1</duration></note>" for x in XK[4 * t:4 * t + 4])
            takte.append(f"<measure>{kopf}{noten}</measure>")
    return ('<score-partwise><part-list><score-part id="P1"><part-name>Voice</part-name></score-part></part-list>'
            f'<part id="P1">{"".join(takte)}</part></score-partwise>')


class Messen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.o = pathlib.Path(cls.tmp.name)
        cls.bild, cls.lage = S.messen(seite(), cls.o / "merk.npz")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_bild_bleibt(self):
        g = seite()
        self.assertEqual(self.bild.shape, g.shape)
        self.assertLess(np.abs(self.bild.astype(int) - g.astype(int)).mean(), 1.0)      # nicht neu gezeichnet, nicht verzogen
        self.assertFalse((self.o / "merk.npz").exists())

    def test_lage(self):
        li = self.lage["linien"]
        self.assertEqual(len(li), len(SYSTEME))
        for l, o in zip(li, SYSTEME):
            self.assertAlmostEqual(l[2][0], o, delta=4)
            self.assertAlmostEqual(l[2][4], o + 4 * Q, delta=4)
            self.assertAlmostEqual(l[1], RECHTS, delta=Q)
        k = np.array(self.lage["koepfe"])
        fehlt = [(x, o) for o in SYSTEME for x in XK if not len(k) or (np.hypot(k[:, 0] - x, k[:, 1] - (o + 2 * Q)) > Q).all()]
        self.assertFalse(fehlt, f"{len(fehlt)} Koepfe fehlen")

    def test_taktstriche(self):
        li = self.lage["linien"]
        for l in li:
            st = [x for x in spieldaten.taktstriche(self.bild, l, l, Q) if x - l[0] > 3 * Q]
            np.testing.assert_allclose(st, STRICH, atol=6)

    def test_bis_spiel_json(self):
        o = self.o / "1"
        o.mkdir()
        cv2.imencode(".webp", self.bild, [cv2.IMWRITE_WEBP_QUALITY, 88])[1].tofile(o / "neu_1.webp")
        (o / "lage_1.json").write_text(json.dumps(self.lage), "utf-8")
        (o / "seiten.json").write_text(json.dumps([dict(b=W, h=H, funde=[], art="original")]), "utf-8")
        (o / "neu_1.musicxml").write_text(musicxml(self.lage["koepfe"]), "utf-8")
        self.assertEqual(spieldaten.stueck(o), (len(SYSTEME) * TAKTE, ""))
        T = json.loads((o / "spiel.json").read_text("utf-8"))["seiten"][0]["takte"]
        for t, x in zip(T, [XK[4 * j:4 * j + 4] for j in range(TAKTE)] * len(SYSTEME)):
            np.testing.assert_allclose([p[1] * W for p in t["punkte"][:4]], x, atol=Q / 2)      # der Strich steht auf den Koepfen


class Schlange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.w = pathlib.Path(self.tmp.name)
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(db.SCHEMA)
        neu = lambda i, vektor, **kw: self.c.execute("INSERT INTO stueck(id,schluessel,titel,art,seiten,sha1,vektor,status,prio,sammelband) VALUES(?,?,?,'pdf',1,?,?,'gelesen',?,?)",
                                                     (i, f"{i}.pdf", f"T{i}", f"s{i}", vektor, kw.get("prio", 1), kw.get("band", 0)))
        neu(1, 1)                                # digital: ja
        neu(2, 0)                                # Scan ohne Lauf der Aufbereitung: nein
        neu(3, 0)                                # von der Aufbereitung unveraendert gelassen: ja
        neu(4, 1)                                # schon aufbereitet: nein
        neu(5, 1, band=1)                        # Sammelband: nein
        self.c.execute("INSERT INTO auf_lauf VALUES(3,'s3',13,'ausgelassen','Druck ist schon sauber',0)")
        neu(6, 0)                                # beschaedigt: nein
        self.c.execute("INSERT INTO auf_lauf VALUES(6,'s6',13,'ausgelassen',?,0)", (S.UNBRAUCHBAR[1],))
        self.c.execute("INSERT INTO aufbereitung(stueck) VALUES(4)")

    def tearDown(self):
        self.tmp.cleanup()

    def test_auswahl(self):
        da = []
        while s := S.naechstes(self.c):
            da.append(s["id"])
            S.merken(self.c, s["id"], s["sha1"], "gemessen", "")
        self.assertEqual(da, [1, 3])
        self.c.execute("UPDATE stueck SET sha1='neu' WHERE id=1")         # Datei geaendert: neu messen
        self.assertEqual(S.naechstes(self.c)["id"], 1)
        self.c.execute("INSERT INTO zuschnitt(stueck,sha_alt,sha_neu) VALUES(1,'s1','neu')")   # nur Raender: nicht
        self.assertIsNone(S.naechstes(self.c))

    def test_lesen(self):
        o = self.w / "1"
        o.mkdir()
        for k in (1, 2, 3):
            cv2.imencode(".webp", np.full((100, 100), 40 * k, np.uint8))[1].tofile(o / f"neu_{k}.webp")
            (o / f"lage_{k}.json").write_text(str(k), "utf-8")
        (o / "seiten.json").write_text(json.dumps([dict(quelle=str(k)) for k in (1, 2, 3)]), "utf-8")
        S.merken(self.c, 1, "s1", "gemessen", "")

        def lesen(bild):
            if (bild.parent / "lage_2.json").read_text() == "2" and bild.name == "neu_2.webp":
                return dict(ok=False, art="NoStaffDetectedError")         # Seite ohne Noten faellt weg, die dritte rueckt nach
            bild.with_suffix(".musicxml").write_text("<x/>", "utf-8")
            return dict(ok=True)

        def spielbar(ort):
            (ort / "spiel.json").write_text("{}", "utf-8")
            return "Player: 8"

        for _ in range(8):
            if p := S.naechste_lesung(self.c):
                S.lese_schritt(self.c, p, lesen, spielbar, self.w)
        self.assertEqual(tuple(self.c.execute("SELECT stand,grund FROM spielbar_lauf").fetchone()), ("fertig", "Player: 8"))
        self.assertEqual([x["quelle"] for x in json.loads((o / "seiten.json").read_text())], ["1", "3"])
        self.assertEqual((o / "lage_2.json").read_text(), "3")
        self.assertFalse((o / "neu_3.webp").exists())

    def test_fehler(self):
        o = self.w / "1"
        o.mkdir()
        (o / "seiten.json").write_text("[{}]", "utf-8")
        S.merken(self.c, 1, "s1", "gemessen", "")
        S.lese_schritt(self.c, S.naechste_lesung(self.c), lambda b: dict(ok=False, art="ValueError", fehler="kaputt"), None, self.w)
        self.assertEqual(self.c.execute("SELECT stand FROM spielbar_lauf").fetchone()[0], "fehler")
        self.assertIsNone(S.naechste_lesung(self.c))


if __name__ == "__main__":
    unittest.main(verbosity=2)
