"""Eine Datei, an der der Arbeiter immer wieder scheitert, darf alles andere nicht aufhalten. Aufruf: python -m unittest test_aussetzen"""
import os, pathlib, tempfile, time, unittest
from unittest import mock

ORT = pathlib.Path(tempfile.mkdtemp(prefix="aussetzen_"))
os.environ.update(NOTEN_SPRACHE="de", NOTEN_DB=str(ORT / "t.db"), NOTEN_ORDNER=str(ORT / "Noten"), NOTEN_ARCHIV=str(ORT / "Archiv"),
                  NOTEN_AUFBEREITET=str(ORT / "auf"), NOTEN_TAUSCHORT=str(ORT / "tausch"), NOTEN_ARBEIT=str(ORT / "arbeit"))
import arbeiter, konfig as K                                           # noqa: E402


class Ende(BaseException):
    pass


class Aussetzen(unittest.TestCase):
    def setUp(self):
        self.assertTrue(str(K.DB).startswith(str(ORT)))
        self.a = a = arbeiter.Arbeiter()
        a.aufbereiter = lambda *x: None
        for t in ("stueck", "ausgesetzt", "band"):
            a.c.execute(f"DELETE FROM {t}")
        a.t_inventur = time.time()

    def tearDown(self):
        self.a.c.rollback()
        self.a.c.close()

    def lege(self, status, sammelband=0):
        for i in (1, 2):
            self.a.c.execute("INSERT INTO stueck(id,schluessel,titel,ordner,art,seiten,sha1,vektor,sammelband,status,prio) VALUES(?,?,?,'','bild',50,?,1,?,?,0)",
                             (i, f"{i}.png", f"Lied {i}", f"x{i}", sammelband, status))
        self.a.c.execute("INSERT INTO liedtext(stueck) VALUES(1),(2)") if sammelband else None
        self.a.c.commit()

    def lauf(self, methode, status, **kw):
        """Stueck 1 scheitert immer; -> bearbeitete Nummern bis Stueck 2 dran war"""
        self.lege(status, **kw)
        dran = []

        def tut(s):
            dran.append(s["id"])
            if s["id"] == 2:
                raise Ende
            raise IndexError("kaputt")
        uhr = [time.time()]

        def schlaf(s):
            uhr[0] += 300
        with mock.patch.object(self.a, methode, tut), mock.patch.object(arbeiter.leerlauf, "sperre", lambda *x: ""), \
             mock.patch.object(arbeiter.ki, "naechster", lambda c: None), mock.patch.object(arbeiter.time, "sleep", schlaf), \
             mock.patch.object(arbeiter.time, "time", lambda: uhr[0]), mock.patch.object(arbeiter.bestand, "inventur", lambda *x: None), \
             mock.patch.object(arbeiter.ausfuhr, "faellig", lambda c: False), self.assertLogs(level="ERROR"), self.assertRaises(Ende):
            self.a.los()
        return dran

    def test_lesen(self):
        self.assertEqual(self.lauf("stueck_lesen", "offen"), [1, 1, 1, 1, 2])
        self.assertFalse(self.a.frei("liest", 1))
        self.assertTrue(self.a.frei("liest", 2))

    def test_sammelband(self):
        self.assertEqual(self.lauf("band_schritt", "gelesen", sammelband=1), [1, 1, 1, 1, 2])

    def test_nach_einem_tag_wieder(self):
        self.a.c.execute("INSERT INTO ausgesetzt VALUES('liest',1,?,'')", (time.time() - 1,))
        self.assertTrue(self.a.frei("liest", 1))


if __name__ == "__main__":
    unittest.main()
