"""Steht eine Notenseite auf dem Kopf (oder quer)? Merkmale aus der Notenschrift:
  - jede Notenzeile beginnt links mit dem Schluessel (und dort steht mehr Tinte als vor dem Ende der Zeile)
  - links vor der Zeile stehen Klammer, Akkolade, Stimmnamen; rechts hinter dem Schlusstaktstrich nichts
  - Liedtext: Oberlaengen sind viel haeufiger als Unterlaengen
  - reicht das nicht: die Texterkennung liest nur auf der richtig stehenden Seite viele Woerter
(Die Halsregel taugt nicht: nach 180 Grad sieht ein Aufwaertshals wieder wie ein Abwaertshals aus.)

Richtung: drehung = Grad GEGEN den Uhrzeigersinn, um die das Bild gedreht werden muss, damit es richtig steht (= np.rot90(bild, drehung // 90))."""
import os
import pathlib
import re
import subprocess
import sys

import cv2
import numpy as np

sys.path.append(str(pathlib.Path(__file__).resolve().parent / "aufbereitung"))
import putzen
import schluessel

SICHER = .9
DPI = 150                                  # darunter verschwinden Ober- und Unterlaengen
TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
FONTS = ("Bravura", "Leland", "MScore")


def _tinte(g, dpi):
    if abs(dpi - DPI) > 3:
        g = cv2.resize(g, None, fx=DPI / dpi, fy=DPI / dpi, interpolation=cv2.INTER_AREA if dpi > DPI else cv2.INTER_CUBIC)
    return putzen.schwarzrand(putzen.hintergrund(g))


def _abstand(i):
    """Linienabstand: haeufigster Abstand zwischen zwei duennen waagerechten Strichen (putzen.abstand braucht dafuer Sekunden)"""
    m = (i[:, ::7] > .35)
    spalte, y = np.nonzero((m[1:] & ~m[:-1]).T)                     # Oberkanten, spaltenweise sortiert
    d = np.diff(y)[np.diff(spalte) == 0]
    h = np.bincount(d[(d >= 6) & (d <= 30)], minlength=32).astype(float)
    if h.sum() < 200:
        return 0.
    j = int(np.argmax(np.convolve(h, np.ones(3), "same")))
    return float((h[j - 1:j + 2] * np.arange(j - 1, j + 2)).sum() / h[j - 1:j + 2].sum())


def _kamm(profil, s):
    """fuenf gleich weit entfernte Zeilen -> (Guete 0..1, y der ersten, Abstand)"""
    best = (0., 0., s)
    n = len(profil)
    weich = np.maximum(profil, np.maximum(np.roll(profil, 1), np.roll(profil, -1)))
    for q in np.arange(.9 * s, 1.11 * s, max(.1, s / 60)):
        y = np.arange(0, n - 4 * q - 1, 1.)
        if not len(y):
            continue
        w = np.stack([weich[np.round(y + k * q).astype(int)] for k in range(5)])
        g = np.sort(w, 0)[:2].mean(0) * .5 + w.mean(0) * .5
        j = int(g.argmax())
        if g[j] > best[0]:
            best = (float(g[j]), float(y[j]), float(q))
    return best


def zeilen(i, s):
    """Notenzeilen: (x0, x1, q, y-Lagen links, y-Lagen rechts)"""
    m = (i > .3).astype(np.uint8)
    li = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8)), cv2.MORPH_OPEN, np.ones((1, int(2.5 * s) | 1), np.uint8))
    block = cv2.morphologyEx(cv2.morphologyEx(li, cv2.MORPH_CLOSE, np.ones((1, int(3 * s) | 1), np.uint8)), cv2.MORPH_CLOSE, np.ones((int(1.4 * s) | 1, 1), np.uint8))
    block = cv2.morphologyEx(block, cv2.MORPH_OPEN, np.ones((int(2.5 * s), 1), np.uint8))           # einzelne Striche sind keine Zeile
    n, l, st, _ = cv2.connectedComponentsWithStats(block)
    aus = []
    for j in range(1, n):
        x, y, w, h, _a = st[j]
        if w < 14 * s or not 3.3 * s < h < 7.5 * s:
            continue
        teil = li[max(0, y - 2):y + h + 2, x:x + w] * (l[max(0, y - 2):y + h + 2, x:x + w] == j)
        enden = []
        for a, b in ((0, int(8 * s)), (w - int(8 * s), w)):
            g, y0, q = _kamm(teil[:, a:b].mean(1), s)
            if g < .45:
                break
            enden.append((np.arange(5) * q + y0 + max(0, y - 2), q))
        if len(enden) == 2:
            aus.append((int(x), int(x + w - 1), float((enden[0][1] + enden[1][1]) / 2), enden[0][0], enden[1][0]))
    return aus


def _schluesselguete(i, x0, x1, ys, q):
    """wie gut sitzt am Zeilenanfang ein Violin- oder Bassschluessel"""
    d = round(.12 * q, 2)
    f = schluessel._ohne(schluessel._feld(i, (x0, x1, ys, q)), d)
    return max(schluessel._passe(f, sch, art, (1., b), d)[0] for art in ("violin", "bass") for sch in FONTS for b in (1., 1.16))


def _fuellung(i, x, ys, q, richtung):
    """Tinte zwischen den Linien auf den ersten 3 q ab x (Schluessel samt Vorzeichen bzw. das, was vor dem Schlussstrich steht)"""
    a, b = sorted((int(x + richtung * .4 * q), int(x + richtung * 3.4 * q)))
    zeilen_ = np.concatenate([np.arange(int(y + .25 * q), int(y + .75 * q) + 1) for y in ys[:4]])
    zeilen_ = zeilen_[(zeilen_ >= 0) & (zeilen_ < i.shape[0])]
    return float((i[zeilen_, max(0, a):max(0, b)] > .4).mean()) if b > max(0, a) else 0.


def _text(i, Z, s):
    """Textzeilen ausserhalb der Notenzeilen: (Zeilen mit Ueberhang oben, mit Ueberhang unten)"""
    m = (i > .35).astype(np.uint8)
    for x0, x1, q, yl, yr in Z:
        m[max(0, int(min(yl[0], yr[0]) - .7 * q)):int(max(yl[4], yr[4]) + .7 * q), max(0, x0 - int(2 * q)):x1 + int(q)] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    K = st[1:]
    K = K[(K[:, 3] > .45 * s) & (K[:, 3] < 2.6 * s) & (K[:, 2] > .15 * s) & (K[:, 2] < 2.5 * s)]
    oben = unten = 0
    mitte = K[:, 1] + K[:, 3] / 2
    frei = np.ones(len(K), bool)
    for j in np.argsort(mitte):
        if not frei[j]:
            continue
        g = frei & (np.abs(mitte - mitte[j] - .3 * s) < .7 * s)
        frei[g] = False
        if g.sum() < 10:
            continue
        t, u = K[g, 1].astype(float), (K[g, 1] + K[g, 3]).astype(float)
        h = np.median(K[g, 3])
        # nur Zeilen mit gemeinsamer Grundlinie (oben oder unten) sind Schrift
        if max((np.abs(t - np.median(t)) <= 1.5).mean(), (np.abs(u - np.median(u)) <= 1.5).mean()) < .5:
            continue
        a, b = (t < np.median(t) - .22 * h).sum(), (u > np.median(u) + .22 * h).sum()
        if abs(a - b) >= max(2, .1 * g.sum()):
            oben, unten = oben + int(a > b), unten + int(b > a)
    return oben, unten


def _rand(i, Z):
    """Zeilen mit Zeichen nur links davor bzw. nur rechts dahinter (Klammer, Akkolade, Stimmnamen, Taktzahl)"""
    links = rechts = 0
    for x0, x1, q, yl, yr in Z:
        def dicht(a, b, ys):
            t = i[max(0, int(ys[0])):int(ys[4]) + 1, max(0, a):max(0, b)]
            return float((t > .4).mean()) if t.size else 0.
        l = dicht(x0 - int(4 * q), x0 - int(.6 * q), yl)
        r = dicht(x1 + int(.6 * q), x1 + int(4 * q), yr)
        links += l > .015 and l > 3 * r
        rechts += r > .015 and r > 3 * l
    return int(links), int(rechts)


def merkmale(i):
    """i: Tinte 0..1 bei 150 dpi -> Zaehler je Merkmal fuer 'steht richtig' / 'steht auf dem Kopf'"""
    M = dict(zeilen=0, schluessel=(0, 0), fuellung=(0, 0), text=(0, 0), rand=(0, 0))
    if min(i.shape) < 300 or (i > .4).mean() < .003 or (i > .4).mean() > .5:
        return M
    s = _abstand(i)
    if not s:
        return M
    a = putzen.winkel(i, s)
    H, W = i.shape
    if abs(a) > .05:
        g = cv2.warpAffine(i, cv2.getRotationMatrix2D((W / 2, H / 2), a, 1), (W, H), flags=cv2.INTER_LINEAR)
        Z, Z0 = zeilen(g, s), zeilen(i, s)
        if len(Z) >= len(Z0):                                        # sonst hat ein Scanbalken den Winkel verfaelscht
            i = g
        else:
            Z = Z0
    else:
        Z = zeilen(i, s)
    M["zeilen"] = len(Z)
    if not Z:
        return M
    r = i[::-1, ::-1].copy()
    auf = ab = voll = leer = 0
    for x0, x1, q, yl, yr in Z[:10]:
        oben = _schluesselguete(i, x0, x1, yl, q)
        kopf = _schluesselguete(r, W - 1 - x1, W - 1 - x0, H - 1 - yr[::-1], q)
        if max(oben, kopf) > .6 and abs(oben - kopf) > .12:
            auf, ab = auf + (oben > kopf), ab + (kopf > oben)
    for x0, x1, q, yl, yr in Z:
        l, re = _fuellung(i, x0, yl, q, 1), _fuellung(i, x1, yr, q, -1)
        if max(l, re) > .08 and abs(l - re) > .35 * max(l, re):
            voll, leer = voll + (l > re), leer + (re > l)
    M.update(schluessel=(int(auf), int(ab)), fuellung=(int(voll), int(leer)), text=_text(i, Z, s), rand=_rand(i, Z))
    return M


def urteil(M):
    """-> (kopfsteht, sicherheit). Sicher (>= .9) nur, wenn der Schluessel oder zwei unabhaengige Merkmale klar stimmen und keines widerspricht"""
    def richtung(paar, mindestens, anteil):
        a, b = paar
        n = a + b
        if n < mindestens or max(a, b) < anteil * n:
            return 0
        return 1 if a > b else -1
    k = richtung(M["schluessel"], 2, .8)
    f = richtung(M["fuellung"], 3, .75)
    t = richtung(M["text"], 3, .75)
    r = richtung(M["rand"], 2, .75)
    stimmen = [x for x in (k, f, t, r) if x]
    if not stimmen:
        return False, 0.
    summe = sum(stimmen)
    seite = 1 if summe > 0 else -1 if summe < 0 else 0
    dafuer, dagegen = sum(x == seite for x in stimmen), sum(x == -seite for x in stimmen)
    if not seite:
        return False, .3
    # ein einzelner Widerspruch wiegt nur dann nicht, wenn drei andere einig sind
    sicher = (dafuer >= 2 and not dagegen) or dafuer >= 3
    wert = min(.99, .9 + .03 * (dafuer - 2) + .01 * min(3, max(M["schluessel"]))) if sicher else .3 + .2 * (dafuer - dagegen)
    return seite < 0, round(float(wert), 2)


def _woerter(g):
    """Anzahl sicher gelesener Woerter"""
    f = 2200 / max(g.shape)
    g = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    try:
        r = subprocess.run([TESS, "-", "-", "-l", "eng+deu", "--psm", "11", "tsv"], input=cv2.imencode(".png", g)[1].tobytes(), capture_output=True, timeout=60,
                           creationflags=0x08000000, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    except (OSError, subprocess.TimeoutExpired):
        return 0
    f = [z.split("\t") for z in r.stdout.decode("utf-8", "replace").splitlines()[1:]]
    return sum(len(z) > 11 and float(z[10]) >= 80 and bool(re.fullmatch(r"[^\W\d_]{3,}[,.!?;:'-]*", z[11].strip())) for z in f)


def _text_entscheidet(g):
    """-> (kopfsteht, sicherheit); gemessen an 37 Seiten: richtig herum 7 bis 67 Woerter, kopfueber hoechstens 12"""
    a, b = _woerter(g), _woerter(g[::-1, ::-1].copy())
    return b > a, .95 if max(a, b) >= 8 and max(a, b) >= 2.5 * min(a, b) else 0.


def drehung(grau, dpi):
    """-> (0 | 90 | 180 | 270, sicherheit). Unsicheres (< SICHER) nicht drehen"""
    vorher = cv2.getNumThreads()                                 # Aufrufer (Leseprogramm, Server) nicht dauerhaft bremsen
    cv2.setNumThreads(1)
    i = _tinte(grau, dpi)
    quer = min(i.shape) >= 300 and putzen.quer(i)
    M = merkmale(np.rot90(i).copy() if quer else i)
    if quer and not M["zeilen"]:
        quer, M = False, merkmale(i)
    kopf, wert = urteil(M)
    if wert < SICHER:
        k, w = _text_entscheidet(np.rot90(grau).copy() if quer else grau)
        if w:
            kopf, wert = k, w
    cv2.setNumThreads(vorher)
    if quer:
        return (270 if kopf else 90), wert
    return (180 if kopf else 0), wert


def kopfstand(grau, dpi):
    """-> (steht auf dem Kopf, sicherheit 0..1)"""
    d, wert = drehung(grau, dpi)
    return d == 180, wert if d in (0, 180) else 0.
