from __future__ import annotations

import fcntl
import os
import struct
import sys
import termios
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import aw_link as bl  # noqa: E402


class PtyDevice:
    """Fake device on a pty: master side answers '?' with `replies`."""

    def __init__(self, replies):
        self.master, self.slave = os.openpty()
        self.path = os.ttyname(self.slave)
        self.received = b""
        self._stop = False
        self._replies = replies
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        import select
        while not self._stop:
            r, _, _ = select.select([self.master], [], [], 0.05)
            if not r:
                continue
            try:
                data = os.read(self.master, 1024)
            except OSError:
                return
            self.received += data
            if b"\n?\n" in data:
                for rep in self._replies:
                    os.write(self.master, rep)

    def close(self):
        self._stop = True
        self.t.join(1)
        os.close(self.master)
        os.close(self.slave)


class LinkTest(unittest.TestCase):
    def test_constants_match_macos_headers(self):
        self.assertEqual(bl.TIOCMBIC, 0x8004746B)
        self.assertEqual(bl.TIOCM_DTR | bl.TIOCM_RTS, 0x006)

    def test_handshake_success_with_boot_noise_first(self):
        dev = PtyDevice([b"ets boot noise\r\n", b'{"hello":"agentwatch","v":1}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertTrue(link.open(dev.path))
        self.assertTrue(link.connected)
        link.send(b'{"s":[]}\n')
        time.sleep(0.2)
        self.assertIn(b'{"s":[]}\n', dev.received)

    def test_failed_handshake_closes_fd(self):
        dev = PtyDevice([b"garbage\n"])
        self.addCleanup(dev.close)
        opened = []
        real_open = os.open

        def spy(*a, **k):
            fd = real_open(*a, **k)
            opened.append(fd)
            return fd

        link = bl.Link()
        with mock.patch.object(bl.os, "open", spy):
            t0 = time.time()
            self.assertFalse(link.open(dev.path))
            self.assertLess(time.time() - t0, 3)
        self.assertFalse(link.connected)
        self.assertEqual(len(opened), 1)
        with self.assertRaises(OSError):
            os.fstat(opened[0])

    def test_open_nonexistent_returns_false(self):
        link = bl.Link()
        self.assertFalse(link.open("/dev/cu.usbmodem-does-not-exist"))
        self.assertFalse(link.connected)

    def test_send_when_closed_raises_oserror(self):
        with self.assertRaises(OSError):
            bl.Link().send(b"x\n")

    def test_open_clears_dtr_rts(self):
        dev = PtyDevice([b'{"hello":"agentwatch","v":1}\n'])
        self.addCleanup(dev.close)
        calls = []
        real = fcntl.ioctl

        def spy(fd, req, *a):
            calls.append((req, a))
            return real(fd, req, *a)

        link = bl.Link()
        self.addCleanup(link.close)
        with mock.patch.object(bl.fcntl, "ioctl", spy):
            link.open(dev.path)
        self.assertTrue(any(req == bl.TIOCMBIC and a and a[0] == struct.pack("i", bl.TIOCM_DTR | bl.TIOCM_RTS)
                            for req, a in calls), calls)

    def test_open_clears_hupcl(self):
        dev = PtyDevice([b'{"hello":"agentwatch","v":1}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertTrue(link.open(dev.path))
        attrs = termios.tcgetattr(link._fd)
        self.assertEqual(attrs[2] & termios.HUPCL, 0)

    def test_send_after_peer_gone_raises(self):
        dev = PtyDevice([b'{"hello":"agentwatch"}\n'])
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertTrue(link.open(dev.path))
        with mock.patch.object(bl.os, "write", side_effect=OSError(5, "io")):
            with self.assertRaises(OSError):
                link.send(b"x\n")
        dev.close()

    def test_ioctl_failure_logged_but_open_succeeds(self):
        dev = PtyDevice([b'{"hello":"agentwatch"}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        real = fcntl.ioctl

        def bad(fd, req, *a):
            if req == bl.TIOCMBIC:
                raise OSError(14, "Bad address")
            return real(fd, req, *a)

        with mock.patch.object(bl.fcntl, "ioctl", bad):
            with self.assertLogs("agentwatch", "WARNING"):
                self.assertTrue(link.open(dev.path))

    def test_poll_alive_drains_and_detects_loss(self):
        dev = PtyDevice([b'{"hello":"agentwatch"}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertFalse(link.poll_alive())          # not open
        self.assertTrue(link.open(dev.path))
        os.write(dev.master, b"x" * 500)
        time.sleep(0.1)
        self.assertTrue(link.poll_alive())
        import select
        self.assertEqual(select.select([link._fd], [], [], 0.1)[0], [])  # drained
        with mock.patch.object(bl.os.path, "exists", return_value=False):
            self.assertFalse(link.poll_alive())
        with mock.patch.object(bl.os, "read", side_effect=OSError(5, "io")):
            os.write(dev.master, b"y")
            time.sleep(0.1)
            self.assertFalse(link.poll_alive())

    def test_handshake_probe_flushes_partial_line(self):
        dev = PtyDevice([b'{"hello":"agentwatch"}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertTrue(link.open(dev.path))
        self.assertTrue(dev.received.startswith(b"\n?\n"))

    def test_poll_alive_false_on_eof(self):
        dev = PtyDevice([b'{"hello":"agentwatch"}\n'])
        self.addCleanup(dev.close)
        link = bl.Link()
        self.addCleanup(link.close)
        self.assertTrue(link.open(dev.path))
        with mock.patch.object(bl.select, "select", return_value=([link._fd], [], [])), \
                mock.patch.object(bl.os, "read", return_value=b""):
            self.assertFalse(link.poll_alive())


if __name__ == "__main__":
    unittest.main()
