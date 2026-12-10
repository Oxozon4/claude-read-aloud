# read-aloud: Claude Code reads its answers to you

A Claude Code plugin that reads each answer aloud the moment Claude finishes, so you can listen instead of reading. I built it because I work better by ear: I dictate prompts and listen to the replies while I look at the code.

- **Streamed.** The first sentence plays while the rest is still being synthesised, so you never wait for the whole answer to be turned into audio.
- **Two languages in one answer.** Each sentence gets a Polish or an English voice, so a Polish answer with an English quote sounds right. A single Polish name ("Our office is in Kraków") does not switch an English sentence.
- **Local first.** [Piper](https://github.com/OHF-Voice/piper1-gpl) voices run offline. If Piper is not ready, [edge-tts](https://github.com/rany2/edge-tts) takes over, and Windows voices are the last resort.
- **Out of your way.** Any key pressed in the terminal stops the reading, and so does sending the next prompt. Markdown, code blocks, links and file paths are not read out.

Platform: **WSL2 on Windows** (audio plays through PowerShell). Python 3.10+.

## Install

```bash
# in Claude Code
/plugin marketplace add Oxozon4/claude-read-aloud
/plugin install read-aloud@read-aloud

# once, in a terminal: venv with Piper and edge-tts, plus an English and a Polish voice
~/.claude/plugins/marketplaces/read-aloud/setup.sh
```

Then in Claude Code:

| Command | What it does |
|---|---|
| `/read-aloud:read` | toggle reading on or off (off by default) |
| `/read-aloud:read status` | on/off, speed, engine |
| `/read-aloud:read speed 1.3` | speed from 0.5 to 2.0 (default 1.2) |
| `/read-aloud:read engine edge` | `piper` (default, offline) or `edge` (online) |
| `/read-aloud:read repeat` | read the last answer again |

Other voices: pick one from the [Piper voice list](https://huggingface.co/rhasspy/piper-voices), download it with `setup.sh <voice-name>` and set it in `PIPER_VOICES` at the top of `scripts/speak.py`.

## How it works

```
Stop hook ─▶ speak.py: last answer ─▶ strip Markdown ─▶ split by language ─▶ chunks
                                                                             │
             speak-player.ps1 ◀── 000.wav, 001.wav, … ◀── Piper HTTP server ◀┘
             (plays in order, stops on a key)               (or edge-tts / Windows voices)
UserPromptSubmit hook ─▶ speak.py stop (kills the whole reading)
```

1. The **Stop** hook passes the last answer to `scripts/speak.py` (runs async, so Claude never waits for it).
2. The text is cleaned of Markdown, then split into sentences, and each sentence is tagged Polish or English by counting unambiguous words. Unsure sentences keep the previous language.
3. Chunks grow on purpose: the first sentence alone, then up to ~120 characters, then ~400. The first chunk is ready fast, and each next one is ready before the previous one ends.
4. Piper keeps its model in memory in a local HTTP server, started in the background on first use (loading a model takes ~2 s). Until it is up, edge-tts reads.
5. Audio files land in a queue folder. A PowerShell player plays them in order and watches the keyboard, but only while a terminal or editor window has focus.
6. Synthesis and playback share one process group, so the **UserPromptSubmit** hook stops everything with one signal.

State (on/off, speed, engine, last answer) lives in `~/.claude/read-aloud`. Set `READ_ALOUD_HOME` to move it.

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests cover Markdown cleaning, language detection, chunking, reading the transcript and the commands. They play no audio.

## Limits

- WSL2 on Windows only. On plain Linux or macOS the hook exits quietly.
- Language detection knows Polish and English. Other languages are read with the voice of the surrounding text.

## License

MIT
