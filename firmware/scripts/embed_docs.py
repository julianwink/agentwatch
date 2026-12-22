# PlatformIO pre-build script: writes src/docs_gen.h (README for the serial `help`
# command, Mac scripts for `install`, setup hint for the display). Logic: gen_embed.py.
import os
import sys

Import("env")  # noqa: F821  (provided by PlatformIO/SCons)

root = env["PROJECT_DIR"]  # noqa: F821
sys.path.insert(0, os.path.join(root, "scripts"))
import gen_embed  # noqa: E402

dst = os.path.join(root, "src", "docs_gen.h")
out = gen_embed.generate(os.path.join(root, ".."))
old = open(dst).read() if os.path.exists(dst) else None
if old != out:
    with open(dst, "w") as f:
        f.write(out)
