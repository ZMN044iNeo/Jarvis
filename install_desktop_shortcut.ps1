$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $repoRoot "launch_jarvis.bat"
if (-not (Test-Path -LiteralPath $launcher)) { throw "launch_jarvis.bat was not found in $repoRoot" }
$desktop = [Environment]::GetFolderPath("Desktop")
$linkPath = Join-Path $desktop "J.A.R.V.I.S. Desktop.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($linkPath)
$shortcut.TargetPath = "$env:WINDIR\System32\cmd.exe"
$shortcut.Arguments = '/c "' + $launcher + '"'
$shortcut.WorkingDirectory = $repoRoot
$shortcut.Description = "Launch J.A.R.V.I.S. local desktop assistant"
$shortcut.WindowStyle = 1
$shortcut.Save()
Write-Host "Created desktop shortcut: $linkPath" -ForegroundColor Green
