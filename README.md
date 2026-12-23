![read-aloud: a kitchen counter where slices of a carrot form a sound wave next to a laptop. “Hey Claude, run the tests, over and out.”](docs/banner.png)

# read-aloud: a conversation with Claude Code, in Polish and English

*Po polsku: [README.pl.md](README.pl.md)*

A Claude Code plugin for people who think better by ear. Say **"hey Claude"**, dictate, finish with **"over and out"**, and the message sends itself. In Polish: **"hej Claude"** and **"koniec"**. The answer is read aloud as soon as Claude finishes. Works in Polish and English, also mixed in one answer.

| System | Reading aloud | "hej Claude" |
|---|---|---|
| WSL2 on Windows | yes | yes |
| Plain Linux | yes, but the shortcuts need [setting up](INSTALL.md#plain-linux) and other keys do not stop it | no, use Claude Code's `/voice tap` |
| Native Windows (PowerShell) | no, [run Claude Code in WSL2](INSTALL.md#native-windows) | no |
| macOS | not yet, [help wanted](https://github.com/Oxozon4/claude-read-aloud/issues) | no |

Needs Python 3.10+.

## Install

Tell Claude Code:

> Install https://github.com/Oxozon4/claude-read-aloud and follow its INSTALL.md

It will ask you to run one `sudo` command and to choose the dictation language and the voice. To do it by hand, follow [INSTALL.md](INSTALL.md).

## Say it

| English | Polish | What happens |
|---|---|---|
| "hey Claude" | "hej Claude" | beep, dictation starts |
| "... over and out" | "... koniec" | after a short pause dictation ends and the message is sent |
| "slash repeat" | "komenda powtórz" | reads the last answer again |
| "slash read speed 1.5" | "komenda czytaj szybkość 1,5" | changes the settings |
| "slash resume" | "komenda wznów" | reads the list of earlier sessions |
| "slash" + the name of your skill | "komenda" + the name | runs the skill |

The "slash" commands are dictated: say "hey Claude" first and "over and out" at the end.

### While it reads

Off by default, because it keeps the microphone open during the reading. Switch it on with `/read-aloud:listen control on`.

| English | Polish | What happens |
|---|---|---|
| "Claude pause" | "Claude pauza" | pauses |
| "Claude resume" | "Claude dalej" | goes on |
| "Claude next" | "Claude następny" | next part |
| "Claude back" | "Claude cofnij" | this part again, or the previous one |
| "Claude stop" | "Claude stop" | ends the reading |
| "Claude repeat" | "Claude powtórz" | reads the whole last answer again, also later |
| "hey Claude" | "hej Claude" | pauses and starts dictation |

Use headphones: through speakers the reader drowns you out and can even call itself. If a command is missed, say it again after a short pause. The terminal window must be active.

## Or press it

| Shortcut | What happens |
|---|---|
| Ctrl+Alt+H | starts dictation (also stops the reading), or ends it |
| Ctrl+Alt+P | pauses the reading, or goes on; while paused you can type and say "hey Claude" |
| Ctrl+Alt+Right | skips to the next part (a few sentences, up to about 400 characters) |
| Ctrl+Alt+Left | reads this part again; right at its start, the previous one |
| any other key in the terminal | stops the reading |

## Settings

| Type | What it does |
|---|---|
| `/read-aloud:read` | reading on or off (off by default) |
| `/read-aloud:read voices` | panel with samples of 16 voices, 10 English ones for Piper and a speed slider |
| `/read-aloud:read speed 1.3` | speed from 0.5 to 2.0 (default 1.2) |
| `/read-aloud:read voice zofia` | sets a voice by name |
| `/read-aloud:read status` | on or off, speed, voice |
| `/read-aloud:repeat` | reads the last answer again |
| `/read-aloud:listen` | "hey Claude" on or off (off by default) |
| `/read-aloud:listen control on` | the commands for while it reads, on or `off` |

You do not have to listen to the end: start answering whenever you have heard enough. Sending a message stops the reading, also a paused one. A pause ends by itself after 30 minutes on WSL2. Two pages (3,600 characters) take about 3 minutes at speed 1.3.

![Voice panel: a speed slider and cards with Microsoft and Piper voices, each with Listen and Choose buttons](docs/panel.png)

Local voices download when you first listen to them or choose them. `setup.sh --all-voices` gets all of them at once (about 900 MB).

## What leaves your computer

- **"hej Claude"** is recognised locally (Vosk). While listening is on, the microphone is open only when a terminal or editor window is active and nothing is being read. With `control on` it is open during the reading too.
- **Dictation** is Claude Code's own feature: the sound goes to Anthropic.
- **Piper voices** (default: Justyna) are local. **Microsoft voices** (Zofia, Marek, Ava and others) get the text of every answer over the internet. Opening the voice panel sends only its fixed sample sentence to Microsoft.

## How it works

```
"hej Claude" ─▶ listen.py (Vosk) ─▶ listen-helper.ps1 holds the space bar ─▶ Claude Code dictation ─▶ "koniec" sends

Stop hook ─▶ speak.py: strip Markdown ─▶ split by language ─▶ chunks ─▶ Piper or Microsoft ─▶ speak-player.ps1
```

- The first sentence plays while the rest is still being made, so there is no wait for the whole answer.
- Each sentence is tagged Polish or English and gets the right voice. Code blocks, links, Markdown and file paths are not read out.
- If the chosen voice fails, Windows voices read instead (WSL2 only). On plain Linux `speak-player.sh` plays the sound with ffplay.
- While reading is on, a hook asks Claude to write for the ear: the conclusion first, short, no tables. Your own instructions on format come first. To change the wording, edit `FOR_THE_EAR` in `scripts/voice_cmd.py`.
- One listener serves all open sessions and ends with the last of them.
- `voice_cmd.py` catches spoken commands before they reach Claude.
- State, voices and logs are in `~/.claude/read-aloud` (move it with `READ_ALOUD_HOME`).

## Limits

- "Koniec" or "over and out" right before a pause always ends dictation, also when it was part of your sentence.
- Several sessions share one reader: a new answer cuts off the one being read, and "repeat" knows only the last one.
- Other languages are read with the voice of the surrounding text.

## Tests

```bash
python3 -m unittest discover -s tests
```

They play no sound and need no setup.

## License

MIT for this code. Setup downloads the rest from its authors: [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL), [edge-tts](https://github.com/rany2/edge-tts), [Vosk](https://alphacephei.com/vosk/), voices from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) and [WitoldG/polish_piper_models](https://huggingface.co/WitoldG/polish_piper_models). Each voice has its own terms.
