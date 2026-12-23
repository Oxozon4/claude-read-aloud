#!/usr/bin/env python3
"""Voice panel in the browser: listen to samples, pick the voice (speak.VOICE_LIST), Piper's English voice
(speak.PIPER_EN_LIST) and the speed.

Usage:  speak-panel.py   -> starts the server in the background (if needed) and opens http://localhost:59136
Writes the same files as /read-aloud:read. The server stops after 15 idle minutes; it then restarts the Piper
server too, so the voices you only sampled do not stay in memory (about 100 MB each).
Page: speak-panel.html.
"""
import json, os, subprocess, sys, tempfile, threading, time, urllib.request, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import speak

PORT = 59136
URL = f"http://localhost:{PORT}/"
ORIGINS = (None, f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}")
IDLE = 15 * 60
# short sentences on purpose: multilingual voices get the language wrong on them, and the sample should show it
SAMPLE = {"pl": "Cześć! Gotowe. Zmiany są już na gałęzi main, a wszystkie testy przechodzą. Dobra, sprawdzę to jutro.",
          "en": "Hi! Done. The changes are on the main branch and all the tests pass. I'll check the rest tomorrow."}
LISTS = {"pl": speak.VOICE_LIST, "en": speak.PIPER_EN_LIST}
cache = {}  # (language, voice, speed) -> (sound, type): the second listen starts at once
heard_piper = set()  # Piper models sampled in the panel
last = time.time()


def sample(lang, vid):
    key = (lang, vid, speak.get_rate())
    if key not in cache:
        engine, name = ("piper", speak.PIPER_EN_LIST[vid][0]) if lang == "en" else speak.VOICE_LIST[vid][:2]
        piper = engine == "piper"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sample")
            if piper:
                speak.ensure_voice(name)
                if not speak.piper_ready(wait=15):
                    raise RuntimeError("the Piper server did not start, run setup.sh")
                speak.piper_save(SAMPLE[lang], path, name, timeout=60)
                heard_piper.add(name)
            else:
                subprocess.run([os.path.join(speak.VENV, "bin/edge-tts"), "--voice", name,
                                f"--rate={speak.edge_rate()}", "--text", SAMPLE[lang], "--write-media", path],
                               check=True, capture_output=True, timeout=30)
            cache[key] = (open(path, "rb").read(), "audio/wav" if piper else "audio/mpeg")
    return cache[key]


def warm():
    """A Microsoft sample takes 5-7 s, so all of them are made up front, before you click."""
    with ThreadPoolExecutor(9) as pool:  # errors (no internet) stay in the futures; a click tries again
        for vid, voice in speak.VOICE_LIST.items():
            if voice[0] == "edge":
                pool.submit(sample, "pl", vid)


def state():
    return {"current": speak.get_voice(), "current_en": speak.get_voice_en(), "rate": speak.get_rate(),
            "on": os.path.exists(speak.ON),
            "voices": [{"id": k, "engine": e, "name": n, "desc": d, "multi": pl == en}
                       for k, (e, pl, en, n, d) in speak.VOICE_LIST.items()],
            "voices_en": [{"id": k, "engine": "piper", "name": n, "desc": d} for k, (m, n, d) in speak.PIPER_EN_LIST.items()]}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        global last
        last = time.time()
        if self.path == "/":
            with open(os.path.join(speak.HERE, "speak-panel.html"), "rb") as f:
                self.reply(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.reply(200, json.dumps(state()).encode())
        elif (p := self.path.split("/"))[1:3] == ["api", "sample"] and len(p) == 5 and p[4] in LISTS.get(p[3], ()):
            try:
                self.reply(200, *sample(p[3], p[4]))
            except Exception as e:
                self.reply(502, f"Could not make the sample: {e}".encode(), "text/plain; charset=utf-8")
        else:
            self.reply(404, b"", "text/plain")

    def do_POST(self):
        global last
        last = time.time()
        p = self.path.split("/")
        if self.headers.get("Origin") not in ORIGINS:  # other pages in the browser cannot change the settings
            self.reply(403, b"", "text/plain")
        elif p[1:3] == ["api", "voice"] and len(p) == 5 and p[4] in LISTS.get(p[3], ()):
            try:
                speak.set_voice(p[4])  # downloads a Piper voice that is not here yet
                self.reply(200, json.dumps(state()).encode())
            except SystemExit as e:
                self.reply(502, str(e).encode(), "text/plain; charset=utf-8")
        elif p[1:3] == ["api", "rate"] and len(p) == 4:
            speak.set_speed(p[3])  # checks the number and clamps it to 0.5-2; its message goes to /dev/null
            threading.Thread(target=warm, daemon=True).start()  # Microsoft samples at the new speed
            self.reply(200, json.dumps(state()).encode())
        else:
            self.reply(404, b"", "text/plain")

    def log_message(self, *args):
        pass


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)

    def watchdog():
        while time.time() - last < IDLE:
            time.sleep(30)
        server.shutdown()

    threading.Thread(target=watchdog, daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    server.serve_forever()
    in_use = {speak.model("pl"), speak.model("en")} if speak.get_engine() == "piper" else set()
    if heard_piper - in_use:  # sampled voices are still loaded: restart with the chosen one only
        subprocess.run(["pkill", "-f", speak.PIPER_SERVER])
        time.sleep(2)
        if speak.get_engine() == "piper":
            speak.piper_ready()


def running():
    try:
        urllib.request.urlopen(URL + "api/state", timeout=1).close()
        return True
    except Exception:
        return False


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()
        sys.exit()
    if not running():
        subprocess.Popen([sys.executable, os.path.realpath(__file__), "serve"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if running():
                break
            time.sleep(0.1)
        else:
            sys.exit("The voice panel did not start")
    if not speak.WINDOWS:
        webbrowser.open(URL)
    else:
        subprocess.run(["explorer.exe", URL])  # the default Windows browser (explorer.exe always returns 1)
    print("Voice panel: " + URL)
