---
name: read
description: Switch reading Claude's answers aloud on or off, set the speed or the engine. Usage /read-aloud:read (toggle), on, off, status, speed 1.3, engine piper|edge, repeat.
disable-model-invocation: true
argument-hint: "[on|off|status|speed <number>|engine piper|edge|repeat]"
---

Run exactly one Bash command, depending on `$ARGUMENTS`:
- empty → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" toggle`
- `on`, `off`, `status`, `repeat` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" <that word>`
- `speed X` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" speed X` (no X shows the current speed)
- `engine X` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" engine X` (no X shows the current engine)

Reply with one short sentence that gives the command's output. Do nothing else.
