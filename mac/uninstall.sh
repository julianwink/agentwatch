#!/bin/bash
# Uninstall AgentWatch. --purge also deletes ~/.agentwatch.
# Honours $HOME; --no-launchctl or AGENTWATCH_NO_LAUNCHCTL=1 skips launchctl.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL="io.github.julianwink.agentwatch"
NO_LAUNCHCTL="${AGENTWATCH_NO_LAUNCHCTL:-0}"
PURGE=0
for a in "$@"; do
  case "$a" in
    --no-launchctl) NO_LAUNCHCTL=1 ;;
    --purge) PURGE=1 ;;
    *) echo "unknown option: $a" >&2; exit 64 ;;
  esac
done

DEST="$HOME/.agentwatch"
SETTINGS="$HOME/.claude/settings.json"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ "$NO_LAUNCHCTL" != "1" ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
fi
rm -f "$PLIST"

/usr/bin/python3 "$SRC/aw_settings.py" remove "$SETTINGS" "$DEST/aw_hook.py"

if [ "$PURGE" = "1" ]; then
  rm -rf "$DEST"
fi
echo "AgentWatch uninstalled"
