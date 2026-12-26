"""Austausch gegen die aufbereitete Fassung, auf eigenen Dateien und eigener Datenbank. Aufruf: python -m unittest test_tausch"""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import hashlib, json, os, pathlib, shutil, tempfile, unittest

ORT = pathlib.Path(tempfile.mkdtemp(prefix="tausch_"))
os.environ.update(NOTEN_DB=str(ORT / "t.db"), NOTEN_ORDNER=str(ORT / "Noten"), NOTEN_ARCHIV=str(ORT / "Archiv"), NOTEN_AUFBEREITET=str(ORT / "auf"),
                  NOTEN_TAUSCHORT=str(ORT / "tausch"), NOTEN_ARBEIT=str(ORT / "arbeit"))
import cv2                                                             # noqa: E402
import numpy as np                                                     # noqa: E402
import pypdfium2 as pdfium                                             # noqa: E402
import auswahl, bestand, db, konfig as K, server, tausch as T, zuschnitt  # noqa: E402
from test_zuschnitt import NOTEN, pdf                                  # noqa: E402

KOPF = {"Host": "127.0.0.1:5000"}
sha = lambda p: hashlib.sha1(p.read_bytes()).hexdigest()


class Tausch(unittest.TestCase):
    def setUp(self):
        self.assertTrue(str(K.NOTEN).startswith(str(ORT)) and str(K.DB).startswith(str(ORT)) and str(K.ARCHIV).startswith(str(ORT)))
        for x in ("Noten", "auf", "Archiv", "arbeit"):
            shutil.rmtree(ORT / x, ignore_errors=True)
        (ORT / "Noten" / "Pop").mkdir(parents=True)
        self.p = ORT / "Noten" / "Pop" / "Lied.pdf"
        self.p.write_bytes(pdf([NOTEN + "0 0 m 9 9 l S", NOTEN]))       # "Scan"
        self.altern()
        c = self.c = db.verbinden()
        self.addCleanup(c.close)
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'").fetchall():
            c.execute(f"DELETE FROM {t}")
        c.commit()
        bestand.inventur(c)
        s = c.execute("SELECT * FROM stueck").fetchone()
        self.i = s["id"]
        c.execute("UPDATE stueck SET status='gelesen',gelesen=1,vektor=0")
        c.execute("INSERT INTO liedtext(stueck,titel) VALUES(?,'Lied')", (self.i,))
        c.execute("INSERT INTO auf_lauf VALUES(?,?,?,'fertig','',1)", (self.i, s["sha1"], auswahl.GILT_AB))
        self.ablegen(["1", "2"])
        self.probe(.99)
        db.setze(c, "tauschen", True)
        self.alt = sha(self.p)

    def altern(self):
        os.utime(self.p, (1e9, 1e9))
        T.erstellt_am(self.p, 1e9)

    def ablegen(self, namen, bilder=None):
        o = ORT / "auf" / str(self.i)
        o.mkdir(parents=True, exist_ok=True)
        roh = pdf([NOTEN] * len(namen))
        (o / "neu.pdf").write_bytes(roh)
        d = pdfium.PdfDocument(roh)
        for k in range(len(namen)):
            b = d[k].render(scale=2, grayscale=True).to_numpy()
            b = np.squeeze(b) if bilder is None else bilder
            cv2.imencode(".webp", b)[1].tofile(o / f"neu_{k + 1}.webp")
        d.close()
        (o / "seiten.json").write_text(json.dumps([dict(name=n, art="neu", b=1, h=1, funde=[]) for n in namen]))
        self.c.execute("INSERT OR REPLACE INTO aufbereitung VALUES(?,?,0,NULL,NULL,1000.5)", (self.i, len(namen)))
        self.c.commit()

    def probe(self, gleich):
        self.c.execute("DELETE FROM auf_noten")
        self.c.executemany("INSERT INTO auf_noten VALUES(?,?,1000.5,?,'',1)", [(self.i, 1, gleich), (self.i, 0, None)])
        self.c.commit()

    def lauf(self):
        s = T.naechstes(self.c)
        return s and T.tauschen(self.c, s)

    def eins(self, q):
        return self.c.execute(q).fetchone()[0]

    def test_austausch_und_zurueck(self):
        self.assertIn("neue Fassung", self.lauf())
        self.assertNotEqual(sha(self.p), self.alt)
        self.assertEqual(sha(ORT / "Archiv" / "Pop" / "Lied.pdf"), self.alt)
        self.assertEqual(self.p.stat().st_mtime, 1e9 + 2)
        self.assertEqual(self.eins("SELECT sha1 FROM stueck"), sha(self.p))
        self.assertEqual(bestand.inventur(self.c), 0)                   # gilt nicht als geaendert
        self.assertEqual(self.eins("SELECT count(*) FROM liedtext"), 1)
        self.assertEqual(self.c.execute(f"SELECT count(*) {auswahl.AUFBEREITUNG_VON} WHERE {auswahl.AUFBEREITUNG_OFFEN}", (auswahl.GILT_AB,)).fetchone()[0], 0)
        self.assertIsNone(self.lauf())                                  # nur einmal
        k = server.app.test_client()
        self.assertIn("Neue Fassung ist im Bestand", k.get("/aufbereitung?tab=entschieden", headers=KOPF).get_data(as_text=True))
        self.assertIn("Original zurückholen", k.get(f"/aufbereitung/{self.i}", headers=KOPF).get_data(as_text=True))
        k.post(f"/aufbereitung/{self.i}/entscheiden", data={"wahl": "original"}, headers=KOPF)
        self.assertEqual(sha(self.p), self.alt)
        self.assertEqual(bestand.inventur(self.c), 0)
        self.assertIsNone(self.lauf())                                  # Original behalten gilt
        k.post(f"/aufbereitung/{self.i}/entscheiden", data={"wahl": "offen"}, headers=KOPF)
        self.assertIn("neue Fassung", self.lauf())                      # auf Wunsch wieder

    def test_zeichen_verschwindet_am_ende(self):
        self.lauf()
        self.assertEqual(T.zeichen(self.c), set())                      # alles aufbereitet: das Zeichen sagt nichts mehr
        self.c.execute("INSERT INTO stueck(schluessel,titel,ordner,art,status,vektor,sammelband) VALUES('x','x','','pdf','gelesen',0,0)")
        self.assertEqual(T.zeichen(self.c), {self.i})

    def test_nur_bei_guter_gegenprobe(self):
        self.probe(.8)
        self.assertIsNone(self.lauf())
        self.c.execute("UPDATE aufbereitung SET entscheidung='neu'")
        self.assertIn("neue Fassung", self.lauf())                      # der Mensch hat zugestimmt

    def test_ausgeschaltet_oder_original_behalten(self):
        db.setze(self.c, "tauschen", False)
        self.assertIsNone(self.lauf())
        db.setze(self.c, "tauschen", True)
        self.c.execute("UPDATE aufbereitung SET entscheidung='original'")
        self.assertIsNone(self.lauf())

    def test_datei_inzwischen_geaendert(self):
        self.p.write_bytes(self.p.read_bytes() + b"\n")
        jetzt = sha(self.p)
        self.assertIn("nicht möglich", self.lauf())
        self.assertEqual(sha(self.p), jetzt)

    def test_datei_offen(self):
        import msvcrt
        with open(self.p, "rb") as f:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            t = self.lauf()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        self.assertIn("nicht möglich", t)
        self.assertEqual(sha(self.p), self.alt)
        self.assertEqual(self.eins("SELECT count(*) FROM tausch"), 0)

    def test_falsches_pdf(self):
        self.ablegen(["1", "2"], np.zeros((842, 595), np.uint8))
        self.assertIn("unverändert", self.lauf())
        self.assertEqual(sha(self.p), self.alt)
        self.assertIsNone(self.lauf())                                  # nicht endlos wiederholen

    def test_leere_seite_entfaellt(self):
        self.ablegen(["2"])
        self.assertIn("neue Fassung", self.lauf())
        self.assertEqual(bestand.inventur(self.c), 1)                   # wird neu gelesen
        self.assertEqual(tuple(self.c.execute("SELECT seiten,status FROM stueck").fetchone()), (1, "offen"))
        T.zurueck(self.c, self.i)
        bestand.inventur(self.c)
        self.assertEqual(self.eins("SELECT seiten FROM stueck"), 2)
        self.assertEqual(sha(self.p), self.alt)

    def test_lesezeichen_bleiben(self):
        roh = zuschnitt.anhaengen(self.p.read_bytes(), [None, None], [("Erstes", 1), ("Zweites", 2)])
        self.p.write_bytes(roh)
        self.altern()
        bestand.inventur(self.c)
        self.c.execute("UPDATE stueck SET status='gelesen',vektor=0")
        self.c.execute("UPDATE auf_lauf SET sha1=?", (sha(self.p),))
        self.assertIn("neue Fassung", self.lauf())
        d = pdfium.PdfDocument(self.p.read_bytes())
        self.assertEqual(zuschnitt._marken(d), [("Erstes", 1), ("Zweites", 2)])
        d.close()

    def test_raender_und_ruecknahme(self):
        db.setze(self.c, "raender_ausblenden", True)
        self.assertIn("ausgeblendet", self.lauf())
        zuschnitt.zurueck(self.c, self.i)                               # nur die Raender
        T.zurueck(self.c, self.i)
        self.assertEqual(sha(self.p), self.alt)

    def test_absturz(self):
        echt = T._abschliessen
        T._abschliessen = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt)
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.lauf()
        finally:
            T._abschliessen = echt
        T.aufraeumen(self.c)
        self.assertEqual(self.eins("SELECT stand FROM tausch"), "im Bestand")
        self.assertEqual(self.eins("SELECT sha1 FROM stueck"), sha(self.p))
        self.assertEqual(bestand.inventur(self.c), 0)


if __name__ == "__main__":
    unittest.main()
