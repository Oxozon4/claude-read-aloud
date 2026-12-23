#!/usr/bin/env bash
# Player for speak.py on Linux without Windows. Plays 000.wav, 001.wav, ... (or .mp3) from the queue folder
# until an "end" file appears. It cannot see key presses: "speak.py stop" ends it.
dir=$1 ext=$2
for ((i = 0; ; i++)); do
  f=$(printf '%s/%03d.%s' "$dir" "$i" "$ext")
  until [ -e "$f" ]; do
    # look at the file once more: it may have landed just before "end"
    if [ -e "$dir/end" ] && [ ! -e "$f" ]; then exit 0; fi
    sleep 0.05
  done
  ffplay -nodisp -autoexit -loglevel error "$f" </dev/null || exit 1
done
