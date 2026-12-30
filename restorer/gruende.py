"""Gruende der Aufbereitung anzeigen. Gespeichert werden sie deutsch, weil der Ablauf sie vergleicht; uebersetzt wird erst hier."""
import re

import sprache
from sprache import T

FEST = {
    "Farbe auf der Seite": "Colour on the page",
    "keine Notensysteme": "No staves",
    "Druck ist schon sauber": "The print is already clean",
    "handgeschriebener Text": "Handwritten text",
    "handgeschrieben": "Handwritten",
    "Scan zu grob zum Nachzeichnen": "Scan too coarse to redraw",
    "Notenlinien zu blass": "Staff lines too faint",
    "Linienabstand unsicher": "Staff line spacing uncertain",
    "Nachzeichnen fehlgeschlagen": "Redrawing failed",
    "Alles aufbereitet": "Everything restored",
    "Zu wenig freier Arbeitsspeicher": "Not enough free memory",
    "Pause": "Paused",
}
UNSICHER = re.compile(r"(\d+) unsichere Stellen beim Nachzeichnen")


def zeigen(text):
    """gespeicherter Grund -> Text in der Sprache der Installation; Unbekanntes bleibt, wie es ist"""
    if not text or sprache.SPRACHE == "de":
        return text
    if m := UNSICHER.fullmatch(text):
        return T("{n} uncertain spots while redrawing", n=m[1])
    return T(FEST[text]) if text in FEST else text
