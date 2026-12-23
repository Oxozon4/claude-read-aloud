#!/usr/bin/env python3
"""Hands-free dictation for Claude Code: "hej Claude" or "hey Claude" holds the space bar down (Claude Code's own
dictation), "koniec" or "over and out" plus a short pause lets go, and the message sends itself (voice.autoSubmit).
Ctrl+Alt+H works like "hej Claude" and also stops the reading; while dictating it works like "koniec".

The microphone is open only while a terminal or editor window is active and nothing is being read aloud
(a paused reading does not count).
The wake phrase is recognised on this computer (Vosk). One process serves all
Claude Code sessions and ends with the last of them.

With "control on" the microphone also stays open while an answer is read, for "Claude pauza / dalej / następny / cofnij /
stop / powtórz" (pause / resume / next / back / stop / repeat), and "hej Claude" pauses the reading and starts dictation.

Usage:
  listen.py on|off|toggle|status
  listen.py control on|off - spoken control of the reading
  listen.py start         - SessionStart hook: notes the session, starts listening in the background (when switched on)
  listen.py stop          - stops the process until the next session starts
  listen.py run           - listens in the foreground until Ctrl+C (for debugging)
Off by default.
"""
import contextlib, fcntl, glob, json, os, shutil, signal, subprocess, sys, time

HOME = os.environ.get("READ_ALOUD_HOME") or os.path.expanduser("~/.claude/read-aloud")
HERE = os.path.dirname(os.path.abspath(__file__))
ON = os.path.join(HOME, "listen.on")
PIDFILE = os.path.join(HOME, "listen.pid")
CONTROL_ON = os.path.join(HOME, "listen.control")
SESSIONS = os.path.join(HOME, "sessions")
LOG = os.path.join(HOME, "listen.log")
SPEAK_PID = os.path.join(HOME, "speak.pid")
# A Polish and an English model listen side by side: each knows its own words and accents.
MODELS = {"pl": os.path.join(HOME, "vosk-model-small-pl-0.22"), "en": os.path.join(HOME, "vosk-model-small-en-us-0.15")}
VENV_PY = os.path.join(HOME, "venv/bin/python")

WAKE = {"pl": ["hej claude", "hey claude", "hej klaudia", "hey klaudia", "hej klaudiusz"], "en": ["hey claude"]}
# As on the radio. Not "end": it sounds like "and", and ordinary sentences end with it.
END = {"pl": "koniec", "en": "over and out"}
SILENCE_LIMIT = 60  # s of silence: a safety net when "koniec" is missed; speaking itself has no limit
RATE = 16000


CONTROL = {
    "pl": {f"{name} {word}": cmd for name in ("claude", "klaudia") for word, cmd in {
        "pauza": "pause", "dalej": "resume", "następny": "next", "cofnij": "back", "stop": "stop", "powtórz": "repeat"}.items()},
    "en": {f"claude {word}": word for word in ("pause", "resume", "next", "back", "stop", "repeat")},
}


def heard_command(ended, control):
    """What a set of ended phrases asks for: "wake", a value of CONTROL, or None. Only a whole phrase counts."""
    for lang, text in ended.items():
        if text in WAKE[lang]:
            return "wake"
        if control and text in CONTROL[lang]:
            return CONTROL[lang][text]
    return None


def reading_state():
    """None, "reading" or "paused"."""
    if not os.path.exists(SPEAK_PID):
        return None
    return "paused" if glob.glob(os.path.join(HOME, "queue-*", "paused")) else "reading"


def control_reading(cmd):
    state = reading_state()
    speak = ["python3", os.path.join(HERE, "speak.py")]
    if cmd == "repeat":  # also when nothing is being read; it goes on by itself
        subprocess.Popen([*speak, "repeat"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif cmd == "stop":
        subprocess.run([*speak, "stop"])
    elif cmd in ("next", "back") or (cmd, state) in (("pause", "reading"), ("resume", "paused")):
        subprocess.run([*speak, "pause" if cmd == "resume" else cmd], stdout=subprocess.DEVNULL)


def is_end(lang, text):
    return f" {text}".endswith(f" {END[lang]}")


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")


def cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().decode(errors="ignore").split("\0")
    except OSError:
        return []


def running_pid():
    try:
        with open(PIDFILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    # after a WSL restart the old number may belong to another program
    return pid if any(a.endswith("listen.py") for a in cmdline(pid)) else None


def is_claude(pid):
    try:
        return os.path.basename(cmdline(pid)[0]) == "claude" or "/claude/versions/" in os.readlink(f"/proc/{pid}/exe")
    except (OSError, IndexError):
        return False


def claude_pid():
    """PID of the Claude Code process that ran the hook (searched among the ancestors)."""
    pid = os.getppid()
    while pid > 1:
        if is_claude(pid):
            return pid
        try:
            with open(f"/proc/{pid}/stat") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except OSError:
            return None
    return None


def sessions():
    """PIDs of the open Claude Code sessions: one file each, those of closed sessions are removed here."""
    alive = []
    for name in os.listdir(SESSIONS):
        if is_claude(name):
            alive.append(name)
        else:
            try:
                os.remove(os.path.join(SESSIONS, name))
            except OSError:
                pass
    return alive


@contextlib.contextmanager
def lock():
    """A session that starts and a listener that ends must not decide at the same moment."""
    with open(os.path.join(HOME, "listen.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def start():
    os.makedirs(SESSIONS, exist_ok=True)
    with lock():
        owner = claude_pid()
        if owner:  # also when listening is off: "on" in another session must know about this one
            open(os.path.join(SESSIONS, str(owner)), "w").close()
        if not os.path.exists(ON) or running_pid() or not sessions():
            return
        with open(LOG, "a") as err:
            p = subprocess.Popen([VENV_PY, os.path.abspath(__file__), "run", "sessions"], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
        with open(PIDFILE, "w") as f:
            f.write(str(p.pid))


def last_session_closed():
    with lock():
        if sessions():
            return False
        os.remove(PIDFILE)
        return True


def stop():
    pid = running_pid()
    if pid:
        try:
            os.killpg(pid, signal.SIGTERM)
        except Exception:
            os.kill(pid, signal.SIGTERM)
    try:
        os.remove(PIDFILE)
    except Exception:
        pass


def status():
    print('Listening for "hej Claude": ' + ("ON" if os.path.exists(ON) else "OFF")
          + (" (running)" if running_pid() else " (starts with the next Claude Code session)" if os.path.exists(ON) else ""))


class Helper:
    def __init__(self):
        ps1 = subprocess.check_output(["wslpath", "-w", os.path.join(HERE, "listen-helper.ps1")], text=True).strip()
        self.p = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.p.stdout.readline()  # "ready"

    def send(self, cmd):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def fg(self):
        self.send("fg")
        return self.p.stdout.readline().strip() == "1"

    def hot(self):
        self.send("hot")
        return self.p.stdout.readline().strip() == "1"


class Mic:
    def __init__(self):
        self.p = None

    def open(self):
        if not self.p:
            self.p = subprocess.Popen(["rec", "-q", "-t", "raw", "-c1", "-r", str(RATE), "-b16", "-e", "signed", "-"],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            os.set_blocking(self.p.stdout.fileno(), False)

    def close(self):
        if self.p:
            self.p.kill()
            self.p.wait()
            self.p = None

    def read(self):
        try:
            return self.p.stdout.read(8000) or b""  # up to 0.25 s of sound
        except Exception:
            return b""


def run(with_sessions):
    import vosk
    vosk.SetLogLevel(-1)
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    models = {lang: vosk.Model(path) for lang, path in MODELS.items()}

    def wake_recognizers():
        return {lang: vosk.KaldiRecognizer(m, RATE, json.dumps(
                    sorted({w for p in [*WAKE[lang], *(CONTROL[lang] if control else [])] for w in p.split()}) + ["[unk]"],
                    ensure_ascii=False))
                for lang, m in models.items()}

    def phrases(data):
        """Phrases that ended (a short silence) in this piece of sound, per language."""
        return {lang: json.loads(r.Result()).get("text", "") for lang, r in recs.items() if r.AcceptWaveform(data)}

    helper, mic = Helper(), Mic()
    control = os.path.exists(CONTROL_ON)
    recs = wake_recognizers()
    dictating, heard, last_check, active = False, 0.0, 0.0, False
    last_cmd, last_cmd_at = "", 0.0
    pressed_at = 0.0  # when the shortcut was pressed; valid for 2 s, so it cannot fire later in another window
    log("start")
    try:
        while True:
            now = time.time()
            if now - last_check > 0.5:
                last_check = now
                if with_sessions and last_session_closed():
                    log("last Claude Code session closed, stopping")
                    return
                hot = helper.hot()
                if hot and dictating:  # a second Ctrl+Alt+H ends dictation instead of "koniec"
                    helper.send("release"); helper.send("beep_off")
                    dictating = False
                    recs = wake_recognizers()
                    log("dictation ended (shortcut)")
                elif hot and helper.fg():
                    pressed_at = now
                    if os.path.exists(SPEAK_PID):  # the voice cannot do it: the microphone is closed while reading
                        subprocess.run(["python3", os.path.join(HERE, "speak.py"), "stop"])
                state = reading_state()
                if os.path.exists(CONTROL_ON) != control and not dictating:
                    control = not control
                    recs = wake_recognizers()
                in_front = helper.fg()
                active = in_front and (control or state != "reading")
                if dictating and (not in_front or state == "reading" or now - heard > SILENCE_LIMIT):
                    helper.send("release"); helper.send("beep_off")
                    dictating = False
                    recs = wake_recognizers()
                    log("dictation cut off (window change, reading or silence)")
                if active:
                    mic.open()
                else:
                    mic.close()
            if not mic.p:
                time.sleep(0.1)
                continue
            data = mic.read()
            if not data:
                time.sleep(0.05)
                continue
            if not dictating:
                # The grammar knows only the wake words, so it turns any loud sentence into "hej hey klaudia...".
                # So the wake phrase must be the whole phrase between two pauses, not a part of running speech.
                ended = phrases(data)
                cmd = heard_command(ended, control)
                if cmd == last_cmd and now - last_cmd_at < 1:
                    continue  # both models hear "Claude stop", one a moment later: that is not a second command
                if not cmd:
                    for lang, t in ended.items():
                        if any(w in t for w in (*WAKE[lang], *(CONTROL[lang] if control else ()))):
                            log(f"rejected: {t!r}")
                elif cmd != "wake":
                    log(f"command: {cmd} ({reading_state()})")
                    control_reading(cmd)
                    recs = wake_recognizers()
                    last_cmd, last_cmd_at = cmd, time.time()
                    continue
                by_key = now - pressed_at < 2
                if by_key or cmd:
                    if reading_state() == "reading":  # with control on: the reading waits while you dictate
                        control_reading("pause")
                        for _ in range(20):
                            if reading_state() != "reading":
                                break
                            time.sleep(0.05)
                    pressed_at = 0.0
                    log("shortcut Ctrl+Alt+H" if by_key else f"wake phrase: {[t for t in ended.values() if t]}")
                    helper.send("beep_on")
                    time.sleep(0.25)
                    helper.send("hold")
                    dictating, heard = True, time.time()
                    # full recognition: "na koniec dnia..." does not end it, only "...koniec" plus silence
                    recs = {lang: vosk.KaldiRecognizer(m, RATE) for lang, m in models.items()}
            else:
                ended = phrases(data)
                if any(ended.values()):
                    heard = time.time()
                if any(is_end(lang, t) for lang, t in ended.items()):
                    helper.send("release"); helper.send("beep_off")
                    dictating = False
                    recs = wake_recognizers()
                    log("dictation ended")
    finally:
        try:
            helper.send("release")
        except Exception:
            pass
        mic.close()
        try:
            if open(PIDFILE).read().strip() == str(os.getpid()):
                os.remove(PIDFILE)
        except Exception:
            pass


def main():
    os.makedirs(HOME, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd in ("on", "toggle") and not shutil.which("powershell.exe"):
        sys.exit('"hej Claude" works only on WSL2. Here use Claude Code\'s own dictation: /voice tap')
    if cmd == "on":
        if not os.path.exists(VENV_PY) or not all(map(os.path.isdir, MODELS.values())):
            sys.exit("Run setup.sh first")
        open(ON, "w").close()
        start()
        status()
    elif cmd == "off":
        if os.path.exists(ON):
            os.remove(ON)
        stop()
        status()
    elif cmd == "toggle":
        main_cmd = "off" if os.path.exists(ON) else "on"
        sys.argv[1:] = [main_cmd]
        main()
    elif cmd == "status":
        status()
    elif cmd == "control":
        if sys.argv[2:] == ["on"]:
            open(CONTROL_ON, "w").close()
        elif sys.argv[2:] == ["off"] and os.path.exists(CONTROL_ON):
            os.remove(CONTROL_ON)
        print("Spoken control while reading: " + ("ON" if os.path.exists(CONTROL_ON) else "OFF"))
    elif cmd == "start":
        start()
    elif cmd == "stop":
        stop()
    elif cmd == "run":
        run(sys.argv[2:] == ["sessions"])


if __name__ == "__main__":
    main()
