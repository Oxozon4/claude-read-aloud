#!/usr/bin/env bash
# One-time setup, safe to run again: checks the system, makes a Python venv (Piper, edge-tts, Vosk),
# downloads the default voices and the Polish wake-phrase model. About 450 MB in ~/.claude/read-aloud.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${READ_ALOUD_HOME:-$HOME/.claude/read-aloud}"
V="$HOME_DIR/venv"
MODEL=vosk-model-small-pl-0.22

fail() { echo "MISSING: $1" >&2; exit 1; }
command -v wslpath >/dev/null || fail "this plugin needs WSL2 on Windows"
command -v powershell.exe >/dev/null || fail "powershell.exe is not reachable from WSL (is Windows interop or its PATH switched off in /etc/wsl.conf?)"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "Python 3.10 or newer"
command -v rec >/dev/null && dpkg -s libsox-fmt-pulse >/dev/null 2>&1 \
  || fail "the microphone recorder. Run: sudo apt install -y sox libsox-fmt-pulse"

mkdir -p "$HOME_DIR"
PACKAGES=("piper-tts[http]" edge-tts vosk)
echo "Installing Python packages..."
# the venv must use the system python3: speak.py runs on it and borrows the venv's packages
if command -v uv >/dev/null; then
  [ -x "$V/bin/python" ] || uv venv --quiet --python "$(command -v python3)" "$V"
  uv pip install --quiet --python "$V/bin/python" --upgrade "${PACKAGES[@]}"
else
  if ! [ -x "$V/bin/pip" ]; then
    rm -rf "$V"
    python3 -m venv "$V" || fail "python3-venv. Run: sudo apt install -y python3-venv"
  fi
  "$V/bin/pip" install --quiet --upgrade "${PACKAGES[@]}"
fi

echo "Downloading voices and the wake-phrase model..."
python3 - "$HERE/scripts" "$HOME_DIR" "$MODEL" <<'PY'
import io, os, sys, urllib.request, zipfile
sys.path.insert(0, sys.argv[1])
import speak
speak.ensure_voice(speak.VOICE_LIST["justyna"][1])
speak.ensure_voice(speak.PIPER_EN_LIST["ryan"][0])
home, model = sys.argv[2:]
if not os.path.isdir(os.path.join(home, model)):
    with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{model}.zip", timeout=120) as r:
        data = io.BytesIO(r.read())
    zipfile.ZipFile(data).extractall(home)
PY
echo "OK: setup finished"
