#!/usr/bin/env python3
"""Claude Code hook: records per-session state for AgentWatch.

Usage: aw_hook.py <Event>   (hook payload JSON on stdin)
Never fails: always exits 0 and prints nothing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time

DETAIL_MAX = 40
KNOWN_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                "Notification", "Stop")


def _is_permission(payload: dict) -> bool:
    ntype = payload.get("notification_type")
    if ntype is not None:
        return ntype == "permission_prompt"
    return "permission" in str(payload.get("message", "")).lower()


def tool_summary(payload: dict) -> str:
    """Short "Tool: arg" label, e.g. "Bash: npm run migrate", "Edit: main.cpp"."""
    name = str(payload.get("tool_name") or "")
    inp = payload.get("tool_input")
    inp = inp if isinstance(inp, dict) else {}
    arg = ""
    if isinstance(inp.get("command"), str):
        arg = inp["command"]
    elif isinstance(inp.get("file_path"), str):
        arg = os.path.basename(inp["file_path"])
    elif isinstance(inp.get("url"), str):
        arg = inp["url"]
    elif isinstance(inp.get("pattern"), str):
        arg = inp["pattern"]
    arg = " ".join(arg.split())
    return ("%s: %s" % (name, arg) if arg else name)[:DETAIL_MAX]


def question_text(payload: dict) -> str:
    """First question of an AskUserQuestion call."""
    inp = payload.get("tool_input")
    qs = inp.get("questions") if isinstance(inp, dict) else None
    if isinstance(qs, list) and qs and isinstance(qs[0], dict):
        q = qs[0].get("question") or qs[0].get("header") or ""
        return " ".join(str(q).split())[:DETAIL_MAX]
    return ""


TITLE_TAIL = 256 * 1024


def _tail(transcript_path):
    """Last TITLE_TAIL bytes of the transcript as text, None if unreadable."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - TITLE_TAIL))
            return f.read().decode("utf-8", "replace")
    except (OSError, TypeError, ValueError):
        return None


def read_title(transcript_path):
    """Session title as shown in the terminal tab: last "custom-title" (/rename)
    wins over last "ai-title". Only the transcript's tail is scanned; None if
    nothing is found there (caller keeps the previous title)."""
    tail = _tail(transcript_path)
    if tail is None:
        return None
    found = {}
    for line in tail.splitlines():
        if '"ai-title"' not in line and '"custom-title"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "custom-title" and isinstance(d.get("customTitle"), str):
            found["custom"] = d["customTitle"]
        elif d.get("type") == "ai-title" and isinstance(d.get("aiTitle"), str):
            found["ai"] = d["aiTitle"]
    return found.get("custom") or found.get("ai")


def last_reply(payload):
    """Text of the reply that ended the turn: from the Stop payload if Claude
    Code provides it, else the last main-thread assistant text in the
    transcript's tail. "" if none is found."""
    msg = payload.get("last_assistant_message")
    if isinstance(msg, str) and msg.strip():
        return msg
    tail = _tail(payload.get("transcript_path"))
    if tail is None:
        return ""
    for line in reversed(tail.splitlines()):
        if '"assistant"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        content = (d.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            texts = [b.get("text", "") for b in content
                     if isinstance(b, dict) and b.get("type") == "text"]
            if texts:
                return texts[-1]
    return ""


def closing_question(text):
    """The last line of a reply if it ends with a question mark (trailing
    Markdown and quotes ignored), else "". A turn that ends this way waits for
    an answer just like an AskUserQuestion call."""
    text = str(text or "").rstrip().rstrip("*_`\"')]> \t\n").rstrip()
    if not text.endswith(("?", "\uff1f")):
        return ""
    return " ".join(text.splitlines()[-1].split()).lstrip("#*_->` ")


def apply_event(event, payload, current, now, pid, title=None, reply=""):
    """Return the new session dict, or None to delete the file."""
    if event == "SessionEnd":
        return None

    if event not in KNOWN_EVENTS:
        return current

    cur = dict(current) if current else None
    if cur is None:
        cwd = str(payload.get("cwd") or "")
        cur = {
            "id": str(payload.get("session_id", "")),
            "name": os.path.basename(cwd.rstrip("/")) or "?",
            "state": "work",
            "detail": "",
            "since": now,
            "updated": now,
            "pid": None,
        }
    if event == "SessionStart" or (cur.get("pid") is None and pid is not None):
        cur["pid"] = pid

    if title:
        cur["title"] = title

    new_state = cur["state"]
    detail = cur.get("detail", "")
    if event == "PreToolUse" and payload.get("tool_name") == "AskUserQuestion":
        new_state, detail = "ask", question_text(payload)
    elif event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse"):
        new_state, detail = "work", ""
        # Remembered so a following permission prompt can name the command.
        cur["tool"] = tool_summary(payload) if event == "PreToolUse" else ""
    elif event == "Notification":
        # A pending question also raises a permission-style notification: keep "ask".
        if _is_permission(payload) and cur["state"] != "ask":
            new_state = "perm"
            # The generic message ("Claude needs your permission") repeats the label: only the tool.
            detail = cur.get("tool", "")
    elif event == "Stop":
        question = closing_question(reply)
        new_state, detail = ("ask", question[:DETAIL_MAX]) if question else ("done", "")

    if new_state != cur["state"]:
        cur["since"] = now
    cur["state"] = new_state
    cur["detail"] = detail
    cur["updated"] = now
    return cur


def find_claude_pid(start_pid, max_levels=6):
    """Best effort: any failure (ps error, timeout, garbage) yields None."""
    try:
        return _walk_to_claude(start_pid, max_levels)
    except Exception:
        return None


def _is_claude(rest):
    """rest = "<comm> <args>". Native binary: comm is claude. npm/Homebrew
    install: comm is node, args mention .../@anthropic-ai/claude-code/cli.js.
    Deliberately not a plain substring match on args (the hook's own shell
    has "agentwatch" / ".claude" in its command line)."""
    low = rest.lower()
    tokens = low.split()
    if not tokens:
        return False
    if "claude" in os.path.basename(tokens[0]):
        return True
    if "@anthropic-ai/claude-code" in low:
        return True
    return any(os.path.basename(t) == "claude" for t in tokens)


def _walk_to_claude(start_pid, max_levels):
    pid = start_pid
    for _ in range(max_levels):
        out = subprocess.run(
            ["ps", "-o", "ppid=,comm=,args=", "-p", str(pid)],
            capture_output=True, text=True, timeout=0.3).stdout.strip()
        if not out:
            return None
        ppid, _, rest = out.partition(" ")
        if _is_claude(rest):
            return pid
        pid = int(ppid)
        if pid <= 1:
            return None
    return None


def _read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main():
    try:
        event = sys.argv[1]
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        sid = payload["session_id"]
        base = os.environ.get("AGENTWATCH_DIR") or os.path.expanduser("~/.agentwatch/sessions")
        os.makedirs(base, exist_ok=True)
        path = os.path.join(base, "%s.json" % sid)
        current = _read(path)
        pid = None
        # Also backfill when missing: sessions started before install never saw SessionStart.
        if event == "SessionStart" or (current is not None and current.get("pid") is None):
            pid = find_claude_pid(os.getppid())
        title = read_title(payload.get("transcript_path"))
        reply = last_reply(payload) if event == "Stop" else ""
        new = apply_event(event, payload, current, time.time(), pid, title, reply)
        if event == "SessionEnd":
            if os.path.exists(path):
                os.remove(path)
        elif new is not None:
            fd, tmp = tempfile.mkstemp(dir=base, suffix=".tmp")
            with os.fdopen(fd, "w") as f:
                json.dump(new, f)
            os.replace(tmp, path)
    except BaseException:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
