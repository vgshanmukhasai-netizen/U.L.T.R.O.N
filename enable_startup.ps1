$startupDir = [Environment]::GetFolderPath("Startup")
if ([string]::IsNullOrWhiteSpace($startupDir) -and -not [string]::IsNullOrWhiteSpace($env:APPDATA)) {
    $startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
}
if ([string]::IsNullOrWhiteSpace($startupDir)) {
    throw "Could not resolve Windows Startup folder path."
}

$shortcutPath = Join-Path $startupDir "ULTRON OS.lnk"

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = "wscript.exe"
$shortcut.Arguments = '"D:\ultron\launch_ultron.vbs"'
$shortcut.WorkingDirectory = "D:\ultron"
$shortcut.IconLocation = "D:\ultron\assets\ultron.ico,0"
$shortcut.Description = "ULTRON OS v7.0 Auto-Popup Assistant"
$shortcut.Save()

Write-Output "Created startup shortcut: $shortcutPath"
