# Sheet Music Restorer for Nextcloud

[Deutsch](README.de.md)

Turns poor scans into clean, searchable, playable sheet music.

![Left: scan with ragged lines. Right: the same bars restored.](docs/before-after.png)

*Schubert, “Die Forelle”, old Peters edition: details of a real scan, before and after.*

A free Windows program restores your scanned sheet music and reads the notes. The matching Nextcloud app lets you search, open, play and share the result anywhere. **The restoring happens on your PC, not on the Nextcloud server.** The program also works without Nextcloud.

- **Restore poor scans:** staff lines, note heads, stems, beams, slurs, clefs and accidentals are redrawn as clean vector shapes. Stains, punch holes, scan shadows and black edges disappear. This is geometry and image processing, not generative AI. Every page is read again and compared with the original
- **Find duplicates** by comparing the music, not the file: same arrangement, different scan quality
- **Search** by title, composer, lyrics, folder, time signature, key signature or the first notes of the melody, in any key
- **Play** pieces in the browser with recorded piano sounds and a cursor running through the real pages
- **And more:** suggest chord symbols, export MusicXML and MIDI, build tables of contents for songbooks, hide white margins, rename files consistently

English and German. Your sheet music stays on your computer and your own Nextcloud. Nothing goes anywhere else unless you add an Anthropic API key, which is optional and only used for undecided duplicates and, if you switch it on, for checking titles (names, folders and lyrics excerpts are sent, in unclear cases an image of the first page), or connect an AI program yourself (see below).

## What is in this repository?

| Folder | Content | Needed? |
|---|---|---|
| `restorer/` | Windows program: restores, reads, compares, plays; web page at `http://127.0.0.1:5000` | yes |
| `nextcloud-app/sheet_music_restorer/` | Nextcloud app: searches, shows and plays what the program has prepared | optional |
| `docs/` | technical documentation (German) | |

They share one file format, so they live and are released together.

## Requirements

- Windows 10 or 11, Python 3.12, 16 GB RAM recommended
- An NVIDIA graphics card is recommended (developed on a GTX 1070 with 8 GB). It also works without one: reading took about 100 seconds per page on one CPU core in our test
- [Ollama](https://ollama.com) with `gemma4:12b` for titles and lyrics, [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) with German and English for text in the scans

## Installation

1. Download this repository (**Code → Download ZIP**) and unpack it to a folder of your choice.
2. Right-click `Install.ps1` → **Run with PowerShell**. If Windows blocks it, open PowerShell in that folder and run:
   ```
   powershell -ExecutionPolicy Bypass -File .\Install.ps1
   ```
   The script checks for Python, installs the packages into the program folder, asks for your sheet music folder, and offers to install Ollama and Tesseract.
3. Start **Sheet Music Restorer** from the desktop icon.

**By default the program does not change any of your files.** Restoring, replacing, renaming, setting aside duplicates and hiding margins are separate switches under *Menu → Settings*. Replaced originals are kept in an archive folder, duplicates are moved to `_Duplicates`, and nothing is deleted. Please make a backup first anyway.

A large collection takes time: roughly 7 CPU minutes per restored page. The program runs on one CPU core while you use the PC and on all cores when it is idle.

### Nextcloud app

Requires Nextcloud 33 to 35 (tested with 35). Your sheet music folder must be synced by the Nextcloud desktop client.

1. Copy `nextcloud-app/sheet_music_restorer` into the `custom_apps` (or `apps`) folder of your Nextcloud and enable it:
   ```
   occ app:enable sheet_music_restorer
   ```
2. Tell the app which folder to use. Open the folder in the Files app; its number is in the address:
   ```
   occ config:app:set sheet_music_restorer ordner --value=FOLDER_ID
   ```
3. The entry **Sheet music** appears for everyone who owns the folder or has it shared with them.

Optional: `occ config:app:set sheet_music_restorer tags --value=1` also writes the tags as Nextcloud tags.

### Ask an AI about your collection (MCP)

The program includes a small [MCP](https://modelcontextprotocol.io) server. With it, an AI program on your PC can answer questions such as “Which waltzes in German do I have?” or “Find the song that starts g g a g c b”. It can search, show details of a piece, list duplicates and report progress. It is **read-only** and cannot change your files.

Claude Code (replace `C:\Restorer` with your program folder):

```
claude mcp add --scope user sheet-music -- "C:\Restorer\temp\venv-gpu\Scripts\python.exe" "C:\Restorer\restorer\mcp_server.py"
```

Claude Desktop and other programs, in their MCP configuration file:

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

Titles, file names, composers and lyrics excerpts from the answers go to the provider of the AI you connect. The sheet music files themselves are not sent.

## Known limits

- Handwritten music is only cleaned gently, not redrawn, and is read poorly
- Scans below about 75 dpi are too coarse. Music recognition makes mistakes, so check a restored page before a concert
- Only process sheet music you are entitled to copy and edit

## Licence

By Cornelius Berger, [AGPL-3.0](LICENSE). Third-party parts are listed in [THIRD-PARTY.md](THIRD-PARTY.md). The note reading is done by [homr](https://github.com/liebharc/homr).
