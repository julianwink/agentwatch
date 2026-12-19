"""AgentWatch: serial link to the ESP32-S3 board (macOS, stdlib only)."""
from __future__ import annotations

import fcntl
import glob
import os
import logging
import select
import struct
import termios
import time

# macOS <sys/ttycom.h>: TIOCMBIC = _IOW('t', 107, int) = 0x8004746b,
# TIOCM_DTR = 0002, TIOCM_RTS = 0004 (verified against the SDK header).
TIOCMBIC = getattr(termios, "TIOCMBIC", 0x8004746B)
TIOCM_DTR = 0x002
TIOCM_RTS = 0x004

HANDSHAKE_TIMEOUT = 1.5
WRITE_TIMEOUT = 1.0
HELLO = b'"hello":"agentwatch"'
log = logging.getLogger("agentwatch")


def candidate_ports() -> list:
    return sorted(glob.glob("/dev/cu.usbmodem*"))


class Link:
    def __init__(self) -> None:
        self._fd = None
        self._path = None

    @property
    def connected(self) -> bool:
        return self._fd is not None

    def open(self, path: str) -> bool:
        """Open the port and handshake. On failure nothing stays open."""
        self.close()
        fd = None
        try:
            fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            self._configure(fd)
            if self._handshake(fd):
                self._fd = fd
                self._path = path
                return True
        except Exception:
            pass
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        return False

    @staticmethod
    def _configure(fd: int) -> None:
        attrs = termios.tcgetattr(fd)
        attrs[0] = 0                                   # iflag
        attrs[1] = 0                                   # oflag
        attrs[2] = (attrs[2] & ~(termios.CSIZE | termios.PARENB | termios.HUPCL
                                 | termios.CSTOPB)) | termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0                                   # lflag
        attrs[4] = termios.B115200
        attrs[5] = termios.B115200
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        try:
            # TIOCMBIC takes a pointer to an int, not an int by value
            fcntl.ioctl(fd, TIOCMBIC, struct.pack("i", TIOCM_DTR | TIOCM_RTS))
        except OSError as e:
            log.warning("could not clear DTR/RTS: %r", e)
        try:
            termios.tcflush(fd, termios.TCIOFLUSH)
        except termios.error:
            pass

    @staticmethod
    def _handshake(fd: int) -> bool:
        deadline = time.monotonic() + HANDSHAKE_TIMEOUT
        os.write(fd, b"\n?\n")  # leading \n flushes a partial line left on the board
        buf = b""
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            r, _, _ = select.select([fd], [], [], remaining)
            if not r:
                continue
            try:
                chunk = os.read(fd, 256)
            except BlockingIOError:
                continue
            if not chunk:
                return False
            buf += chunk
            for line in buf.split(b"\n")[:-1]:
                if HELLO in line:
                    return True
            buf = buf[-512:]

    def poll_alive(self) -> bool:
        """Drain pending device output; False if the port vanished or errors."""
        fd = self._fd
        if fd is None:
            return False
        try:
            if not os.path.exists(self._path):
                return False
            for _ in range(64):
                r, _, _ = select.select([fd], [], [], 0)
                if not r:
                    break
                if not os.read(fd, 4096):
                    return False  # EOF: device hung up, path still present
        except BlockingIOError:
            pass
        except (OSError, ValueError):
            return False
        return True

    def send(self, line: bytes) -> None:
        if self._fd is None:
            raise OSError(9, "link not open")
        deadline = time.monotonic() + WRITE_TIMEOUT
        view = memoryview(line)
        while len(view):
            try:
                n = os.write(self._fd, view)
            except BlockingIOError:
                n = 0
            if n:
                view = view[n:]
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OSError(110, "write timeout")
            select.select([], [self._fd], [], remaining)

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
