#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
missing=()
for p in python3 python3-tk python3-venv ffmpeg xdg-utils zenity; do
 if ! dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q '^install ok installed$'; then missing+=("$p"); fi
done
if ((${#missing[@]})); then sudo apt update; sudo apt install "${missing[@]}"; fi
app="$HOME/.local/share/ski-video-downloader"
mkdir -p "$app" "$HOME/.local/share/applications"
python3 -m venv "$app/venv"
"$app/venv/bin/python" -m pip install --upgrade 'yt-dlp[default,deno,curl-cffi]'
install -m 755 ski-video-downloader.py "$app/ski-video-downloader.py"
install -m 644 native_dialogs.py "$app/native_dialogs.py"
install -m 644 subtitle_tools.py "$app/subtitle_tools.py"
install -m 644 ski.png "$app/ski.png"
cat > "$HOME/.local/share/applications/ski-video-downloader.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=SKI CineTools – Video Downloader
Exec="$app/venv/bin/python" "$app/ski-video-downloader.py"
Icon=$app/ski.png
Terminal=false
Categories=AudioVideo;Network;
EOF
printf 'Εγκαταστάθηκε. Αναζήτησε SKI CineTools στο μενού.\n'
