<#
  Installs Sheet Music Restorer into this folder. Can be run again. Does not touch your sheet music.
  Meldungen auf Deutsch, wenn Windows auf Deutsch eingestellt ist.
#>
param([string]$Notenordner, [switch]$OhneGrafikkarte, [switch]$OhneZusatz, [switch]$OhneSymbol)
$ErrorActionPreference = 'Stop'
$de = (Get-UICulture).TwoLetterISOLanguageName -eq 'de'
function T([string]$englisch, [string]$deutsch) { if ($de) { $deutsch } else { $englisch } }
$hier = $PSScriptRoot
$prog = Join-Path $hier 'restorer'
$venv = Join-Path $hier 'temp\venv-gpu'
$python = Join-Path $venv 'Scripts\python.exe'

function Invoke-Programm([string]$datei, [string[]]$werte) {
    & $datei @werte
    if ($LASTEXITCODE -ne 0) { throw "$(T 'Failed' 'Fehlgeschlagen'): $datei $werte" }
}
function Test-Ja($frage) { return (Read-Host "$frage $(T '[y/N]' '[j/N]')") -match '^[jJyY]' }

Write-Host '1. Python 3.12'
$da = $false
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.12 -c 'pass'; $da = $LASTEXITCODE -eq 0 }
if (-not $da) {
    Write-Host (T 'Python 3.12 is missing. Please install it first, then run this script again:' 'Python 3.12 fehlt. Bitte zuerst installieren und dieses Skript neu starten:')
    Write-Host '  winget install -e --id Python.Python.3.12'
    exit 1
}

Write-Host (T '2. Packages (several GB, takes a few minutes)' '2. Pakete (mehrere GB, dauert einige Minuten)')
if (-not (Test-Path -LiteralPath $python)) { Invoke-Programm 'py' @('-3.12', '-m', 'venv', $venv) }
$karte = -not $OhneGrafikkarte -and [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
$liste = if ($karte) { 'requirements.txt' } else { 'requirements-cpu.txt' }
Write-Host "   $(T 'NVIDIA graphics card' 'NVIDIA-Grafikkarte'): $(if ($karte) { T 'yes' 'ja' } else { T 'no, reading will take much longer' 'nein, das Lesen dauert deutlich länger' })"
Invoke-Programm $python @('-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', 'pip')
Invoke-Programm $python @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', (Join-Path $prog $liste))

Write-Host (T '   Music recognition models (about 250 MB)' '   Modelle der Notenerkennung (rund 250 MB)')
Invoke-Programm (Join-Path $venv 'Scripts\homr.exe') @('--init', '--no-title')

Write-Host (T '3. Sheet music folder' '3. Notenordner')
$env_datei = Join-Path $prog '.env'
if (Test-Path -LiteralPath $env_datei) {
    Write-Host "   $(T 'unchanged, see' 'bleibt wie eingestellt in') $env_datei"
} else {
    if (-not $Notenordner) {
        Add-Type -AssemblyName System.Windows.Forms
        $wahl = New-Object System.Windows.Forms.FolderBrowserDialog
        $wahl.Description = T 'Folder with your sheet music' 'Ordner mit deinen Noten'
        if ($wahl.ShowDialog() -ne 'OK') { throw (T 'No sheet music folder selected.' 'Kein Notenordner gewählt.') }
        $Notenordner = $wahl.SelectedPath
    }
    if (-not (Test-Path -LiteralPath $Notenordner -PathType Container)) { throw "$(T 'Folder not found' 'Ordner nicht gefunden'): $Notenordner" }
    $zeilen = @((T '# All settings: .env.beispiel' '# Vorlage mit allen Angaben: .env.beispiel'), "NOTEN_ORDNER=$Notenordner")
    if (-not (Get-Process nextcloud -ErrorAction SilentlyContinue)) { $zeilen += (T '# Delete this line once the Nextcloud client syncs this folder' '# Zeile löschen, wenn der Nextcloud-Client diesen Ordner abgleicht'), 'NOTEN_NEXTCLOUD=aus' }
    [IO.File]::WriteAllLines($env_datei, $zeilen)
}

if (-not $OhneZusatz) {
    Write-Host (T '4. Additional programs' '4. Zusatzprogramme')
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue) -and (Test-Ja (T '   Install Ollama (reads titles and lyrics)?' '   Ollama installieren (liest Titel und Liedtexte)?'))) {
        Invoke-Programm 'winget' @('install', '-e', '--id', 'Ollama.Ollama')
        $env:Path += ";$env:LOCALAPPDATA\Programs\Ollama"
    }
    if ((Get-Command ollama -ErrorAction SilentlyContinue) -and (Test-Ja (T '   Download the language model gemma4:12b (several GB)?' '   Sprachmodell gemma4:12b laden (mehrere GB)?'))) { Invoke-Programm 'ollama' @('pull', 'gemma4:12b') }
    if (-not (Test-Path 'C:\Program Files\Tesseract-OCR\tesseract.exe') -and (Test-Ja (T '   Install Tesseract (text in scans)? Tick German under "Additional language data" there.' '   Tesseract installieren (Text in Scans)? Bitte dort unter "Additional language data" German ankreuzen.'))) {
        Invoke-Programm 'winget' @('install', '-e', '--id', 'UB-Mannheim.TesseractOCR', '--interactive')
    }
    if (Test-Ja (T '   Continue in the background after every Windows sign-in?' '   Bei jeder Windows-Anmeldung im Hintergrund weiterlesen?')) { & (Join-Path $prog 'Autostart-einrichten.ps1') }
}

if (-not $OhneSymbol) {
    Write-Host (T '5. Desktop icon' '5. Symbol auf dem Desktop')
    & (Join-Path $prog 'Desktop-Icon-anlegen.ps1')
}
Write-Host ''
Write-Host (T 'Done. Start "Sheet Music Restorer" from the desktop. By default the program does not change any file, see Menu > Settings.' 'Fertig. Starte „Sheet Music Restorer“ auf dem Desktop. Ab Werk verändert das Programm keine Datei, siehe Menü > Einstellungen.')
