#!/usr/bin/env bash
# One-time setup: a Python venv with Piper and edge-tts, and the default voices.
# Re-run with voice names to add more, e.g. ./setup.sh de_DE-thorsten-medium
set -euo pipefail
HOME_DIR="${READ_ALOUD_HOME:-$HOME/.claude/read-aloud}"
mkdir -p "$HOME_DIR/voices"
V="$HOME_DIR/venv"
if command -v uv >/dev/null; then
  [ -x "$V/bin/python" ] || uv venv --quiet "$V"
  uv pip install --quiet --python "$V/bin/python" --upgrade "piper-tts[http]" edge-tts
else
  if ! [ -x "$V/bin/pip" ]; then
    rm -rf "$V"
    python3 -m venv "$V" || { echo "Install python3-venv (sudo apt install python3-venv) or uv, then run again." >&2; exit 1; }
  fi
  "$V/bin/pip" install --quiet --upgrade "piper-tts[http]" edge-tts
fi
VOICES=("$@")
[ ${#VOICES[@]} -gt 0 ] || VOICES=(en_US-ryan-medium pl_PL-gosia-medium)
"$V/bin/python" -m piper.download_voices --data-dir "$HOME_DIR/voices" "${VOICES[@]}"
echo "Done. Switch reading on in Claude Code with /read-aloud:read on"
