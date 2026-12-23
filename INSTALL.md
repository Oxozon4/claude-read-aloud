# Installation guide for Claude Code

This file is written for the agent. A person can say: **"Install https://github.com/Oxozon4/claude-read-aloud and follow its INSTALL.md"**, and can also follow the steps by hand.

Agent: go through the steps in order. Talk to the user in their language. Do not mark a step as done until its check passes. Steps marked **USER** need the person: ask, then wait for the answer.

## 1. Check the system

```bash
grep -qi microsoft /proc/version && command -v powershell.exe wslpath python3 && python3 --version; ls -d /mnt/wslg
```

Needed: Python 3.10+ and about 520 MB of free space. Then it depends on the system:

- **WSL2 with WSLg** on Windows 10 or 11: everything works, go on with step 2.
- **Plain Linux** (no `powershell.exe`, no "microsoft" in `/proc/version`): reading aloud works, "hej Claude" does not. Follow [Plain Linux](#plain-linux).
- **Native Windows** (PowerShell, Git Bash): the plugin does not run there. Follow [Native Windows](#native-windows).
- **macOS**: not supported, stop here and say so.

## 2. System packages (**USER**: needs their password)

Ask the user to type this in the Claude Code prompt, or run it in a separate terminal if `sudo` cannot ask for the password there:

```
! sudo apt update && sudo apt install -y sox libsox-fmt-pulse python3-venv
```

Check: `command -v rec && dpkg -s libsox-fmt-pulse | grep Status`

## 3. Plugin

```bash
claude plugin marketplace add Oxozon4/claude-read-aloud
claude plugin install read-aloud@read-aloud
```

Check: `claude plugin list` shows `read-aloud@read-aloud` as enabled.

## 4. Voices and Python packages

Takes a few minutes on a slow connection, so use a long timeout.

```bash
bash ~/.claude/plugins/marketplaces/read-aloud/setup.sh
```

Check: the last line is `OK: setup finished`. `MISSING: ...` names what to fix. The script is safe to run again.

This downloads two local voices, Justyna and Ryan. Every other one in the voice panel downloads by itself (about 60 MB) when the user first listens to it or chooses it. **USER**: only if they want all 17 on disk now, for example to switch voices offline, run the script with `--all-voices` (about 900 MB more).

## 5. Dictation in Claude Code

The plugin presses the space bar; the speech-to-text is Claude Code's own voice dictation. It needs a claude.ai login (not an API key), and the sound goes to Anthropic for transcription.

Merge this into `~/.claude/settings.json`. Read the file first and keep everything else in it:

```json
{ "voice": { "enabled": true, "mode": "hold", "autoSubmit": true } }
```

`mode` must be `hold`, and without `autoSubmit` the word "koniec" or "over and out" ends dictation but does not send the message.

**USER**: ask which language they dictate in. Claude Code takes the dictation language from the top-level `language` setting, for example `"language": "polish"`. The same setting makes Claude always answer in that language, so explain that and let them decide. If dictation already comes out in the right language, leave it unset.

## 6. Voice (**USER**: privacy choice)

Ask which one they want:

- **Justyna** (default): runs on their computer, the answers never leave it.
- **Zofia**: a Microsoft voice, sounds more natural, but the text of every answer is sent to Microsoft. Not for confidential work.

```bash
python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py voice zofia     # or: justyna
python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py speed 1.2       # 0.5 to 2.0
```

## 7. Switch on and check

```bash
python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py on
python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/listen.py on
echo "Cześć! Czytanie na głos działa. And this is the English voice." | python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py say
timeout 3 rec -q -c1 -r 16000 /tmp/read-aloud-mic.wav; sox /tmp/read-aloud-mic.wav -n stat 2>&1 | grep Maximum; rm -f /tmp/read-aloud-mic.wav
```

- **USER**: did they hear both sentences? If not, see Troubleshooting.
- The maximum amplitude must be above 0. Exactly `0.000000` means that Windows blocks the microphone.
- `python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/listen.py status` must say `ON (running)`.

**USER**, optional: do they want to control the reading by voice ("Claude pauza", "Claude dalej", ...)? It keeps the microphone open during the reading and works best with headphones. If yes:

```bash
python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/listen.py control on
```

## 8. Restart and try it (**USER**)

Hooks load at the start of a session. Tell the user to close Claude Code, open it again and then:

1. Say **"hej Claude"**, wait for the beep, say **"opowiedz mi krótko, co potrafisz, koniec"**. In English: **"hey Claude"**, the beep, **"tell me briefly what you can do, over and out"**. The message sends itself. If the phrase is not picked up, press **Ctrl+Alt+H** instead, and again to finish.
2. Listen to the answer.
3. During the reading press Ctrl+Alt+P: it pauses, and goes on after the second press. Ctrl+Alt+Right skips ahead, Ctrl+Alt+Left goes back.
4. Press any other key during the reading: it stops.

Tell them the three commands to remember: `/read-aloud:read`, `/read-aloud:listen` and `/read-aloud:read voices`.

## Plain Linux

What is different: "hej Claude", "koniec" and Ctrl+Alt+H are missing, and a key press does not stop the reading. Sending a message does.

1. **USER**: `! sudo apt install -y ffmpeg python3-venv` (or the same packages from their distribution). Check: `command -v ffplay`.
2. Do steps 3, 4 and 6 above.
3. Dictation: merge `{ "voice": { "enabled": true, "mode": "tap" } }` into `~/.claude/settings.json` and settle the language as in step 5. In an empty prompt one tap on the space bar starts dictation, the next one ends it and sends the message (three words or more).
4. Switch on and check. **USER**: did they hear both sentences?

   ```bash
   python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py on
   echo "Cześć! Czytanie na głos działa. And this is the English voice." | python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py say
   ```
5. **USER**: to control the reading, add keyboard shortcuts in the desktop settings (GNOME: Settings → Keyboard → Custom Shortcuts), with the full home path instead of `~`. Stop it before dictating. The same command with `pause`, `next` and `back` instead of `stop` pauses or goes on, skips ahead and goes back:

   ```
   python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/speak.py stop
   ```
6. Restart Claude Code.

## Native Windows

The scripts use Linux process groups, `/proc` and Linux paths, so do not try to run or patch them in PowerShell. Offer the user two ways and let them choose:

**A. Run Claude Code in WSL2 (everything works).** The user keeps Windows and the same terminal.

1. **USER**, in PowerShell as administrator: `wsl --install -d Ubuntu`, then restart the computer and create the Linux user.
2. **USER**, in the Ubuntu window: `curl -fsSL https://claude.ai/install.sh | bash`, then start `claude` and log in.
3. **USER**: paste the install sentence from the README into that new session. It starts again from step 1 of this file.

Their projects on `C:` are under `/mnt/c/`, but file access there is slower; projects kept in the Linux home folder are faster. Settings from Windows (`C:\Users\<name>\.claude`) do not carry over by themselves.

**B. Stay in native Windows (dictation only, without this plugin).** Merge `{ "voice": { "enabled": true, "mode": "tap" } }` into the user settings: tap space, speak, tap space, and the message is sent. Answers are not read aloud.

## Troubleshooting

| Problem | What to do |
|---|---|
| `MISSING: powershell.exe` | Windows interop or its PATH is off in `/etc/wsl.conf` (`[interop]`). Turn it on, then `wsl --shutdown` in PowerShell. |
| Nothing is read | `/read-aloud:read status` must say ON. Check the Windows output device and volume. |
| A robotic voice reads | The chosen voice failed and Windows voices took over. Local voice: run `setup.sh` again. Microsoft voice: check the internet. |
| Amplitude 0 | Windows Settings → Privacy & security → Microphone → allow desktop apps. Then `wsl --shutdown` and start again. |
| "hej Claude" does nothing | The terminal window must be active and nothing may be read at that moment. Look at `~/.claude/read-aloud/listen.log`. |
| The beep plays, but no dictation starts | Hold the space bar by hand. If that does not dictate either, run `/voice hold` and read its message. |
| Dictation types nonsense | Wrong language, see step 5. |
| Ctrl+Alt+P or an arrow does nothing | Another program uses that shortcut. Close it or change its shortcut; the rest of the plugin works. |
| Ctrl+Alt+H does nothing | Another program uses the shortcut; `listen.log` says so. |

## Update and uninstall

```bash
claude plugin marketplace update read-aloud && claude plugin update read-aloud@read-aloud

python3 ~/.claude/plugins/marketplaces/read-aloud/scripts/listen.py off
pkill -f "piper.http_server --host 127.0.0.1 --port 59135"
claude plugin uninstall read-aloud@read-aloud
claude plugin marketplace remove read-aloud
rm -r ~/.claude/read-aloud   # voices, Python packages, settings
```
