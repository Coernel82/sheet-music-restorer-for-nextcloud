"""Tests zu lesevergleich.py mit kuenstlichen Stuecken:  python -m unittest test_lesevergleich"""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import json
import random
import sqlite3
import unittest
import xml.etree.ElementTree as ET

import lesevergleich as F

DUR = [0, 2, 4, 5, 7, 9, 11, 12, 14, 16]


def melodie(seed, n=120, grund=60):
    z = random.Random(seed)
    return [[grund + z.choice(DUR), z.choice((2, 4, 4, 8, 8))] for _ in range(n)]


def chor(seed=1, **kw):
    return [melodie(seed + k, grund=g, **kw) for k, g in enumerate((67, 60, 55, 48))]


def seiten(stimmen, vorz=0, teile=1):
    r = []
    for t in range(teile):
        st = [[x for note in s[len(s) * t // teile:len(s) * (t + 1) // teile] for x in note] for s in stimmen]
        r.append(dict(st=st, sl=["G2:0", "G2:0", "F4:0", "F4:0"][:len(stimmen)], takte=len(st[0]) // 8, vorz=vorz, seite=t + 1))
    return r


def hoeher(stimmen, d, ab=0):
    return [[[p + (d if i >= ab else 0), w] for i, (p, w) in enumerate(s)] for s in stimmen]


class Lesevergleich(unittest.TestCase):
    def test_gleich(self):
        r = F.vergleiche(seiten(chor()), seiten(chor(), teile=2))
        self.assertTrue(r["vergleichbar"])
        self.assertEqual((r["halbtoene"], r["grad"], r["abweichungen"]), (0, 1.0, []))

    def test_transponiert(self):
        for d, v in ((2, 2), (-3, 3), (1, -5)):
            r = F.vergleiche(seiten(chor()), seiten(hoeher(chor(), d), vorz=v))
            self.assertEqual((r["halbtoene"], r["grad"], r["abweichungen"]), (d, 1.0, []))

    def test_tonartwechsel(self):
        b = hoeher(hoeher(chor(), 2), 1, ab=70)
        r = F.vergleiche(seiten(chor()), seiten(b))
        self.assertTrue(r["vergleichbar"])
        wechsel = [t for t in r["abschnitte"] if t["wechsel"]]
        self.assertEqual({t["halbtoene"] for t in wechsel}, {3})
        self.assertEqual(len(wechsel), 4)
        self.assertEqual(r["abweichungen"], [])

    def test_einzelne_fehler(self):
        b = hoeher(chor(), 2)
        b[0][30][0] += 1
        b[1][50][1] = 16
        del b[2][40]
        b[3].insert(60, [50, 4])
        r = F.vergleiche(seiten(chor()), seiten(b, vorz=2))
        arten = {(x["stimme_a"], x["art"], x["ort_a"]["nr"]) for x in r["abweichungen"]}
        self.assertEqual(len(r["abweichungen"]), 4, r["abweichungen"])
        self.assertIn((2, "Notenwert", 51), arten)
        self.assertIn((3, "fehlt", 41), arten)
        self.assertTrue(any(s == 1 and a in ("Ton", "Vorzeichen") and n == 31 for s, a, n in arten))
        self.assertTrue(any(s == 4 and a == "zusätzlich" for s, a, n in arten))

    def test_wiederholung_entscheidet(self):
        a = chor()
        for s in a:
            s[60:80] = [list(x) for x in s[10:30]]
        b = [[list(x) for x in s] for s in a]
        b[0][65][0] += 2
        r = F.vergleiche(seiten(a), seiten(b))
        self.assertEqual([x["falsch"] for x in r["abweichungen"]], ["B"])
        r = F.vergleiche(seiten(b), seiten(a))
        self.assertEqual([x["falsch"] for x in r["abweichungen"]], ["A"])

    def test_umgestellter_akkord(self):
        b = chor()
        b[0][20], b[0][21] = b[0][21], b[0][20]
        self.assertEqual(F.vergleiche(seiten(chor()), seiten(b))["abweichungen"], [])

    def test_anderes_arrangement(self):
        r = F.vergleiche(seiten(chor()), seiten(chor(50)))
        self.assertFalse(r["vergleichbar"])
        self.assertEqual(r["abweichungen"], [])
        # gleiche Melodie, drei andere Stimmen
        b = chor(50)
        b[0] = chor()[0]
        r = F.vergleiche(seiten(chor()), seiten(b))
        self.assertFalse(r["vergleichbar"])

    def test_fehlender_takt(self):
        b = chor()
        for s in b:
            del s[48:56]
        r = F.vergleiche(seiten(chor()), seiten(b))
        self.assertTrue(r["vergleichbar"])
        self.assertEqual({x["art"] for x in r["abweichungen"]}, {"fehlt"})
        self.assertEqual(sorted(x["stimme_a"] for x in r["abweichungen"]), [1, 2, 3, 4])
        self.assertTrue(all(len(x["a"]) == 8 for x in r["abweichungen"]))

    def test_taktsumme(self):
        def note(dauer):
            return f"<note><pitch><step>C</step><octave>4</octave></pitch><duration>{dauer}</duration><type>quarter</type></note>"
        kopf = "<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
        takte = [kopf + note(1) * 4, note(1) * 3, note(1) * 4]
        x = ET.fromstring("<score-partwise><part>" + "".join(f"<measure>{t}</measure>" for t in takte) + "</part></score-partwise>")
        r = F.aus_musicxml(x)
        self.assertEqual(r["taktfehler"], [[2]])
        self.assertEqual(r["taktnr"][0], [1] * 4 + [2] * 3 + [3] * 4)
        self.assertEqual(len(r["taktnr"][0]), len(r["st"][0]) // 2)

    def test_anzeige_tonart(self):
        for d, v, wort in ((0, 0, "in derselben Tonart"), (2, 2, "einen Ganzton höher"), (-3, 3, "eine kleine Terz tiefer")):
            r = F.anzeige(F.vergleiche(seiten(chor()), seiten(hoeher(chor(), d), vorz=v)))
            self.assertIn(wort, r["saetze"][0])
            self.assertEqual(r["saetze"][1:], ["Keine einzelnen abweichenden Noten gefunden."])

    def test_anzeige_nicht_vergleichbar(self):
        for b in (seiten(chor(50)), []):
            r = F.anzeige(F.vergleiche(seiten(chor()), b))
            self.assertEqual((len(r["saetze"]), r["stellen"]), (1, []))
            self.assertTrue(r["saetze"][0].startswith("Nicht vergleichbar: "))

    def test_anzeige_hoechstens_zehn_mit_urteil_zuerst(self):
        a = chor(n=400)
        for s in a:
            s[300:320] = [list(x) for x in s[10:30]]
        b = hoeher(a, 2)
        for i in range(40, 280, 16):
            b[1][i][1] = 16
        b[0][305][0] += 2                       # durch die Wiederholung entscheidbar, steht hinten im Stueck
        r = F.anzeige(F.vergleiche(seiten(a), seiten(b, vorz=2)))
        self.assertEqual(len(r["stellen"]), 10)
        self.assertEqual(r["saetze"][1], "10 von 16 Stellen:")
        self.assertIn("Fassung B falsch", r["stellen"][0]["falsch"])
        self.assertIn("in der Tonart von B", r["stellen"][0]["was"])
        self.assertIn("Offen", r["stellen"][1]["falsch"])
        self.assertIn("Seite 1, Notenzeile 1", r["stellen"][0]["ort_a"])

    def test_laden(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE seite(stueck, nr, abdruck)")
        c.executemany("INSERT INTO seite VALUES(?,?,?)", [(1, 2, json.dumps(dict(st=[]))), (1, 1, json.dumps(dict(st=[]))), (1, 3, None)])
        self.assertEqual([s["seite"] for s in F.laden(c, 1)], [1, 2])


if __name__ == "__main__":
    unittest.main()
