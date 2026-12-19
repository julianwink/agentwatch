import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MAC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MAC))
import aw_settings as bs  # noqa: E402

HP = "/h/.agentwatch/aw_hook.py"
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
          "Notification", "Stop", "SessionEnd")


def ours(settings, event):
    return [h for g in settings["hooks"].get(event, []) for h in g["hooks"]
            if "aw_hook.py" in h["command"]]


class TestSettings(unittest.TestCase):
    def test_add_all_events_idempotent(self):
        s = bs.add_hooks({}, HP)
        s = bs.add_hooks(s, HP)
        for ev in EVENTS:
            self.assertEqual(len(ours(s, ev)), 1)
            self.assertEqual(ours(s, ev)[0]["command"],
                             "/usr/bin/python3 %s %s 2>/dev/null || true" % (HP, ev))
            self.assertEqual(ours(s, ev)[0]["type"], "command")

    def test_keeps_foreign(self):
        foreign = {"hooks": [{"type": "command", "command": "echo hi"}]}
        s = {"model": "x", "hooks": {"Stop": [foreign]}}
        s = bs.add_hooks(s, HP)
        self.assertEqual(s["model"], "x")
        self.assertEqual(s["hooks"]["Stop"][0], foreign)
        self.assertEqual(len(s["hooks"]["Stop"]), 2)
        s = bs.remove_hooks(s, HP)
        self.assertEqual(s["hooks"], {"Stop": [foreign]})

    def test_remove_cleans_empty(self):
        s = bs.remove_hooks(bs.add_hooks({"a": 1}, HP), HP)
        self.assertEqual(s, {"a": 1})

    def test_input_not_mutated(self):
        orig = {}
        bs.add_hooks(orig, HP)
        self.assertEqual(orig, {})


class TestFailSafe(unittest.TestCase):
    def test_command_failsafe_missing_script(self):
        s = bs.add_hooks({}, "/nonexistent dir/aw_hook.py")
        cmd = ours(s, "Stop")[0]["command"]
        self.assertTrue(cmd.endswith("|| true"))
        r = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True)
        self.assertEqual(r.returncode, 0)
        s = bs.remove_hooks(s, "/nonexistent dir/aw_hook.py")
        self.assertEqual(s, {})


class TestScripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = dict(os.environ, HOME=str(self.home), AGENTWATCH_NO_LAUNCHCTL="1")
        self.settings = self.home / ".claude" / "settings.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_sh(self, name, *args):
        return subprocess.run(["/bin/bash", str(MAC / name), *args], env=self.env,
                              capture_output=True, text=True)

    def test_install_twice_and_uninstall(self):
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps(
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo x"}]}]}}))
        for _ in range(2):
            r = self.run_sh("install.sh")
            self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(self.settings.read_text())
        for ev in EVENTS:
            self.assertEqual(len(ours(s, ev)), 1, ev)
        self.assertEqual(len(s["hooks"]["Stop"]), 2)
        self.assertTrue(list(self.settings.parent.glob("settings.json.bak-*")))
        b = self.home / ".agentwatch"
        for f in ("aw_hook.py", "aw_daemon.py", "aw_state.py", "aw_link.py"):
            self.assertTrue((b / f).is_file(), f)
        plist = self.home / "Library/LaunchAgents/io.github.julianwink.agentwatch.plist"
        txt = plist.read_text()
        self.assertIn(str(b / "aw_daemon.py"), txt)
        self.assertNotIn("~", txt)
        self.assertNotIn("__HOME__", txt)
        # plist valid
        import plistlib
        d = plistlib.loads(plist.read_bytes())
        self.assertEqual(d["Label"], "io.github.julianwink.agentwatch")
        self.assertTrue(d["RunAtLoad"] and d["KeepAlive"])
        self.assertEqual(d["ThrottleInterval"], 10)

        (b / "sessions").mkdir(exist_ok=True)
        r = self.run_sh("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(self.settings.read_text())
        self.assertEqual(s["hooks"], {"Stop": [{"hooks": [{"type": "command", "command": "echo x"}]}]})
        self.assertFalse(plist.exists())
        self.assertTrue(b.exists())
        r = self.run_sh("uninstall.sh", "--purge")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(b.exists())

    def test_creates_settings(self):
        r = self.run_sh("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(ours(json.loads(self.settings.read_text()), "Stop")), 1)

    def test_invalid_json_aborts(self):
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text("{not json")
        r = self.run_sh("install.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.settings.read_text(), "{not json")
        self.assertFalse(list(self.settings.parent.glob("settings.json.bak-*")))
        self.assertFalse((self.home / "Library/LaunchAgents/io.github.julianwink.agentwatch.plist").exists())

    def test_symlinked_settings_preserved(self):
        d = self.home / ".claude"
        d.mkdir(parents=True)
        target = self.home / "dotfiles" / "settings.json"
        target.parent.mkdir()
        target.write_text("{}")
        self.settings.symlink_to(target)
        r = self.run_sh("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual(len(ours(json.loads(target.read_text()), "Stop")), 1)

    def test_home_with_space(self):
        home = self.home / "my home"
        home.mkdir()
        self.env["HOME"] = str(home)
        r = self.run_sh("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads((home / ".claude/settings.json").read_text())
        cmd = ours(s, "Stop")[0]["command"]
        r = subprocess.run(["/bin/sh", "-c", cmd], input=b"", capture_output=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("aw_hook.py", cmd)
        r = self.run_sh("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("hooks", json.loads((home / ".claude/settings.json").read_text()))


if __name__ == "__main__":
    unittest.main()
