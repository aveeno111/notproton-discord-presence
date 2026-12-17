# NotProton Discord Presence

Shows "Playing <game>" in Discord on macOS for Windows games run through NotProton.

Discord on a Mac doesn't recognise games running under Wine. This small background helper spots NotProton games and sets your Discord status, using Discord's own name and icon for the game. The status clears when you quit.

Unofficial: not affiliated with Discord, Valve or NotProton.

## Requirements

- macOS with NotProton and the Discord desktop app
- Apple's Command Line Tools, for Python 3 (`xcode-select --install`)

There are no other dependencies.

## Install

1. Download [NotProtonDiscordPresence.zip](https://github.com/aveeno111/notproton-discord-presence/releases/latest/download/NotProtonDiscordPresence.zip) and unzip it.
2. Double-click `Install.command`.
3. macOS will probably block it the first time, because the download isn't signed by an Apple-registered developer. If you trust it, go to **System Settings → Privacy & Security**, click **Open Anyway**, and confirm.

It lists your games and the Discord entry each one uses, then starts the helper. The helper also starts each time you log in. You can delete the download afterwards. To update, download the new version and install it the same way.

If you cloned the repository instead, run `./install.sh` in its folder.

In Discord, turn on activity sharing in the activity privacy settings.

## Games Discord doesn't know

Some games have no Discord entry, and the list shows `NO Discord app` for them. To show one anyway:

1. Create an application in the [Discord Developer Portal](https://discord.com/developers/applications), named after the game.
2. Copy `overrides.example.json` to `~/Library/Application Support/NotProtonDiscordPresence/overrides.json`.
3. Map the game's Steam app ID to your application ID. `fallback` is used for every other unknown game. Remove any line you don't need.

## Limits

- It shows the game and time played, not in-game details such as the map or match.
- It only covers games started through NotProton.
- It has been used with Deadlock and Diablo IV. Other games should work but haven't been tested.

## How it works

Every 5 seconds it looks through running processes for a game NotProton has launched, then sets the status over Discord's local socket. It reads NotProton's launchers and log, and Steam's library files, to tell games apart.

Its only internet request is a weekly download of Discord's public game list. Everything else stays on your Mac.

The log is at `~/Library/Application Support/NotProtonDiscordPresence/presence.log`.

## Uninstall

Double-click `Uninstall.command` from the download, or run `./uninstall.sh`. It keeps `overrides.json` if you made one.

## License

[MIT](LICENSE)
