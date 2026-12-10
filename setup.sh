#!/usr/bin/env bash
# One-time setup: a Python venv with Piper and edge-tts, and the default voices.
# Re-run with voice names to add more, e.g. ./setup.sh de_DE-thorsten-medium
set -euo pipefail
HOME_DIR="${READ_ALOUD_HOME:-$HOME/.claude/read-aloud}"
mkdir -p "$HOME_DIR/voices"
[ -x "$HOME_DIR/venv/bin/python" ] || python3 -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/pip" install --quiet --upgrade "piper-tts[http]" edge-tts
VOICES=("$@")
[ ${#VOICES[@]} -gt 0 ] || VOICES=(en_US-ryan-medium pl_PL-gosia-medium)
"$HOME_DIR/venv/bin/python" -m piper.download_voices --data-dir "$HOME_DIR/voices" "${VOICES[@]}"
echo "Done. Switch reading on in Claude Code with /read-aloud:read on"
