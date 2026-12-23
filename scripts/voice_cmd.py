#!/usr/bin/env python3
"""UserPromptSubmit hook: spoken commands.

A message that starts with "slash" / "ukośnik" / "komenda" / "polecenie" plus a command name:
  - read ...    -> runs speak.py right away, the message never reaches Claude
  - repeat      -> reads the last answer again, also without Claude (typed /read-aloud:repeat too)
  - listen ...  -> runs listen.py
  - resume      -> lists earlier sessions; "slash resume 2" puts the command in the clipboard
  - a skill     -> asks Claude to run that skill (personal and project skills)
  - a built-in  -> blocks and says it has to be typed
Everything else passes. While reading is on, Claude is also asked to write the answer for the ear (FOR_THE_EAR).
"""
import json, os, re, shutil, subprocess, sys

TRIGGER = r"(?:slash|slesz|slasz|ukośnik|komenda|polecenie)"
BUILTIN = {"clear", "compact", "model", "config", "hooks", "help", "exit", "quit", "resume",
           "cost", "memory", "permissions", "init", "status", "login", "logout", "doctor", "fast"}
HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("READ_ALOUD_HOME") or os.path.expanduser("~/.claude/read-aloud")
SPEAK = [sys.executable, os.path.join(HERE, "speak.py")]
LISTEN = [sys.executable, os.path.join(HERE, "listen.py")]


ON = os.path.join(HOME, "on")
FOR_THE_EAR = (
    "The read-aloud plugin will read your final answer to the user aloud, so write it for the ear. Start with the "
    "conclusion in one or two sentences, so they can decide whether to keep listening. Then keep it short, in plain "
    "full sentences, the most important first. Avoid tables, long lists, paths and symbols. Code blocks are not read "
    "out: when the user needs one, say in a sentence what it does. This is only about the form of the answer: do the "
    "work as thoroughly as usual, and never drop a warning or a failure to be brief. The user's own instructions on "
    "format and length come first, and so does a table or a list they ask for. A closing \"koniec\" or \"over and out\" in "
    "their message only ended the dictation."
)


def skill_dirs(cwd):
    dirs = [os.path.expanduser("~/.claude/skills")]
    d = cwd or os.getcwd()
    while True:
        dirs.append(os.path.join(d, ".claude", "skills"))
        if d == os.path.dirname(d):
            return dirs
        d = os.path.dirname(d)


def read_args(rest):
    """Turns spoken /read arguments into speak.py arguments; None = not recognised."""
    if rest == "":
        return ["toggle"]
    if re.fullmatch(r"(on|włącz|wlacz|włączone)", rest):
        return ["on"]
    if re.fullmatch(r"(off|of|wyłącz|wylacz|wyłączone)", rest):
        return ["off"]
    if re.fullmatch(r"(status|stan)", rest):
        return ["status"]
    m = re.fullmatch(r"(?:speed|spid|spit|szybkość|szybkosc|tempo|prędkość)\s*(?:na\s+)?([\d.,]*)\s*(?:x|razy)?", rest)
    if m:
        return ["speed", m.group(1).replace(",", ".").rstrip(".")]
    return None


NUM_WORDS = {"jeden": 1, "jedynka": 1, "pierwsza": 1, "pierwszą": 1, "dwa": 2, "dwójka": 2, "druga": 2, "drugą": 2,
             "trzy": 3, "trójka": 3, "trzecia": 3, "trzecią": 3, "cztery": 4, "czwórka": 4, "czwarta": 4, "czwartą": 4,
             "pięć": 5, "piątka": 5, "piąta": 5, "piątą": 5, "sześć": 6, "szósta": 6, "szóstą": 6,
             "siedem": 7, "siódma": 7, "siódmą": 7, "osiem": 8, "ósma": 8, "ósmą": 8}


def resume(rest, cwd):
    from sessions import sessions
    lst = sessions(cwd, 8)
    if not lst:
        out({"decision": "block", "reason": "🎙️ No earlier sessions in this project."})
    if rest == "":
        listing = "\n".join(f"{x['n']}. {x['title']} ({x['when']}, messages: {x['messages']})" for x in lst)
        out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
            "The user said \"slash resume\": they want to hear the list of earlier sessions. Read it briefly, in the "
            "language you two have been using, with numbers and without ids (the answer is read aloud), and ask which "
            "one to pick; they can say \"slash resume 2\". Do not run any tools.\n" + listing)}})
    w = rest.split()[0]
    n = 1 if w in ("last", "latest", "ostatnia", "ostatnią", "ostatnio") else NUM_WORDS.get(w)
    if n is None and w.isdigit():
        n = int(w)
    if n is None:
        return
    if not 1 <= n <= len(lst):
        out({"decision": "block", "reason": f'🎙️ There is no session {n}, only {len(lst)}. Say "slash resume" to hear the list.'})
    x = lst[n - 1]
    cmd = f"/resume {x['id']}"
    clip = shutil.which("clip.exe")
    if clip:
        subprocess.run([clip], input=cmd.encode("utf-16le"), check=False)
    out({"decision": "block", "reason": (
        f"🎙️ Session {n}: {x['title']} ({x['when']}).\n"
        + ("The command is in the clipboard, paste it with Ctrl+V and Enter:  " if clip else "Type:  ") + cmd)})


def out(obj):
    extra = obj.get("hookSpecificOutput")
    if extra and os.path.exists(ON):
        extra["additionalContext"] = (extra["additionalContext"] + "\n\n" + FOR_THE_EAR).strip()
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def repeat():
    if not os.path.exists(os.path.join(HOME, "last.txt")):
        out({"decision": "block", "reason": "🎙️ /repeat → Nothing to repeat yet."})
    # in the background without our stdout: reading takes longer than the hook timeout
    subprocess.Popen([*SPEAK, "repeat"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out({"decision": "block", "reason": "🎙️ /repeat → Reading the last answer again."})


def command(data):
    text = data.get("prompt", "").strip()
    if len(text) > 120:
        return
    t = text.lower()
    t = re.sub(r"\bspacj[aię]\b", " ", t)       # some people say "spacja" (space)
    t = re.sub(r"[\s.,!?…]+(koniec|over and out)[\s.,!?…]*$", "", t)  # the words that ended the dictation
    t = re.sub(r"[!?…]+$|\.$", "", t).strip()   # full stop added by dictation
    t = re.sub(r"\s+", " ", t)
    if t in ("/repeat", "/read-aloud:repeat"):
        repeat()
    m = re.match(TRIGGER + r"\s*[,:]?\s*/?([a-ząćęłńóśźż][\w-]*)\s*(.*)$", t)
    if not m:
        return
    name, rest = m.group(1), m.group(2).strip()
    name = {"rid": "read", "czytaj": "read"}.get(name, name)

    if name == "read":
        args = read_args(rest)
        if args is None:
            return  # not recognised: let Claude see it as a normal message
        res = subprocess.run([*SPEAK, *args], capture_output=True, text=True).stdout.strip()
        out({"decision": "block", "reason": f"🎙️ /read {' '.join(args)} → {res}"})

    if name in ("repeat", "ripit", "rypit", "powtórz", "powtorz"):
        if rest:
            return  # an ordinary sentence, not a command
        repeat()

    if name in ("listen", "lisen", "słuchaj", "nasłuch"):
        args = read_args(rest)
        if args is None or args[0] not in ("on", "off", "toggle", "status"):
            return
        r = subprocess.run([*LISTEN, *args], capture_output=True, text=True)
        res = (r.stdout or r.stderr).strip()
        out({"decision": "block", "reason": f"🎙️ /listen {args[0]} → {res}"})

    if name in ("resume", "rezium", "rizjum", "wznów"):
        resume(rest, data.get("cwd") or os.getcwd())

    if name in BUILTIN:
        out({"decision": "block",
             "reason": f"🎙️ /{name} is a built-in command and cannot be run by voice, type it instead."})

    if any(os.path.isfile(os.path.join(d, name, "SKILL.md")) for d in skill_dirs(data.get("cwd"))):
        out({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                f"The user gave the voice command /{name}"
                + (f" with the arguments: {rest}" if rest else "")
                + f". Run the skill \"{name}\" with the Skill tool (turn spoken numbers into digits, "
                "e.g. 'zero trzy' -> 03), as if they had typed the command. If this is clearly a question ABOUT the "
                "command rather than a call of it, answer normally."
            )}})


def main():
    command(json.load(sys.stdin))  # a recognised command answers and exits
    if os.path.exists(ON):
        out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ""}})


if __name__ == "__main__":
    main()
