#!/usr/bin/env bash
# One-time setup, safe to run again: checks the system, makes a Python venv (Piper, edge-tts, Vosk),
# downloads the default voices and, on WSL2, the wake-phrase models (Polish and English). About 520 MB in ~/.claude/read-aloud.
# With --all-voices it downloads every Piper voice of the panel, about 900 MB more.
# On plain Linux only reading aloud works, so the wake-phrase parts are skipped.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${READ_ALOUD_HOME:-$HOME/.claude/read-aloud}"
V="$HOME_DIR/venv"
MODELS="vosk-model-small-pl-0.22 vosk-model-small-en-us-0.15"
case "${1:-}" in
  "") ALL= ;;
  --all-voices) ALL=1 ;;
  *) echo "Usage: setup.sh [--all-voices]" >&2; exit 2 ;;
esac

fail() { echo "MISSING: $1" >&2; exit 1; }
[ "$(uname -s)" = Linux ] || fail "WSL2 on Windows, or Linux"
WSL=; if grep -qi microsoft /proc/version; then WSL=1; fi
[ -z "$WSL" ] || command -v powershell.exe >/dev/null || fail "powershell.exe is not reachable from WSL (is Windows interop or its PATH switched off in /etc/wsl.conf?)"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "Python 3.10 or newer"
if [ -z "$WSL" ]; then
  command -v ffplay >/dev/null || fail "ffplay. Install the ffmpeg package, e.g. sudo apt install -y ffmpeg"
else
  command -v rec >/dev/null && dpkg -s libsox-fmt-pulse >/dev/null 2>&1 \
  || fail "the microphone recorder. Run: sudo apt install -y sox libsox-fmt-pulse"
fi

mkdir -p "$HOME_DIR"
PACKAGES=("piper-tts[http]<2" edge-tts)  # 2.0 renames the module we start
[ -z "$WSL" ] || PACKAGES+=(vosk)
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

echo "Downloading voices..."
python3 - "$HERE/scripts" "$HOME_DIR" "${WSL:+$MODELS}" "$ALL" <<'PY'
import io, os, sys, urllib.request, zipfile
sys.path.insert(0, sys.argv[1])
import speak
speak.ensure_voice(speak.VOICE_LIST["justyna"][1])
speak.ensure_voice(speak.PIPER_EN_LIST["ryan"][0])
home, models, everything = sys.argv[2:]
if everything:
    names = [v[1] for v in speak.VOICE_LIST.values() if v[0] == "piper"] + [v[0] for v in speak.PIPER_EN_LIST.values()]
    for i, name in enumerate(names, 1):
        print(f"  {i}/{len(names)} {name}", flush=True)
        speak.ensure_voice(name)
for model in models.split():
    if not os.path.isdir(os.path.join(home, model)):
        with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{model}.zip", timeout=120) as r:
            data = io.BytesIO(r.read())
        zipfile.ZipFile(data).extractall(home)
PY
echo "OK: setup finished"
