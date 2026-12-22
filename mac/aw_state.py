"""AgentWatch: load session files, prune dead ones, build the USB snapshot."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

MAX_SESSIONS = 8
NAME_MAX = 24
DETAIL_MAX = 40
TITLE_MAX = 52  # two display lines; longer titles end in "..."
STALE_SECONDS = 12 * 3600
MAX_BYTES = 1536  # device line buffer is 2048
_RANK = {"perm": 0, "ask": 0, "done": 1, "work": 2}


_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_TS_MAX = 1e11


def _num(v) -> bool:
    # plain comparisons work for arbitrary ints and reject NaN/Infinity
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and 0 <= v <= _TS_MAX)


def _valid(d) -> bool:
    return (isinstance(d, dict)
            and isinstance(d.get("id"), str)
            and _ID_RE.fullmatch(d["id"]) is not None
            and isinstance(d.get("state"), str) and d["state"] in _RANK
            and _num(d.get("since")) and _num(d.get("updated"))
            and (d.get("pid") is None
                 or (isinstance(d["pid"], int) and not isinstance(d["pid"], bool))))


def load_sessions(dir: Path) -> list:
    """Read all <id>.json files; temp files (.tmp) and unreadable ones are skipped."""
    out = []
    try:
        paths = sorted(Path(dir).glob("*.json"))
    except OSError:
        return out
    for p in paths:
        try:
            data = json.loads(p.read_text())
            if _valid(data):
                out.append(data)
        except Exception:
            continue
    return out


def pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (ProcessLookupError, OverflowError, OSError):
        return False
    return True


def prune(dir: Path, sessions: list, now: float,
          is_alive: Callable[[int], bool]) -> list:
    """Delete files of dead PIDs and of sessions not updated for 12 h."""
    kept = []
    for s in sessions:
        pid = s.get("pid")
        stale = now - s.get("updated", 0) > STALE_SECONDS
        dead = pid is not None and not is_alive(pid)
        if stale or dead:
            try:
                (Path(dir) / ("%s.json" % s.get("id", ""))).unlink()
            except Exception:
                pass
        else:
            kept.append(s)
    return kept


_TRANSLIT = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
             "ß": "ss", "€": "EUR", "–": "-", "—": "-", "„": "\"", "“": "\"", "”": "\"", "’": "'", "…": "..."}


def _clean(text, limit: int) -> str:
    """ASCII-only (device font): umlauts transliterated, other chars -> '?',
    control characters -> space; truncated after cleaning."""
    out = []
    for c in str(text):
        if c in _TRANSLIT:
            out.append(_TRANSLIT[c])
        elif ord(c) < 32 or ord(c) == 127:
            out.append(" ")
        elif ord(c) > 126:
            out.append("?")
        else:
            out.append(c)
    return "".join(out)[:limit]


def snapshot(sessions: list, now: float) -> dict:
    ordered = sorted(sessions, key=lambda s: (_RANK.get(s.get("state"), 3),
                                              s.get("since", now)))
    entries = []
    for s in ordered[:MAX_SESSIONS]:
        e = {"n": _clean(s.get("name", ""), NAME_MAX),
             "st": s.get("state", "work")}
        d = _clean(s.get("detail", ""), DETAIL_MAX)
        if d:
            e["d"] = d
        ti = _clean(s.get("title", ""), 10 ** 4).strip()
        if len(ti) > TITLE_MAX:
            ti = ti[:TITLE_MAX - 3].rstrip() + "..."
        if ti:
            e["ti"] = ti
        e["t"] = max(0, int(now - s.get("since", now)))
        entries.append(e)
    return {"s": entries}


def encode(snap: dict) -> bytes:
    """Compact JSON line; drops trailing sessions until it fits MAX_BYTES.
    "off": 1 (Mac display asleep) and "lock": 1 (Mac locked) are passed through."""
    entries = list(snap.get("s", []))
    extra = {k: 1 for k in ("off", "lock") if snap.get(k)}
    while True:
        data = json.dumps(dict({"s": entries}, **extra), separators=(",", ":")).encode("utf-8") + b"\n"
        if len(data) <= MAX_BYTES or not entries:
            return data
        entries.pop()
