#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app="$HOME/Library/Application Support/SKI CineTools/VideoDownloader"
arch="$(uname -m)"
case "$arch" in
 arm64)
  export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
  if ! command -v brew >/dev/null; then
   echo 'Εγκαταστήστε πρώτα το Homebrew από https://brew.sh και εκτελέστε ξανά.'
   exit 1
  fi
  echo 'Apple Silicon: Python, Tk και FFmpeg μέσω Homebrew.'
  ;;
 x86_64)
  # Avoid choosing the Intel branch when Terminal is running under Rosetta.
  if [[ "$(sysctl -in sysctl.proc_translated 2>/dev/null || true)" == 1 ]]; then
   echo 'Ανοίξτε το Terminal χωρίς Rosetta και εκτελέστε ξανά τον εγκαταστάτη.'
   exit 1
  fi
  echo 'Intel: επίσημη Python 3.14.11 (αν χρειάζεται) και FFmpeg/FFprobe στον φάκελο της εφαρμογής.'
  echo 'Η εγκατάσταση της Python ενδέχεται να απαιτήσει κωδικό διαχειριστή.'
  ;;
 *) echo "Μη υποστηριζόμενη αρχιτεκτονική: $arch"; exit 1;;
esac
read -r -p 'Να προχωρήσει η εγκατάσταση; [y/N] ' answer
[[ "$answer" =~ ^[yY]$ ]] || exit 0
mkdir -p "$app" "$HOME/Applications"
if [[ "$arch" == arm64 ]]; then
 brew install python@3.13 python-tk@3.13 ffmpeg
 py="$(brew --prefix python@3.13)/bin/python3.13"
 venv="$app/venv"
 "$py" -m venv "$venv"
 "$venv/bin/python" -m pip install --upgrade 'yt-dlp[default,deno,curl-cffi]'
else
 work="$(mktemp -d "${TMPDIR:-/tmp}/ski-intel.XXXXXXXX")"
 trap 'rm -rf -- "$work"' EXIT
 py=/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14
 fetch() { curl --fail --location --connect-timeout 20 --max-time 180 "$1" -o "$2"; }
 if ! "$py" -c 'import sys, platform, tkinter; assert sys.version_info[:3] >= (3,14,11); assert platform.machine()=="x86_64"' 2>/dev/null; then
  pkg="$work/python-3.14.11-macos11.pkg"
  echo 'Λήψη επίσημης Python...'
  fetch 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-macos11.pkg' "$pkg"
  printf '%s  %s\n' 'ce89b7aaf6567e80fb08ff2e99626c5779ebf40cba81bcae477060a4b7eefbf9' "$pkg" | shasum -a 256 -c -
  pkgutil --check-signature "$pkg"
  sudo installer -verbose -pkg "$pkg" -target /
 fi
 "$py" -c 'import sys, platform, tkinter; assert sys.version_info[:3] >= (3,14,11); assert platform.machine()=="x86_64"'
 base='https://ffmpeg.martin-riedl.de/download/macos/amd64/1795212433_9.1'
 mkdir -p "$app/bin"
 for tool in ffmpeg ffprobe; do
  echo "Λήψη και έλεγχος $tool..."
  archive="$work/$tool.zip"
  fetch "$base/$tool.zip.sha256" "$archive.sha256"
  fetch "$base/$tool.zip" "$archive"
  expected=$(awk 'NR==1 {print $1}' "$archive.sha256")
  [[ "$expected" =~ ^[[:xdigit:]]{64}$ ]]
  printf '%s  %s\n' "$expected" "$archive" | shasum -a 256 -c -
  unzip -t "$archive"
  "$py" - "$archive" "$tool" "$work/$tool" <<'PYTHON'
import sys, zipfile, shutil
from pathlib import PurePosixPath
archive, tool, dest = sys.argv[1:]
with zipfile.ZipFile(archive) as z:
    matches = [i for i in z.infolist() if not i.is_dir() and PurePosixPath(i.filename).name == tool and not i.filename.startswith('__MACOSX/')]
    if len(matches) != 1:
        raise RuntimeError(f'Expected exactly one {tool}: {matches}')
    with z.open(matches[0]) as src, open(dest, 'wb') as dst:
        shutil.copyfileobj(src, dst)
PYTHON
  chmod 755 "$work/$tool"
  lipo "$work/$tool" -verify_arch x86_64
  "$work/$tool" -version
 done
 for tool in ffmpeg ffprobe; do install -m 755 "$work/$tool" "$app/bin/$tool"; done
 # Separate environment: preserve any prior Homebrew-based Intel environment.
 venv="$app/venv-intel"
 "$py" -m venv "$venv"
 "$venv/bin/python" -m pip install --only-binary=:all: --upgrade certifi 'yt-dlp[default,deno,curl-cffi]'
fi
cp ski-video-downloader.py subtitle_tools.py native_dialogs.py ski.png "$app/"
cat > "$HOME/Applications/SKI Video Downloader.command" <<'LAUNCH'
#!/bin/bash
set -euo pipefail
app="$HOME/Library/Application Support/SKI CineTools/VideoDownloader"
if [[ "$(uname -m)" == x86_64 ]]; then
 venv="$app/venv-intel"
 export PATH="$app/bin:$venv/bin:$PATH"
 export SSL_CERT_FILE="$("$venv/bin/python" -m certifi)"
else
 venv="$app/venv"
 export PATH="/opt/homebrew/bin:/usr/local/bin:$venv/bin:$PATH"
fi
exec "$venv/bin/python" "$app/ski-video-downloader.py"
LAUNCH
chmod +x "$HOME/Applications/SKI Video Downloader.command"
"$HOME/Applications/SKI Video Downloader.command"
