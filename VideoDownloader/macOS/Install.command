#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for path in /opt/homebrew/bin /usr/local/bin; do export PATH="$path:$PATH"; done
if ! command -v brew >/dev/null; then
 echo 'Εγκατάστησε πρώτα το Homebrew από https://brew.sh και εκτέλεσε ξανά.'
 exit 1
fi
read -r -p 'Εγκατάσταση Python, Tk και FFmpeg μέσω Homebrew; [y/N] ' answer
[[ "$answer" =~ ^[yY]$ ]] || exit 0
brew install python@3.13 python-tk@3.13 ffmpeg
app="$HOME/Library/Application Support/SKI CineTools/VideoDownloader"
mkdir -p "$app" "$HOME/Applications"
"$(brew --prefix python@3.13)/bin/python3.13" -m venv "$app/venv"
"$app/venv/bin/python" -m pip install --upgrade 'yt-dlp[default]'
cp ski-video-downloader.py ski.png "$app/"
cat > "$HOME/Applications/SKI Video Downloader.command" <<'LAUNCH'
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
app="$HOME/Library/Application Support/SKI CineTools/VideoDownloader"
exec "$app/venv/bin/python" "$app/ski-video-downloader.py"
LAUNCH
chmod +x "$HOME/Applications/SKI Video Downloader.command"
"$HOME/Applications/SKI Video Downloader.command"
