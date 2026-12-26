"""Schlagworte fuer die Suche und fuer Nextcloud."""
import csv
import re

import lieder
import vergleich

GRUPPEN = {
    "Stil": ["Musical", "Klassik", "Pop", "Jazz", "Rock", "Folk", "Film", "Gospel"],
    "Charakter": ["Uptempo", "Ballade", "Ecken und Kanten"],
    "Anlass": ["Weihnachten", "Hochzeit", "Vorspiel", "Vorsingen"],
    "Besetzung": ["Chor", "Klavier", "Duett", "SATB", "SAB", "SSA", "SSAB", "SSAA", "TTBB"],
    "Stimmlage": ["Sopran", "Mezzosopran", "Alt", "Tenor", "Bariton", "Bass"],
    "Technik": ["Belt", "Twang", "Legit", "Sprechqualität", "Kopfstimme", "Bruststimme", "Mixstimme"],
    "Sprache": ["Deutsch", "Englisch", "Französisch", "Italienisch", "Spanisch", "Latein"],
    "Art": ["Sammelband"],
}
ALLE = {t for l in GRUPPEN.values() for t in l}
SPRACHE = dict(de="Deutsch", en="Englisch", fr="Französisch", it="Italienisch", es="Spanisch", la="Latein")
# Ordner- und Dateinamen sind von Hand vergeben, deshalb verlaesslich
PFAD = [("Musical", r"\\musicals?\\|\\artus\\|\\next to normal\\|a musical|conductor'?s score|vocal score"), ("Film", r"\\filmmusik\\|\\disney"),
        ("Klassik", r"\\klassik\\"), ("Pop", r"\\pop\b|\\interpreten\\|notensammlung pop"), ("Rock", r"\\pop und rock\\"),
        ("Jazz", r"\\jazz"), ("Gospel", r"\\gospel\\|\\worship\\|gospel"), ("Weihnachten", r"weihnacht|christmas|x-?mas|carol\b"),
        ("Hochzeit", r"hochzeit|wedding"), ("Chor", r"\\chor|\bchor\b|som chor|chorliteratur"), ("Klavier", r"\\klavier\\"),
        ("Duett", r"\bduett?\b")]
PFAD = [(t, re.compile(m, re.I)) for t, m in PFAD]


def finden(liste, titel, pfad, sprache):
    """-> (schlagworte, schwierigkeit oder None). titel: alle bekannten Titel des Stuecks"""
    tags = {t for t, m in PFAD if m.search("\\" + pfad)}
    tags |= {b for b in vergleich.besetzung(" ".join(t for t in titel if t)) if b in ALLE}
    tags |= {SPRACHE[s] for s in (sprache or "").split("+") if s in SPRACHE}
    if tags & {"SATB", "SAB", "SSA", "SSAB", "SSAA", "TTBB"}:
        tags.add("Chor")
    schwer, ort = None, lieder.norm(pfad)
    teile = {lieder.norm(x) for t in titel if t for x in [t, *re.split(r"\s+[-–]\s+|\s*[\(\[]", t)]}
    for n in teile:
        for musical, plus, s in liste.get(n, ()):
            if musical and musical in ort or not musical and len(n) >= 8 or len(n) >= 14:
                tags |= plus
                schwer = schwer or s
    return tags, schwer
