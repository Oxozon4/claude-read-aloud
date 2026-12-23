#!/usr/bin/env python3
"""Reads Claude's last answer aloud (Stop hook), streamed: the first sentence plays while
the rest is still being synthesised. The chosen voice decides the engine: Piper (local, default)
or edge-tts (Microsoft neural voices, needs internet). When it fails, Windows voices read instead.
Playback on WSL runs in speak-player.ps1, which stops as soon as a key is pressed in the terminal.
On plain Linux it runs in speak-player.sh (ffplay): no key detection and no Windows voices.

Usage:
  speak.py          - Stop hook: JSON on stdin, reads the answer (only when switched on)
  speak.py stop     - stops the current reading (UserPromptSubmit hook)
  speak.py pause|next|back - pauses or goes on, skips a part, repeats a part (for keyboard shortcuts)
  speak.py repeat   - reads the last answer again
  speak.py say      - reads the text on stdin, even when reading is off
  speak.py on|off|toggle|status
  speak.py speed [1.2]           - shows or sets the speed (0.5-2.0)
  speak.py voice [name]          - shows or sets the voice (VOICE_LIST or PIPER_EN_LIST)
Off by default. State lives in ~/.claude/read-aloud (override with READ_ALOUD_HOME).
"""
import asyncio, glob, json, os, re, shutil, signal, subprocess, sys, tempfile, time, urllib.request

HOME = os.environ.get("READ_ALOUD_HOME") or os.path.expanduser("~/.claude/read-aloud")
HERE = os.path.dirname(os.path.abspath(__file__))
ON = os.path.join(HOME, "on")
PIDFILE = os.path.join(HOME, "speak.pid")
LAST = os.path.join(HOME, "last.txt")
RATEFILE = os.path.join(HOME, "rate")
VENV = os.path.join(HOME, "venv")  # made by setup.sh
WINDOWS = shutil.which("powershell.exe") is not None  # WSL; without it: plain Linux
DEFAULT_RATE = 1.2  # 1.0 = normal speed

# Voices to choose from (/read-aloud:read voice X, or the panel with samples: speak-panel.py).
# id: (engine, model for Polish, model for English, name, description).
# edge: Microsoft neural voices (edge-tts, free, needs internet: the text of the answer goes to Microsoft).
#   "Multilingual" voices read both languages in one voice but guess the language themselves, so short
#   Polish sentences ("Gotowe.") sometimes get an English accent. The free service offers no way to force it.
# piper: local voices, nothing leaves the computer. Files in PIPER_DIR, downloaded when first chosen.
VOICE_LIST = {
    "zofia": ("edge", "pl-PL-ZofiaNeural", "en-US-AvaNeural", "Zofia", "woman, Polish Microsoft voice"),
    "marek": ("edge", "pl-PL-MarekNeural", "en-US-AndrewNeural", "Marek", "man, Polish Microsoft voice"),
    "ava": ("edge", "en-US-AvaMultilingualNeural", "en-US-AvaMultilingualNeural", "Ava", "woman, expressive and warm"),
    "emma": ("edge", "en-US-EmmaMultilingualNeural", "en-US-EmmaMultilingualNeural", "Emma", "woman, cheerful and clear"),
    "thalita": ("edge", "pt-BR-ThalitaMultilingualNeural", "pt-BR-ThalitaMultilingualNeural", "Thalita", "woman, Brazilian voice"),
    "andrew": ("edge", "en-US-AndrewMultilingualNeural", "en-US-AndrewMultilingualNeural", "Andrew", "man, warm and confident"),
    "brian": ("edge", "en-US-BrianMultilingualNeural", "en-US-BrianMultilingualNeural", "Brian", "man, casual"),
    "william": ("edge", "en-AU-WilliamMultilingualNeural", "en-AU-WilliamMultilingualNeural", "William", "man, Australian voice"),
    "hyunsu": ("edge", "ko-KR-HyunsuMultilingualNeural", "ko-KR-HyunsuMultilingualNeural", "Hyunsu", "man, Korean voice"),
    "justyna": ("piper", "pl_PL-justyna_wg_glos-medium", None, "Justyna", "woman, high voice"),
    "gosia": ("piper", "pl_PL-gosia-medium", None, "Gosia", "woman"),
    "zenski": ("piper", "pl_PL-zenski_wg_glos-medium", None, "Żeński (female)", "woman, lower voice"),
    "jarvis": ("piper", "pl_PL-jarvis_wg_glos-medium", None, "Jarvis", "man, low voice"),
    "meski": ("piper", "pl_PL-meski_wg_glos-medium", None, "Męski (male)", "man"),
    "darkman": ("piper", "pl_PL-darkman-medium", None, "Darkman", "man"),
    "mc": ("piper", "pl_PL-mc_speech-medium", None, "MC Speech", "man"),
}
# English voices for Piper: the piper voices above (those with None) read English sentences with one of these.
PIPER_EN_LIST = {
    "ryan": ("en_US-ryan-medium", "Ryan", "man, American"),
    "joe": ("en_US-joe-medium", "Joe", "man, American"),
    "john": ("en_US-john-medium", "John", "man, American"),
    "alan": ("en_GB-alan-medium", "Alan", "man, British"),
    "northern": ("en_GB-northern_english_male-medium", "Northern", "man, northern England"),
    "lessac": ("en_US-lessac-medium", "Lessac", "woman, American"),
    "amy": ("en_US-amy-medium", "Amy", "woman, American"),
    "kristin": ("en_US-kristin-medium", "Kristin", "woman, low voice, American"),  # woman according to the source (LibriVox), pitch about 145 Hz
    "jenny": ("en_GB-jenny_dioco-medium", "Jenny", "woman, British"),
    "cori": ("en_GB-cori-medium", "Cori", "woman, British"),
}
PIPER_DIR = os.path.join(HOME, "voices")
VOICEFILE = os.path.join(HOME, "voice")
VOICE_EN_FILE = os.path.join(HOME, "voice_en")
PIPER_PORT = 59135
PIPER_URL = f"http://127.0.0.1:{PIPER_PORT}/"
PIPER_SERVER = f"piper.http_server --host 127.0.0.1 --port {PIPER_PORT}"  # pattern for pgrep and pkill
# Last resort, offline: Windows voices
SAPI_VOICES = {"en": "Microsoft Zira Desktop", "pl": "Microsoft Paulina Desktop"}

PL_CHARS = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
# only unambiguous words (no "to", "a", "i", "on", "no", "do")
PL_WORDS = set("""w z na się nie jest że jak czy ale po dla od jeśli tak są mam masz
też tylko już jeszcze może będzie oraz albo przez przy pod nad bo więc który która które
co ten ta te tego tym jego ich mi mnie ci ciebie sobie ze we są był była było""".split())
EN_WORDS = set("""the and is are of it this that you your for with be not can will
was were have has had would should could from by an or but if what which there their
they them we our my me he she his her its into than then just also about all some
in at as how why when who too much once use here these those yes
don ve ll re d s t""".split())  # last line: the endings of "don't", "I've", "I'd"


def stop():
    try:
        with open(PIDFILE) as f:
            group = int(f.read().strip())
        os.killpg(group, signal.SIGTERM)
        os.killpg(group, signal.SIGCONT)  # a player paused with SIGSTOP gets the first signal only now
    except Exception:
        pass
    try:
        os.remove(PIDFILE)
    except Exception:
        pass
    for d in glob.glob(os.path.join(HOME, "queue-*")):
        shutil.rmtree(d, ignore_errors=True)


def control(cmd):
    """Passes pause, next or back to the player that is reading now."""
    queues = glob.glob(os.path.join(HOME, "queue-*"))
    if not queues:
        print("Nothing is being read")
    for d in queues:
        tmp = os.path.join(d, "cmd.part")
        with open(tmp, "w") as f:
            f.write(cmd)
        os.replace(tmp, os.path.join(d, "cmd"))


def switch(cmd):
    on = os.path.exists(ON)
    if cmd == "toggle":
        cmd = "off" if on else "on"
    if cmd == "on":
        open(ON, "w").close()
    elif cmd == "off":
        stop()
        if on:
            os.remove(ON)
    print("Read aloud: " + ("ON" if os.path.exists(ON) else "OFF"))


def last_text(data):
    text = data.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = data.get("transcript_path")
    if not path or not os.path.exists(path):
        return ""
    parts = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            msg = e.get("message") or {}
            if e.get("type") == "user":
                c = msg.get("content")
                # a real user message (not a tool result) starts a new turn
                if isinstance(c, str) or (isinstance(c, list) and any(b.get("type") == "text" for b in c if isinstance(b, dict))):
                    parts = []
            elif e.get("type") == "assistant":
                for b in msg.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "text":
                        parts.append(b["text"])
    return "\n\n".join(parts)


def clean(t):
    t = re.sub(r"```.*?```", " ", t, flags=re.S)          # code blocks
    t = re.sub(r"`([^`]*)`", r"\1", t)                      # inline code
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)          # links
    t = re.sub(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", "", t, flags=re.M)  # table separators
    t = t.replace("|", ", ")
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.M)             # headings
    t = re.sub(r"^\s*[-*+]\s+(\[[ xX]\]\s*)?", "", t, flags=re.M)  # bullets, checkboxes
    t = re.sub(r"[*_~>]+", "", t)
    # paths and file names; not .js or .ts, so "Next.js" survives
    t = re.sub(r"[\w./~-]+\.(?:md|py|json|sh|html|ps1|txt|ya?ml)\b(?::\d+)?",
               "plik" if lang_of(t) == "pl" else "file", t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n", "\n", t).strip()


def lang_of(sentence):
    words = re.findall(r"[^\W\d_]+", sentence.lower())
    # a word with a Polish letter counts once, not the whole sentence: "Our office is in Kraków" stays English
    pl = sum(w in PL_WORDS or any(c in PL_CHARS for c in w) for w in words)
    en = sum(w in EN_WORDS for w in words)
    if en > pl:
        return "en"
    if pl > en:
        return "pl"
    return None  # unsure: keep the language of the previous sentence


def segments(text):
    out, cur = [], lang_of(text) or "en"  # a sentence with no known words gets the language of the whole answer
    for s in re.split(r"(?<=[.!?:;])\s+|\n", text):
        s = s.strip()
        if not s:
            continue
        cur = lang_of(s) or cur
        if out and out[-1][0] == cur:
            out[-1][1] += " " + s
        else:
            out.append([cur, s])
    return out


def chunked(segs):
    """First sentence alone (fast start), the second chunk up to ~120 characters (ready before
    the first sentence ends), the rest up to ~400 characters."""
    out = []
    for lang, text in segs:
        for s in re.split(r"(?<=[.!?:;])\s+", text):
            limit = 120 if len(out) <= 2 else 400
            if out and out[-1][0] == lang and len(out) > 1 and len(out[-1][1]) + len(s) < limit:
                out[-1][1] += " " + s
            else:
                out.append([lang, s])
    return out


def get_rate():
    try:
        return min(2.0, max(0.5, float(open(RATEFILE).read().strip())))
    except Exception:
        return DEFAULT_RATE


def set_speed(arg):
    if arg:
        try:
            r = float(arg.replace(",", ".").rstrip("x×"))
        except ValueError:
            print("Give a number, e.g. 1.2")
            return
        with open(RATEFILE, "w") as f:
            f.write(str(min(2.0, max(0.5, r))))
    print(f"Speed: {get_rate():g}x")


def edge_rate():
    return f"{round((get_rate() - 1) * 100):+d}%"


def read_choice(path, options, default):
    try:
        with open(path) as f:
            v = f.read().strip()
    except OSError:
        v = ""
    return v if v in options else default


def get_voice():
    return read_choice(VOICEFILE, VOICE_LIST, "justyna")


def get_voice_en():
    return read_choice(VOICE_EN_FILE, PIPER_EN_LIST, "ryan")


def get_engine():
    return VOICE_LIST[get_voice()][0]


def model(lang):
    """Model of the chosen voice for this language."""
    return VOICE_LIST[get_voice()][1 if lang == "pl" else 2] or PIPER_EN_LIST[get_voice_en()][0]


def voice_url(name):
    if "_wg_glos-" in name:  # community voices
        return f"https://huggingface.co/WitoldG/polish_piper_models/resolve/main/{name}.onnx"
    locale, speaker, quality = name.split("-")
    return ("https://huggingface.co/rhasspy/piper-voices/resolve/main/"
            f"{locale[:2]}/{locale}/{speaker}/{quality}/{name}.onnx")


def ensure_voice(name):
    """Downloads a Piper voice (about 60 MB) unless it is already here."""
    os.makedirs(PIPER_DIR, exist_ok=True)
    for ext in (".onnx.json", ".onnx"):
        path = os.path.join(PIPER_DIR, name + ext)
        if os.path.exists(path):
            continue
        fd, tmp = tempfile.mkstemp(dir=PIPER_DIR, suffix=".part")
        try:
            with os.fdopen(fd, "wb") as f, urllib.request.urlopen(voice_url(name) + ext[5:], timeout=60) as r:
                shutil.copyfileobj(r, f)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


def set_voice(arg):
    arg = arg.lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))  # "żeński" -> "zenski"
    if arg and arg not in VOICE_LIST and arg not in PIPER_EN_LIST:
        sys.exit("No such voice. Polish and English: " + ", ".join(VOICE_LIST)
                 + ". English for Piper: " + ", ".join(PIPER_EN_LIST) + ".")
    if arg:
        english = arg in PIPER_EN_LIST
        name = PIPER_EN_LIST[arg][0] if english else VOICE_LIST[arg][1]
        if english or VOICE_LIST[arg][0] == "piper":
            try:
                ensure_voice(name)
                if not english:
                    ensure_voice(PIPER_EN_LIST[get_voice_en()][0])
            except OSError as e:
                sys.exit(f"Could not download the voice {name}: {e}")
        with open(VOICE_EN_FILE if english else VOICEFILE, "w") as f:
            f.write(arg)
    en = PIPER_EN_LIST[get_voice_en()][1]
    print(f"Voice: {VOICE_LIST[get_voice()][3]} ("
          + ("Microsoft, online)" if get_engine() == "edge" else f"Piper, local; English: {en})"))


def piper_ready(wait=0):
    """True when the Piper server answers. Otherwise starts it and waits up to `wait` seconds (it needs about 3)."""
    deadline = time.time() + wait
    while True:
        try:
            urllib.request.urlopen(PIPER_URL + "info", timeout=0.5).close()
            return True
        except Exception:
            pass
        python = os.path.join(VENV, "bin/python")
        voice = model("pl") if get_engine() == "piper" else VOICE_LIST["justyna"][1]
        if not os.path.exists(python) or not os.path.exists(os.path.join(PIPER_DIR, voice + ".onnx")):
            return False
        if subprocess.run(["pgrep", "-f", PIPER_SERVER], capture_output=True).returncode != 0:
            subprocess.Popen(
                [python, "-m", *PIPER_SERVER.split(), "-m", voice],
                cwd=PIPER_DIR,  # the server looks for voices here
                start_new_session=True,  # own process group: "speak.py stop" does not kill it
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if time.time() >= deadline:
            return False
        time.sleep(0.3)


def piper_save(text, path, voice, timeout=15):
    body = json.dumps({"text": text, "voice": voice, "length_scale": 1 / get_rate()})
    req = urllib.request.Request(PIPER_URL + "synthesize", body.encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(path, "wb") as f:
        f.write(r.read())


def winpath(path):
    return subprocess.check_output(["wslpath", "-w", path], text=True).strip()


def start_player(qdir, mode):
    if not WINDOWS:
        return subprocess.Popen([os.path.join(HERE, "speak-player.sh"), qdir, mode], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         winpath(os.path.join(HERE, "speak-player.ps1")), winpath(qdir), mode, str(round((get_rate() - 1) * 10))],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def speak_queue(chunks, qdir, engine):
    if engine == "edge":
        for sp in glob.glob(os.path.join(VENV, "lib/python3*/site-packages")):
            sys.path.insert(0, sp)
        import edge_tts
    ext = "wav" if engine == "piper" else "mp3"
    # Piper runs on the CPU and takes every core, so one at a time: the next chunk is ready soonest
    sem = asyncio.Semaphore(1 if engine == "piper" else 3)

    async def synth(i, lang, text):
        async with sem:
            tmp = os.path.join(qdir, f"{i:03d}.part")
            if engine == "piper":
                await asyncio.to_thread(piper_save, text, tmp, model(lang))
            else:
                await edge_tts.Communicate(text, model(lang), rate=edge_rate()).save(tmp)
            os.rename(tmp, os.path.join(qdir, f"{i:03d}.{ext}"))

    # the first chunk before the player starts: a broken engine fails right away and Windows voices take over
    first = asyncio.create_task(synth(0, *chunks[0]))
    player = start_player(qdir, ext)
    try:
        await asyncio.wait_for(first, 15)
        rest = asyncio.gather(*(synth(i, l, t) for i, (l, t) in enumerate(chunks) if i > 0))
        while not rest.done():
            if player.poll() is not None:  # stopped with a key
                rest.cancel()
                return
            await asyncio.sleep(0.1)
        await rest
    except Exception:
        if not os.path.exists(os.path.join(qdir, f"000.{ext}")):
            player.kill()
            raise
    finally:
        open(os.path.join(qdir, "end"), "w").close()
    await asyncio.to_thread(player.wait)


def speak_sapi(chunks, qdir):
    with open(os.path.join(qdir, "lines.txt"), "w", encoding="utf-8-sig") as f:
        # one line per chunk: "voice name<TAB>text"
        for lang, s in chunks:
            f.write(SAPI_VOICES[lang] + "\t" + s + "\n")
    start_player(qdir, "sapi").wait()


def main():
    os.makedirs(HOME, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    arg = sys.argv[2] if len(sys.argv) > 2 else ""
    if cmd == "stop":
        stop()
        return
    if cmd in ("pause", "next", "back"):
        control(cmd)
        return
    if cmd in ("on", "off", "toggle", "status"):
        switch(cmd)
        if cmd == "status":
            set_speed("")
            set_voice("")
        return
    if cmd == "speed":
        set_speed(arg)
        return
    if cmd == "voice":
        set_voice(arg)
        return
    if cmd == "repeat":
        time.sleep(0.5)  # the "stop" hook starts in parallel with the same prompt: let it finish first
        try:
            with open(LAST, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            print("Nothing to repeat yet")
            return
    else:
        # "say" is an explicit request, so it works even when reading is off
        if cmd != "say" and not os.path.exists(ON):
            return
        text = clean(sys.stdin.read() if cmd == "say" else last_text(json.load(sys.stdin)))
        if not text:
            return
        with open(LAST, "w", encoding="utf-8") as f:
            f.write(text)
    if not WINDOWS and not shutil.which("ffplay"):
        sys.exit("read-aloud needs ffplay on Linux: install ffmpeg")
    stop()  # never two readings at once
    if os.getpgrp() != os.getpid():
        os.setsid()  # own process group: "speak.py stop" kills synthesis and playback together
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    qdir = tempfile.mkdtemp(prefix="queue-", dir=HOME)
    try:
        chunks = chunked(segments(text))
        try:
            if get_engine() == "piper" and not piper_ready(wait=15):
                raise RuntimeError("no Piper server")
            asyncio.run(speak_queue(chunks, qdir, get_engine()))
        except Exception as e:  # Windows voices, never Microsoft's servers when a local voice was chosen
            if not WINDOWS:
                sys.exit(f"The voice failed: {e!r}")
            for f in os.listdir(qdir):
                os.remove(os.path.join(qdir, f))
            speak_sapi(chunks, qdir)
    finally:
        shutil.rmtree(qdir, ignore_errors=True)
        try:
            with open(PIDFILE) as f:
                if f.read().strip() == str(os.getpid()):
                    os.remove(PIDFILE)
        except Exception:
            pass


if __name__ == "__main__":
    main()
