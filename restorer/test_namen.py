"""Tests fuer namen.py, ohne Datenbank und ohne Notenordner."""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import inspect
import re
import unittest
from unittest import mock

import namen as N


def st(nr, pfad, titel=None, komp=None, **kw):
    ordner, _, datei = pfad.rpartition("\\")
    return dict(id=nr, ordner=ordner, datei=datei, anzahl=1, seiten=3, sha1=str(nr), titel=titel, komponist=komp, arrangeur=None, abschrift=None,
                sprache=None, vorzeichen=None, alt_komp=set()) | kw


def neu(*stuecke):
    return [N.zeile(z) for z in N.alle(list(stuecke))]


class Namen(unittest.TestCase):
    def test_programm_kann_nicht_umbenennen(self):
        q = inspect.getsource(N)
        self.assertIsNone(re.search(r"\.(rename|renames|replace_file|unlink|rmdir|write_bytes|write_text)\(|shutil|os\.(replace|remove|rename)|\bUPDATE\b|\bINSERT\b|\bDELETE\b", q))
        self.assertIn("?mode=ro", q)

    def test_nummer_unterstriche_quelle(self):
        a, = neu(st(1, r"Musical\Joseph\Joseph-Any_Dream_Will_Do-Sheetzbox.pdf"))
        self.assertEqual(a["neu"], "Any Dream Will Do – Joseph.pdf")
        b, = neu(st(1, r"Klavier\576 - LIKE A ROLLING STONE.pdf", "Like a Rolling Stone"))
        self.assertEqual((b["neu"], b["sicherheit"]), ("Like a Rolling Stone.pdf", "hoch"))

    def test_zahlen_im_titel_bleiben(self):
        for n in ("14 Years.pdf", "9 to 5 - Get Out.pdf"):
            self.assertTrue(neu(st(1, "Diverse\\" + n))[0]["neu"].startswith(n.split()[0]), n)

    def test_besetzung_tonart_sprache_in_die_klammer(self):
        a, = neu(st(1, r"Chor\Gloria (EsDur) SSAB.pdf"))
        self.assertEqual(a["neu"], "Gloria [SSAB, Es-Dur].pdf")
        b, = neu(st(1, r"Chor\Maskenball SATB Deutsch.pdf"))
        self.assertEqual(b["neu"], "Maskenball [SATB, Deutsch].pdf")

    def test_zweisprachig_und_stabil(self):
        # alt -> (deutsch, englisch); jede Fassung wird in beiden Sprachen gelesen, ein zweiter Lauf aendert nichts
        faelle = [(r"Chor\Gloria (EsDur) SSAB.pdf", "Gloria [SSAB, Es-Dur].pdf", "Gloria [SSAB, E♭ major].pdf"),
                  (r"Chor\Maskenball SATB Deutsch.pdf", "Maskenball [SATB, Deutsch].pdf", "Maskenball [SATB, German].pdf"),
                  (r"Chor\Lied (H).pdf", "Lied [H].pdf", "Lied [B natural].pdf"),
                  (r"Chor\Lied (B-Dur).pdf", "Lied [B-Dur].pdf", "Lied [B♭ major].pdf"),
                  (r"Chor\Lied 4-stimmig + Klavier.pdf", "Lied [Klavier, 4-stimmig].pdf", "Lied [Piano, 4-part].pdf"),
                  (r"Pop\Abba book.pdf", "Abba [Sammelband].pdf", "Abba [Collection].pdf")]
        for alt, de, en in faelle:
            ordner = alt.rpartition("\\")[0]
            for englisch, soll in ((False, de), (True, en)):
                with mock.patch.object(N, "ENGLISCH", englisch):
                    for quelle in (alt, ordner + "\\" + de, ordner + "\\" + en):
                        a, = neu(st(1, quelle))
                        self.assertEqual((a["neu"], a["aendert"]), (soll, "nein" if quelle.endswith("\\" + soll) else "ja"), quelle)

    def test_englisch_klavierauszug(self):
        with mock.patch.object(N, "ENGLISCH", True):
            a, = neu(st(1, r"Musical\Hair\Hair - Klavierauszug.pdf", seiten=60))
            b, = neu(st(1, "Musical\\Hair\\" + a["neu"], seiten=60))
        self.assertEqual((a["neu"], b["neu"]), ("Hair [Vocal Score].pdf", "Hair [Vocal Score].pdf"))

    def test_werk_aus_dem_namen(self):
        a, = neu(st(1, r"Chor\Aquarius - aus 'Hair' (SSAB).pdf", "Aquarius"))
        self.assertEqual(a["neu"], "Aquarius – Hair [SSAB].pdf")

    def test_widerspruch_ist_niedrig_und_behaelt_den_dateinamen(self):
        a, = neu(st(1, r"Diverse\Jemand wartet auf dich.pdf", "SOMEONE'S WAITING FOR YOU"))
        self.assertEqual((a["neu"], a["sicherheit"]), ("Jemand wartet auf dich.pdf", "niedrig"))

    def test_komponist_nur_mit_zweiter_quelle(self):
        a, = neu(st(1, r"Diverse\Here with me.pdf", "Here with me", "Dildo Armstrong"))
        self.assertEqual(a["neu"], "Here with me.pdf")
        r = neu(*[st(i, rf"Musical\Lied Nummer {w}.pdf", None, "Jason Robert Brown") for i, w in enumerate(("eins", "zwei", "drei"))])
        self.assertIn("Jason Robert Brown", r[0]["neu"])

    def test_komponist_nicht_bei_popsongs(self):
        r = neu(*[st(i, rf"Pop\Lied Nummer {w}.pdf", None, "Jason Robert Brown") for i, w in enumerate(("eins", "zwei", "drei"))])
        self.assertNotIn("Brown", r[0]["neu"])

    def test_bildserie_behaelt_zaehler(self):
        a, = neu(st(1, r"Chor\The rose S1.jpeg", anzahl=2))
        self.assertEqual(a["neu"], "The rose Seite 1.jpeg")

    def test_verbotene_zeichen_und_laenge(self):
        n = N.zusammen('Wer? "Ich": a/b <c>.', "W|erk", None, [], ".pdf")
        self.assertIsNone(re.search(r'[<>:"/\\|?*]', n))
        lang = N.zusammen("ä" * 300, "Werk", "Komponist", ["SATB"], ".pdf")
        self.assertLessEqual(len(lang.encode()), N.MAX_BYTES)
        self.assertTrue(lang.endswith(" [SATB].pdf"))
        self.assertEqual(N.zusammen("CON", None, None, [], ".pdf"), "_CON.pdf")

    def test_gleiche_namen_werden_getrennt_oder_gemeldet(self):
        a, b = neu(st(1, r"Chor\1 - Halleluja.pdf", seiten=2), st(2, r"Chor\2 - Halleluja.pdf", seiten=4))
        self.assertNotEqual(a["neu"], b["neu"])
        a, b = neu(st(1, r"Chor\1 - Halleluja.pdf"), st(2, r"Chor\2 - Halleluja.pdf"))
        self.assertTrue(a["konflikt"] and b["konflikt"])
        self.assertEqual(a["sicherheit"], "niedrig")

    def test_teilnummer_bleibt(self):
        a, b = neu(st(1, r"Musical\Wicked\Wicked (Vocal Selections Part 1).pdf"), st(2, r"Musical\Wicked\Wicked (Vocal SelectionsPart 2).pdf"))
        self.assertIn("Part 1", a["neu"])
        self.assertIn("Part 2", b["neu"])
        self.assertIn(("art", "Part 2"), [N.klammerwort("Part 2")])

    def test_kein_wort_geht_verloren(self):
        for n in ("Aida - Sinn fuer Stil - Elton John.pdf", "Sister_Act_2_-_Back_in_the_Habit.pdf", "Mezzo-Belter, Volume 1.pdf"):
            self.assertEqual(N.alle([st(1, "Diverse\\" + n)])[0]["verloren"], [], n)


if __name__ == "__main__":
    unittest.main()
