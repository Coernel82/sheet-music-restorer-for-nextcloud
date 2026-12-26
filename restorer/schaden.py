"""Leere und beschaedigte Seiten einer Datei finden (nur lesend).
Beschaedigte JPEGs lassen sich oeffnen, der Decoder meldet das nur auf stderr: deshalb laeuft die Pruefung als eigener Prozess."""
import json
import os
import re
import struct
import subprocess
import sys

SCHWER = re.compile(rb"premature end|bad huffman|found marker|invalid.*(?:code|scan|component)|incomplete", re.I)


FAX = re.compile(rb"Bad code word at line (\d+)")


def _tiff(w, h, d):
    """Fax-komprimierte Bilddaten in eine TIFF-Huelle packen, damit der Decoder sie pruefen kann"""
    e = [(256, 4, w), (257, 4, h), (258, 3, 1), (259, 3, 4), (262, 3, 0), (273, 4, 122), (277, 3, 1), (278, 4, h), (279, 4, len(d))]
    b = b"II*\0" + struct.pack("<IH", 8, len(e))
    for t, a, v in e:
        b += struct.pack("<HHI", t, a, 1) + (struct.pack("<HH", v, 0) if a == 3 else struct.pack("<I", v))
    return b + b"\0" * 4 + d


def _leer(g):
    """weisse Seite, einzelne Staubkoerner erlaubt -> (leer, Anteil der Seitenbreite, den der Inhalt einnimmt)"""
    import cv2
    import numpy as np
    b = g.shape[1]
    g = g[int(g.shape[0] * .03):int(g.shape[0] * .97), int(g.shape[1] * .03):int(g.shape[1] * .97)]
    m = (g.astype(int) < cv2.GaussianBlur(g, (0, 0), 25).astype(int) - 40).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    st = st[1:][st[1:, 4] >= 25]
    return (True, 0.) if len(st) <= 3 else (False, float((st[:, 0] + st[:, 2]).max() - st[:, 0].min()) / b)


def _kind(pfade):
    import ctypes
    import pathlib

    import cv2
    import numpy as np
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    marke = lambda nr: os.write(2, f"\n@@{nr}\n".encode())
    leer, defekt, breite, n = [], [], [], 0
    if pfade[0].lower().endswith(".pdf"):
        d = pdfium.PdfDocument(pfade[0])
        n = len(d)
        for i in range(n):
            try:
                s = d[i]
                w, h = s.get_size()
                g = s.render(scale=min(620 / w, 877 / h), grayscale=True).to_numpy()
                l, x = _leer(g.reshape(g.shape[:2]))
                leer.append(i + 1) if l else breite.append(x)
                for o in s.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
                    f = (o.get_filters() or [""])[-1]
                    if f not in ("DCTDecode", "CCITTFaxDecode"):
                        continue
                    x0, y0, x1, y1 = o.get_bounds()
                    if (x1 - x0) * (y1 - y0) < .05 * w * h:
                        continue
                    k = raw.FPDFImageObj_GetImageDataRaw(o.raw, None, 0)
                    b = ctypes.create_string_buffer(k)
                    raw.FPDFImageObj_GetImageDataRaw(o.raw, b, k)
                    if o.get_filters() == ["CCITTFaxDecode"]:
                        os.write(2, f"\n@@F{i + 1}\n".encode())
                        cv2.imdecode(np.frombuffer(_tiff(*o.get_px_size(), b.raw[:k]), np.uint8), cv2.IMREAD_GRAYSCALE)
                    elif o.get_filters() == ["DCTDecode"]:
                        marke(i + 1)
                        if cv2.imdecode(np.frombuffer(b.raw, np.uint8), cv2.IMREAD_REDUCED_GRAYSCALE_2) is None:
                            defekt.append(i + 1)
            except Exception as e:
                marke(i + 1)
                os.write(2, b"incomplete: " + repr(e).encode()[:200])
        d.close()
    else:
        for p in pfade:
            n += 1
            marke(n)
            b = np.frombuffer(pathlib.Path(p).read_bytes(), np.uint8)
            g = cv2.imdecode(b, 0)
            if g is not None:
                l, x = _leer(cv2.resize(g, (620, 877), interpolation=cv2.INTER_AREA))
                leer.append(n) if l else breite.append(x)
    print(json.dumps(dict(leer=leer, defekt=defekt, breite=round(max(breite), 3) if breite else None)))


def pruefen(pfade):
    """-> dict(leer=[Seiten], defekt=[Seiten], breite=groesster Anteil der bedruckten Breite)"""
    r = subprocess.run([sys.executable.replace("pythonw", "python"), os.path.abspath(__file__), *map(str, pfade)], capture_output=True,
                       timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    e = json.loads(r.stdout or b'{"leer":[],"defekt":[],"breite":null}')
    t = re.split(rb"\n@@(?:F\d+|(\d+))\r?\n", r.stderr)
    e["defekt"] = sorted(set(e["defekt"]) | {int(nr) for nr, text in zip(t[1::2], t[2::2]) if nr and SCHWER.search(text)})
    t = re.split(rb"\n@@F(\d+)\r?\n", r.stderr)
    fax = {int(nr): FAX.findall(text) for nr, text in zip(t[1::2], t[2::2])}
    schlecht = [nr for nr, z in fax.items() if z and int(z[0]) > 2]
    if schlecht and (len(fax) == 1 or len([1 for z in fax.values() if z]) <= .5 * len(fax)):   # meldet fast jede Seite Fehler, ist es nur eine andere Fax-Variante
        e["defekt"] = sorted(set(e["defekt"]) | set(schlecht))
    return e


if __name__ == "__main__":
    _kind(sys.argv[1:])
