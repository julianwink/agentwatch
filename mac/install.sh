#!/bin/bash
# Install AgentWatch: copy scripts, merge hooks, load LaunchAgent.
# Honours $HOME; --no-launchctl or AGENTWATCH_NO_LAUNCHCTL=1 skips launchctl.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL="io.github.julianwink.agentwatch"
NO_LAUNCHCTL="${AGENTWATCH_NO_LAUNCHCTL:-0}"
[ "${1:-}" = "--no-launchctl" ] && NO_LAUNCHCTL=1

DEST="$HOME/.agentwatch"
SETTINGS="$HOME/.claude/settings.json"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

# 1. Validate settings.json (no write): invalid JSON aborts before any change.
/usr/bin/python3 "$SRC/aw_settings.py" check "$SETTINGS" "$DEST/aw_hook.py"

# 2. Copy files, so hooks never point at a missing script.
mkdir -p "$DEST/sessions" "$HOME/Library/LaunchAgents"
cp "$SRC"/aw_*.py "$SRC/uninstall.sh" "$DEST/"  # uninstall.sh: usable without the repo

# 3. Merge hooks.
/usr/bin/python3 "$SRC/aw_settings.py" add "$SETTINGS" "$DEST/aw_hook.py"

# launchd does not expand ~, so write absolute paths.
sed "s|__HOME__|$HOME|g" "$SRC/$LABEL.plist" > "$PLIST"

if [ "$NO_LAUNCHCTL" != "1" ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
fi
echo "AgentWatch installed ($DEST)"
