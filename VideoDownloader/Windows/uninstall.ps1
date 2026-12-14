$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$app=Join-Path $env:LOCALAPPDATA 'SKI-CineTools\VideoDownloader'
$script=Join-Path $app 'ski-video-downloader.py'
$title='SKI CineTools - Video Downloader'
try {
 if ([System.Windows.Forms.MessageBox]::Show('Remove SKI Video Downloader? Personal settings and downloaded files will be kept. Shared Python and FFmpeg will not be removed.',$title,'YesNo','Question') -ne 'Yes') {exit 0}
 $running=Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -and ($_.CommandLine.IndexOf($script,[StringComparison]::OrdinalIgnoreCase) -ge 0 -or ($_.CommandLine -match 'ski-video-downloader\.py' -and $_.ExecutablePath -and $_.ExecutablePath.StartsWith($app+'\',[StringComparison]::OrdinalIgnoreCase))) }
 if ($running) {throw 'Close SKI Video Downloader and try again.'}
 Set-Location -LiteralPath $env:LOCALAPPDATA
 # Remove only files owned by this application; preserve settings outside this folder and unrelated files.
 foreach ($name in @('venv','__pycache__','ski-video-downloader.py','subtitle_tools.py','native_dialogs.py','ski.png','ski.ico')) {
   $path=Join-Path $app $name
   if (Test-Path -LiteralPath $path) {Remove-Item -LiteralPath $path -Recurse -Force}
 }
 foreach ($location in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))) {
   if ($location) {
     $path=Join-Path $location 'SKI Video Downloader.lnk'
     if (Test-Path -LiteralPath $path) {Remove-Item -LiteralPath $path -Force}
   }
 }
 $key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SKICineTools.VideoDownloader'
 if (Test-Path -LiteralPath $key) {Remove-Item -LiteralPath $key -Force}
 $self=Join-Path $app 'uninstall.ps1'
 if (Test-Path -LiteralPath $self) {Remove-Item -LiteralPath $self -Force}
 if ((Test-Path -LiteralPath $app) -and -not (Get-ChildItem -LiteralPath $app -Force | Select-Object -First 1)) {Remove-Item -LiteralPath $app -Force}
 [void][System.Windows.Forms.MessageBox]::Show('SKI Video Downloader was removed.',$title,'OK','Information')
 exit 0
} catch {
 [void][System.Windows.Forms.MessageBox]::Show($_.Exception.Message,$title,'OK','Error')
 exit 1
}
