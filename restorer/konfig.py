"""Zentrale Einstellungen. Alles, was sich staendig aendert, liegt unter temp/ (Synology sichert das nicht)."""
import os
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROJEKT = HIER.parent
TEMP = PROJEKT / "temp"
ENV = HIER / ".env"                           # eigene Einstellungen, Vorlage: .env.beispiel


def _aus_datei():
    """NOTEN_*-Zeilen aus .env. Ist NOTEN_ORDNER schon als Umgebungsvariable gesetzt (Tests), zaehlt die Datei nicht"""
    if "NOTEN_ORDNER" in os.environ:
        return {}
    try:
        zeilen = ENV.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    paare = (z.partition("=")[::2] for z in zeilen if z.strip().startswith("NOTEN_"))
    return {n.strip(): w.strip().strip("\"'") for n, w in paare if w.strip()}


def env_wert(name):
    """Wert einer Zeile in .env, "" wenn es sie nicht gibt"""
    try:
        zeilen = ENV.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ""
    for z in zeilen:
        n, _, w = z.partition("=")
        if n.strip() == name:
            return w.strip().strip("\"'")
    return ""


def env_setze(name, wert):
    """eine Zeile in .env setzen, leerer Wert entfernt sie; alle anderen Zeilen bleiben, wie sie sind"""
    try:
        zeilen = ENV.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        zeilen = []
    zeilen = [z for z in zeilen if z.partition("=")[0].strip() != name] + ([f"{name}={wert}"] if wert else [])
    neu = ENV.with_name(ENV.name + ".neu")
    neu.write_text("".join(z + "\n" for z in zeilen), encoding="utf-8")
    neu.replace(ENV)


_E = {**_aus_datei(), **{n: w for n, w in os.environ.items() if n.startswith("NOTEN_")}}
NOTEN = Path(_E.get("NOTEN_ORDNER") or Path.home() / "Nextcloud" / "Noten")
NEXTCLOUD = "NOTEN_ORDNER" not in os.environ and _E.get("NOTEN_NEXTCLOUD", "an").lower() not in ("aus", "nein", "0")   # auf den Abgleich des Nextcloud-Clients achten
ARCHIV = Path(_E.get("NOTEN_ARCHIV") or (NOTEN.parent if "NOTEN_ORDNER" in os.environ else Path.home()) / "Sheet-Music-Originals")   # Originale ersetzter Dateien, siehe tausch.py
DB = Path(_E.get("NOTEN_DB", TEMP / "db" / "bestand.db"))
ARBEIT = Path(_E.get("NOTEN_ARBEIT", TEMP / "arbeit"))      # gerenderte Seiten, Wegwerfdaten
VORSCHAU = ARBEIT / "vorschau"
WOCHENSTAND = (DB.parent if "NOTEN_DB" in os.environ else PROJEKT / "daten") / "noten-wochenstand.db"
LOG = DB.parent / "arbeiter.log"
AUSFUHR = NOTEN / "_SheetMusicRestorer" / "bestand.sqlite"   # fuer die Nextcloud-App
AUSFUHR_S = 12 * 3600                 # zweimal am Tag
DUPLIKATE = "_Duplicates"                      # Unterordner von NOTEN; wird nie gescannt
PORT = int(_E.get("NOTEN_PORT", "5000"))
MELDUNG_URL = _E.get("NOTEN_MELDUNG_URL", "")   # hierhin geht alle 10 Minuten der Stand der Aufbereitung

BILDER = {".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp", ".png", ".webp", ".xif"}
LIEDER_AB = 8                                 # ab so vielen Seiten kann ein Einzelstueck mehrere Lieder enthalten
SAMMELBAND_AB = 51                            # Seiten

# Leerlauf
LEERLAUF_S = int(_E.get("NOTEN_LEERLAUF", "60"))       # so lange ohne Eingabe, dann alle CPUs statt einer
MIN_RAM_MB = 2500                             # so viel muss zum Start frei sein
NEU_RAM_MB = 1500                             # darunter wird das Sprachmodell neu geladen (gibt seinen Zwischenspeicher frei)
NOT_RAM_MB = 500                              # darunter wird abgebrochen, damit der PC benutzbar bleibt
RESCAN_S = 600

# Vergleich (Schwellen aus dem Pilot: gleich 0,92-1,00, verschieden <= 0,67)
GLEICH = 0.90
VERSCHIEDEN = 0.70
MIN_NOTEN = 24

# Ollama
OLLAMA = "http://127.0.0.1:11434"
MODELL_GROSS, RAM_GROSS_MB = "gemma4:26b", 13000
MODELL = "gemma4:12b"

# Bezahlte KI fuer Grenzfaelle: Schluessel in restorer/.env (ANTHROPIC_API_KEY=...)
KI_MODELL = "claude-sonnet-5-6"
KI_MODELL_KLEIN = "claude-haiku-5-5"          # viele kurze Texte, siehe titelki.py
KI_PREISE = {KI_MODELL: (2.0, 10.0), KI_MODELL_KLEIN: (0.1, 0.5)}   # USD je Mio. Token Eingabe/Ausgabe
KI_LIMIT_USD = 15.0                           # Obergrenze insgesamt; danach bleiben Faelle liegen
