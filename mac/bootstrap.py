"""AgentWatch: stage 2 of the serial install (stdlib only, Python 3.9+).

The firmware embeds this file and sends it as the first line of its reply to
the `install` command. The one-liner from the README / the device's display
exec()s that line with `f` = the open serial port. This script then reads the
rest of the reply (base64 of a tar.gz with the Mac scripts, terminated by a
line `--- end ---`), unpacks it to a temp dir and runs install.sh from there.
"""
import base64
import io
import os
import select
import subprocess
import sys
import tarfile
import tempfile

END = b"--- end ---"
TIMEOUT = 5.0


def read_payload(fd, timeout=TIMEOUT):
    """Read base64 lines from fd until the END line; return the decoded bytes."""
    buf = b""
    parts = []
    while True:
        if not select.select([fd], [], [], timeout)[0]:
            raise SystemExit("agentwatch: device stopped sending; replug it and retry")
        chunk = os.read(fd, 4096)
        if not chunk:
            raise SystemExit("agentwatch: port closed while reading")
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.strip()
            if line == END:
                return base64.b64decode(b"".join(parts), validate=True)
            parts.append(line)


def unpack(blob, dest):
    """Extract the payload: flat, regular, non-hidden files only."""
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for m in tar:
            if not m.isfile() or m.name != os.path.basename(m.name) or m.name.startswith("."):
                raise SystemExit("agentwatch: unexpected entry in payload: %r" % m.name)
            with open(os.path.join(dest, m.name), "wb") as out:
                out.write(tar.extractfile(m).read())


def main(port):
    blob = read_payload(port.fileno())
    port.close()  # the daemon started by install.sh needs the port
    with tempfile.TemporaryDirectory() as tmp:
        unpack(blob, tmp)
        return subprocess.call(["/bin/bash", os.path.join(tmp, "install.sh")])


if __name__ == "__main__" and "f" in globals():
    sys.exit(main(f))  # noqa: F821  (f is set by the one-liner)
