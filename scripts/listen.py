#!/usr/bin/env python3
"""Hands-free dictation for Claude Code: "hej Claude" holds the space bar down (Claude Code's own dictation),
"koniec" plus a short pause lets go, and the message sends itself (voice.autoSubmit).
Ctrl+Alt+H works like "hej Claude" and also stops the reading; while dictating it works like "koniec".

The microphone is open only while a terminal or editor window is active and nothing is being read aloud.
The wake phrase is recognised on this computer (Vosk). The process lives only as long as the Claude Code session.

Usage:
  listen.py on|off|toggle|status
  listen.py start         - SessionStart hook: starts listening in the background (when switched on)
  listen.py stop          - SessionEnd hook
  listen.py run           - listens in the foreground (for debugging)
Off by default.
"""
import json, os, shutil, signal, subprocess, sys, time

HOME = os.environ.get("READ_ALOUD_HOME") or os.path.expanduser("~/.claude/read-aloud")
HERE = os.path.dirname(os.path.abspath(__file__))
ON = os.path.join(HOME, "listen.on")
PIDFILE = os.path.join(HOME, "listen.pid")
LOG = os.path.join(HOME, "listen.log")
SPEAK_PID = os.path.join(HOME, "speak.pid")
MODEL = os.path.join(HOME, "vosk-model-small-pl-0.22")
VENV_PY = os.path.join(HOME, "venv/bin/python")

WAKE = ["hej claude", "hey claude", "hej klaudia", "hey klaudia", "hej klaudiusz"]
END = "koniec"
SILENCE_LIMIT = 60  # s of silence: a safety net when "koniec" is missed; speaking itself has no limit
RATE = 16000


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")


def running_pid():
    try:
        pid = int(open(PIDFILE).read().strip())
        os.kill(pid, 0)
        return pid
    except Exception:
        return None


def claude_pid():
    """PID of the Claude Code process that ran the hook (searched among the ancestors)."""
    pid = os.getppid()
    while pid > 1:
        try:
            argv0 = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[0].decode(errors="ignore")
            exe = os.readlink(f"/proc/{pid}/exe")
            if os.path.basename(argv0) == "claude" or "/claude/versions/" in exe:
                return pid
            pid = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
        except Exception:
            return None
    return None


def start():
    if not os.path.exists(ON) or running_pid():
        return
    owner = claude_pid() or 0
    subprocess.Popen([VENV_PY, os.path.abspath(__file__), "run", str(owner)],
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=open(LOG, "a"))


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
          + (" (running)" if running_pid() else " (not running)"))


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


def run(owner):
    import vosk
    vosk.SetLogLevel(-1)
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    model = vosk.Model(MODEL)
    wake_words = sorted({w for p in WAKE for w in p.split()})
    def recognizer(words):
        return vosk.KaldiRecognizer(model, RATE, json.dumps(words + ["[unk]"], ensure_ascii=False))

    helper, mic = Helper(), Mic()
    rec = recognizer(wake_words)
    dictating, heard, last_check, active = False, 0.0, 0.0, False
    pressed_at = 0.0  # when the shortcut was pressed; valid for 2 s, so it cannot fire later in another window
    log(f"start (claude pid {owner})")
    try:
        while True:
            now = time.time()
            if now - last_check > 0.5:
                last_check = now
                if owner and not os.path.exists(f"/proc/{owner}"):
                    log("Claude Code closed, stopping")
                    return
                hot = helper.hot()
                if hot and dictating:  # a second Ctrl+Alt+H ends dictation instead of "koniec"
                    helper.send("release"); helper.send("beep_off")
                    dictating = False
                    rec = recognizer(wake_words)
                    log("dictation ended (shortcut)")
                elif hot and helper.fg():
                    pressed_at = now
                    if os.path.exists(SPEAK_PID):  # the voice cannot do it: the microphone is closed while reading
                        subprocess.run(["python3", os.path.join(HERE, "speak.py"), "stop"])
                speaking = os.path.exists(SPEAK_PID)
                active = helper.fg() and not speaking
                if dictating and (not active or now - heard > SILENCE_LIMIT):
                    helper.send("release"); helper.send("beep_off")
                    dictating = False
                    rec = recognizer(wake_words)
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
                text = json.loads(rec.Result()).get("text", "") if rec.AcceptWaveform(data) else ""
                if text not in WAKE and any(w in text for w in WAKE):
                    log(f"rejected: {text!r}")
                by_key = now - pressed_at < 2
                if by_key or text in WAKE:
                    pressed_at = 0.0
                    log("shortcut Ctrl+Alt+H" if by_key else f"wake phrase: {text!r}")
                    helper.send("beep_on")
                    time.sleep(0.25)
                    helper.send("hold")
                    dictating, heard = True, time.time()
                    # full recognition: "na koniec dnia..." does not end it, only "...koniec" plus silence
                    rec = vosk.KaldiRecognizer(model, RATE)
            else:
                if rec.AcceptWaveform(data):  # end of a phrase (a short silence)
                    words = json.loads(rec.Result()).get("text", "").split()
                    if words:
                        heard = time.time()
                    if words and words[-1] == END:
                        helper.send("release"); helper.send("beep_off")
                        dictating = False
                        rec = recognizer(wake_words)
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
        if not os.path.exists(VENV_PY) or not os.path.isdir(MODEL):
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
    elif cmd == "start":
        start()
    elif cmd == "stop":
        stop()
    elif cmd == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 0)


if __name__ == "__main__":
    main()
