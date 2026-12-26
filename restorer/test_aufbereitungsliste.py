"""Einteilung der Aufbereitungsliste und Sammeluebernahme, auf einer eigenen kleinen Datenbank"""
import os, pathlib, tempfile, unittest

ORT = tempfile.mkdtemp(prefix="notenliste_")
os.environ["NOTEN_DB"] = str(pathlib.Path(ORT, "t.db"))
import auswahl, db, server                                            # noqa: E402


class Liste(unittest.TestCase):
    def setUp(self):
        self.assertTrue(str(server.K.DB).startswith(ORT), "nie auf der echten Datenbank")
        c = self.c = db.verbinden()
        sp = [r[1] for r in c.execute("PRAGMA table_info(aufbereitung)")]
        self.assertEqual(sp, ["stueck", "seiten", "funde", "entscheidung", "entschieden", "am"])
        self.addCleanup(c.close)
        for t in ("aufbereitung", "auf_noten", "auf_lauf", "stueck"):
            c.execute(f"DELETE FROM {t}")
        self.stueck(1, auswahl.GILT_AB, [(1, .99, ""), (0, None, "Player: 3")])
        self.stueck(2, auswahl.GILT_AB, [(1, .99, ""), (2, .80, "x"), (0, None, "")])
        self.stueck(3, auswahl.GILT_AB, [(1, .99, "")])                 # Gegenprobe laeuft noch
        self.stueck(4, auswahl.GILT_AB - 1, [(1, .99, ""), (0, None, "")])   # alter Stand
        self.stueck(5, auswahl.GILT_AB, [(1, None, "Bild fehlt"), (0, None, "")])
        c.commit()

    def stueck(self, i, fassung, noten):
        c = self.c
        c.execute("INSERT INTO stueck(id,schluessel,sha1,titel,ordner,art) VALUES(?,?,?,?,'','pdf')", (i, f"k{i}", f"s{i}", f"Stueck{i}x"))
        c.execute("INSERT INTO aufbereitung VALUES(?,1,7,NULL,NULL,?)", (i, 1000.123456 + i))
        c.execute("INSERT INTO auf_lauf(stueck,sha1,fassung,stand,grund,am) VALUES(?,?,?,'fertig','',1)", (i, f"s{i}", fassung))
        for s, g, t in noten:
            c.execute("INSERT INTO auf_noten VALUES(?,?,?,?,?,1)", (i, s, 1000.123456 + i, g, t))

    def liste(self, tab):
        r = server.app.test_client().get(f"/aufbereitung?tab={tab}", headers={"Host": "127.0.0.1:5000"})
        self.assertEqual(r.status_code, 200)
        return {i for i in range(1, 6) if f"Stueck{i}x" in r.get_data(as_text=True)}

    def test_einteilung(self):
        self.assertEqual([self.liste(t) for t in ("gut", "offen", "arbeit", "entschieden")], [{1}, {2, 5}, {3, 4}, set()])

    def test_sammeluebernahme(self):
        daten = {"stueck": [f"{i}:{1000.123456 + i}" for i in range(1, 6)]}
        server.app.test_client().post("/aufbereitung/alle-gut", data=daten, headers={"Host": "127.0.0.1:5000"})
        self.assertEqual(self.liste("entschieden"), {1})                # nur das gegengeprueft gute

    def test_neu_gezeichnet(self):
        server.app.test_client().post("/aufbereitung/alle-gut", data={"stueck": "1:999.0"}, headers={"Host": "127.0.0.1:5000"})
        self.assertEqual(self.liste("entschieden"), set())              # seit dem Anzeigen neu gezeichnet


if __name__ == "__main__":
    unittest.main()
