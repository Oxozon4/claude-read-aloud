#!/usr/bin/env bash
# Player for speak.py on Linux without Windows. Plays 000.wav, 001.wav, ... (or .mp3) from the queue folder
# until an "end" file appears. It cannot see key presses: "speak.py stop|pause|next|back" control it,
# the last three through a "cmd" file.
dir=$1 ext=$2 i=0 paused=

read_cmd() {  # sets cmd and paused
  cmd=
  if [ -e "$dir/cmd" ]; then cmd=$(<"$dir/cmd"); rm -f "$dir/cmd"; fi
  if [ "$cmd" = pause ]; then
    if [ "$paused" ]; then paused=; rm -f "$dir/paused"; else paused=1; : >"$dir/paused"; fi
  fi
}

while :; do
  while :; do
    f=$(printf '%s/%03d.%s' "$dir" "$i" "$ext")
    # "end" before the file: the last part may land just before "end"
    end=; [ -e "$dir/end" ] && end=1
    if [ -e "$f" ]; then [ "$paused" ] || break; elif [ "$end" ]; then exit 0; fi
    read_cmd
    if [ "$cmd" = back ] && [ "$i" -gt 0 ]; then i=$((i - 1)); fi
    sleep 0.05
  done
  ffplay -nodisp -autoexit -loglevel error "$f" </dev/null &
  pid=$! ticks=0  # about 0.1 s each, not counted while paused
  while kill -0 "$pid" 2>/dev/null; do
    read_cmd
    case $cmd in
      pause) if [ "$paused" ]; then kill -STOP "$pid"; else kill -CONT "$pid"; fi ;;
      next | back) break ;;
    esac
    [ "$paused" ] || ticks=$((ticks + 1))
    sleep 0.1
  done
  case $cmd in
    next | back)
      kill "$pid" 2>/dev/null; kill -CONT "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
      paused=; rm -f "$dir/paused" ;;  # skipping also ends the pause
    *) wait "$pid" || exit 1 ;;
  esac
  if [ "$cmd" != back ]; then i=$((i + 1)); elif [ "$ticks" -lt 20 ] && [ "$i" -gt 0 ]; then i=$((i - 1)); fi
done
