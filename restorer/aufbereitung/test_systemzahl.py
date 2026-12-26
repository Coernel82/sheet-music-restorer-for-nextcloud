"""Kuenstliche Faelle fuer systemzahl: geteiltes System, ueberzaehlige Zeile, fehlendes System, nicht zuzuordnen.
Laeuft nach dem Einbau in restorer/aufbereitung, vorher mit PYTHONPATH auf neu_code und die Aufbereitung."""
import io
import unittest

import spieldaten
import systemzahl

Q = 10.


def noten(systeme):
    """systeme = [[x der Note je Takt]]; None = Takt nur mit Pause"""
    takte = []
    for s, xs in enumerate(systeme):
        for k, x in enumerate(xs):
            neu = '<print new-system="yes"/>' if s and not k else ""
            ton = "<rest/>" if x is None else "<pitch><step>C</step><octave>4</octave></pitch>"
            takte.append(f'<measure number="{len(takte) + 1}">{neu}<note>{ton}<duration>4</duration>'
                         f'<!--imgpos:{9999 if x is None else x},0--></note></measure>')
    return "".join(takte)


def xml(*stimmen):
    liste = "".join(f'<score-part id="P{i}"><part-name>Voice</part-name></score-part>' for i in range(len(stimmen)))
    teile = "".join(f'<part id="P{i}">{noten(s)}</part>' for i, s in enumerate(stimmen))
    return io.BytesIO(f"<score-partwise><part-list>{liste}</part-list>{teile}</score-partwise>".encode())


def richten(systeme, *stimmen):
    """systeme = [[linker Rand, Strich, ...]] -> Takte je System (0 = weggelassen)"""
    G, _ = systemzahl.richten(xml(*stimmen), [[x] * len(stimmen) for x in systeme], lambda s, k: s[0], spieldaten.lesen, Q)
    return [len(g) for g in G]


DREI = [0, 300, 600, 900]
ZWEI = [0, 450, 900]
M = [150, 450, 750]                                        # Noten mitten in den drei Takten


class Zuordnung(unittest.TestCase):
    def test_geteiltes_system(self):
        self.assertEqual(richten([DREI, DREI], [M[:2], M[2:], M]), [3, 3])

    def test_ueberzaehlige_zeile(self):
        self.assertEqual(richten([DREI, DREI], [M, [None], M]), [3, 3])

    def test_fehlendes_system(self):
        self.assertEqual(richten([DREI, ZWEI, DREI], [M, M]), [3, 0, 3])

    def test_fehlende_trennung(self):
        self.assertEqual(richten([DREI, ZWEI], [M + [220, 670]]), [3, 2])

    def test_stimme_verliert_takt(self):
        # nur das System mit der Luecke faellt weg, die folgenden bleiben richtig
        self.assertEqual(richten([DREI] * 4, [M] * 4, [M, M[1:], M, M]), [3, 0, 3, 3])

    def test_nicht_zuzuordnen(self):
        # zwei gleiche Systeme, nur eins gelesen: welches, ist offen
        self.assertEqual(richten([DREI, DREI], [M]), [0, 0])

    def test_lage_passt_nicht(self):
        self.assertEqual(richten([DREI], [[750, 450, 150]]), [0])

    def test_pausen_ohne_ort(self):
        self.assertEqual(richten([DREI], [[None, None, None]]), [3])


class Bild(unittest.TestCase):
    def test_griffbild_ist_keine_zeile(self):
        li = [[100, 3000, [], 26], [2086, 2313, [], 26], [100, 3000, [], 26], [700, 3000, [], 26]]
        self.assertEqual(systemzahl.echte(li), [li[0], li[2], li[3]])

    def test_bericht(self):
        self.assertEqual(systemzahl.bericht([(4, []), (4, [2]), (3, [1, 2, 3])]), ["Seite 2 System 2", "Seite 3"])


if __name__ == "__main__":
    unittest.main()
