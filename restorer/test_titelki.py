"""Titel von der KI pruefen lassen: eigene Datenbank, nachgestellte KI, kein Netz. Aufruf: python -m unittest test_titelki"""
import types
import unittest
from unittest import mock

import test_umbenennen as TU
from test_umbenennen import KOPF, U, bestand, db, server
import abgleich
import ki
import konfig as K
import titelki as t


class Attrappe:
    """gibt je Modell vorbereitete Antworten: {Modell: {nr: (urteil, titel, werk, komponist, fassung)}}"""
    def __init__(self, antworten):
        self.antworten, self.rufe, self.messages = antworten, [], self

    def parse(self, model, messages, output_format, **k):
        text = messages[0]["content"][-1]["text"]
        self.rufe.append((model, len(messages[0]["content"])))
        zeile = output_format.model_fields["namen"].annotation.__args__[0]
        n = [zeile(nr=i, grund="g", urteil=x[0], titel=x[1], werk=x[2], komponist=x[3], fassung=x[4]) for i, x in self.antworten[model].items() if f'"nr": {i},' in text]
        return types.SimpleNamespace(stop_reason="end_turn", parsed_output=output_format(namen=n), usage=types.SimpleNamespace(input_tokens=1000, output_tokens=100))


class Titel(unittest.TestCase):
    setUp0, lege, dateien = TU.Umbenennen.setUp, TU.Umbenennen.lege, TU.Umbenennen.dateien

    def setUp(self):
        self.setUp0()
        db.setze(self.c, "titel_ki", True)
        for p in (mock.patch.object(ki, "schluessel", lambda: "x"), mock.patch.object(U.zuschnitt, "abgleich_laeuft", lambda: True),
                  mock.patch.object(abgleich, "angekommen", lambda p: True), mock.patch.object(ki, "_bild", lambda c, s, n: dict(type="image"))):
            p.start()
            self.addCleanup(p.stop)

    def stand(self, i):
        r = self.c.execute("SELECT stand,neu FROM titelki WHERE stueck=?", (i,)).fetchone()
        return r and tuple(r)

    def fertig(self, i, stand="bleibt"):
        self.c.execute("INSERT INTO umbenannt SELECT id,schluessel,'','niedrig','',?,0 FROM stueck WHERE id=?", (stand, i))
        self.c.commit()

    def a(self, titel, gedruckt="", **k):
        return dict(dict(id=1, titel=titel, ordner="Pop", datei=titel + ".pdf", art="pdf", seiten=3, band=False, gedruckt=gedruckt, komponist="", arrangeur="", text=""), **k)

    def test_gegenprobe(self):
        self.assertEqual(t.erfunden("Ain't No Sunshine – Bill Withers", self.a("Aintnosunshine – Bill Withers")), [])
        self.assertEqual(t.erfunden("Ich gehör nur mir", self.a("Ich gehör nur mirr")), [])
        self.assertEqual(t.erfunden("Feelings – Morris Albert", self.a("Feelings")), ["Morris", "Albert"])
        self.assertEqual(t.verloren("352 - Chicago - hard_to_say_im_sorry_chicago", "Hard to Say I'm Sorry – Chicago"), [])
        self.assertEqual(t.verloren("Bill (low) SATB v2", "Bill [SATB]"), ["low", "v2"])
        self.assertEqual(t.verloren("Morgen schon—Auszugsversion", "One Day More [Auszugsversion]"), ["Morgen", "schon"])

    def test_verbessern_vorschlagen_lassen(self):
        gut, holprig, verlust = self.lege(r"Pop\Adia.pdf", "ADIA"), self.lege(r"Pop\hard_to_say_im_sorry.pdf", "HARD TO SAY I'M SORRY"), self.lege(r"Pop\Bill (low).pdf", "BILL")
        for i in (gut, holprig, verlust):
            self.fertig(i)
        x = Attrappe({K.KI_MODELL_KLEIN: {gut: ("ok", "", "", "", ""), holprig: ("aendern", "Hard to Say I'm Sorry", "Chicago", "", ""), verlust: ("aendern", "Bill", "", "", "")},
                      K.KI_MODELL: {verlust: ("aendern", "Bill", "", "", "")}})
        t.schritt(self.c, x)
        self.assertEqual(x.rufe, [(K.KI_MODELL_KLEIN, 1), (K.KI_MODELL, 2)])       # nur der heikle Fall geht mit Bild ans grosse Modell
        self.assertEqual(self.stand(gut), ("ok", ""))
        self.assertEqual(self.stand(verlust), ("vorschlag", "Bill"))
        U.schritt(self.c)
        self.assertEqual(self.dateien(), ["Pop/Adia.pdf", "Pop/Bill (low).pdf", "Pop/Hard to Say I'm Sorry.pdf"])   # Chicago ist nirgends belegt
        self.assertIsNone(t.schritt(self.c, x))                                    # nichts doppelt fragen
        self.assertAlmostEqual(db.hole(self.c, "ki_kosten"), (1000 * .1 + 100 * .5 + 1000 * 2 + 100 * 10) / 1e6)
        web = server.app.test_client()
        self.assertIn("Bill (low).pdf", web.get("/dateinamen?tab=ki", headers=KOPF).get_data(as_text=True))
        U.von_hand(self.c, holprig, "hard_to_say_im_sorry.pdf")                    # zurueck, und dabei bleibt es
        self.assertIn("Pop/hard_to_say_im_sorry.pdf", self.dateien())
        self.assertIsNone(t.schritt(self.c, x))

    def test_bildserie_und_so_lassen(self):
        o = TU.ORT / "Noten" / "Pop/HARD_TO_SAY"
        o.mkdir(parents=True)
        for n in (1, 2):
            (o / f"x_{n}.jpg").write_bytes(b"bild%d" % n)
            TU.os.utime(o / f"x_{n}.jpg", (1e9, 1e9))
            TU.tausch.erstellt_am(o / f"x_{n}.jpg", 1e9)
        bestand.inventur(self.c)
        i, = self.c.execute("SELECT id FROM stueck WHERE art='bild'").fetchone()
        self.c.execute("UPDATE stueck SET status='gelesen',gelesen=1")
        self.c.execute("INSERT INTO liedtext(stueck,titel) VALUES(?,'Hard to Say')", (i,))
        U.bildtitel(self.c)
        j = self.lege(r"Pop\Bill (low).pdf", "BILL")
        self.fertig(j)
        t.schritt(self.c, Attrappe({K.KI_MODELL_KLEIN: {i: ("aendern", "Hard to Say", "", "", ""), j: ("aendern", "Bill", "", "", "")}, K.KI_MODELL: {j: ("aendern", "Bill", "", "", "")}}))
        U.bildtitel(self.c)
        titel = lambda: self.c.execute("SELECT titel FROM stueck WHERE id=?", (i,)).fetchone()[0]
        self.assertEqual(titel(), "Hard to Say")
        web = server.app.test_client()
        web.post(f"/dateinamen/{i}", data={"name": "Hard to Say 2", "tab": "ki"}, headers=KOPF)
        self.assertEqual(titel(), "Hard to Say 2")
        U.bildtitel(self.c)
        self.c.execute("UPDATE titelki SET stand='vorschlag',neu='Bill' WHERE stueck=?", (j,))
        self.c.commit()
        seite = web.get("/dateinamen?tab=ki", headers=KOPF).get_data(as_text=True)
        self.assertTrue('value="Bill (low).pdf"' in seite and 'value="Bill"' in seite)                # eigener Name und KI-Vorschlag stehen getrennt
        self.assertEqual((titel(), sorted(x.name for x in o.iterdir())), ("Hard to Say 2", ["x_1.jpg", "x_2.jpg"]))
        web.post(f"/dateinamen/{j}", data={"behalten": "1", "tab": "ki"}, headers=KOPF)
        self.assertNotIn("Bill (low)", web.get("/dateinamen?tab=ki", headers=KOPF).get_data(as_text=True))
        self.assertIn("Pop/Bill (low).pdf", self.dateien())
        self.assertIsNone(t.schritt(self.c, Attrappe({})))
        self.c.execute("UPDATE titelki SET stand='vorschlag' WHERE stueck=?", (j,))
        self.c.commit()
        web.post(f"/dateinamen/{j}", data={"ki": "1", "name": "Bill (low).pdf", "tab": "ki"}, headers=KOPF)
        self.assertIn("Pop/Bill.pdf", self.dateien())
        web.post(f"/dateinamen/{j}", data={"zurueck": "Bill (low).pdf", "name": "Bill.pdf", "tab": "umbenannt"}, headers=KOPF)
        self.assertIn("Pop/Bill (low).pdf", self.dateien())

    def test_schreibweise_und_komponist(self):
        self.assertEqual(t.umgeschrieben("Louenesee - Span", "Louesee – Span"), ["Louenesee"])
        self.assertEqual(t.umgeschrieben("hard_to_say_im_sorry", "Hard to Say I'm Sorry"), [])
        i = self.lege(r"Pop\Louenesee.pdf", "Louesee")
        self.fertig(i)
        x = Attrappe({K.KI_MODELL_KLEIN: {i: ("aendern", "Louesee", "", "", "")}, K.KI_MODELL: {i: ("ok", "", "", "", "")}})
        t.schritt(self.c, x)                                                       # der Lesefehler im Druck geht nicht ungeprueft durch
        self.assertEqual((len(x.rufe), self.stand(i)), (2, ("ok", "")))
        n = types.SimpleNamespace(titel="Memory", werk="", komponist="Andrew Lloyd Webber", fassung="")
        a = self.a("memory_", komponist="Andrew Lloyd Webber")
        self.assertEqual(t.bauen(a, n)[0], "Memory")                               # nur einmal gelesen: weglassen
        self.assertEqual(t.bauen(dict(a, gelaeufig={"andrewlloydwebber"}), n)[0], "Memory – Andrew Lloyd Webber")

    def test_name_vergeben(self):
        """gibt es den neuen Namen schon, wird daraus ein Vorschlag und nicht immer wieder gefragt (und bezahlt)"""
        self.fertig(self.lege(r"Pop\Hard to Say.pdf", "Hard to Say"))
        self.c.execute("INSERT INTO titelki SELECT id,'','ok','','','',0 FROM stueck")
        i = self.lege(r"Pop\hard_to_say.pdf", "Hard to Say")
        self.fertig(i, "umbenannt")
        t.eintragen(self.c, t.angaben(self.c, self.c.execute("SELECT min(id) FROM stueck").fetchone()[0]), "ok", "", "", "")
        x = Attrappe({K.KI_MODELL_KLEIN: {i: ("aendern", "Hard to Say", "", "", "")}})
        t.schritt(self.c, x)
        U.schritt(self.c)
        self.assertEqual(self.stand(i), ("vorschlag", "Hard to Say"))
        self.assertIsNone(t.schritt(self.c, x))
        self.assertEqual(len(x.rufe), 1)

    def test_ohne_schalter_oder_geld(self):
        self.fertig(self.lege(r"Pop\a_b.pdf", "A B"))
        db.setze(self.c, "titel_ki", False)
        self.assertIsNone(t.schritt(self.c, Attrappe({})))
        db.setze(self.c, "titel_ki", True)
        db.setze(self.c, "ki_kosten", K.KI_LIMIT_USD)
        self.assertIsNone(t.schritt(self.c, Attrappe({})))

    def test_buch_behaelt_seinen_namen(self):
        self.assertTrue(t.anderer(self.a("Whistle down the wind (book)"), "The Vaults of Heaven"))      # nur "the" gemeinsam
        self.assertTrue(t.bauen(self.a("James_Blunt_-_Back_to_Bedlam", "High", seiten=40), types.SimpleNamespace(titel="High", werk="James Blunt", komponist="", fassung="Back to Bedlam"))[1])

    def test_namensregel(self):
        """Titel – Werk – Komponist [Besetzung, Fassung, Tonart, Sprache, Rest], einheitlich geschrieben"""
        self.assertEqual(t.klammer_ordnen(["Piano solo", "BOOK", "in B flat minor", "SATB", "piano solo", "tief"]), ["SATB", "Piano Solo", "B-Moll", "tief"])
        self.assertEqual(t.klammer_ordnen(["French lyrics", "D Major", "Piano", "v2"]), ["Klavier", "D-Dur", "Französisch", "v2"])
        a = lambda ordner, **k: self.a("x", **dict(dict(ordner=ordner), **k))
        k = types.SimpleNamespace(ganz=lambda p: {"Webber": "Andrew Lloyd Webber"}.get(p, p))
        r = lambda *x, **y: t.nach_regel(*x, k, **y)
        self.assertEqual(r(a(r"Filmmusik\Robin Hood"), "Finale", "", "Michael Kamen", []), "Finale – Robin Hood – Michael Kamen")
        self.assertEqual(r(a("Diverse"), "Memory", "Cats", "Webber, Tim Rice", ["SATB"]), "Memory – Cats – Andrew Lloyd Webber & Tim Rice [SATB]")
        self.assertEqual(r(a(r"Klassik\Schumann, Robert"), "Träumerei", "", "Schumann", []), "Träumerei – Robert Schumann")
        self.assertEqual(r(a(r"Interpreten\Aerosmith"), "Angel", "Armageddon", "Diane Warren", []), "Angel – Aerosmith")
        self.assertEqual(r(a(r"Interpreten\Joan Osbourne"), "One of Us", "Joan Osborne", "", []), "One of Us – Joan Osborne")
        self.assertEqual(r(a(r"Interpreten\Adele", seiten=90), "19", "Adele", "", []), "19 – Adele [Sammelband]")
        self.assertEqual(r(a(r"Musical\Cats", seiten=90), "Cats", "Cats", "", ["Vocal Selections"]), "Cats [Vocal Selections]")

    def test_werk_nur_mit_beleg(self):
        n = types.SimpleNamespace(titel="Skyscraper", werk="Demi Lovato", komponist="", fassung="")
        self.assertEqual(t.bauen(self.a("Skyscraper – Demi Levato"), n)[0], "Skyscraper – Demi Lovato")                 # Tippfehler im Namen
        n.werk = "Camp Rock"
        self.assertEqual(t.bauen(self.a("Skyscraper"), n), ("Skyscraper", ""))                                                # unbelegt: weglassen
        k = types.SimpleNamespace(genannt={"camprock"}, ganz=lambda p: p)
        self.assertEqual(t.bauen(self.a("Skyscraper", gesehen=True, wissen=k), n)[0], "Skyscraper – Camp Rock")               # im Bestand bekannt
        neu, einwand = t.bauen(self.a("Skyscraper low"), n)
        self.assertTrue(neu == "Skyscraper – Camp Rock" and einwand)                                                          # als Vorschlag vollstaendig


if __name__ == "__main__":
    unittest.main()
