import os, pathlib, subprocess, sys, tempfile, unittest
from unittest import mock
ORT = pathlib.Path(tempfile.mkdtemp())
os.environ.update(NOTEN_DB=str(ORT / "t.db"), NOTEN_ORDNER=str(ORT / "Noten"), NOTEN_SPRACHE="de")
import db, konfig, server


class Einstellungen(unittest.TestCase):
    def test_schalter(self):
        k = server.app.test_client()
        r = k.get("/einstellungen", base_url="http://127.0.0.1")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b"checked", r.data)                            # ab Werk aendert das Programm keine Datei
        self.assertIn("nicht gefunden", r.data.decode())
        self.assertEqual(k.post("/einstellungen", base_url="http://127.0.0.1", data={"aufbereiten": "on"}).status_code, 302)
        c = db.verbinden()
        self.assertEqual([bool(db.hole(c, n, False)) for n, *_ in server.SCHALTER], [True] + [False] * 5)
        c.close()
        self.assertEqual(k.post("/einstellungen", base_url="http://127.0.0.1", headers={"Origin": "http://boese.example"}).status_code, 403)

    def test_sprache(self):
        env = ORT / "sprache.env"
        env.write_text("# x\nANTHROPIC_API_KEY=abc\nNOTEN_SPRACHE=de\n", "utf-8")
        k = server.app.test_client()
        with mock.patch.object(konfig, "ENV", env):
            for wahl, rest in (("en", "NOTEN_SPRACHE=en\n"), ("", "")):
                self.assertEqual(k.post("/einstellungen", base_url="http://127.0.0.1", data={"sprache": wahl}).status_code, 302)
                self.assertEqual(env.read_text("utf-8"), "# x\nANTHROPIC_API_KEY=abc\n" + rest)
            k.post("/einstellungen", base_url="http://127.0.0.1", data={"sprache": "fr\nNOTEN_PORT=1"})
            self.assertEqual(env.read_text("utf-8"), "# x\nANTHROPIC_API_KEY=abc\n")

    def test_schluessel(self):
        env = ORT / "ki.env"
        env.write_text("# x\n", "utf-8")
        k = server.app.test_client()
        geheim = "sk-" + "test_" + "a1B_-" * 8
        sende = lambda **d: k.post("/einstellungen", base_url="http://127.0.0.1", data=d)
        with mock.patch.object(konfig, "ENV", env):
            sende(ki_schluessel=geheim)
            self.assertEqual(env.read_text("utf-8"), f"# x\nANTHROPIC_API_KEY={geheim}\n")
            seite = k.get("/einstellungen", base_url="http://127.0.0.1").data.decode()
            self.assertNotIn(geheim, seite)                             # nie wieder ausgeben
            self.assertIn("Gespeichert", seite)
            for d in ({}, {"ki_schluessel": ""}, {"ki_schluessel": "kurz"}, {"ki_schluessel": geheim + "\nNOTEN_PORT=1"}):
                sende(**d)
                self.assertEqual(env.read_text("utf-8"), f"# x\nANTHROPIC_API_KEY={geheim}\n")
            sende(ki_entfernen="on")
            self.assertEqual(env.read_text("utf-8"), "# x\n")

    def test_datei(self):
        env = {n: w for n, w in os.environ.items() if not n.startswith("NOTEN_")}
        (ORT / "konfig.py").write_text(pathlib.Path(konfig.__file__).read_text("utf-8"), "utf-8")
        (ORT / ".env").write_text("# x\nNOTEN_ORDNER=C:\\Meine Noten\nNOTEN_NEXTCLOUD=aus\nNOTEN_PORT=5055\n", "utf-8")
        ruf = lambda **w: subprocess.run([sys.executable, "-c", "import konfig as K;print(K.NOTEN,K.NEXTCLOUD,K.PORT)"], cwd=ORT, env={**env, **w}, capture_output=True, text=True).stdout.strip()
        self.assertEqual(ruf(), "C:\\Meine Noten False 5055")
        self.assertEqual(ruf(NOTEN_ORDNER="C:\\t"), "C:\\t False 5000")   # Umgebung geht vor


unittest.main() if __name__ == "__main__" else None
