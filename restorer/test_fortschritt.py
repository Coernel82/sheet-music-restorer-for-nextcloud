import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import pathlib
import tempfile
import time
import unittest
from unittest import mock

import db
import fortschritt as F
from aufbereitung import spielquelle


def stueck(c, i, status="gelesen", sammelband=0, vektor=0, seiten=2, titel=None):
    c.execute("INSERT INTO stueck(id,schluessel,titel,art,seiten,sha1,vektor,sammelband,status) VALUES(?,?,?,'pdf',?,?,?,?,?)",
              (i, f"s{i}", titel or f"Stueck_{i}", seiten, f"h{i}", vektor, sammelband, status))


class Fortschritt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = pathlib.Path(self.tmp.name)
        with mock.patch.object(db.K, "DB", self.o / "x.db"), mock.patch.object(db.K, "TEMP", self.o):
            self.c = c = db.verbinden()
        c.execute(spielquelle.TABELLE)
        for i in (1, 2, 3, 4, 5):
            stueck(c, i)                                   # Scans
        stueck(c, 6, vektor=1)
        for i, status in ((7, "keine_noten"), (8, "fehlt"), (9, "verschoben"), (10, "offen"), (11, "fehler")):
            stueck(c, i, status)
        c.execute("INSERT INTO auf_lauf VALUES(1,'h1',99,'fertig','',1)")
        c.execute("INSERT INTO auf_lauf VALUES(2,'h2',1,'fertig','',1)")          # alter Stand: kommt wieder dran
        c.execute("INSERT INTO paar(a,b,urteil) VALUES(3,4,'duplikat')")          # 3 und 4 warten auf den Menschen
        c.execute("INSERT INTO zuschnitt(stueck,text) VALUES(1,'ausgeblendet')")
        c.execute("INSERT INTO zuschnitt(stueck,text) VALUES(2,'schreibt')")      # noch nicht fertig
        c.execute("INSERT INTO liedtext(stueck,modell) VALUES(1,'gemma')")
        c.execute("INSERT INTO liedtext(stueck,modell) VALUES(2,'PDF-Text')")     # zaehlt noch nicht
        for i, ordner in ((1, "auf"), (6, "spiel"), (5, "auf")):                  # 5: Ordner ohne Zeile in aufbereitung
            (self.o / ordner / str(i)).mkdir(parents=True)
            (self.o / ordner / str(i) / "spiel.json").write_text("{}")
        c.execute("INSERT INTO aufbereitung(stueck) VALUES(1)")
        c.commit()

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def zahlen(self):
        return {z["id"]: (z["erledigt"], z["gesamt"]) for z in F.zaehlen(self.c, self.o / "auf", self.o / "spiel", time.time())}

    def test_nenner(self):
        z = self.zahlen()
        self.assertEqual(z["einzel"], (7, 8))              # 1-6 und Fehler von 6 + offen; ohne keine_noten, fehlt, verschoben
        self.assertEqual(z["aufbereitung"], (1, 3))        # 1 fertig; 2 und 5 offen; 3, 4 warten
        self.assertEqual(z["raender"], (1, 6))             # 1-7 und 10 ohne die zwei wartenden; 'schreibt' offen
        self.assertEqual(z["texte"], (1, 7))
        self.assertEqual(z["duplikate"], (0, 1))
        self.assertEqual(z["player"], (2, 6))

    def test_gleiche_auswahl_wie_der_prozess(self):
        from aufbereitung import aufbereiter
        self.assertIn(aufbereiter.naechstes(self.c)["id"], (2, 5))

    def test_taetigkeit(self):
        c, jetzt = self.c, time.time()
        db.setze(c, "aufbereiten", True)
        db.setze(c, "auf_stand", dict(stueck=2, titel="A_Natural_Woman", seite=3, seiten=6, am=jetzt))
        db.setze(c, "lauf", dict(phase="liest", stueck=10, titel="Lied", seite=1))
        t = F.taetigkeit(c, jetzt, True)
        self.assertEqual(t["aufbereitung"], "A Natural Woman, Seite 3 von 6")
        self.assertEqual(t["einzel"], "Lied, Seite 1 von 2")
        # zwischendurch vermisst derselbe Prozess ein sauberes Stueck: die alten Seitenzahlen gehoeren nicht dazu
        db.setze(c, "auf_stand", dict(stueck=6, titel="Sauber", seite=3, seiten=6, am=jetzt))
        t = F.taetigkeit(c, jetzt, True)
        self.assertEqual(t["player"], "Sauber, wird vermessen")
        self.assertNotIn("aufbereitung", t)
        # was nur wartet, wird auf der Statusseite nicht hervorgehoben
        db.setze(c, "auf_stand", dict(warten="Akku", am=jetzt))
        ruht = set()
        t = F.taetigkeit(c, jetzt, True, ruht)
        self.assertIn("aufbereitung", ruht)
        self.assertIn("einzel", t)
        self.assertNotIn("einzel", ruht)

    def test_restdauer(self):
        jetzt = 1_000_000
        z = [jetzt - 60 * i for i in range(20)]
        self.assertEqual(F.restdauer(z, 30, jetzt), "etwa 30 Minuten")
        self.assertEqual(F.restdauer(z[:5] + [t - 50000 for t in z[5:]], 30, jetzt), "etwa 30 Minuten")   # Pause zaehlt nicht
        self.assertIsNone(F.restdauer(z[:8], 30, jetzt))                  # zu wenig Daten
        self.assertIsNone(F.restdauer(z, 30, jetzt + 90000))              # zu alt
        self.assertIsNone(F.restdauer(z, 0, jetzt))


class Melden(Fortschritt):
    def test_schickt_nur_zahlen(self):
        with mock.patch.object(F.urllib.request, "urlopen") as u, mock.patch.object(F.K, "TEMP", self.o):
            F.melden(self.c, "http://beispiel/x")
        d = F.json.loads(u.call_args[0][0].data)
        self.assertEqual(set(d), {"prozent", "erledigt", "gesamt", "rest"})
        self.assertEqual(d["prozent"], 100 * d["erledigt"] // d["gesamt"])


if __name__ == "__main__":
    unittest.main()
