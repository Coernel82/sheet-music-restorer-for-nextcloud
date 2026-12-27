"""Merkbuch des Nextcloud-Clients finden und lesen. Aufruf: python -m unittest test_abgleich"""
import os
import pathlib
import sqlite3
import tempfile
import unittest
from unittest import mock

import abgleich
import konfig as K


class Merkbuch(unittest.TestCase):
    def pruefe(self, wurzel_teile, vor):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            noten = t / "Cloud" / "Noten"
            (noten / "Pop").mkdir(parents=True)
            for n in ("da.pdf", "neu.pdf"):
                (noten / "Pop" / n).write_bytes(b"abc")
                os.utime(noten / "Pop" / n, (1e9, 1e9))
            c = sqlite3.connect(t.joinpath(*wurzel_teile) / ".sync_1.db")
            c.execute("CREATE TABLE metadata(path,modtime,filesize)")
            c.execute("INSERT INTO metadata VALUES(?,?,?)", (vor + "Pop/da.pdf", 1000000000, 3))
            c.commit()
            c.close()
            with mock.patch.multiple(K, NOTEN=noten, NEXTCLOUD=True, TEMP=t / "temp"), mock.patch.object(abgleich, "_stand", [0.0, {}]):
                self.assertTrue(abgleich.angekommen(r"Pop\da.pdf"))
                self.assertFalse(abgleich.angekommen(r"Pop\neu.pdf"))

    def test_ganze_cloud(self):
        self.pruefe(("Cloud",), "Noten/")

    def test_nur_der_notenordner(self):
        self.pruefe(("Cloud", "Noten"), "")


if __name__ == "__main__":
    unittest.main()
