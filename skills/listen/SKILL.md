---
name: listen
description: Switch hands-free dictation on or off ("hej Claude" starts it, "koniec" ends and sends). Usage /read-aloud:listen (toggle), on, off, status.
disable-model-invocation: true
argument-hint: "[on|off|status]"
---

Run exactly one Bash command, depending on `$ARGUMENTS`:
- empty → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/listen.py" toggle`
- `on`, `włącz` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/listen.py" on`
- `off`, `wyłącz` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/listen.py" off`
- `status`, `stan` → `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/listen.py" status`

Reply with one short sentence that gives the command's output, in the language the user has been using. Do nothing else.
