$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
function RefreshPath {
 $env:Path = (@($env:Path,[Environment]::GetEnvironmentVariable('Path','Machine'),[Environment]::GetEnvironmentVariable('Path','User'),(Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links')) | Where-Object {$_}) -join ';'
}
function InstallTool($id) {
 if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {throw 'Install App Installer (winget) from Microsoft Store first.'}
 if ((Read-Host "Install $id using winget? [Y/N]") -notmatch '^[yY]$') {throw 'Installation cancelled.'}
 & winget.exe install --id $id --exact --source winget --accept-package-agreements --accept-source-agreements
 if ($LASTEXITCODE -ne 0) {throw "winget failed: $LASTEXITCODE"}
 RefreshPath
}
try {
 RefreshPath
 $app=Join-Path $env:LOCALAPPDATA 'SKI-CineTools\VideoDownloader'
 New-Item -ItemType Directory -Force -Path $app | Out-Null
 $py=Join-Path $app 'venv\Scripts\python.exe'
 if (-not (Test-Path -LiteralPath $py)) {
   $base=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
   if (-not (Test-Path -LiteralPath $base)) {InstallTool 'Python.Python.3.13'}
   if (-not (Test-Path -LiteralPath $base)) {throw 'Python 3.13 not found in expected user location.'}
   & $base -m venv (Join-Path $app 'venv'); if ($LASTEXITCODE -ne 0) {throw 'venv failed'}
 }
 if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue)) {InstallTool 'Gyan.FFmpeg'}
 if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue)) {throw 'FFmpeg not found. Restart terminal and try again.'}
 & $py -m pip show yt-dlp | Out-Null
 if ($LASTEXITCODE -ne 0) {& $py -m pip install 'yt-dlp[default]'; if ($LASTEXITCODE -ne 0) {throw 'yt-dlp install failed'}}
 & $py (Join-Path $PSScriptRoot 'ski-video-downloader.py')
 exit $LASTEXITCODE
} catch {Write-Host $_ -ForegroundColor Red; exit 1}
