$ErrorActionPreference = 'Stop'
$exe = Join-Path $PSScriptRoot 'ClassroomCloud.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    Write-Error "ClassroomCloud.exe was not found next to this installer."
    exit 1
}
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
New-Item -Path $runKey -Force | Out-Null
$value = '"' + $exe + '" --background'
New-ItemProperty -Path $runKey -Name 'ClassroomCloud' -Value $value -PropertyType String -Force | Out-Null
Write-Host 'Classroom Cloud autostart is enabled for the current Windows user.'
Write-Host 'The server will start silently after the next sign-in.'
