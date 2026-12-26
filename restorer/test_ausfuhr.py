"""Akkorde und Exportdateien fuer die Nextcloud-App. Aufruf: python -m unittest test_ausfuhr (im Ordner restorer)"""
import json
import pathlib
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

import akkorde
import akkordpdf
import akkordvorschlag
import ausfuhr
import test_akkordpdf as kunst
from export import __main__ as ausgabe


class Zugaben(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        w = pathlib.Path(t.name)
        self.quelle, self.ort = w / "aufbereitet" / "7", w / "abspielen" / "7"
        self.quelle.mkdir(parents=True)
        (self.quelle / "spiel.json").write_text("{}")
        self.c = sqlite3.connect(":memory:")
        self.c.executescript("CREATE TABLE stueck(id, titel, sha1); CREATE TABLE liedtext(stueck, titel, komponist, arrangeur, sprache);"
                             "INSERT INTO stueck VALUES(7, 'Lied: Wohin?', 'x')")
        self.noten, self.rechnungen = b"a", 0

        def export(sid, ziel, quelle):
            self.rechnungen += 1
            if isinstance(self.noten, Exception):
                raise self.noten
            ziel.mkdir(parents=True, exist_ok=True)
            for art in ("musicxml", "mid"):
                (ziel / f"{sid}.{art}").write_bytes(self.noten)

        for p in (mock.patch.object(ausgabe, "exportieren", export), mock.patch.object(ausfuhr.K, "TEMP", w),
                  mock.patch.object(akkordvorschlag, "fuer_player", lambda *a: dict(gedruckt="nein", akkorde=[]))):
            p.start()
            self.addCleanup(p.stop)

    def lauf(self):
        ausfuhr.zugaben(self.c, 7, self.quelle, self.ort)
        return {p.name: p.stat().st_mtime_ns for p in self.ort.iterdir()}

    def test_unveraendert_wird_weder_gerechnet_noch_geschrieben(self):
        erst = self.lauf()
        self.assertEqual(sorted(erst), ["Lied Wohin.mid", "Lied Wohin.musicxml", "akkorde.json"])
        self.assertEqual(self.lauf(), erst)
        self.assertEqual(self.rechnungen, 1)

    def test_neuer_stand_mit_gleichem_inhalt_wird_nicht_geschrieben(self):
        erst = self.lauf()
        (self.quelle / "spiel.json").write_text("{ }")
        self.assertEqual(self.lauf(), erst)
        self.assertEqual(self.rechnungen, 2)

    def test_neuer_titel_raeumt_die_alten_namen_weg(self):
        self.lauf()
        self.c.execute("UPDATE stueck SET titel='Neu'")
        self.assertEqual(sorted(self.lauf()), ["Neu.mid", "Neu.musicxml", "akkorde.json"])

    def test_fehler_laesst_das_alte_stehen_und_versucht_es_wieder(self):
        erst = self.lauf()
        (self.quelle / "spiel.json").write_text("{ }")
        self.noten = RuntimeError("kein Speicher")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.lauf(), erst)
        self.noten = b"neu"
        self.lauf()
        self.assertEqual((self.ort / "Lied Wohin.mid").read_bytes(), b"neu")

    def test_ohne_gelesene_noten_nichts_zum_herunterladen(self):
        self.lauf()
        (self.quelle / "spiel.json").write_text("{ }")
        self.noten = FileNotFoundError()
        self.assertEqual(sorted(self.lauf()), ["akkorde.json"])

    def test_dateiname(self):
        self.assertEqual(ausfuhr.dateiname('a/b\\c:d*e?f"g<h>i|j. ', 3), "a b c d e f g h i j")
        self.assertEqual(ausfuhr.dateiname("...", 3), "3")


class AkkordPdf(unittest.TestCase):
    """echtes Setzen auf einer Kunstseite; Vorschlaege und Export sind ersetzt"""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        w = pathlib.Path(t.name)
        self.quelle, self.ort = w / "aufbereitet" / "7", w / "abspielen" / "7"
        self.quelle.mkdir(parents=True)
        (self.quelle / "spiel.json").write_text("{}")
        (self.quelle / "seiten.json").write_text(json.dumps([dict(b=kunst.BP * kunst.DPI, h=kunst.HP * kunst.DPI)]))
        (self.quelle / "lage_1.json").write_text(json.dumps(kunst.lage()))
        kunst.kunstseite(self.quelle / "neu.pdf")
        self.c = sqlite3.connect(":memory:")
        self.c.executescript("CREATE TABLE stueck(id, titel, sha1); CREATE TABLE liedtext(stueck, titel, komponist, arrangeur, sprache);"
                             "INSERT INTO stueck VALUES(7, 'Lied', 'x')")
        self.akkorde = [kunst.akk(100, 0), kunst.akk(300, 1, "G7")]

        def export(sid, ziel, quelle):
            ziel.mkdir(parents=True, exist_ok=True)
            for art in ("musicxml", "mid"):
                (ziel / f"{sid}.{art}").write_bytes(b"n")

        self.setzen = mock.Mock(wraps=akkordpdf.erzeuge)
        for p in (mock.patch.object(ausgabe, "exportieren", export), mock.patch.object(ausfuhr.K, "TEMP", w / "arbeit"),
                  mock.patch.object(akkordpdf, "erzeuge", self.setzen),
                  mock.patch.object(akkordvorschlag, "fuer_player", lambda *a: dict(gedruckt="nein", akkorde=self.akkorde))):
            p.start()
            self.addCleanup(p.stop)
        self.pdf = self.ort / "akkorde.pdf"

    def lauf(self):
        ausfuhr.zugaben(self.c, 7, self.quelle, self.ort)
        return sorted(p.name for p in self.ort.iterdir())

    def anstossen(self):
        """neuer Gesamtstand ohne Aenderung an Vorlage oder Vorschlaegen"""
        self.c.execute("UPDATE stueck SET sha1=sha1||'x'")

    def test_wird_mit_ausgegeben_und_nicht_neu_gesetzt(self):
        self.assertEqual(self.lauf(), ["Lied.mid", "Lied.musicxml", "akkorde.json", "akkorde.pdf"])
        self.assertTrue(self.pdf.read_bytes().startswith(b"%PDF"))
        zeit = self.pdf.stat().st_mtime_ns
        self.lauf()
        self.anstossen()
        self.lauf()
        self.assertEqual((self.setzen.call_count, self.pdf.stat().st_mtime_ns), (1, zeit))

    def test_neue_vorschlaege_oder_neue_vorlage_setzen_neu(self):
        self.lauf()
        self.akkorde = [kunst.akk(100, 0, "D")]
        self.anstossen()
        self.lauf()
        self.assertEqual(self.setzen.call_count, 2)
        kunst.kunstseite(self.quelle / "neu.pdf", tinte=[(400, 60, 20, 20)])
        self.lauf()                                              # neu.pdf allein genuegt als Anstoss
        self.assertEqual(self.setzen.call_count, 3)

    def test_geloeschte_datei_kommt_wieder(self):
        self.lauf()
        self.pdf.unlink()
        self.assertIn("akkorde.pdf", self.lauf())

    def test_ohne_vorschlaege_kein_pdf(self):
        self.lauf()
        self.akkorde = []
        self.anstossen()
        self.assertEqual(self.lauf(), ["Lied.mid", "Lied.musicxml", "akkorde.json"])

    def test_ohne_platz_kein_pdf_und_kein_zweiter_versuch(self):
        (self.quelle / "lage_1.json").unlink()
        self.assertNotIn("akkorde.pdf", self.lauf())
        self.anstossen()
        self.lauf()
        self.assertEqual(self.setzen.call_count, 1)

    def test_fehler_beim_setzen_haelt_die_uebrige_ausgabe_nicht_auf(self):
        gut = self.setzen.side_effect
        self.setzen.side_effect = RuntimeError("kaputt")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.lauf(), ["Lied.mid", "Lied.musicxml", "akkorde.json"])
        self.setzen.side_effect = gut
        self.assertIn("akkorde.pdf", self.lauf())

    def test_gesperrte_zieldatei_haelt_die_uebrige_ausgabe_nicht_auf(self):
        echt = ausfuhr.os.replace

        def gesperrt(a, b):
            if pathlib.Path(b).name == "akkorde.pdf":
                raise PermissionError(b)
            echt(a, b)

        with mock.patch.object(ausfuhr.os, "replace", gesperrt), self.assertLogs(level="ERROR"):
            self.assertIn("Lied.mid", self.lauf())
        self.assertIn("akkorde.pdf", self.lauf())


class Schreibweise(unittest.TestCase):
    def test_nur_buchstaben_zahlen_kreuz_b_und_slash(self):
        for art in akkorde.ARTEN:
            for grund in range(12):
                for bass in akkorde.ARTEN[art][0]:
                    for fuenfe in range(-7, 8):
                        s = akkorde.symbol(grund, art, (grund + bass) % 12, fuenfe)
                        self.assertRegex(s, re.compile(r"^[A-G][♯♭]*[a-z0-9♭]*(/[A-G][♯♭]*)?$"))


if __name__ == "__main__":
    unittest.main()
