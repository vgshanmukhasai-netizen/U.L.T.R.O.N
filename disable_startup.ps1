$startupDir = [Environment]::GetFolderPath("Startup")
if ([string]::IsNullOrWhiteSpace($startupDir) -and -not [string]::IsNullOrWhiteSpace($env:APPDATA)) {
    $startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
}
if ([string]::IsNullOrWhiteSpace($startupDir)) {
    throw "Could not resolve Windows Startup folder path."
}

$shortcutPath = Join-Path $startupDir "ULTRON OS.lnk"

if (Test-Path $shortcutPath) {
    Remove-Item -Force $shortcutPath
    Write-Output "Removed startup shortcut: $shortcutPath"
} else {
    Write-Output "Startup shortcut not present: $shortcutPath"
}
