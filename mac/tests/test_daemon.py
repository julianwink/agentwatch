from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import aw_daemon as bd  # noqa: E402

NOW = 1000.0


class FakeLink:
    def __init__(self, answering=()):
        self.answering = set(answering)
        self.connected = False
        self.port = None
        self.sent = []
        self.opened = []
        self.fail_send = False
        self.open_raises = False
        self.alive = True

    def open(self, path):
        self.opened.append(path)
        if self.open_raises:
            raise RuntimeError("boom")
        if path in self.answering:
            self.connected = True
            self.port = path
            return True
        return False

    def poll_alive(self):
        return self.alive

    def send(self, line):
        if self.fail_send:
            raise OSError(5, "gone")
        self.sent.append(line)

    def close(self):
        self.connected = False
        self.port = None


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class DaemonTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.clock = Clock(NOW)

    def write(self, i, state="work", detail=""):
        (self.dir / ("%s.json" % i)).write_text(json.dumps(
            {"id": str(i), "name": "p%s" % i, "state": state, "detail": detail,
             "since": NOW - 10, "updated": NOW - 1, "pid": None}))

    def daemon(self, link, ports):
        self.asleep = False
        self.locked = False
        return bd.Daemon(self.dir, link, self.clock, ports=ports,
                         is_alive=lambda p: True, asleep=lambda: self.asleep,
                         locked=lambda: self.locked)

    def test_locked_hides_sessions_immediately(self):
        self.write(1)
        link = FakeLink(answering=["a"])
        d = self.daemon(link, lambda: ["a"])
        d.step()
        self.assertEqual(len(json.loads(link.sent[-1])["s"]), 1)
        n = len(link.sent)
        self.locked = True
        d.step()  # no heartbeat due yet: the change alone triggers a send
        self.assertEqual(len(link.sent), n + 1)
        self.assertEqual(json.loads(link.sent[-1]), {"s": [], "lock": 1})
        self.asleep = True
        d.step()
        self.assertEqual(json.loads(link.sent[-1]), {"s": [], "off": 1, "lock": 1})
        self.locked = self.asleep = False
        d.step()
        msg = json.loads(link.sent[-1])
        self.assertNotIn("lock", msg)
        self.assertEqual(len(msg["s"]), 1)

    def test_display_asleep_sends_off_immediately(self):
        self.write(1)
        link = FakeLink(answering=["a"])
        d = self.daemon(link, lambda: ["a"])
        d.step()
        self.assertNotIn("off", json.loads(link.sent[-1]))
        n = len(link.sent)
        self.asleep = True
        d.step()  # no heartbeat due yet: the change alone triggers a send
        self.assertEqual(len(link.sent), n + 1)
        self.assertEqual(json.loads(link.sent[-1])["off"], 1)
        self.asleep = False
        d.step()
        self.assertNotIn("off", json.loads(link.sent[-1]))

    def test_ignores_port_without_handshake(self):
        link = FakeLink(answering=["b"])
        d = self.daemon(link, lambda: ["a", "b"])
        d.step()
        self.assertEqual(link.opened, ["a", "b"])
        self.assertEqual(link.port, "b")

    def test_retries_only_every_2s_when_disconnected(self):
        link = FakeLink()
        d = self.daemon(link, lambda: ["a"])
        d.step()
        self.clock.t += 1
        d.step()
        self.assertEqual(link.opened, ["a"])
        self.clock.t += 1
        d.step()
        self.assertEqual(link.opened, ["a", "a"])

    def test_sends_on_change_and_heartbeat(self):
        self.write("1")
        link = FakeLink(answering=["a"])
        d = self.daemon(link, lambda: ["a"])
        d.step()
        self.assertEqual(len(link.sent), 1)
        self.clock.t = NOW + 1          # only t changes -> no send
        d.step()
        self.assertEqual(len(link.sent), 1)
        self.write("1", state="done")   # real change
        self.clock.t = NOW + 2
        d.step()
        self.assertEqual(len(link.sent), 2)
        self.clock.t = NOW + 6          # < 5 s since last send
        d.step()
        self.assertEqual(len(link.sent), 2)
        self.clock.t = NOW + 7          # >= 5 s heartbeat
        d.step()
        self.assertEqual(len(link.sent), 3)

    def test_reconnects_after_port_vanishes(self):
        self.write("1")
        link = FakeLink(answering=["a"])
        ports = ["a"]
        d = self.daemon(link, lambda: list(ports))
        d.step()
        first = link.sent[0]
        link.fail_send = True
        self.clock.t += 1
        self.write("1", state="perm")
        d.step()                        # send raises -> disconnected
        self.assertFalse(link.connected)
        link.fail_send = False
        ports[:] = ["b"]
        link.answering = {"b"}
        self.clock.t += 1
        d.step()
        self.clock.t += 1
        d.step()
        self.assertEqual(link.port, "b")
        self.assertEqual(len(link.sent), 2)
        self.assertEqual(json.loads(link.sent[1])["s"][0]["st"], "perm")
        self.assertNotEqual(first, link.sent[1])

    def test_resends_full_snapshot_after_reconnect_even_if_unchanged(self):
        self.write("1")
        link = FakeLink(answering=["a"])
        d = self.daemon(link, lambda: ["a"])
        d.step()
        link.fail_send = True
        self.clock.t += 6
        d.step()
        link.fail_send = False
        self.clock.t += 2
        d.step()
        self.assertEqual(len(link.sent), 2)

    def test_unplug_detected_without_state_change_and_fast_replug(self):
        self.write("1")
        link = FakeLink(answering=["a"])
        ports = ["a"]
        d = self.daemon(link, lambda: list(ports))
        d.step()
        self.clock.t += 1
        link.alive = False                 # unplugged, state unchanged
        d.step()
        self.assertFalse(link.connected)
        link.alive = True
        ports[:] = ["b"]
        link.answering = {"b"}
        self.clock.t += 1
        d.step()
        self.assertEqual(link.port, "b")   # within 2 simulated seconds
        self.assertEqual(len(link.sent), 2)

    def test_step_never_raises(self):
        link = FakeLink(answering=["a"])
        link.open_raises = True
        d = self.daemon(link, lambda: ["a"])
        d.step()

    def test_step_never_raises_when_ports_raises(self):
        def bad():
            raise RuntimeError("x")
        self.daemon(FakeLink(), bad).step()

    def test_unexpected_error_while_connected_disconnects(self):
        link = FakeLink(answering=["a"])
        d = self.daemon(link, lambda: ["a"])
        d.step()
        d._dir = None  # force an unexpected exception in load
        self.clock.t += 1
        d.step()
        self.assertFalse(link.connected)

    def test_prunes_dead_pid_sessions(self):
        (self.dir / "9.json").write_text(json.dumps(
            {"id": "9", "name": "x", "state": "work", "detail": "", "since": NOW - 5,
             "updated": NOW - 1, "pid": 4242}))
        link = FakeLink(answering=["a"])
        d = bd.Daemon(self.dir, link, self.clock, ports=lambda: ["a"],
                      is_alive=lambda p: False, asleep=lambda: False,
                      locked=lambda: False)
        d.step()
        self.assertFalse((self.dir / "9.json").exists())
        self.assertEqual(json.loads(link.sent[0]), {"s": []})

    def test_log_dir_uses_aw_home(self):
        os.environ["AGENTWATCH_HOME"] = str(self.dir)
        self.addCleanup(os.environ.pop, "AGENTWATCH_HOME", None)
        self.assertEqual(bd.log_path(), self.dir / "daemon.log")


if __name__ == "__main__":
    unittest.main()
