#!/usr/bin/env python3
"""Reads Claude's last answer aloud (Stop hook), streamed: the first sentence plays while
the rest is still being synthesised. Engines: Piper (local, default), edge-tts (Microsoft
neural voices, needs internet), and Windows voices when both fail.
Playback runs in speak-player.ps1, which stops as soon as a key is pressed in the terminal.

Usage:
  speak.py          - Stop hook: JSON on stdin, reads the answer (only when switched on)
  speak.py stop     - stops the current reading (UserPromptSubmit hook)
  speak.py repeat   - reads the last answer again
  speak.py say      - reads the text on stdin, even when reading is off
  speak.py on|off|toggle|status
  speak.py speed [1.2]           - shows or sets the speed (0.5-2.0)
  speak.py engine [piper|edge]   - shows or sets the engine
Off by default. State lives in ~/.claude/read-aloud (override with READ_ALOUD_HOME).
"""
import asyncio, glob, json, os, re, shutil, signal, subprocess, sys, tempfile, time, urllib.request

HOME = os.environ.get("READ_ALOUD_HOME") or os.path.expanduser("~/.claude/read-aloud")
HERE = os.path.dirname(os.path.abspath(__file__))
ON = os.path.join(HOME, "on")
PIDFILE = os.path.join(HOME, "speak.pid")
LAST = os.path.join(HOME, "last.txt")
RATEFILE = os.path.join(HOME, "rate")
ENGINEFILE = os.path.join(HOME, "engine")
VENV = os.path.join(HOME, "venv")  # setup.sh installs piper-tts and edge-tts here
DEFAULT_RATE = 1.2  # 1.0 = normal speed

# Piper voices (offline). Loading a model takes about 2 s, so a piper.http_server started in the
# background on the first reading keeps it in memory. Any voice from
# huggingface.co/rhasspy/piper-voices works: download it with setup.sh and put its name here.
PIPER_DIR = os.path.join(HOME, "voices")
PIPER_VOICES = {"en": "en_US-ryan-medium", "pl": "pl_PL-gosia-medium"}
PIPER_PORT = 59125
PIPER_URL = f"http://127.0.0.1:{PIPER_PORT}/"
# Microsoft neural voices (edge-tts, free, needs internet). List: edge-tts --list-voices
EDGE_VOICES = {"en": "en-US-AndrewNeural", "pl": "pl-PL-MarekNeural"}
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
            os.killpg(int(f.read().strip()), signal.SIGTERM)
    except Exception:
        pass
    try:
        os.remove(PIDFILE)
    except Exception:
        pass
    for d in glob.glob(os.path.join(HOME, "queue-*")):
        shutil.rmtree(d, ignore_errors=True)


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


def get_engine():
    try:
        return open(ENGINEFILE).read().strip() or "piper"
    except Exception:
        return "piper"


def set_engine(arg):
    if arg in ("piper", "edge"):
        with open(ENGINEFILE, "w") as f:
            f.write(arg)
    elif arg:
        print("Engine: piper or edge")
        return
    print(f"Engine: {get_engine()}")


def piper_ready():
    """True when the Piper server answers; otherwise starts it in the background (ready in ~3 s)."""
    try:
        urllib.request.urlopen(PIPER_URL + "info", timeout=0.5).close()
        return True
    except Exception:
        python = os.path.join(VENV, "bin/python")
        if not os.path.exists(python):
            return False
        if subprocess.run(["pgrep", "-f", "piper.http_server"], capture_output=True).returncode == 0:
            return False  # already starting (loading the model)
        subprocess.Popen(
            [python, "-m", "piper.http_server",
             "--host", "127.0.0.1", "--port", str(PIPER_PORT), "-m", PIPER_VOICES["en"]],
            cwd=PIPER_DIR,  # the server looks for voices here
            start_new_session=True,  # own process group: "speak.py stop" does not kill it
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return False


def piper_save(lang, text, path, timeout=15):
    body = json.dumps({"text": text, "voice": PIPER_VOICES[lang], "length_scale": 1 / get_rate()})
    req = urllib.request.Request(PIPER_URL + "synthesize", body.encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(path, "wb") as f:
        f.write(r.read())


def winpath(path):
    return subprocess.check_output(["wslpath", "-w", path], text=True).strip()


def start_player(qdir, mode):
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
                await asyncio.to_thread(piper_save, lang, text, tmp)
            else:
                await edge_tts.Communicate(text, EDGE_VOICES[lang], rate=f"{round((get_rate() - 1) * 100):+d}%").save(tmp)
            os.rename(tmp, os.path.join(qdir, f"{i:03d}.{ext}"))

    # the first chunk before the player starts: a broken engine fails right away and the next one takes over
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
    if cmd in ("on", "off", "toggle", "status"):
        switch(cmd)
        if cmd == "status":
            set_speed("")
            set_engine("")
        return
    if cmd == "speed":
        set_speed(arg)
        return
    if cmd == "engine":
        set_engine(arg)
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
    if not shutil.which("powershell.exe"):
        print("read-aloud plays audio through Windows and needs WSL2", file=sys.stderr)
        return
    stop()  # never two readings at once
    os.setsid()  # own process group: "speak.py stop" kills synthesis and playback together
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    qdir = tempfile.mkdtemp(prefix="queue-", dir=HOME)
    try:
        chunks = chunked(segments(text))
        # Piper server still starting? edge-tts reads this answer
        engines = ["piper", "edge"] if get_engine() == "piper" and piper_ready() else ["edge"]
        for engine in engines:
            try:
                asyncio.run(speak_queue(chunks, qdir, engine))
                break
            except Exception:
                for f in os.listdir(qdir):  # an empty queue for the next engine
                    os.remove(os.path.join(qdir, f))
        else:
            speak_sapi(chunks, qdir)  # no engine worked: Windows voices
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
