"""Tests mit selbst geschriebenen Mini-Partituren. Aufruf aus restorer/:  python -m unittest export.test_export"""
import os

os.environ["NOTEN_SPRACHE"] = "de"          # die Erwartungen stehen auf Deutsch

import pathlib
import struct
import tempfile
import unittest
import xml.etree.ElementTree as X
from fractions import Fraction

from . import auffuellen, midi, pruefen, zusammenfuegen
from .__main__ import abschliessen


def lies_midi(datei):
    """kleiner Gegenleser -> (Format, Teilung, [Spur: [(ab, dauer, hoehe)] in Ticks], [(Tick, bpm)])"""
    d = pathlib.Path(datei).read_bytes()
    assert d[:4] == b"MThd"
    _, fmt, zahl, teilung = struct.unpack(">IHHH", d[4:14])
    o, spuren, tempi = 14, [], []

    def menge():
        nonlocal o
        v = 0
        while True:
            b = d[o]
            o += 1
            v = v << 7 | b & 127
            if b < 128:
                return v

    for _ in range(zahl):
        assert d[o:o + 4] == b"MTrk"
        ende = o + 8 + struct.unpack(">I", d[o + 4:o + 8])[0]
        o += 8
        t, offen, noten = 0, {}, []
        while o < ende:
            t += menge()
            status = d[o]
            o += 1
            if status == 0xFF:
                art = d[o]
                o += 1
                n = menge()
                if art == 0x51:
                    tempi.append((t, round(60e6 / int.from_bytes(d[o:o + n], "big"))))
                o += n
            elif status >> 4 == 0xC:
                o += 1
            else:
                h, staerke = d[o], d[o + 1]
                o += 2
                if status >> 4 == 9 and staerke:
                    assert h not in offen
                    offen[h] = t
                else:
                    a = offen.pop(h)
                    noten.append((a, t - a, h))
        assert not offen and o == ende
        spuren.append(sorted(noten))
    assert o == len(d)
    return fmt, teilung, spuren, tempi


def note(ton, dauer, staff=1, stimme=1, halt="", akkord=False, mehr=""):
    """ton 'C4', 'Fis' als 'F#4', '' = Pause"""
    if ton:
        h = f"<pitch><step>{ton[0]}</step>{'<alter>1</alter>' if '#' in ton else ''}<octave>{ton[-1]}</octave></pitch>"
    else:
        h = "<rest/>"
    tie = "".join(f'<tie type="{a}"/>' for a in halt.split())
    return f"<note>{'<chord/>' if akkord else ''}{h}<duration>{dauer}</duration>{tie}<voice>{stimme}</voice>{mehr}<staff>{staff}</staff></note>"


def seite(parts, teilung=1, zeit="4/4", ton=0):
    """parts = [(name, systeme, [Takt-XML])]"""
    z, n = zeit.split("/")
    liste, body = "", ""
    for p, (name, systeme, takte) in enumerate(parts):
        liste += f'<score-part id="P{p + 1}"><part-name>{name}</part-name></score-part>'
        kopf = (f"<attributes><divisions>{teilung}</divisions><key><fifths>{ton}</fifths></key><time><beats>{z}</beats><beat-type>{n}</beat-type></time>"
                + (f"<staves>{systeme}</staves>" if systeme > 1 else "")
                + "".join(f'<clef number="{c + 1}"><sign>{"F" if c else "G"}</sign><line>{4 if c else 2}</line></clef>' for c in range(systeme)) + "</attributes>")
        body += f'<part id="P{p + 1}">' + "".join(f'<measure number="{i + 1}">{kopf if not i else ""}{t}</measure>' for i, t in enumerate(takte)) + "</part>"
    return X.fromstring(f'<score-partwise version="4.0"><part-list>{liste}</part-list>{body}</score-partwise>')


VOLL = note("C5", 4)


def klavier(rechts, links, dauer=4):
    return rechts + f"<backup><duration>{dauer}</duration></backup>" + links


BEGLEITUNG = klavier(note("E4", 4), note("C3", 4, 2, 5))


class Zusammenfuegen(unittest.TestCase):
    def test_stimmen_takte_teilung(self):
        a = seite([("Piano", 2, [BEGLEITUNG, BEGLEITUNG])])                                   # Vorspiel ohne Gesang
        b = seite([("Voice", 1, [note("C5", 16)]), ("Piano", 2, [klavier(note("E4", 16), note("C3", 16, 2, 5), 16)])], teilung=4)
        w, meldungen, fuell, je = zusammenfuegen.verbinden([a, b], "Titel", "Jemand")
        self.assertEqual([p.findtext("part-name") for p in w.iter("score-part")], ["Voice", "Piano"])
        self.assertEqual(je, [2, 1])
        self.assertEqual(fuell, 2)
        self.assertEqual(len(meldungen), 1)
        for p in w.findall("part"):
            self.assertEqual([m.get("number") for m in p.findall("measure")], ["1", "2", "3"])
        self.assertEqual({e.text for e in w.iter("divisions")}, {"4"})
        self.assertEqual(sum(1 for _ in w.iter("time")), 2)                                  # je Part genau einmal
        self.assertEqual(len(w.findall("part")[1].findall("measure/attributes/clef")), 2)
        self.assertEqual({d.text for d in w.iter("duration")}, {"16"})
        self.assertEqual(w.findtext("work/work-title"), "Titel")

    def test_aenderungen_und_liedtext(self):
        a = seite([("Voice", 1, [note("C5", 4, mehr="<lyric><text>La</text></lyric>")])])
        b = seite([("Voice", 1, [note("C5", 3)])], zeit="3/4", ton=2)
        w, *_ = zusammenfuegen.verbinden([a, b])
        self.assertEqual([e.text for e in w.iter("fifths")], ["0", "2"])
        self.assertEqual([e.text for e in w.iter("beats")], ["4", "3"])
        self.assertEqual(sum(1 for _ in w.iter("clef")), 1)
        self.assertEqual(w.findtext(".//lyric/text"), "La")
        self.assertEqual(w.find("part/measure[2]/print").get("new-page"), "yes")

    def test_erste_gelesene_seite_ist_nicht_seite_eins(self):
        a = seite([("Voice", 1, [VOLL, note("C5", 3)])])
        w, *_ = zusammenfuegen.verbinden([a, seite([("Voice", 1, [note("C5", 3)])])], nummern=[2, 3])
        self.assertEqual([h["seite"] for h in pruefen.hinweise(w)], [2, 3])

    def test_auftakt_zaehlt_als_null(self):
        w, *_ = zusammenfuegen.verbinden([seite([("Voice", 1, [note("G4", 1), VOLL, note("C5", 3)])])])
        self.assertEqual([m.get("number") for m in w.iter("measure")], ["0", "1", "2"])
        self.assertEqual(pruefen.hinweise(w), [])

    def test_zwei_gesangsstimmen(self):
        a = seite([("Voice", 1, [note("C5", 4)]), ("Voice", 1, [note("A4", 4)]), ("Piano", 2, [BEGLEITUNG])])
        b = seite([("Voice", 1, [note("D5", 4)]), ("Piano", 2, [BEGLEITUNG])])
        w, _, fuell, _ = zusammenfuegen.verbinden([a, b])
        self.assertEqual([p.findtext("part-name") for p in w.iter("score-part")], ["Voice", "Voice", "Piano"])
        self.assertEqual(fuell, 1)


def spiel(*takte, sprung=None):
    return dict(seiten=[dict(takte=list(takte))], sprung=sprung or [])


def toene(*namen):
    """ein Takt je Ton"""
    return zusammenfuegen.verbinden([seite([("Voice", 1, [note(n, 4) for n in namen])])])


def hoehen(w, wdh=True):
    return [n[2] for n in midi.noten(w, wdh)[0][0]["noten"]]


class Ablauf(unittest.TestCase):
    def test_klammern(self):
        w, _, _, je = toene("C4", "D4", "E4", "F4")
        zusammenfuegen.spiel_ergaenzen(w, spiel({"wdh": "v"}, {"wdh": "r", "schluss": 1}, {}, {}), je)
        self.assertEqual([e.get("number") for e in w.iter("ending")], ["1", "1", "2", "2"])
        self.assertEqual(midi.folge(w), [0, 1, 0, 2, 3])
        self.assertEqual(midi.folge(w, False), [0, 1, 2, 3])

    def test_dreimal(self):
        w, _, _, je = toene("C4", "D4", "E4")
        zusammenfuegen.spiel_ergaenzen(w, spiel({}, {"wdh": "r", "schluss": 1, "oft": 2}, {}), je)
        self.assertEqual(midi.folge(w), [0, 1, 0, 1, 0, 2])

    def test_ds_al_coda(self):
        w, _, _, je = toene("C4", "D4", "E4", "F4", "G4")
        zusammenfuegen.spiel_ergaenzen(w, spiel({}, {}, {}, {}, {}, sprung=[dict(von=3, nach=1, ab=2, coda=4)]), je)
        self.assertEqual(midi.folge(w), [0, 1, 2, 3, 1, 2, 4])

    def test_dc_al_fine(self):
        w, _, _, je = toene("C4", "D4", "E4")
        zusammenfuegen.spiel_ergaenzen(w, spiel({}, {}, {}, sprung=[dict(von=2, nach=0, ende=1)]), je)
        self.assertEqual(midi.folge(w), [0, 1, 2, 0, 1])

    def test_unpassendes_spiel(self):
        w, _, _, je = toene("C4")
        vorher = X.tostring(w)
        self.assertEqual(len(zusammenfuegen.spiel_ergaenzen(w, spiel({}, {}), je)), 1)
        self.assertEqual(X.tostring(w), vorher)


class Midi(unittest.TestCase):
    def test_datei(self):
        takt1 = klavier(note("E4", 2) + note("G4", 2, halt="start"), note("C3", 4, 2, 5) + note("G3", 4, 2, 5, akkord=True))
        takt2 = klavier(note("G4", 2, halt="stop") + note("", 2), note("C3", 4, 2, 5))
        w, _, _, je = zusammenfuegen.verbinden([seite([("Piano", 2, [takt1, takt2])])])
        zusammenfuegen.spiel_ergaenzen(w, spiel({"tempo": 120}, {}), je)
        with tempfile.TemporaryDirectory() as o:
            midi.schreiben(w, pathlib.Path(o) / "a.mid")
            fmt, t, spuren, tempi = lies_midi(pathlib.Path(o) / "a.mid")
        self.assertEqual((fmt, len(spuren), tempi), (1, 3, [(0, 120)]))
        self.assertEqual(spuren[1], [(0, 2 * t, 64), (2 * t, 4 * t, 67)])                       # Haltebogen verbunden
        self.assertEqual(spuren[2], [(0, 4 * t, 48), (0, 4 * t, 55), (4 * t, 4 * t, 48)])


def arten(*parts, **kw):
    w, *_ = zusammenfuegen.verbinden([seite(list(parts), **kw)])
    return [(h["takt"], h["stimme"], h["art"]) for h in pruefen.hinweise(w)]


class Pruefen(unittest.TestCase):
    def test_richtig(self):
        self.assertEqual(arten(("Voice", 1, [VOLL, VOLL]), ("Piano", 2, [BEGLEITUNG, BEGLEITUNG])), [])

    def test_triole_und_vorschlag(self):
        tri = note("C5", 1) * 3
        vor = "<note><grace/><pitch><step>D</step><octave>5</octave></pitch><voice>1</voice></note>"
        self.assertEqual(arten(("Voice", 1, [vor + tri + note("C5", 9)]), teilung=3), [])

    def test_fuellung(self):
        self.assertEqual(arten(("Voice", 1, [VOLL, note("C5", 3), VOLL]), ("Piano", 2, [BEGLEITUNG] * 3)), [(2, "Gesang", "takt_zu_kurz")])
        self.assertEqual(arten(("Voice", 1, [VOLL, note("C5", 5), VOLL])), [(2, "Stimme", "takt_zu_voll")])

    def test_geteilter_takt_am_wiederholungszeichen(self):
        strich = '<barline location="right"><repeat direction="backward"/></barline>'
        self.assertEqual(arten(("Voice", 1, [VOLL, note("C5", 3) + strich, note("C5", 1), VOLL])), [])

    def test_haltebogen(self):
        self.assertEqual(arten(("Voice", 1, [note("C5", 4, halt="start"), note("C5", 4, halt="stop")])), [])
        self.assertEqual(arten(("Voice", 1, [note("C5", 4, halt="start"), note("D5", 4, halt="stop")])),
                         [(1, "Stimme", "haltebogen"), (2, "Stimme", "haltebogen")])

    def test_haltebogen_nach_kurzem_takt(self):
        a = seite([("Voice", 1, [note("C5", 2, halt="start"), note("C5", 4, halt="stop")]), ("Piano", 2, [BEGLEITUNG] * 2)])
        self.assertNotIn("haltebogen", [h["art"] for h in pruefen.hinweise(zusammenfuegen.verbinden([a])[0])])

    def test_umfang_und_vorzeichen(self):
        self.assertEqual(arten(("Voice", 1, [note("C2", 4)]), ("Piano", 2, [BEGLEITUNG])), [(1, "Gesang", "tonumfang")])
        self.assertEqual(arten(("Voice", 1, [note("C2", 4)])), [])                            # ohne Klavier evtl. ein Instrument
        w = seite([("Voice", 1, [VOLL]), ("Piano", 2, [BEGLEITUNG])])
        w.find("part/measure/attributes/key/fifths").text = "2"
        self.assertEqual([h["art"] for h in pruefen.hinweise(w)], ["vorzeichen"])

    def test_kehrende_stelle(self):
        a = note("C5", 1) + note("D5", 1) + note("E5", 1) + note("F5", 1)
        b = note("C5", 1) + note("D5", 1) + note("E5", 1) + note("G5", 1)
        self.assertEqual(arten(("Voice", 1, [a, a, b])), [(3, "Stimme", "abweichung")])
        self.assertEqual(arten(("Voice", 1, [a, b])), [])                                     # einmal gegen einmal: keine Mehrheit


def tri(ton, dauer=4, art="eighth", **kw):
    return note(ton, dauer, mehr=f"<type>{art}</type><time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>", **kw)


def klang(w):
    """Hoehe und Dauer jeder gelesenen Note, in Vierteln"""
    return [(n["hoehe"], n["dauer"]) for t in zusammenfuegen.partitur(w)[1] for teil in t["teile"] for n in teil["noten"]
            if not n["fuell"] and not n["ganzpause"]]


def haertefaelle():
    """-> (kurzer Takt mit offener Triole, zu langer Takt) als Seiten; Teilung 12"""
    voll = klavier(note("E4", 48), note("C3", 48, 2, 5), 48)
    fw = "<forward><duration>8</duration></forward>"
    offen = klavier(note("D5", 12) + note("E5", 12) + fw + tri("C5", 8, "quarter") + tri("B4", 8, "quarter"),
                    note("C3", 6, 2, 5) + note("", 6, 2, 5) + note("", 12, 2, 5) + tri("", 8, "quarter", staff=2, stimme=5), 48)
    lang = klavier(note("A4", 24) + note("C5", 24) + tri("B4", 8, "quarter") + tri("A4", 8, "quarter"), note("C3", 48, 2, 5), 72)
    kurz = seite([("Voice", 1, [note("C5", 48), note("C5", 12) + tri("D5"), note("C5", 48)]), ("Piano", 2, [voll, offen, voll])], teilung=12)
    zulang = seite([("Voice", 1, [note("C5", 48), note("C5", 48), note("C5", 48)]), ("Piano", 2, [voll, lang, voll])], teilung=12)
    return kurz, zulang


def voll_je_stimme(w):
    """je Takt und System: erreicht die laengste Stimme die gemeinsame Taktlaenge, und ist keine Triole offen?"""
    for t in zusammenfuegen.partitur(w)[1]:
        enden = {}
        for p, teil in enumerate(t["teile"]):
            for n in teil["noten"]:
                if not n["vorschlag"]:
                    enden[p, n["system"]] = max(enden.get((p, n["system"]), 0), n["ab"] + n["dauer"])
        assert len(set(enden.values())) == 1 and auffuellen.binaer(next(iter(enden.values()))), (t["nr"], enden)


class Auffuellen(unittest.TestCase):
    def test_noten_bleiben(self):
        for roh in haertefaelle():
            w, *_ = zusammenfuegen.verbinden([roh])
            vorher = klang(w)
            hinweise, stellen = abschliessen(w)
            self.assertEqual(klang(w), vorher)
            self.assertTrue(stellen and hinweise)
            voll_je_stimme(w)
            self.assertIn("prüfen", [e.text for e in w.iter("words")])
            # nachtraegliches Pruefen findet die Stellen noch
            self.assertTrue([h for h in pruefen.hinweise(w) if h["takt"] == 2])

    def test_ohne_marken(self):
        w, *_ = zusammenfuegen.verbinden([haertefaelle()[0]])
        abschliessen(w, marken=False)
        self.assertEqual(list(w.iter("words")), [])

    def test_auftakt_bleibt_kurz_und_volle_takte_unberuehrt(self):
        w, *_ = zusammenfuegen.verbinden([seite([("Voice", 1, [note("G4", 1), VOLL, note("C5", 3)])])])
        self.assertEqual(abschliessen(w), ([], 0))
        self.assertEqual([t["teile"][0]["ende"] for t in zusammenfuegen.partitur(w)[1]], [1, 4, 3])


if __name__ == "__main__":
    unittest.main()
