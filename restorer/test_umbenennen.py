"""Umbenennen auf eigenen Dateien und eigener Datenbank. Aufruf: python -m unittest test_umbenennen"""
import os, pathlib, shutil, tempfile, unittest
from unittest import mock

ORT = pathlib.Path(tempfile.mkdtemp(prefix="namen_"))
os.environ.update(NOTEN_DB=str(ORT / "t.db"), NOTEN_ORDNER=str(ORT / "Noten"), NOTEN_ARBEIT=str(ORT / "arbeit"))
import abgleich, bestand, db, konfig as K, server, tausch, umbenennen as U  # noqa: E402

KOPF = {"Host": "127.0.0.1:5000"}


class Umbenennen(unittest.TestCase):
    def setUp(self):
        self.assertTrue(str(K.NOTEN).startswith(str(ORT)) and str(K.DB).startswith(str(ORT)))
        shutil.rmtree(ORT / "Noten", ignore_errors=True)
        c = self.c = db.verbinden()
        self.addCleanup(c.close)
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'").fetchall():
            c.execute(f"DELETE FROM {t}")
        c.commit()
        db.setze(c, "umbenennen", True)

    def lege(self, pfad, gedruckt=None):
        p = ORT / "Noten" / pfad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"%PDF-1.4 " + str(pfad).encode())
        os.utime(p, (1e9, 1e9))
        tausch.erstellt_am(p, 1e9)
        with mock.patch.object(bestand, "pdf_daten", lambda x: (2, 0, 200)):
            bestand.inventur(self.c)
        i = self.c.execute("SELECT id FROM stueck WHERE schluessel=?", (pfad,)).fetchone()[0]
        self.c.execute("UPDATE stueck SET status='gelesen',gelesen=1 WHERE id=?", (i,))
        self.c.execute("INSERT INTO liedtext(stueck,titel) VALUES(?,?)", (i, gedruckt))
        self.c.commit()
        return i

    def lauf(self):
        r = []
        for _ in range(4):
            r.append(U.schritt(self.c))
            db.setze(self.c, "namen_sperre", 0)
        return [x for x in r if x]

    def dateien(self):
        return sorted(p.relative_to(ORT / "Noten").as_posix() for p in (ORT / "Noten").rglob("*.pdf"))

    def test_umbenennen_bleibt_dasselbe_stueck(self):
        i = self.lege(r"Musical\Joseph\Joseph-Any_Dream_Will_Do-Sheetzbox.pdf", "Any Dream Will Do")
        self.assertEqual(self.lauf(), ["1 Namen geprüft", "1 Dateien umbenannt"])
        self.assertEqual(self.dateien(), ["Musical/Joseph/Any Dream Will Do – Joseph.pdf"])
        self.assertEqual(bestand.inventur(self.c), 0)
        s = self.c.execute("SELECT id,titel,status FROM stueck").fetchall()
        self.assertEqual([tuple(x) for x in s], [(i, "Any Dream Will Do – Joseph", "gelesen")])
        self.assertEqual(self.lauf(), [])                               # jedes Stueck nur einmal

    def test_zurueck_und_von_hand(self):
        i = self.lege(r"Musical\Joseph\Joseph-Any_Dream_Will_Do-Sheetzbox.pdf", "Any Dream Will Do")
        self.lauf()
        k = server.app.test_client()
        self.assertIn("Any Dream Will Do – Joseph", k.get("/dateinamen", headers=KOPF).get_data(as_text=True))
        k.post(f"/dateinamen/{i}", data={"name": "Joseph-Any_Dream_Will_Do-Sheetzbox.pdf"}, headers=KOPF)
        self.assertEqual(self.dateien(), ["Musical/Joseph/Joseph-Any_Dream_Will_Do-Sheetzbox.pdf"])
        self.assertEqual(self.lauf(), [])                               # bleibt, wie der Mensch es will
        self.assertIn("Sheetzbox", k.get("/dateinamen?tab=bleibt", headers=KOPF).get_data(as_text=True))
        k.post(f"/dateinamen/{i}", data={"name": "Mein/Name"}, headers=KOPF)
        self.assertEqual(self.dateien(), ["Musical/Joseph/Mein-Name.pdf"])

    def test_titel_von_bildserien(self):
        """Seitenbilder heissen nur nach dem Musical, der Ordner nennt das Lied"""
        o = ORT / "Noten" / "Musical/Elisabeth/Songbook/Elisabeth - Wie du"
        o.mkdir(parents=True)
        for n in (1, 2, 3):
            (o / f"Elisabeth - _000{n}.jpg").write_bytes(b"bild%d" % n)
            os.utime(o / f"Elisabeth - _000{n}.jpg", (1e9, 1e9))
            tausch.erstellt_am(o / f"Elisabeth - _000{n}.jpg", 1e9)
        with mock.patch.object(bestand, "bild_daten", lambda x: (3, 0, 200)):
            bestand.inventur(self.c)
        titel = lambda: self.c.execute("SELECT titel FROM stueck").fetchone()[0]
        self.assertEqual(titel(), "Elisabeth")
        self.assertEqual(U.bildtitel(self.c), 1)
        self.assertTrue(titel().startswith("Wie du – Elisabeth"), titel())
        self.assertEqual(U.bildtitel(self.c), 0)
        self.assertEqual(len(list(o.glob("Elisabeth - _000*.jpg"))), 3)       # die Dateien bleiben, wie sie sind

    def test_nichts_ueberschreiben(self):
        i = self.lege(r"Pop\A.pdf")
        self.lege(r"Pop\B.pdf")
        for name in ("B", "b.pdf", "", "..", "con"):
            with self.assertRaises(ValueError):
                U.aendern(self.c, i, name)
        self.assertEqual(self.dateien(), ["Pop/A.pdf", "Pop/B.pdf"])
        U.aendern(self.c, i, "a.pdf")                                   # nur Gross- und Kleinschreibung
        self.assertEqual(os.listdir(ORT / "Noten" / "Pop"), ["a.pdf", "B.pdf"])

    def test_unsicheres_bleibt(self):
        self.lege(r"Diverse\Jemand wartet auf dich_x.pdf", "SOMEONE'S WAITING FOR YOU")
        self.lauf()
        self.assertEqual(self.dateien(), ["Diverse/Jemand wartet auf dich_x.pdf"])
        self.assertEqual(self.c.execute("SELECT stand FROM umbenannt").fetchone()[0], "bleibt")

    def test_zerrissene_klammer_bleibt(self):
        self.lege(r"Interpreten\Queen\Queen_-_Made_In_Heaven_(Piano_Songbook).pdf")
        self.lauf()
        self.assertIn("(Piano_Songbook)", self.dateien()[0])

    def test_wartet_auf_abgleich(self):
        self.lege(r"Musical\Joseph\Joseph-Any_Dream_Will_Do-Sheetzbox.pdf", "Any Dream Will Do")
        with mock.patch.object(abgleich, "angekommen", lambda *a: False):
            self.lauf()
        self.assertIn("Sheetzbox", self.dateien()[0])
        self.lauf()
        self.assertNotIn("Sheetzbox", self.dateien()[0])

    def test_datei_offen(self):
        i = self.lege(r"Pop\A.pdf")
        with open(ORT / "Noten" / "Pop" / "A.pdf", "rb"):
            with self.assertRaises(ValueError):
                U.aendern(self.c, i, "Neu.pdf")
        self.assertEqual(self.c.execute("SELECT schluessel FROM stueck").fetchone()[0], r"Pop\A.pdf")

    def test_erledigtes_verschwindet_aus_der_liste(self):
        a, b = (self.lege(p, "Any Dream Will Do") for p in (r"Musical\Joseph\Joseph-Any_Dream_Will_Do-Sheetzbox.pdf", r"Musical\Evita\Evita-Any_Dream_Will_Do-Sheetzbox.pdf"))
        self.lauf()
        web = server.app.test_client()
        js = {**KOPF, "Accept": "application/json"}
        ids = lambda q="": [i for i in (a, b) if f'id="s{i}"' in web.get("/dateinamen?q=" + q, headers=KOPF).get_data(as_text=True)]
        self.assertEqual(ids(), [a, b])
        r = web.post(f"/dateinamen/{a}", data={"tab": "umbenannt", "name": "Mein Name.pdf"}, headers=js).get_json()
        self.assertTrue(r["ok"] and "Mein Name.pdf" in r["text"])
        self.assertEqual((r["zahlen"]["umbenannt"], ids(), ids("Mein")), (1, [b], [a]))      # ueber die Suche weiter zu finden
        r = web.post(f"/dateinamen/{b}", data={"tab": "umbenannt", "name": "~"}, headers=js).get_json()
        self.assertEqual((r["ok"], r["zahlen"]["umbenannt"], ids()), (False, 1, [b]))        # Fehler: der Eintrag bleibt
        self.assertEqual(web.post(f"/dateinamen/{b}", data={"tab": "umbenannt", "name": "Zwei.pdf"}, headers=KOPF).status_code, 302)   # ohne Skript
        self.assertEqual(ids(), [])


if __name__ == "__main__":
    unittest.main()
