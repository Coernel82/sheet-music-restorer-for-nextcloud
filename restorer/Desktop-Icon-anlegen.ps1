<#
  Legt die Verknüpfung "Sheet Music Restorer" auf dem Desktop an.
#>
$ErrorActionPreference = 'Stop'
$de = (Get-UICulture).TwoLetterISOLanguageName -eq 'de'
$skript = Join-Path $PSScriptRoot 'Start-Restorer.ps1'
$ziel = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Sheet Music Restorer.lnk'

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($ziel)
$link.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$link.Arguments = "-WindowStyle Hidden -ExecutionPolicy Bypass -File `"$skript`""
$link.WorkingDirectory = $PSScriptRoot
$link.WindowStyle = 7
$link.Description = $(if ($de) { 'Noten aufbereiten, suchen und abspielen' } else { 'Restore, search and play sheet music' })
$link.IconLocation = (Join-Path $env:SystemRoot 'System32\imageres.dll') + ',103'
$link.Save()
Write-Host "$(if ($de) { 'Verknüpfung angelegt' } else { 'Shortcut created' }): $ziel"
