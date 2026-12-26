"""Vorschaubilder duerfen nie gleichzeitig in pdfium laufen (Absturz des Servers am 26.12.2026)."""
import threading
import time
import unittest
from unittest import mock

import bild
import server


class Pdfsperre(unittest.TestCase):
    def test_nacheinander(self):
        drin, hoch = [0], [0]

        def langsam(c, *a):
            drin[0] += 1
            hoch[0] = max(hoch[0], drin[0])
            time.sleep(.02)
            drin[0] -= 1
            return __file__

        def abruf():
            with server.app.test_request_context():
                server.bild_senden("vorschau", 1, 1, 400).close()

        with mock.patch.object(bild, "vorschau", langsam), mock.patch.object(server, "get_db", lambda: None):
            t = [threading.Thread(target=abruf) for _ in range(8)]
            [x.start() for x in t]
            [x.join() for x in t]
        self.assertEqual(hoch[0], 1)


if __name__ == "__main__":
    unittest.main()
