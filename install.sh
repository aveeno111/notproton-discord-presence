#!/bin/bash
# Installs (or updates) the helper and starts it at login. No sudo needed.
set -euo pipefail

LABEL="local.notproton-discord-presence"
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/Library/Application Support/NotProtonDiscordPresence"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

if ! xcode-select -p >/dev/null 2>&1; then
  echo "Python 3 comes with Apple's Command Line Tools. Install them with:" >&2
  echo "  xcode-select --install" >&2
  exit 1
fi

mkdir -p "$DEST" "$HOME/Library/LaunchAgents"
cp "$SRC/presence.py" "$DEST/presence.py"

/usr/bin/python3 -I - "$LABEL" "$DEST" "$PLIST" <<'PY'
import plistlib, sys
label, dest, path = sys.argv[1:]
with open(path, "wb") as f:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", "-I", f"{dest}/presence.py"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 30,
        "ProcessType": "Background",
        "StandardOutPath": f"{dest}/presence.log",
        "StandardErrorPath": f"{dest}/presence.log",
    }, f)
PY

# Run once from here: Terminal can usually read Steam libraries on external
# drives, which the background job may not. The result is saved for it.
echo "Your NotProton games:"
/usr/bin/python3 -I "$DEST/presence.py" --list

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
for _ in 1 2 3 4 5; do
  if launchctl bootstrap "$DOMAIN" "$PLIST" 2>/dev/null; then
    echo "Installed and running."
    exit 0
  fi
  sleep 1
done
echo "Couldn't start the helper. Try logging out and back in." >&2
exit 1
