# Sheet Music Restorer

Liest die Noten im Notenordner (`NOTEN_ORDNER` in `.env`), findet Duplikate auch bei unterschiedlicher Scanqualität und macht den Bestand durchsuchbar (Titel, Komponist, Liedtext, Melodieanfang).

**Start:** Desktop-Symbol „Sheet Music Restorer“ (oder `Start-Restorer.ps1`), dann http://127.0.0.1:5000/. Der Arbeitsprozess startet außerdem bei der Windows-Anmeldung (Aufgabe „Sheet Music Restorer worker“). Der Webserver startet nur über das Symbol.

## Ablauf

1. **Inventur** (`bestand.py`, alle 10 Minuten, auch während der PC benutzt wird): neue, geänderte, umbenannte und entfernte Dateien. Neue Noten kommen zuerst dran. Bildserien (`…_0001.tif`, `… 3 von 5.JPG`) gelten als ein Stück.
2. **Lesen** (`omr_dienst.py`, homr auf der Grafikkarte): die ersten beiden und die letzte Seite mit Noten.
3. **Vergleich** (`vergleich.py`): sofort nach dem Lesen gegen alle anderen Stücke.
   - Gleiche Noten heißt: Die *schwächste* Stimme stimmt zu mindestens 90 % überein. Unter 70 % ist es ein anderes Arrangement, dazwischen ein Grenzfall.
   - Übereinandergelegte Seiten erkennen dieselbe Druckvorlage (auch handgeschriebene Partituren) und zusätzliche Tinte (Eintragungen, Stempel).
   - Andere Sprache = andere Fassung, nie ein Duplikat.
4. **Liedtext** (`texte.py`, Ollama): abschreiben; die Sprache bestimmt eine feste Wortliste, nicht das Modell. Wenn alle Einzelstücke gelesen sind, folgen Titel, Komponist und Textanfang aller Stücke für die Suche.
5. **Lieder in Sammelbänden** (`lieder.py`): Ist alles andere fertig, werden die Bände (ab 51 Seiten) vollständig gelesen. Mögliche Liedanfänge erkennt das Programm an Taktangabe, Platz über den Noten und Schlussstrich davor, auch mitten auf der Seite. Die Überschrift liest Gemma; ohne lesbare Überschrift gilt das Lesezeichen im PDF. Danach findet die Suche jedes Lied mit Titel, Text, Melodie und Seite.
6. **Prüfen** (Weboberfläche): Der Mensch entscheidet. Die schwächere Fassung wird nach `Noten\_Duplicates` verschoben (Rückgängig möglich). Automatisch verschoben wird nur, wenn `auto_aussortieren` an ist und **alle** Seiten verglichen sind (`komplett.py`): gleiche Druckvorlage auf jeder Seite, keine Datei beschädigt (`schaden.py`), keine zusätzliche Tinte in der Fassung, die geht. Zurückgenommene Paare sind danach gesperrt. Gelöscht wird nie.

**Wie viel Leistung?** Automatik rechnet ständig, aber nur auf einer CPU, solange der PC benutzt wird oder etwas im Vollbild läuft. Nach einer Minute ohne Eingabe (`LEERLAUF_S`) sind es alle CPUs. „Volle Leistung“ nimmt immer alle, „Pause“ hält ganz an. Grafikkarte und Arbeitsspeicher werden auch im gedrosselten Betrieb belegt; unter 2,5 GB freiem Arbeitsspeicher beginnt kein neuer Rechenlauf.

## Grenzfälle mit Claude Sonnet

Schlüssel unter „Menü → Einstellungen“ eintragen (landet in `restorer\.env`, wird nie wieder angezeigt). Ohne Schlüssel warten die Fälle in der Datenbank. Höchstkosten: `KI_LIMIT_USD` in `konfig.py` (15 $, insgesamt). Es gehen nur die gelesenen Seiten der betroffenen Paare an Anthropic.

## MCP-Server (`mcp_server.py`)

KI-Programme starten ihn selbst über stdio; vier nur lesende Werkzeuge (`search_sheet_music`, `get_piece`, `list_duplicates`, `get_status`). Das Protokoll ist von Hand umgesetzt, damit kein Paket dazukommt. Die Datenbank wird mit `mode=ro` geöffnet. Einrichten: siehe README im Hauptordner.

## Daten

| Ort | Inhalt |
|---|---|
| `..\temp\db\bestand.db` | Arbeitsdatenbank, ändert sich ständig, nicht in der Synology-Sicherung |
| `..\daten\noten-wochenstand.db` | Stand der Datenbank, höchstens einmal pro Woche geschrieben, wird gesichert |
| `..\temp\db\arbeiter.log`, `omr.log`, `server.log` | Protokolle |
| `..\temp\arbeit` | gerenderte Seiten und Vorschaubilder, jederzeit löschbar |

Wiederherstellen: `noten-wochenstand.db` nach `temp\db\bestand.db` kopieren.

## Neu einrichten

```
py -3.12 -m venv ..\temp\venv-gpu
..\temp\venv-gpu\Scripts\python -m pip install -r requirements.txt
```
`nvidia-cudnn-cu12` muss auf 9.10.2.21 bleiben (neuere Versionen stürzen auf der GTX 1070 ab). Ollama-Modelle: `gemma4:12b`, bei mehr als 13 GB freiem RAM `gemma4:26b`.

Schwellen und Pfade stehen in `konfig.py`.

## Weiße Ränder ausblenden (`zuschnitt.py`)

- Setzt in PDFs je Seite den sichtbaren Ausschnitt (CropBox) mit rund 2 mm Rest-Rand. Alle Seiten eines Stücks behalten denselben Maßstab.
- Seitenzahlen, Fußzeilen und Bleistift gelten als Inhalt; Scanschatten, schwarze Ränder und Heftlöcher nicht.
- Die Angaben werden nur ans Dateiende angehängt (rund 300 Byte je Seite), das Original steht unverändert davor.
- Zurücknehmen: `zuschnitt.py zurueck <Stücknummer>` oder `zuschnitt.py zurueck alle`. Danach ist die Datei bytegenau wie vorher.
- Unverändert bleiben geschützte PDFs, Bilddateien und Stücke, bei denen es weniger als 3 % bringt.
- Läuft nur bei laufendem Nextcloud-Client und höchstens 1,5 GB am Tag. Schalter: Zustand `raender_ausblenden`.

## Aufbereitung schlechter Scans (`aufbereitung/`)

Reine Bildverarbeitung und Geometrie, keine KI. Aus einem Arbeitsordner unter `temp/` aufrufen:

1. `vorstufe.py <stueck>:<seite>:<dpi> …` entzerrt und reinigt, entfernt Locherpunkte und Klammern vom Rand (`rand.py`)
2. `schnell.py <stueck>_<seite> …` zeichnet Köpfe, Hälse, Balken, Bögen und Linien als Vektorformen nach (`geometrie.py`, `hohl.py`, `kurven.py`, `vektor.py`) und vergleicht mit dem Original (`kontrolle.py`: fehlt / neu)
   - `halte.py`: Haltebögen zwischen zwei gleich hohen Köpfen als eine symmetrische Kurve, auch wenn sie auf einer Notenlinie liegen. `balkenspalt()` trennt hohle Köpfe von Lücken zwischen Balken. Bekannt: liegt eine Taktangabe auf dem Bogen, kann er dort abreißen (826, Seite 4).
3. `ablegen.py <stueck> <seiten> ../aufbereitet ../db/bestand.db` legt die Seiten für den Prüfbereich „Aufbereitung“ ab

Der Prüfbereich speichert nur die Entscheidung. Originale werden weder verschoben noch gelöscht.
Gitarrengriffbilder (`griff.py`) werden als Ganzes neu gezeichnet, wenn Saiten, Bünde und Finger eindeutig sind; sonst bleibt der Druck stehen und die Stelle erscheint als „Griffbild unklar“ im Prüfbereich.
Kreuze und Auflösungszeichen (`kreuz.py`) werden als Ganzes an ihrer Form erkannt, vor der Halssuche aus der Seite genommen und mit dem Seitenmedian neu gezeichnet. Unklare bleiben Druck und erscheinen als „Vorzeichen unklar“. Jedes der vier Teile eines Kreuzes oder Auflösungszeichens muss auf Tinte liegen (`deckung`), sonst ist es ein Taktstrich, den Notenlinien kreuzen. ♭ und ♭♭ zeichnet `bee.py` nach demselben Muster, Doppelkreuze `doppel.py`.

Schutz gegen erfundene Zeichen: Taktangaben (`ziffern.py`) werden vor der Kopf- und Halssuche ausgeblendet und bleiben Druck. Ein ♭ braucht gedruckte Tinte in seinem Bauch (`bee.py`). Notensysteme, deren Linien deutlich schlechter gedeckt sind als auf der Seite üblich, werden verworfen; sind alle Linien zu blass, wird die Seite nur gesäubert. Ein Kopf mit durchgehend dicker Tinte links und rechts ist ein Stück Balken (`beidseits` in `geometrie.py`). Text wird je Seite nur nachgezeichnet, wenn mindestens 60 % der Wörter passen. `notenprobe.py` meldet außerdem Takt- und Tonarten, die erst nach dem Nachzeichnen gelesen werden.
Schlüssel (`schluessel.py`): Violin-, Bass-, Alt- und Tenorschlüssel aus freien Notenschriften (`schriften/`, SIL OFL), Größe und Breite am Druck eingepasst. Deckt keine Schrift den Druck, bleibt er stehen.
8va, rit. und cresc. (`strichel.py`): gestrichelte Linien ab vier Strichen werden gleichmäßig nachgezeichnet.
Weiche Scans (`putzen.ohne_saum`): Grauer Saum direkt neben kräftiger Tinte wird vorab entfernt, sonst bleibt er als zweiter Strich stehen.
Scannerkratzer (`kratzer.py`): dünner, fast senkrechter Strich über mindestens 42 % der Seitenhöhe, der auch zwischen den Systemen weiterläuft. Abgezogen wird nur sein Kontrast, gekreuzte Zeichen bleiben.
Text (`schrift.py`): Tesseract liest, die am besten passende von zwölf Schriftfamilien wird Buchstabe für Buchstabe gegen den Druck geprüft. Eine Zeile wird nur nachgezeichnet, wenn mindestens drei Viertel ihrer Buchstaben bestehen, sonst bleibt sie Druck.

Hälse an Balken (`geometrie.balkenhaelse`): An jedem Balkenende sitzt ein Hals. Ist er im Druck unsichtbar, wird er zum passenden Kopf ergänzt und als „Hals ergänzt“ gemeldet; ein Balkenende ohne Hals und Kopf erscheint als „Balkenende ohne Hals“.

Blasse Hälse und Taktstriche (`blasse.py`): Von Notenköpfen und Systemen aus wird die Spur im Original verfolgt, sobald sie sich vom Papierrauschen der Seite abhebt. `kontrolle.py` nutzt dieselbe Messung: Belegte Striche gelten nicht als „neu“, fehlende blasse Striche werden als „fehlt“ gemeldet.
Buch- und Heftscans (`buch.py`, vor allem anderen auf dem Graubild): schwarze Scanränder, Buchfalz samt Streifen der Nachbarseite, Lochreihen und Spiralen der Ringheftung, gestanzte Kämme und einzelne Aktenlocher (auch halbe). Gelöschtes wird mit dem Papierton daneben gefüllt. Notensysteme sind geschützt; Stimmnamen links bleiben, weil nur Spalten geleert werden, die im Takt der Bindung wechseln.
Doppelseiten (`doppelseite.py`): Querformat mit freiem Streifen in der Mitte wird in `4a` und `4b` getrennt. Quer gedruckte Noten bleiben ganz. Eine Lochreihe im Falz wird auf beiden Hälften entfernt.
Schutzregeln der Fassung 7, alle im Maß des Linienabstands q der Seite:

- Weiter als 9 q von jedem System steht nur Text: dort wird nichts nachgezeichnet, das Druckbild bleibt.
- Balkenenden, Pausen und Schlüsselteile sind kein Notenkopf (`balkenende`, `pause`); ein gefüllter Kopf außerhalb des Systems braucht einen Hals.
- Ein Balken auf einer Notenlinie muss dicker sein als die Linien daneben (`linienbalken.massstab`), und seine Hälse enden dort mit dem freien Ende.
- Steile kurze Balken werden mit schrägem Kern gesucht. Zu zwei halslosen Köpfen mit gemeinsamem Balken werden die Hälse ergänzt (`balken_ohne_haelse`), hauchdünne Halsspuren findet `halsspur.py`.
- Bleistift (`stift.py`) wird grau über die neue Seite gelegt. Zerrissene blasse Wörter bleiben Druck (`wortzone.py`), schmale Öffnungen in Ziffern und Buchstaben bleiben offen (`luecken.py`).

Liedtext unter einem Hals (`geometrie.vor_text`): Der Hals endet an der Lücke vor den Buchstaben.
- `putzen.ohne_sprung`: In zerrissenen Notenlinien kann der verfolgte Verlauf auf die Nachbarlinie rutschen; alle Noten dahinter stünden eine Terz falsch. Solche Sprünge werden erkannt und zurückgenommen (`SPRUNG` protokolliert sie). `ganze_systeme` verbindet Stücke desselben Systems.
- `schrift.py` misst das Tintenverhältnis je Schrift und Größe; `geometrie.doppelte` entfernt doppelt gefundene Hälse.

Dazu in Fassung 8:

- `halsspur.knoten`: Von einem Hals sind manchmal nur die Kreuzungen mit den Notenlinien gedruckt. Zwei Knoten in der Halsspalte genügen als Beweis.
- `getrennt`: Ein Taktstrich über mehrere Systeme wird geteilt, wenn in der Lücke dazwischen nichts gedruckt ist.
- `teilen`: Stehen zwei Systeme nebeneinander (Coda), werden ihre Notenlinien nicht durch die Lücke gezogen.
- In einer Sekunde bekommt der versetzte Kopf keinen eigenen Hals (`balkenhaelse`). Hälse laufen nicht in den Liedtext (`vor_text`).
- `nur_gedruckt`: Steht am Ende einer kurzen Notenzeile nur Text (Strophen neben dem letzten System), enden die Notenlinien davor. `kontrolle.fremde_linien` meldet Notenlinien, die trotzdem durch Text laufen.
- Unklare Vorzeichen (`UNKLAR`) und unsichere Griffbilder bleiben als Druckbild stehen, Vorzeichen in Graustufen.

Bekannte Grenzen: Vorlagen unter etwa 75 dpi sind zu grob.

### Automatischer Lauf über den Bestand

`aufbereiter.py` (Nebenprozess des Arbeitsprozesses, Schalter: Zustand `aufbereiten`) nimmt sich nacheinander alle gescannten Einzelstücke vor und legt sie im
Prüfbereich ab. Im Notenordner ändert er nichts. Reihenfolge: Scans ab 110 dpi zuerst, grobe danach. Nicht dran sind Sammelbände, digital gesetzte
Noten, beschädigte Dateien, schon entschiedene Stücke und Stücke in einem offenen Duplikatpaar.

`einzeln.py` entscheidet je Seite:

| Art | Wann |
|---|---|
| `neu`: nachgezeichnet | Regelfall |
| `sanft`: nur Papier, Schatten und Ränder gesäubert | Handschrift (`hand.py`), keine Notensysteme, Scan zu grob, mehr als 14 unsichere Stellen |
| `original`: unverändert | echte Farbe auf der Seite, oder der Druck ist schon sauber (`sauber.py`: digital gesetzte Seiten) |

`fuenf.py` prüft, ob die fünf Linien richtig sitzen: viele Hilfslinien dicht am System konnten das Raster um eine Linie verschieben, dann wären alle Noten eine Terz falsch.
Umrisse von Buch- und Blattkanten neben oder am Rand der Seite nimmt `blattkante.py` weg (im Prüfbereich „Entfernt: Blattkante“). Läuft links oder rechts der Notenzeilen eine Kopierkante über die ganze Seite, fällt auch alles außerhalb von ihr und der Schatten bis zum Systemstrich weg. Notenlinien beginnen am Systemstrich.
Stücke aus Bilddateien (`foto.py`) laufen genauso; falsch herum liegende Seiten werden gedreht, wenn `kopfstand.py` sicher ist. Das gilt auch für Lesen und Vorschau (`bild.py`, Speicher `drehung.db`).

Ist mehr als ein Drittel eines Stücks Handschrift, wird das ganze Stück nur sanft gesäubert. Tabelle `auf_lauf` merkt sich Datei-Prüfsumme und `FASSUNG`.
Verbesserungen: `FASSUNG` in `aufbereiter.py` erhöhen, das gilt dann für alle noch offenen Stücke. Fertige Stücke ab `GILT_AB` bleiben, wie sie sind;
`GILT_AB` nur bei echten Fehlern anheben, sonst beginnt der ganze Bestand von vorn (Entschiedenes nie).

Zeichen aus Notenschriften (`glyphen.py`, Ordner `schriften`): Taktangaben (`ziffern.py`), Vorzeichen am Zeilenanfang (`vorzeichnung.py`), Pausen (`pausen.py`),
Lautstärke (`dynamik.py`), Fähnchen (`faehnchen.py`). Alle messen erst, ob das Zeichen genau zum Druck passt; im Zweifel bleibt der Druck stehen.
Flache Bögen an Notenlinien schließt `flachbogen.py`, Körner des Papiers nimmt `staub.py` weg, Reste schiefer Notenlinien `linienrest.py`.
Jede Seite rechnet in einem eigenen Prozess,
ein Absturz trifft nur dieses Stück. Protokoll: `temp/db/aufbereiter.log`.

## Player

`/abspielen/<Stück>` spielt ein Stück ab; ein Strich läuft in den echten Notenseiten mit. Quelle ist die Aufbereitung (`temp/aufbereitet`, hat Vorrang) oder,
für digital gesetzte und schon saubere Stücke, `aufbereitung/spielquelle.py` (`temp/spielbar`): Die Seiten bleiben, wie sie sind, gemessen werden nur
Systeme und Köpfe. Der Aufbereiter misst im Wechsel mit der Aufbereitung je ein Stück; der Arbeitsprozess liest danach je Schritt eine Seite mit homr
(Tabelle `spielbar_lauf`: gemessen, fertig, ausgelassen, fehler; Zeile löschen = noch einmal). Im Prüfbereich erscheinen diese Stücke nicht.

- `aufbereitung/spruenge.py` findet D.C., D.S., Segno, To Coda, Coda und Fine (Texterkennung zwischen den Systemen, Segno und Coda-Zeichen als Form).
  `plan()` legt daraus den Ablauf für den Player fest (`sprung` in `spiel.json`). Fehlt Absprung oder Ziel, wird wie gedruckt gespielt und im Player darauf hingewiesen.
- `aufbereitung/spieldaten.py <Stück> <Seiten> <Zielordner>` verbindet die von homr gelesenen Noten mit der Lage der Systeme,
  Taktstriche und Notenköpfe aus der Aufbereitung und schreibt `spiel.json`. Nach jeder neuen Aufbereitung erneut ausführen.
- Klang: Aufnahmen in `static/klang` (Herkunft und Lizenz in `QUELLEN.txt`), kein MIDI-Klang des Systems.
- Wiederholungen, Klammern, Sprünge und gedruckte Tempoangaben werden gespielt, soweit sie sicher erkannt sind. Takte, deren Notenwerte nicht aufgehen, werden gemeldet.

- Akkordvorschläge (`akkordvorschlag.py`, nur auf Wunsch): `akkorddruck.py` sieht nach, ob schon Akkorde gedruckt sind (gemerkt in `akkorddruck.json` neben den Spieldaten),
  sonst rechnet `akkorde.py` Vorschläge aus den gelesenen Noten. Sie stehen nur im Player, nicht in den Noten.

### Stand Fassung 9 der Aufbereitung

- Zweite und dritte Balken sitzen genau dort, wo sie gedruckt sind, und enden mit ihrer Tinte.
- Hälse verschiedener Systeme, die genau übereinander liegen, werden getrennt.
- Sich berührende hohle Köpfe in Dreiklängen werden ergänzt.
- Hilfslinien durch eine Ganze gelten nur, wenn sie auf beiden Seiten über deren Rand hinausragen.
- Schriftstärke von Text wird je Schrift und Größe am Druck gemessen.
- Barré-Bögen und Kreuze von Griffbildern werden nicht mehr als Bindebögen gelesen.

### Stand Fassung 10 der Aufbereitung

- Der weiße Raum zwischen zwei Balken oder zwei vollen Köpfen ist kein hohler Kopf: ein Kopf ist geschlossen und hat dünne Ränder.
- Griffbilder, deren Gitter nicht verstanden wird (Barré-Bogen), bleiben Druckbild.
- Arpeggio-Schlangen und blasse Kompressionsschatten neben Strichen werden nicht mehr als Hälse gezeichnet.
- Hilfslinien werden auch neben einem berührenden Hals und durch breite Ganze gefunden.
- Kreuze brauchen zwei gedruckte Längsstriche oder ein sicheres Nachbarkreuz. Taktnummern am Schlüssel bleiben stehen.
- Vor dem Einspielen neben „fehlt/neu“ immer den Bildvergleich machen: zittrige Striche sieht die Zählung nicht.

### Stand Fassung 11 der Aufbereitung

- Blasse Hälse werden nur bis zur ersten leeren Stelle verlängert, nicht in Text oder Schmutz hinein.
- Läuft der Strich durch das ganze System am Kopf vorbei, ohne dass ein Kopf an ihm hängt, ist es ein Taktstrich und der hohle Kopf erfunden.
- Hilfslinien einseitig neben Köpfen werden ganz oder gar nicht gezeichnet; nicht durch den hohlen Nachbarkopf.
- Bögen laufen bis zum gedruckten Ende; nicht verstandene Griffbilder bleiben im Graustufenbild des Drucks.
- Auflösungszeichen behalten ihre Spitzen und werden nicht mehr als Kreuz gezeichnet.
- Seiten mit handgeschriebenem Text werden nur sanft gesäubert (`handtext.py`; findet nur einen Teil der Handschrift).

### Stand Fassung 12 der Aufbereitung

- Gegenprobe jedes gezeichneten Notenkopfs am Druck (`kopfprobe.py`, kleines Faltnetz in `netz.npz`, nur numpy, rund 1 s je Seite). Sie arbeitet
  unabhängig von den Zeichenregeln. Ab 0,97 gilt ein Kopf als widerlegt (`schnell.SICHER`): Die Seite wird ohne ihn noch einmal gezeichnet, dort bleibt
  das Druckbild. Darunter steht er als Hinweis `kopf` im Prüfbereich und zählt nicht zu `MAX_FUNDE`.

## Inhaltsverzeichnisse

Dateien mit mehreren Liedern, die noch keine brauchbaren PDF-Lesezeichen haben, bekommen je Lied eines (`zuschnitt.py`, Einstellung
`inhaltsverzeichnis`). Grundlage sind die in der Liedersuche gefundenen Überschriften (`lieder.py`); außer Sammelbänden werden dafür auch
Einzelstücke ab 8 Seiten (`LIEDER_AB`) ganz gelesen. Vorhandene Lesezeichen, die keine Lieder benennen, bleiben, die Lieder kommen als
Gruppe „Lieder“ dazu. Geschrieben wird zusammen mit den Rändern in einem Anhang; `zuschnitt.py zurueck <Stück>` entfernt beides bytegenau.

### Aufbereitung, Fassung 14

- Halbe, deren Loch von einer Notenlinie geteilt oder fast zugelaufen ist, bleiben hohl; was unklar ist, bleibt Druck.
- Griffbilder: Griff aus dem Druck gelesen und mit der Bibliothek chords-db (`aufbereitung/quelle`, MIT) geprüft; der gelesene Griff entscheidet auch über festklebende x und o.
- Notenprobe: tauschen auf einer Seite mindestens zwei Noten Halbe gegen Viertel, und das in drei Lesungen, kommt die Seite in `auf_sanft` und wird beim nächsten Durchgang nur gesäubert.
- Messung der Notenlinien rund 70-mal schneller, bitgleich (`test_linien.py`).

Fassung 15: Griffbilder werden nur gezeichnet, wenn die Punkte im Druck eindeutig rund sind oder die Bibliothek genau diesen Griff unter dem gedruckten Akkordnamen kennt (ein x auf einer Saite wurde sonst zum Punkt). Doppelkreuze müssen frei stehen, sonst wurde ein Teil eines Auflösungszeichens dazu.

## PDF mit Akkorden
`akkordpdf.py` legt die Vorschläge aus `akkordvorschlag.py` als Vektortext über das PDF (Route `/abspielen/<id>/akkorde.pdf`). Unsichere stehen in Klammern, die Vorlage bleibt unverändert. Der Knopf erscheint im Player, sobald „Akkorde vorschlagen“ angehakt ist, und nur bei Stücken ohne gedruckte Akkorde.

### Fassung 18
`putzen.schwarzrand` lässt die Akkolade stehen, auch wenn sie im äußersten Rand liegt (neben ihr läuft der Anfangsstrich des Systems); vorher fehlte sie auf 11 von 75 Seiten. `buchschatten.py` nimmt die schwarze Buchkante samt Körnung weg, bevor die Notenlinien gesucht werden. `GILT_AB` steht deshalb auf 18: ältere Fassungen werden neu gezeichnet.

### Fassung 17
`aufbereitung/randrest.py` nimmt Staubpunkte, Kantenstriche und Splitter neben dem Notenblock weg; dicht an Akkolade, Taktstrich oder Schrift bleibt alles stehen.

### Fassung 16
`zweistimmig.py`: Stehen in einer Kopfspalte ein Hals nach oben (Oberstimme) und einer nach unten (Unterstimme), gehört jeder Kopf zu genau einem davon. Die Trennstelle zeigt der Druck: Wo ein Hals an zwei Köpfen entlangläuft, ist die Seite schwarz, sonst bleibt eine weiße Kerbe. Ist der Druck nicht eindeutig, ändert die Regel nichts. Fertige Stücke ab Fassung 15 gelten weiter (`GILT_AB`).

## Fassung 19
`aufbereitung/weissstrich.py`: Ein nachgezeichneter Hals oder Bogen läuft nicht über eine Strecke ab 0,6 Linienabständen, auf der
das Original weiß ist. Solche Enden werden gekürzt, Lücken in der Mitte getrennt; Taktstriche und Hälse ohne zweite Seite bleiben.

`aufbereitung/anfangsstrich.py`: In verzogenen Scans steht der gedruckte Strich am Systemanfang schräg. Sein Rest neben dem neu
gezeichneten senkrechten Strich fällt weg; Klammern und Doppelstriche bleiben.

`aufbereitung/akkordkopf.py`: In blassen Rasterscans werden gefüllte Köpfe, die an der Kopfsuche scheitern, über und unter einem
sicheren Kopf am selben Hals gesucht (genau auf Linie oder Zwischenraum, Vergleich mit der mittleren Kopfform der Seite). Im Zweifel bleibt der Druck.

`aufbereitung/arpeggio.py`: Senkrechte Wellenlinien (Arpeggio) bleiben gedruckt; vorher konnten die Bögen der Welle als Notenköpfe gelten.
Dazu vier Schutzregeln: ein Barré-Bogen ist kein Sattel (`griff._gleich_dick`), nebeneinander stehende Griffbilder sind keine Notenzeile
(`putzen.griffzeilen`), Köpfe der Nachbarzeile bekommen keine Hilfslinien (`hilfslinien.py`), und der erste oder letzte Buchstabe
eines Worts am beschnittenen Blattrand ist kein Kantenstrich (`randrest._wort`).

`aufbereitung/halsrest.py`: Ist der Hals einer Halben im blassen Scan nur noch als Kette von Druckresten zu sehen, belegen sich hohler
Kopf und Kette gegenseitig (rechts hoch oder links runter, 2,5 bis 4,3 Linienabstände). Taktstriche und vorbeilaufende Striche zählen nicht.

Notenlinien enden am letzten Taktstrich: Zog ein Schatten am Blattrand eine Zeile darüber hinaus, wird sie zurückgenommen, wenn die
Nachbarzeile dort endet und dahinter nichts gedruckt ist (`geometrie.buendig`).

Tempoangaben: Die Note vor „= 63“ liest die Texterkennung als J oder d. Sie wird nicht als Buchstabe gesetzt, sondern bleibt mit der Zahl
gedruckt (`schrift.ohne_notenwert`).

**Schwarze Scankanten** (`aufbereitung/scankante.py`): dicke, längliche Flecken direkt am Blattrand (Scannerdeckel, Buchrücken) werden entfernt, erkannt an den vielen Körnern ringsum. Neben einem Notensystem geht nur der dicke Kern weg, Klammern und Notenlinien bleiben. Ohne erkannte Notenzeilen passiert nichts.

**Leersaiten-Kreise** (`aufbereitung/griffkreise.py`): Ein Kreis über einem Griffbild, der im Druck ein geschlossenes Loch hat, wird als Ring neu gesetzt. Vorher kamen rund 6 % aufgerissen heraus (wie ein „C“). Ein x hat kein Loch und bleibt unberührt.

## Liste der Aufbereitungen

Eingeteilt wird nach der Gegenprobe (`auf_noten`), nicht nach der Zahl der markierten Stellen, denn die hat fast jedes Stück: „Gegenprobe gut“, „Genauer ansehen“ (Noten weichen ab oder waren nicht lesbar), „Noch in Arbeit“ (Gegenprobe läuft oder alter Codestand) und „Entschieden“. Unter „Gegenprobe gut“ lassen sich alle angezeigten Stücke auf einmal übernehmen. Der Server prüft dabei jedes Stück noch einmal; Dateien ändert er nicht.

## Notenlinien grober Scans

Scans unter rund 115 dpi werden nicht nachgezeichnet, nur sanft gesäubert. `aufbereitung/groblinien.py` zieht dort die Notenlinien durch: Lage und Krümmung kommen aus dem Bild, es wird nur Tinte ergänzt, hohle Köpfe und Vorzeichen bleiben frei. Systeme mit doppelt gedruckten Linien bleiben, wie sie sind.

Verwechslungen bei Zeichen: Ein doppelter Taktstrich auf Notenlinien gilt nicht als Kreuz (`kreuz._doppelstrich`), ein Kreuz, das als Auflöser besser passt, wird Auflöser (`kreuz._umdeuten`), und der kurze Balken zweier Vorschlagsnoten ist kein Notenkopf (`vorschlagsbalken.py`).

## Erfundene Noten auf Titelblättern
homr liest auf Titelblättern und leeren Seiten immer dieselbe Folge aus zehn Tönen. `abdruck.erfunden` erkennt sie; solche
Seiten zählen beim Duplikatvergleich nicht. Echte Begleitfiguren, die sich nur wiederholen, sind davon nicht betroffen.

## Blasse Notenhälse
`blasshals.py` zeichnet Hälse durch, die in blassen Scans gestrichelt stehen blieben, weil der hohle Kopf an ihrem Ende nicht
erkannt wurde. Bedingung sind Kopf und Druckspur; auf 18 Prüfseiten anderer Stücke entstand kein einziger falscher Hals.

## Neue Fassungen im Bestand (`tausch.py`)
Besteht ein aufbereitetes Stück die Gegenprobe, ersetzt der Arbeitsprozess die Datei am selben Ort unter demselben Namen. Vorher liegt das Original
geprüft im Archiv (`NOTEN_ARCHIV` in `.env`). Nextcloud behält Datei-Nummer, Schlagworte und Freigaben. Zurück: Seite
„Aufbereitung“, Reiter „Erledigt“, „Original zurückholen“. Auffällige Stücke warten auf „Aufbereitung ist gut“. Bildserien (JPG) werden nicht ersetzt.
Schalter: Zustand `tauschen`.
Das Zeichen „Aufbereitet“ in den Listen verschwindet, sobald 99 % der Scans erledigt sind (`tausch.zeichen`).

## Dateinamen (`umbenennen.py`, Regeln in `namen.py`)
`Titel – Musical, Film oder Interpret – Komponist [Fassung].pdf`, je Stück einmal, Ordner bleiben. Ist die Reihenfolge geraten, der Titel widersprüchlich
oder der Name schon vergeben, bleibt der alte Name (Seite „Dateinamen“ im Menü, dort auch zurücknehmen oder selbst benennen). Schalter: Zustand `umbenennen`.

`titelki.py` (Schalter `titel_ki`): Haiku prüft alle Namen stapelweise als Text, Sonnet nur Unklares mit erster Notenseite und Liedtext. Übernommen wird nur, was belegt ist und keine Angabe
verliert; der Rest steht unter „Dateinamen“ → „KI-Vorschläge“. Jedes Stück wird einmal geprüft, von Hand Benanntes nie.

**Reihenfolge ist wichtig** (`abgleich.py`): Inhalt und Name einer Datei dürfen nie beide geändert sein, bevor der Nextcloud-Client die erste Änderung
hochgeladen hat. Sonst hält er sie für eine neue Datei, und Schlagworte und Freigaben sind weg.

## Frühere Fassungen wiedererkennen
`kennung.py` merkt sich die Prüfsumme jeder Datei, bevor sie beschnitten, durch die aufbereitete Fassung ersetzt oder als Doublette aussortiert wird.
Taucht sie wieder auf, trägt die Inventur sie sofort als sicheres Duplikat ein, ohne sie zu lesen. Das Original muss dafür nicht mehr vorhanden sein.

## Dateigröße
`aufbereitung/kurven.py` ersetzt die aus kurzen Geraden bestehenden Umrisse durch Bezierkurven (Abweichung höchstens 0,22 Pixel bei 400 dpi, rund 0,014 mm).
Blasse Reste liegen als Bild mit 16 Graustufen dahinter. Beides zusammen: rund 60 % kleiner bei gleichem Aussehen.

## Wenn etwas immer wieder scheitert

Scheitert der Arbeiter viermal nacheinander an derselben Datei oder Aufgabe, ruht sie einen Tag (Tabelle `ausgesetzt`), alles andere läuft weiter.
