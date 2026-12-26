import http.server
import json
import threading
import unittest
from unittest import mock

import texte


class Lesen(unittest.TestCase):
    def test_vollstaendig(self):
        self.assertEqual(texte.lesen('{"titel":"A","komponist":"","arrangeur":"","liedtext":"x"}')["titel"], "A")

    def test_abgebrochen(self):
        r = texte.lesen('{"titel": "Abendlied", "komponist": "J. A. P. Schulz", "arrangeur": "", "liedtext": "Der Mond ist aufgegangen\\ndie goldnen \\u00e')
        self.assertEqual(r["titel"], "Abendlied")
        self.assertEqual(r["liedtext"], "Der Mond ist aufgegangen\ndie goldnen")

    def test_schleife(self):
        r = texte.lesen('{"titel": "B", "komponist": "", "arrangeur": "", "liedtext": "Sing with me my love, ' + "la la " * 200)
        self.assertLess(len(r["liedtext"]), 60)

    def test_nichts_gelesen(self):
        with self.assertRaises(ValueError):
            texte.lesen('{"titel": "B", "komponist": "", "arrangeur": "", "liedtext": "' + "\\u00" * 50)

    def antwort(self, *zeilen):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                for z in zeilen:
                    self.wfile.write(json.dumps(z).encode() + b"\n")

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        with mock.patch.object(texte.K, "OLLAMA", f"http://127.0.0.1:{s.server_port}"):
            a = texte.Abfrage("m", [])
            a.t.join(10)
        s.shutdown()
        s.server_close()
        return a

    def test_schleife_abgebrochen(self):
        """Ollama bricht nach einer Wiederholungsschleife mit einem Fehler ab: der Anfang bleibt"""
        t = '{"titel": "B", "komponist": "", "arrangeur": "", "liedtext": "one two three four '
        a = self.antwort(dict(message=dict(content=t)), dict(message=dict(content="la la " * 60)), dict(error="prediction aborted, token repeat limit reached"))
        self.assertIsNone(a.fehler)
        self.assertTrue(a.teil and a.verbunden)
        self.assertTrue(a.ergebnis["liedtext"].startswith("one two three four"))

    def test_schleife_ohne_text(self):
        a = self.antwort(dict(message=dict(content='{"titel": "')), dict(error="prediction aborted, token repeat limit reached"))
        self.assertIn("repeat", a.fehler)
        self.assertTrue(a.verbunden)

    def test_dienst_weg(self):
        """Verbindung endet mitten in der Antwort: Fehler des Dienstes, nicht der Seite"""
        a = self.antwort(dict(message=dict(content='{"titel": "B", "komponist": "", "arrangeur": "", "liedtext": "one two three four five')))
        self.assertTrue(a.fehler)
        self.assertFalse(a.verbunden)

    def test_abfrage(self):
        """der ganze Weg ueber HTTP: vollstaendige und abgebrochene Antwort"""
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                b = json.dumps(dict(message=dict(content='{"titel": "A", "komponist": "", "arrangeur": "", "liedtext": "one two three four five'), done=True)).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        with mock.patch.object(texte.K, "OLLAMA", f"http://127.0.0.1:{s.server_port}"):
            a = texte.Abfrage("m", [])
            a.t.join(10)
        s.shutdown()
        self.assertIsNone(a.fehler)
        self.assertEqual(a.ergebnis["liedtext"], "one two three four five")


if __name__ == "__main__":
    unittest.main()
