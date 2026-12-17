#!/bin/bash
# Stops and removes the helper. Keeps overrides.json if you made one.
set -euo pipefail

LABEL="local.notproton-discord-presence"
DEST="$HOME/Library/Application Support/NotProtonDiscordPresence"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
rm -f "$DEST/presence.py" "$DEST/presence.log" "$DEST/discord-games.json" "$DEST/game-folders.json"
rmdir "$DEST" 2>/dev/null || true
echo "Uninstalled."
