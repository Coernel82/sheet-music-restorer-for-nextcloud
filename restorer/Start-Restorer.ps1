<#
  Startet Server und Arbeitsprozess versteckt (falls sie noch nicht laufen) und öffnet den Browser.
#>
param([switch]$OhneBrowser)

$ErrorActionPreference = 'Stop'
$de = (Get-UICulture).TwoLetterISOLanguageName -eq 'de'
$hier = $PSScriptRoot
$pythonw = Join-Path $hier '..\temp\venv-gpu\Scripts\pythonw.exe'
$port = 5000
if ($env:NOTEN_PORT) { $port = [int]$env:NOTEN_PORT }

function Test-NotenPort {
    $tcp = New-Object System.Net.Sockets.TcpClient
    try { $tcp.Connect('127.0.0.1', $port); return $true }
    catch { return $false }
    finally { $tcp.Close() }
}

function Show-NotenFehler($text) {
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($text, 'Sheet Music Restorer')
    exit 1
}

if (-not (Test-Path -LiteralPath $pythonw)) { Show-NotenFehler "$(if ($de) { 'Python wurde nicht gefunden' } else { 'Python was not found' }):`n$pythonw" }
$pythonw = (Resolve-Path -LiteralPath $pythonw).Path

if (-not (Test-NotenPort)) {
    Start-Process -FilePath $pythonw -ArgumentList 'server.py' -WorkingDirectory $hier -WindowStyle Hidden
}

$arbeiter = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*arbeiter.py*' }
if (-not $arbeiter -and (Test-Path -LiteralPath (Join-Path $hier 'arbeiter.py'))) {
    Start-Process -FilePath $pythonw -ArgumentList 'arbeiter.py' -WorkingDirectory $hier -WindowStyle Hidden
}

$bereit = $false
foreach ($versuch in 1..60) {
    if (Test-NotenPort) { $bereit = $true; break }
    Start-Sleep -Milliseconds 500
}
if (-not $bereit) { Show-NotenFehler $(if ($de) { "Der Server antwortet nicht auf Port $port.`nSiehe temp\db\server.log." } else { "The server does not respond on port $port.`nSee temp\db\server.log." }) }

if (-not $OhneBrowser) { Start-Process "http://127.0.0.1:$port/" }
