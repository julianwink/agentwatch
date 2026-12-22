import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

MAC = Path(__file__).resolve().parent.parent
ROOT = MAC.parent
sys.path.insert(0, str(MAC))
sys.path.insert(0, str(ROOT / "firmware" / "scripts"))
import bootstrap  # noqa: E402
import gen_embed  # noqa: E402

GLOB = "glob.glob('/dev/cu.usbm*')[0]"


class TestOneLiner(unittest.TestCase):
    def test_readme_shows_the_same_one_liner(self):
        self.assertIn(gen_embed.ONE_LINER, (ROOT / "README.md").read_text())

    def test_header_is_ascii_and_deterministic(self):
        a = gen_embed.generate(str(ROOT))
        self.assertEqual(a, gen_embed.generate(str(ROOT)))
        a.encode("ascii")
        self.assertIn("kInstall", a)


class TestPayload(unittest.TestCase):
    def test_payload_roundtrip(self):
        reply = gen_embed.build_install(str(MAC))
        stage2, rest = reply.split(b"\n", 1)
        self.assertTrue(stage2.startswith(b"exec("))
        r, w = os.pipe()
        os.write(w, rest)
        os.close(w)
        blob = bootstrap.read_payload(r)
        os.close(r)
        with tempfile.TemporaryDirectory() as tmp:
            bootstrap.unpack(blob, tmp)
            names = set(os.listdir(tmp))
            for n in ("install.sh", "uninstall.sh", "aw_daemon.py", "aw_hook.py",
                      "aw_settings.py", "io.github.julianwink.agentwatch.plist"):
                self.assertIn(n, names)
                self.assertEqual((Path(tmp) / n).read_bytes(), (MAC / n).read_bytes())

    def test_silent_device_times_out(self):
        r, w = os.pipe()
        try:
            with self.assertRaises(SystemExit):
                bootstrap.read_payload(r, timeout=0.05)
        finally:
            os.close(r)
            os.close(w)

    def test_unpack_rejects_paths(self):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w:gz") as tar:
            info = tarfile.TarInfo("../evil.sh")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                bootstrap.unpack(raw.getvalue(), os.path.join(tmp))
            self.assertEqual(os.listdir(tmp), [])


class TestEndToEnd(unittest.TestCase):
    """The README one-liner against a fake device on a pty."""

    def test_one_liner_installs_from_device(self):
        master, slave = os.openpty()
        reply = gen_embed.build_install(str(MAC))

        def device():
            buf = b""
            while not buf.endswith(b"install\n"):
                buf += os.read(master, 64)
            os.write(master, reply)

        threading.Thread(target=device, daemon=True).start()
        code = gen_embed.ONE_LINER[len('python3 -c "'):-1]
        self.assertIn(GLOB, code)
        code = code.replace(GLOB, repr(os.ttyname(slave)))
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, AGENTWATCH_NO_LAUNCHCTL="1")
            r = subprocess.run(["/usr/bin/python3", "-c", code], env=env,
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("AgentWatch installed", r.stdout)
            dest = Path(home) / ".agentwatch"
            for n in ("aw_daemon.py", "aw_hook.py", "uninstall.sh"):
                self.assertTrue((dest / n).is_file(), n)
            s = json.loads((Path(home) / ".claude" / "settings.json").read_text())
            self.assertIn("aw_hook.py", json.dumps(s["hooks"]["Stop"]))
            # uninstall works from the installed copy, without the repo
            r = subprocess.run(["/bin/bash", str(dest / "uninstall.sh"), "--purge"], env=env,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(dest.exists())
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    unittest.main()
