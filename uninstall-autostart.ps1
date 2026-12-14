$ErrorActionPreference = 'Stop'
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
if (Test-Path $runKey) {
    Remove-ItemProperty -Path $runKey -Name 'ClassroomCloud' -ErrorAction SilentlyContinue
}
Write-Host 'Classroom Cloud autostart has been removed for the current Windows user.'
