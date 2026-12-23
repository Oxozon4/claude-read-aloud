"""Recent Claude Code sessions of a project, for the spoken "slash resume". Number 1 is the newest one except the current."""
import json, os, re, time


def project_dir(cwd):
    return os.path.expanduser("~/.claude/projects/" + re.sub(r"[^a-zA-Z0-9]", "-", cwd))


def info(path):
    title, first, n = "", "", 0
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            t = e.get("type")
            if t == "custom-title":
                title = e.get("customTitle") or title
            elif t == "ai-title" and not title.startswith("!"):
                title = e.get("aiTitle") or title
            elif t == "user":
                c = (e.get("message") or {}).get("content")
                if isinstance(c, str) and not c.startswith("<"):
                    n += 1
                    first = first or c
    return title, " ".join(first.split())[:90], n


def when(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def sessions(cwd, limit=8):
    d = project_dir(cwd)
    if not os.path.isdir(d):
        return []
    files = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".jsonl")),
                   key=os.path.getmtime, reverse=True)
    out = []
    for p in files[1:]:  # skip the current session
        title, first, n = info(p)
        if n == 0:
            continue
        out.append({"n": len(out) + 1, "id": os.path.basename(p)[:-6], "when": when(os.path.getmtime(p)),
                    "title": title or first, "messages": n})
        if len(out) >= limit:
            break
    return out
