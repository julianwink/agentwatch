#!/usr/bin/env python3
"""Merge/remove AgentWatch hooks in a Claude Code settings.json.

CLI: aw_settings.py add|remove|check <settings.json> <hook_path>
Aborts (exit 2, file untouched) if the settings file is invalid JSON.
"""
import copy
import json
import os
import shlex
import shutil
import sys
import time

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
          "Notification", "Stop", "SessionEnd")
PYTHON = "/usr/bin/python3"


def _is_ours(hook, hook_path):
    return isinstance(hook, dict) and hook_path in str(hook.get("command", ""))


def add_hooks(settings, hook_path):
    s = copy.deepcopy(settings)
    hooks = s.setdefault("hooks", {})
    for ev in EVENTS:
        groups = hooks.setdefault(ev, [])
        if any(_is_ours(h, hook_path)
               for g in groups if isinstance(g, dict) for h in g.get("hooks", [])):
            continue
        groups.append({"hooks": [{"type": "command",
                                  "command": "%s %s %s 2>/dev/null || true"
                                             % (PYTHON, shlex.quote(hook_path), ev)}]})
    return s


def remove_hooks(settings, hook_path):
    s = copy.deepcopy(settings)
    hooks = s.get("hooks")
    if not isinstance(hooks, dict):
        return s
    for ev in list(hooks):
        kept = []
        for g in hooks[ev]:
            if isinstance(g, dict) and isinstance(g.get("hooks"), list):
                g["hooks"] = [h for h in g["hooks"] if not _is_ours(h, hook_path)]
                if not g["hooks"]:
                    continue
            kept.append(g)
        if kept:
            hooks[ev] = kept
        else:
            del hooks[ev]
    if not hooks:
        del s["hooks"]
    return s


def main(argv):
    if len(argv) != 4 or argv[1] not in ("add", "remove", "check"):
        print(__doc__, file=sys.stderr)
        return 64
    mode, path, hook_path = argv[1:]
    path = os.path.realpath(path)  # keep symlinked settings.json a symlink
    exists = os.path.exists(path)
    if exists:
        try:
            with open(path) as f:
                settings = json.load(f)
            if not isinstance(settings, dict):
                raise ValueError("top level is not an object")
        except ValueError as e:
            print("ERROR: %s is not valid JSON (%s); nothing changed." % (path, e),
                  file=sys.stderr)
            return 2
    else:
        if mode in ("remove", "check"):
            return 0
        settings = {}
    if mode == "check":
        return 0
    new = add_hooks(settings, hook_path) if mode == "add" else remove_hooks(settings, hook_path)
    if new == settings and exists:
        return 0
    if exists:
        shutil.copy2(path, "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S")))
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp-agentwatch"
    with open(tmp, "w") as f:
        json.dump(new, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
