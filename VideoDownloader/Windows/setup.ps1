$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
function RefreshPath {
 $env:Path = (@($env:Path,[Environment]::GetEnvironmentVariable('Path','Machine'),[Environment]::GetEnvironmentVariable('Path','User'),(Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'),(Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps')) | Where-Object {$_}) -join ';'
}
# WinGet is required only when a prerequisite is missing.
function GetWorkingWinGet {
 RefreshPath
 $cmd=Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
 if (-not $cmd) {return}
 try {
   & $cmd.Source --version | Out-Null
   if ($LASTEXITCODE -eq 0) {return $cmd.Source}
 } catch { }
}
function EnsureWinGet {
 $winget=GetWorkingWinGet
 if ($winget) {return $winget}
 Write-Host 'Λείπει ή δεν λειτουργεί ο διαχειριστής εγκατάστασης των Windows (App Installer).' -ForegroundColor Yellow
 if ((Read-Host 'Να γίνει αυτόματη αποκατάσταση από τη Microsoft; [Y/N]') -notmatch '^[yYνΝ]$') {throw 'Η εγκατάσταση ακυρώθηκε.'}
 try {
   Write-Host 'Έλεγχος εγγραφής του App Installer...'
   Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe -ErrorAction Stop | Out-Null
 } catch {Write-Host ('Η επανεγγραφή δεν ολοκληρώθηκε: '+$_.Exception.Message) -ForegroundColor Yellow}
 $winget=GetWorkingWinGet
 if ($winget) {return $winget}
 $oldTls=[Net.ServicePointManager]::SecurityProtocol
 try {
   Write-Host 'Εγκατάσταση/επιδιόρθωση από το επίσημο Microsoft.WinGet.Client...'
   [Net.ServicePointManager]::SecurityProtocol=$oldTls -bor [Net.SecurityProtocolType]::Tls12
   $repo=Get-PSRepository -Name PSGallery -ErrorAction Stop
   $uri=[uri]$repo.SourceLocation
   if ($uri.Scheme -ne 'https' -or $uri.Host -ne 'www.powershellgallery.com' -or $uri.AbsolutePath.TrimEnd('/') -ne '/api/v2') {throw 'Μη αναμενόμενη διεύθυνση PowerShell Gallery.'}
   Install-PackageProvider -Name NuGet -Scope CurrentUser -Force -ErrorAction Stop | Out-Null
   Install-Module -Name Microsoft.WinGet.Client -Scope CurrentUser -Repository PSGallery -Force -ErrorAction Stop | Out-Null
   Import-Module Microsoft.WinGet.Client -Force -ErrorAction Stop | Out-Null
   Microsoft.WinGet.Client\Repair-WinGetPackageManager -Force -Latest -ErrorAction Stop | Out-Null
 } catch {
   Write-Host ('Η αυτόματη αποκατάσταση δεν ολοκληρώθηκε: '+$_.Exception.Message) -ForegroundColor Yellow
 } finally {[Net.ServicePointManager]::SecurityProtocol=$oldTls}
 # Allow a short interval for the app execution alias to be registered.
 for ($attempt=0; $attempt -lt 6; $attempt++) {
   $winget=GetWorkingWinGet
   if ($winget) {return $winget}
   if ($attempt -lt 5) {Start-Sleep -Seconds 2}
 }
 throw 'Δεν ήταν δυνατή η αυτόματη εγκατάσταση του App Installer. Εγκαταστήστε ή ενημερώστε το από https://apps.microsoft.com/detail/9nblggh4nns1 και εκτελέστε ξανά τον εγκαταστάτη. Σε υπηρεσιακό υπολογιστή επικοινωνήστε με τον διαχειριστή IT.'
}
function InstallTool($id) {
 $winget=EnsureWinGet
 if ((Read-Host "Install $id using winget? [Y/N]") -notmatch '^[yYνΝ]$') {throw 'Installation cancelled.'}
 & $winget install --id $id --exact --source winget --accept-package-agreements --accept-source-agreements
 if ($LASTEXITCODE -ne 0) {throw "winget failed: $LASTEXITCODE"}
 RefreshPath
}
try {
 RefreshPath
 $app=Join-Path $env:LOCALAPPDATA 'SKI-CineTools\VideoDownloader'
 $script=Join-Path $app 'ski-video-downloader.py'
 $running=Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -and ($_.CommandLine.IndexOf($script,[StringComparison]::OrdinalIgnoreCase) -ge 0 -or ($_.CommandLine -match 'ski-video-downloader\.py' -and $_.ExecutablePath -and $_.ExecutablePath.StartsWith($app+'\',[StringComparison]::OrdinalIgnoreCase))) }
 if ($running) {throw 'Close SKI Video Downloader before installing or upgrading.'}
 New-Item -ItemType Directory -Force -Path $app | Out-Null
 $py=Join-Path $app 'venv\Scripts\python.exe'
 $pyw=Join-Path $app 'venv\Scripts\pythonw.exe'
 if (-not (Test-Path -LiteralPath $py)) {
   $base=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
   if (-not (Test-Path -LiteralPath $base)) {InstallTool 'Python.Python.3.13'}
   if (-not (Test-Path -LiteralPath $base)) {throw 'Python 3.13 not found in expected user location.'}
   & $base -m venv (Join-Path $app 'venv'); if ($LASTEXITCODE -ne 0) {throw 'venv failed'}
 }
 if (-not (Test-Path -LiteralPath $pyw)) {throw 'pythonw.exe not found in the application environment.'}
 if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue)) {InstallTool 'Gyan.FFmpeg'}
 if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue)) {throw 'FFmpeg not found. Restart terminal and try again.'}
 & $py -m pip install --upgrade 'yt-dlp[default,deno,curl-cffi]'
 if ($LASTEXITCODE -ne 0) {throw 'Dependency install failed'}
 foreach ($file in @('ski-video-downloader.py','subtitle_tools.py','native_dialogs.py','ski.png','ski.ico','uninstall.ps1')) {
   $src=Join-Path $PSScriptRoot $file
   $dst=Join-Path $app $file
   if ($src -ne $dst) {Copy-Item -LiteralPath $src -Destination $dst -Force}
 }
 $icon=Join-Path $app 'ski.ico'
 $ws=New-Object -ComObject WScript.Shell
 foreach ($location in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))) {
   if (-not $location) {throw 'Windows shortcut folder not found.'}
   New-Item -ItemType Directory -Force -Path $location | Out-Null
   $shortcut=$ws.CreateShortcut((Join-Path $location 'SKI Video Downloader.lnk'))
   $shortcut.TargetPath=$pyw
   $shortcut.Arguments='"'+$script+'"'
   $shortcut.WorkingDirectory=$app
   $shortcut.IconLocation=$icon+',0'
   $shortcut.Description='SKI CineTools - Video Downloader'
   $shortcut.Save()
 }
 $key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SKICineTools.VideoDownloader'
 New-Item -Path $key -Force | Out-Null
 $ps=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
 $uninstall='"'+$ps+'" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "'+(Join-Path $app 'uninstall.ps1')+'"'
 $values=@{DisplayName='SKI CineTools - Video Downloader';DisplayVersion='1.6.2';Publisher='SKI CineTools';InstallLocation=$app;DisplayIcon=$icon+',0';UninstallString=$uninstall;URLInfoAbout='https://yannis-next.github.io/SKI-CineTools/'}
 foreach ($name in $values.Keys) {New-ItemProperty -LiteralPath $key -Name $name -Value $values[$name] -PropertyType String -Force | Out-Null}
 foreach ($name in @('NoModify','NoRepair')) {New-ItemProperty -LiteralPath $key -Name $name -Value 1 -PropertyType DWord -Force | Out-Null}
 Write-Host 'Installation complete. Shortcuts created on Desktop and Start menu.' -ForegroundColor Green
 Start-Process -FilePath $pyw -ArgumentList ('"'+$script+'"') -WorkingDirectory $app
 exit 0
} catch {Write-Host $_ -ForegroundColor Red; exit 1}
