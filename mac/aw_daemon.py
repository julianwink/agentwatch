"""AgentWatch daemon: keeps the USB display updated, survives unplug/replug."""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import logging.handlers
import os
import time
from pathlib import Path
from typing import Callable

from aw_link import Link, candidate_ports
from aw_state import encode, load_sessions, pid_alive, prune, snapshot

RETRY_SECONDS = 2.0
HEARTBEAT_SECONDS = 5.0

log = logging.getLogger("agentwatch")

_cg = None


def display_asleep() -> bool:
    """Main display asleep (energy saver / lock), Mac itself still awake.
    Best effort: any failure counts as awake."""
    global _cg
    try:
        if _cg is None:
            _cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics"))
            _cg.CGMainDisplayID.restype = ctypes.c_uint32
            _cg.CGDisplayIsAsleep.argtypes = [ctypes.c_uint32]
            _cg.CGDisplayIsAsleep.restype = ctypes.c_bool
        return bool(_cg.CGDisplayIsAsleep(_cg.CGMainDisplayID()))
    except Exception:
        return False


_cf = None


def screen_locked() -> bool:
    """Login session locked (lock screen showing), display possibly still on.
    Best effort: any failure counts as unlocked."""
    global _cf
    try:
        if _cf is None:
            cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
            cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics"))
            cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
            cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
            cf.CFStringCreateWithCString.restype = ctypes.c_void_p
            cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            cf.CFDictionaryGetValue.restype = ctypes.c_void_p
            cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
            cf.CFBooleanGetValue.restype = ctypes.c_bool
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            key = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)  # UTF-8
            _cf = (cf, cg, key)
        cf, cg, key = _cf
        d = cg.CGSessionCopyCurrentDictionary()
        if not d:
            return False
        try:
            v = cf.CFDictionaryGetValue(d, key)  # key is absent while unlocked
            return bool(v and cf.CFBooleanGetValue(v))
        finally:
            cf.CFRelease(d)
    except Exception:
        return False


def aw_home() -> Path:
    return Path(os.environ.get("AGENTWATCH_HOME") or os.path.expanduser("~/.agentwatch"))


def log_path() -> Path:
    return aw_home() / "daemon.log"


def session_dir() -> Path:
    return Path(os.environ.get("AGENTWATCH_DIR")
                or os.path.expanduser("~/.agentwatch/sessions"))


def _key(snap: dict) -> bytes:
    """Encoded snapshot without the volatile `t` fields."""
    return encode({"s": [{k: v for k, v in e.items() if k != "t"}
                         for e in snap.get("s", [])], "off": snap.get("off"),
                   "lock": snap.get("lock")})


class Daemon:
    def __init__(self, dir: Path, link: Link, clock: Callable[[], float],
                 ports: Callable[[], list] = candidate_ports,
                 is_alive: Callable[[int], bool] = pid_alive,
                 asleep: Callable[[], bool] = display_asleep,
                 locked: Callable[[], bool] = screen_locked) -> None:
        self._dir = dir
        self._link = link
        self._clock = clock
        self._ports = ports
        self._is_alive = is_alive
        self._asleep = asleep
        self._was_asleep = False
        self._locked = locked
        self._was_locked = False
        self._last_try = None
        self._last_key = None
        self._last_send = 0.0

    def step(self) -> None:
        try:
            now = self._clock()
            if not self._link.connected:
                self._try_connect(now)
            if self._link.connected:
                self._update(now)
        except Exception as e:
            self._disconnect("error: %r" % (e,))

    def _try_connect(self, now: float) -> None:
        if self._last_try is not None and now - self._last_try < RETRY_SECONDS:
            return
        self._last_try = now
        for port in self._ports():
            try:
                ok = self._link.open(port)
            except Exception:
                ok = False
            if ok:
                self._last_key = None
                log.info("connected %s", port)
                return

    def _update(self, now: float) -> None:
        if not self._link.poll_alive():
            raise OSError(19, "port gone")
        sessions = prune(self._dir, load_sessions(self._dir), now, self._is_alive)
        snap = snapshot(sessions, now)
        locked = self._locked()
        if locked != self._was_locked:
            log.info("mac %s", "locked" if locked else "unlocked")
            self._was_locked = locked
        if locked:
            snap = {"s": [], "lock": 1}  # no session names or titles while locked
        asleep = self._asleep()
        if asleep != self._was_asleep:
            log.info("mac display %s", "asleep" if asleep else "awake")
            self._was_asleep = asleep
        if asleep:
            snap["off"] = 1
        key = _key(snap)
        if key != self._last_key or now - self._last_send >= HEARTBEAT_SECONDS:
            self._link.send(encode(snap))
            self._last_key = key
            self._last_send = now

    def _disconnect(self, why: str) -> None:
        try:
            was = self._link.connected
            self._link.close()
        except Exception:
            was = False
        self._last_try = None
        self._last_key = None
        if was:
            log.info("disconnected (%s)", why)

    def run(self) -> None:
        while True:
            self.step()
            time.sleep(1)


def _setup_logging() -> None:
    path = log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(str(path), maxBytes=1_000_000,
                                                 backupCount=1)
    except OSError:
        h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)


if __name__ == "__main__":
    _setup_logging()
    Daemon(session_dir(), Link(), time.time).run()
