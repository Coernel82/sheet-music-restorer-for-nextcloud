"""mit AES geschuetzte PDF ohne Kennwort: pypdf fehlt dafuer ein Paket, pdfium springt ein"""
import os
import tempfile
import unittest
from unittest import mock

import pypdf

import foto


class Lesbar(unittest.TestCase):
    def test_ausweg_ueber_pdfium(self):
        with tempfile.TemporaryDirectory() as o:
            p = os.path.join(o, "a.pdf")
            w = pypdf.PdfWriter()
            for b in (200, 300):
                w.add_blank_page(b, 400)
            w.write(p)
            echt = pypdf.PdfReader

            def leser(x):
                if isinstance(x, str):
                    raise pypdf.errors.DependencyError("cryptography>=3.1 is required for AES algorithm")
                return echt(x)
            with mock.patch.object(pypdf, "PdfReader", leser):
                r = foto.lesbar(p)
            self.assertEqual([int(s.mediabox.width) for s in r.pages], [200, 300])


if __name__ == "__main__":
    unittest.main()
