# Richtet die Aufgabe "Sheet Music Restorer worker" ein: startet den Arbeitsprozess bei der Anmeldung (keine Adminrechte noetig).
# Wieder entfernen: Unregister-ScheduledTask -TaskName 'Sheet Music Restorer worker'
$ErrorActionPreference = 'Stop'
$de = (Get-UICulture).TwoLetterISOLanguageName -eq 'de'
$name = 'Sheet Music Restorer worker'
$pythonw = (Resolve-Path (Join-Path $PSScriptRoot '..\temp\venv-gpu\Scripts\pythonw.exe')).Path
$ich = "$env:USERDOMAIN\$env:USERNAME"
$aktion = New-ScheduledTaskAction -Execute $pythonw -Argument 'arbeiter.py' -WorkingDirectory $PSScriptRoot
$ausloeser = New-ScheduledTaskTrigger -AtLogOn -User $ich
$ausloeser.Delay = 'PT2M'
$einstell = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
$wer = New-ScheduledTaskPrincipal -UserId $ich -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $aktion -Trigger $ausloeser -Settings $einstell -Principal $wer -Description $(if ($de) { 'Liest ständig Noten, bei Benutzung des PCs nur auf einer CPU, und erkennt neue Dateien' } else { 'Reads sheet music in the background, on one CPU core while the PC is in use, and picks up new files' }) -Force | Out-Null
Write-Host "$(if ($de) { 'Aufgabe eingerichtet' } else { 'Task created' }): $name"
