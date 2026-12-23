---
name: read
description: Switch reading Claude's answers aloud on or off, set the speed or the voice, open the voice panel with samples. Usage /read-aloud:read (toggle), on, off, status, speed 1.3, voices (panel), voice zofia.
disable-model-invocation: true
argument-hint: "[on|off|status|speed <number>|voices|voice <name>]"
---

Run exactly one Bash command, depending on `$ARGUMENTS`:
- empty → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" toggle`
- `on`, `włącz` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" on`
- `off`, `wyłącz` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" off`
- `status`, `stan` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" status`
- `speed X`, `szybkość X`, `tempo X` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" speed X` (no X shows the current speed)
- `voices`, `głosy`, `panel` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak-panel.py"` (opens the voice panel in the browser)
- `voice X`, `głos X` or just a voice name → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/speak.py" voice X` (no X shows the current voice, a wrong name prints the list)

Reply with one short sentence that gives the command's output, in the language the user has been using. Do nothing else.
