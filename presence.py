#!/usr/bin/python3
"""Discord "Playing ..." status for Windows games run through NotProton.

Discord on macOS can't see games running under Wine, so this watches for
NotProton games and tells Discord about them over its local connection.
Each game uses Discord's own entry for it (real name and icon) when there
is one. Games Discord doesn't know can be given an app ID in overrides.json.
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import uuid

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
NOTPROTON = os.path.join(HOME, "Library/Application Support/notproton")
LAUNCHERS = os.path.join(NOTPROTON, "launchers")
NOTPROTON_LOG = os.path.join(NOTPROTON, "notproton.log")
STEAM = os.path.join(HOME, "Library/Application Support/Steam")
CACHE = os.path.join(HERE, "discord-games.json")
OVERRIDES = os.path.join(HERE, "overrides.json")
FOLDERS = os.path.join(HERE, "game-folders.json")

POLL_SECONDS = 5
REFRESH_GAMES_SECONDS = 60
RESEND_SECONDS = 30
CACHE_MAX_AGE = 7 * 24 * 3600

# Program names too common to identify a game by.
GENERIC_EXES = {
    "launcher.exe", "game.exe", "start.exe", "setup.exe", "client.exe",
    "main.exe", "play.exe", "run.exe", "app.exe", "unitycrashhandler64.exe",
    "crashreporter.exe", "steam.exe", "steamwebhelper.exe",
}


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------- Discord list

def load_discord_games():
    """Discord's public list of games it can show, slimmed and cached weekly."""
    fresh = os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < CACHE_MAX_AGE
    if not fresh:
        try:
            req = urllib.request.Request(
                "https://discord.com/api/v9/applications/detectable",
                headers={"User-Agent": "notproton-discord-presence"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = json.load(r)
            slim = [{
                "id": a["id"],
                "name": a["name"],
                "aliases": a.get("aliases") or [],
                "exes": sorted({e["name"].replace("\\", "/").split("/")[-1].lower()
                                for e in (a.get("executables") or [])
                                if e.get("os") == "win32" and e.get("name")}),
            } for a in raw]
            tmp = CACHE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(slim, f)
            os.replace(tmp, CACHE)
            log(f"updated Discord game list ({len(slim)} games)")
        except Exception as e:
            log(f"couldn't update Discord game list: {e}")
    try:
        with open(CACHE) as f:
            return json.load(f)
    except Exception:
        return []


# ------------------------------------------------------------- local games

def read_vdf_value(text, key):
    m = re.search(r'"%s"\s+"([^"]*)"' % re.escape(key), text)
    return m.group(1) if m else None


def steam_manifests():
    """appid -> {"installdir", "name"}, remembered between runs.

    Libraries on external drives may be unreadable from a background job,
    so whatever can be read is saved to game-folders.json and reused."""
    try:
        with open(FOLDERS) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    found = _read_manifests()
    merged = {**saved, **found}
    if merged != saved:
        tmp = FOLDERS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(merged, f, indent=1)
        os.replace(tmp, FOLDERS)
    return merged


def _read_manifests():
    libs = [STEAM]
    try:
        with open(os.path.join(STEAM, "steamapps/libraryfolders.vdf")) as f:
            libs += re.findall(r'"path"\s+"([^"]+)"', f.read())
    except OSError:
        pass
    out = {}
    for lib in dict.fromkeys(libs):
        apps = os.path.join(lib, "steamapps")
        try:
            names = os.listdir(apps)
        except OSError:
            continue
        for n in names:
            m = re.fullmatch(r"appmanifest_(\d+)\.acf", n)
            if not m:
                continue
            try:
                with open(os.path.join(apps, n), errors="replace") as f:
                    t = f.read()
            except OSError:
                continue
            out[m.group(1)] = {"installdir": read_vdf_value(t, "installdir"),
                               "name": read_vdf_value(t, "name")}
    return out


def exes_from_notproton_log():
    """installdir (lowercase) -> program names NotProton has launched from it."""
    out = {}
    try:
        with open(NOTPROTON_LOG, errors="replace") as f:
            for line in f:
                if "[launch]" not in line or ".exe" not in line.lower():
                    continue
                for path in re.findall(r"'([^']+\.exe)'", line, flags=re.I):
                    p = path.replace("\\", "/")
                    m = re.search(r"/steamapps/common/([^/]+)/", p, flags=re.I)
                    if m:
                        out.setdefault(m.group(1).lower(), set()).add(p.split("/")[-1].lower())
    except OSError:
        pass
    return out


def load_overrides():
    try:
        with open(OVERRIDES) as f:
            return {str(k): str(v) for k, v in json.load(f).items() if not str(k).startswith("_")}
    except (OSError, ValueError):
        return {}


def find_discord_app(names, exes, discord):
    """Best Discord entry: full name first, then program name, then name parts."""
    names = [n for n in names if n]
    full = {norm(n) for n in names}
    full |= {norm(re.sub(r"\b(remastered|definitive edition|goty edition|goty)\b", "", n, flags=re.I))
             for n in names}
    parts = set()
    for n in names:
        for part in re.split(r"\s+[—–-]\s+|:\s*", n):
            if len(norm(part)) >= 4:
                parts.add(norm(part))
    full.discard("")

    def by_name(keys):
        for a in discord:
            if norm(a["name"]) in keys or any(norm(x) in keys for x in a["aliases"]):
                return a

    specific = {e for e in exes if e not in GENERIC_EXES}
    by_exe = next((a for a in discord if specific & set(a["exes"])), None) if specific else None
    return by_name(full) or by_exe or by_name(parts - full)


def build_games(discord):
    manifests = steam_manifests()
    log_exes = exes_from_notproton_log()
    overrides = load_overrides()
    fallback = overrides.get("fallback")
    games = {}
    try:
        entries = os.listdir(LAUNCHERS)
    except OSError:
        entries = []
    for appid in entries:
        if not appid.isdigit():
            continue
        apps = [x for x in os.listdir(os.path.join(LAUNCHERS, appid)) if x.endswith(".app")]
        title = apps[0][:-4] if apps else None
        man = manifests.get(appid, {})
        installdir = (man.get("installdir") or "").lower()
        if not installdir and title:
            # Guess the folder from NotProton's log by name ("Diablo IV" ~ "Diablo® IV").
            t = norm(title)
            for d in log_exes:
                if len(norm(d)) >= 4 and (t.startswith(norm(d)) or norm(d).startswith(t)):
                    installdir = d
                    break
        exes = set(log_exes.get(installdir, set())) if installdir else set()
        app = find_discord_app([title, man.get("name")], exes, discord)
        if app:
            exes |= {e for e in app["exes"] if e not in GENERIC_EXES}
        name = (app or {}).get("name") or man.get("name") or title or appid
        client_id = overrides.get(appid) or (app or {}).get("id") or fallback
        custom = client_id != (app or {}).get("id")
        games[appid] = {
            "appid": appid, "name": name, "client_id": client_id, "custom": custom,
            "markers": [f"/notproton/launchers/{appid}/"]
                       + ([f"/steamapps/common/{installdir}/"] if installdir else []),
            "exes": sorted(exes),
        }
    return games


# ------------------------------------------------------------- processes

def parse_etime(s):
    days = 0
    if "-" in s:
        d, s = s.split("-", 1)
        days = int(d)
    parts = [int(p) for p in s.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, sec = parts
    return days * 86400 + h * 3600 + m * 60 + sec


def running_game(games):
    """The NotProton game that's running (newest if several), with its start time."""
    try:
        out = subprocess.run(["/bin/ps", "-axww", "-o", "pid=,etime=,args="],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return None, None
    me = os.getpid()
    found = {}
    now = time.time()
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or int(parts[0]) == me:
            continue
        args = parts[2].replace("\\", "/").lower()
        if "notproton" not in args and ".exe" not in args:
            continue
        for g in games.values():
            hit = any(m in args for m in g["markers"]) or any(
                re.search(r"(^|[/\s\"'])%s($|[\s\"'])" % re.escape(e), args) for e in g["exes"])
            if hit:
                start = now - parse_etime(parts[1])
                found[g["appid"]] = min(found.get(g["appid"], start), start)
    if not found:
        return None, None
    appid = max(found, key=found.get)
    return games[appid], int(found[appid])


# ------------------------------------------------------------- Discord IPC

def ipc_paths():
    dirs = []
    for v in ("TMPDIR", "TMP", "TEMP"):
        if os.environ.get(v):
            dirs.append(os.environ[v])
    try:
        dirs.append(subprocess.run(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"],
                                   capture_output=True, text=True).stdout.strip())
    except Exception:
        pass
    dirs.append("/tmp")
    for d in dict.fromkeys(x for x in dirs if x):
        for i in range(10):
            yield os.path.join(d, f"discord-ipc-{i}")


class Discord:
    def __init__(self, client_id):
        self.client_id = client_id
        self.sock = None
        last = "Discord isn't running"
        for path in ipc_paths():
            if not os.path.exists(path):
                continue
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(5)
            try:
                s.connect(path)
                self.sock = s
                self._send(0, {"v": 1, "client_id": client_id})
                op, data = self._recv()
                if data.get("evt") == "READY":
                    return
                raise ConnectionError(data.get("message") or data)
            except Exception as e:
                last = e
                s.close()
                self.sock = None
        raise ConnectionError(last)

    def _send(self, op, payload):
        data = json.dumps(payload).encode()
        self.sock.sendall(struct.pack("<II", op, len(data)) + data)

    def _recv(self):
        head = self._exact(8)
        op, n = struct.unpack("<II", head)
        return op, json.loads(self._exact(n) or b"{}")

    def _exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Discord closed the connection")
            buf += chunk
        return buf

    def set_activity(self, activity):
        self._send(1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()),
                       "args": {"pid": os.getpid(), "activity": activity}})
        op, data = self._recv()
        if op == 2 or data.get("evt") == "ERROR":
            raise ConnectionError((data.get("data") or {}).get("message") or data)

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


def activity_for(game, start):
    act = {"type": 0, "timestamps": {"start": start * 1000}}
    if game["custom"]:
        # A shared app ID: put the real game name where Discord shows it.
        act["details"] = game["name"]
        act["status_display_type"] = 2
    return act


# ------------------------------------------------------------- main loop

def main():
    if "--list" in sys.argv:
        for g in build_games(load_discord_games()).values():
            who = f"Discord app {g['client_id']}" if g["client_id"] else "NO Discord app (add one to overrides.json)"
            print(f"{g['appid']:>8}  {g['name']}  ->  {who}")
        return

    log("started")
    discord_games, games, games_at = [], {}, 0
    conn, current, shown_start, sent_at, warned = None, None, None, 0, set()
    while True:
        try:
            if time.time() - games_at > REFRESH_GAMES_SECONDS:
                discord_games = load_discord_games()
                new_games = build_games(discord_games)
                if new_games.keys() != games.keys() or not games_at:
                    log("games: " + ", ".join(
                        f"{g['name']}{'' if len(g['markers']) > 1 or g['exes'] else ' (can only spot it by its launcher)'}"
                        for g in new_games.values()))
                games, games_at = new_games, time.time()

            game, start = running_game(games)
            key = game["appid"] if game and game["client_id"] else None
            if key and key == current:
                start = shown_start  # ps rounds to seconds; keep the timer steady

            if key != current or (conn and time.time() - sent_at > RESEND_SECONDS):
                if key and (conn is None or conn.client_id != game["client_id"]):
                    if conn:
                        conn.close()
                    conn = Discord(game["client_id"])
                if key:
                    conn.set_activity(activity_for(game, start))
                    sent_at = time.time()
                    if key != current:
                        log(f"showing: {game['name']}")
                elif conn:
                    conn.close()
                    conn = None
                    log("game closed, status cleared")
                current, shown_start = key, start
            if game and not game["client_id"] and game["appid"] not in warned:
                log(f"{game['name']} is running but has no Discord app; add one to overrides.json")
                warned.add(game["appid"])
        except Exception as e:
            log(f"Discord not reachable ({e}); retrying")
            if conn:
                conn.close()
            conn, current = None, None
            time.sleep(15)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
