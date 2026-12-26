"""Frueher vorhandene Fassungen wiedererkennen. Aufruf: python -m unittest test_kennung"""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import shutil
import unittest

import test_tausch as TT                                               # legt Umgebung und Bestand an
from test_tausch import NOTEN, ORT, T, bestand, db, pdf, sha
import aktionen, kennung, komplett                                      # noqa: E401


class Kennung(TT.Tausch):
    def neu(self, name, inhalt):
        q = ORT / "Noten" / "Neu" / name
        q.parent.mkdir(exist_ok=True)
        q.write_bytes(inhalt)
        T.erstellt_am(q, 1e9)
        TT.os.utime(q, (1e9, 1e9))
        bestand.inventur(self.c)
        return q, self.c.execute("SELECT * FROM stueck WHERE schluessel=?", (f"Neu\\{name}",)).fetchone()

    def tausche(self):
        roh = self.p.read_bytes()
        T.tauschen(self.c, T.naechstes(self.c))
        self.assertNotEqual(self.p.read_bytes(), roh)
        shutil.rmtree(ORT / "Archiv")                                   # Original ganz geloescht
        return roh

    def test_original_wieder_hochgeladen(self):
        roh = self.tausche()
        db.setze(self.c, "auto_aussortieren", True)
        q, s = self.neu("Anderer Name.pdf", roh)
        self.assertIn("bereits aufbereitet", self.c.execute("SELECT grund FROM paar").fetchone()[0])
        self.assertIn("bleibt", komplett.aussortieren(self.c))
        self.assertFalse(q.exists())
        self.assertTrue((ORT / "Noten" / "_Duplicates" / "Neu" / "Anderer Name.pdf").is_file())
        self.assertTrue(self.p.is_file())
        # zurueckgenommen: bleibt dann auch
        aktionen.rueckgaengig(self.c, 1)
        bestand.inventur(self.c)
        self.assertTrue(q.exists())
        self.assertIsNone(komplett.aussortieren(self.c))

    def test_kette_und_unbekannt(self):
        roh = self.tausche()
        _, s = self.neu("Fremd.pdf", pdf([NOTEN + "0 0 m 5 5 l S"]))
        self.assertIsNone(self.c.execute("SELECT 1 FROM paar").fetchone())
        # das aufbereitete Stueck wurde selbst zugunsten von "Fremd" aussortiert
        self.c.execute("UPDATE stueck SET status='verschoben' WHERE id=?", (self.i,))
        kennung.merken(self.c, sha(self.p), s["id"], "aussortiert")
        self.assertEqual(kennung.finden(self.c, TT.hashlib.sha1(roh).hexdigest(), 0)[0]["id"], s["id"])

    def test_nachtragen(self):
        roh = self.tausche()
        self.c.execute("DELETE FROM kennung")
        kennung.nachtragen(self.c)
        kennung.nachtragen(self.c)
        self.assertEqual(kennung.finden(self.c, TT.hashlib.sha1(roh).hexdigest(), 0)[0]["id"], self.i)

    def test_ueberschrieben(self):
        roh = self.tausche()
        self.p.write_bytes(roh)
        self.altern()
        bestand.inventur(self.c)
        self.assertIsNone(self.c.execute("SELECT 1 FROM tausch").fetchone())
        self.assertIsNone(self.c.execute("SELECT entscheidung FROM aufbereitung").fetchone()[0])


for n in [n for n in dir(TT.Tausch) if n.startswith("test_")]:          # die laufen schon in test_tausch
    setattr(Kennung, n, None)
del TT.Tausch

if __name__ == "__main__":
    unittest.main()
