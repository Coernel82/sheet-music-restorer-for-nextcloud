# Noten-Restaurator (Sheet Music Restorer) für Nextcloud

[English](README.md)

Macht aus schlechten Scans saubere Noten, die man durchsuchen und abspielen kann.

![Links der Scan mit ausgefransten Linien, rechts dieselben Takte aufbereitet.](docs/before-after.png)

*Schubert, „Die Forelle“, alte Peters-Ausgabe: Ausschnitte eines echten Scans, vorher und nachher.*

Ein kostenloses Windows-Programm bereitet deine eingescannten Noten auf und liest sie. Mit der passenden Nextcloud-App suchst, öffnest, spielst und teilst du das Ergebnis überall. **Aufbereitet wird auf deinem PC, nicht auf dem Nextcloud-Server.** Das Programm läuft auch ohne Nextcloud.

- **Schlechte Scans aufbereiten:** Notenlinien, Köpfe, Hälse, Balken, Bögen, Schlüssel und Vorzeichen werden als saubere Vektorformen nachgezeichnet. Flecken, Lochungen, Scanschatten und schwarze Ränder verschwinden. Das ist Geometrie und Bildverarbeitung, keine Bild-KI. Jede Seite wird danach erneut gelesen und mit dem Original verglichen
- **Duplikate finden** anhand der Musik statt der Datei: gleiches Arrangement, andere Scanqualität
- **Suchen** nach Titel, Komponist, Liedtext, Ordner, Taktart, Vorzeichen oder den ersten Tönen der Melodie, in jeder Tonart
- **Abspielen** im Browser mit aufgenommenem Klavierklang, ein Strich läuft in den echten Notenseiten mit
- **Und mehr:** Akkorde vorschlagen, MusicXML und MIDI ausgeben, Inhaltsverzeichnisse für Sammelbände anlegen, weiße Ränder ausblenden, Dateien einheitlich benennen

Deutsch und Englisch. Deine Noten bleiben auf deinem Computer und deiner eigenen Nextcloud. Woandershin geht nur etwas, wenn du einen Anthropic-Schlüssel einträgst. Das ist freiwillig und dient nur unklaren Duplikaten. Oder du verbindest selbst ein KI-Programm (siehe unten).

## Was liegt in diesem Repository?

| Ordner | Inhalt | Nötig? |
|---|---|---|
| `restorer/` | Windows-Programm: bereitet auf, liest, vergleicht, spielt ab; Seite unter `http://127.0.0.1:5000` | ja |
| `nextcloud-app/sheet_music_restorer/` | Nextcloud-App: durchsucht, zeigt und spielt, was das Programm vorbereitet hat | nein |
| `docs/` | technische Beschreibung | |

Beide Teile benutzen dasselbe Dateiformat, deshalb liegen sie zusammen und erscheinen gemeinsam.

## Voraussetzungen

- Windows 10 oder 11, Python 3.12, 16 GB Arbeitsspeicher empfohlen
- NVIDIA-Grafikkarte empfohlen (entwickelt auf einer GTX 1070 mit 8 GB). Ohne geht es auch: Das Lesen dauerte im Test rund 100 Sekunden je Seite auf einem Prozessorkern
- [Ollama](https://ollama.com) mit `gemma4:12b` für Titel und Liedtexte, [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) mit Deutsch und Englisch für Text in den Scans

## Installation

1. Repository herunterladen (**Code → Download ZIP**) und in einen Ordner deiner Wahl entpacken.
2. Rechtsklick auf `Install.ps1` → **Mit PowerShell ausführen**. Sperrt Windows das Skript, öffne PowerShell in diesem Ordner und gib ein:
   ```
   powershell -ExecutionPolicy Bypass -File .\Install.ps1
   ```
   Das Skript prüft Python, installiert die Pakete in den Programmordner, fragt nach deinem Notenordner und bietet Ollama und Tesseract zur Installation an.
3. **Sheet Music Restorer** über das Symbol auf dem Desktop starten.

**Ab Werk ändert das Programm keine deiner Dateien.** Aufbereiten, Ersetzen, Umbenennen, Duplikate aussortieren und Ränder ausblenden sind einzelne Schalter unter *Menü → Einstellungen*. Ersetzte Originale liegen im Archivordner, Duplikate in `_Duplicates`, gelöscht wird nichts. Mach trotzdem vorher eine Sicherung.

Ein großer Bestand braucht Zeit: rund 7 Minuten Prozessorzeit je aufbereiteter Seite. Solange du am PC arbeitest, rechnet das Programm auf einem Kern, im Leerlauf auf allen.

### Nextcloud-App

Benötigt Nextcloud 33 bis 35 (getestet mit 35). Der Notenordner muss vom Nextcloud-Client auf dem PC abgeglichen werden.

1. `nextcloud-app/sheet_music_restorer` in den Ordner `custom_apps` (oder `apps`) deiner Nextcloud kopieren und einschalten:
   ```
   occ app:enable sheet_music_restorer
   ```
2. Der App den Ordner nennen. Öffne ihn in „Dateien“, seine Nummer steht in der Adresse:
   ```
   occ config:app:set sheet_music_restorer ordner --value=ORDNERNUMMER
   ```
3. Der Eintrag **Noten** erscheint bei allen, denen der Ordner gehört oder freigegeben ist.

Auf Wunsch schreibt `occ config:app:set sheet_music_restorer tags --value=1` die Schlagworte auch als Nextcloud-Tags.

### Eine KI nach deinen Noten fragen (MCP)

Zum Programm gehört ein kleiner [MCP](https://modelcontextprotocol.io)-Server. Damit kann ein KI-Programm auf deinem PC Fragen beantworten wie „Welche Walzer auf Deutsch habe ich?“ oder „Welches Lied beginnt mit g g a g c h?“. Es kann suchen, Angaben zu einem Stück zeigen, Duplikate auflisten und den Fortschritt melden. Der Zugriff ist **nur lesend**, deine Dateien kann es nicht ändern.

Claude Code (`C:\Restorer` durch deinen Programmordner ersetzen):

```
claude mcp add --scope user sheet-music -- "C:\Restorer\temp\venv-gpu\Scripts\python.exe" "C:\Restorer\restorer\mcp_server.py"
```

Claude Desktop und andere Programme, in deren MCP-Konfigurationsdatei:

```json
{
  "mcpServers": {
    "sheet-music": {
      "command": "C:\\Restorer\\temp\\venv-gpu\\Scripts\\python.exe",
      "args": ["C:\\Restorer\\restorer\\mcp_server.py"]
    }
  }
}
```

Titel, Dateinamen, Komponisten und Auszüge aus Liedtexten gehen mit den Antworten an den Anbieter der KI, die du verbindest. Die Notendateien selbst werden nicht verschickt.

## Bekannte Grenzen

- Handschriftliche Noten werden nur sanft gesäubert, nicht nachgezeichnet, und schlecht gelesen
- Scans unter etwa 75 dpi sind zu grob. Notenerkennung macht Fehler: Sieh dir eine aufbereitete Seite vor dem Konzert an
- Bearbeite nur Noten, die du kopieren und bearbeiten darfst

## Lizenz

Von Cornelius Berger, [AGPL-3.0](LICENSE). Fremde Bestandteile stehen in [THIRD-PARTY.md](THIRD-PARTY.md). Die Noten liest [homr](https://github.com/liebharc/homr).
