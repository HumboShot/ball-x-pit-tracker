"""BALL x PIT encyclopedia tracker. Reads the save file and shows what is still missing."""
import argparse
import json
import re
import socket
import threading
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import odin_save
import steam_achievements
from live_run import LiveRun

HERE = Path(__file__).resolve().parent
SAVE_DIR = Path.home() / "AppData/LocalLow/Kenny Sun/BALL x PIT"
ICONS = HERE / "icons"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".ttf": "font/ttf"}
DATA = json.loads((HERE / "data.json").read_text(encoding="utf-8"))


def find_save():
    saves = [p for p in SAVE_DIR.glob("meta*.yankai") if re.fullmatch(r"meta\d+\.yankai", p.name)]
    if not saves:
        raise FileNotFoundError(f"No save file found in {SAVE_DIR}")
    return max(saves, key=lambda p: p.stat().st_mtime)


def rows(node):
    return node.get("$items", []) if node else []


@lru_cache(maxsize=1)
def read_progress(path, saved_at):
    save = odin_save.load(path)
    levels = rows(save["LvlData"])
    playthroughs = [levels] + [rows(group) for group in rows(save["NGPlusLvlData"])]
    defeated = {}
    for playthrough in playthroughs:
        for level in playthrough:
            for enemy in rows(level["EnemyData"]):
                key = f"{level['Type']}:{enemy['Type']}"
                defeated[key] = defeated.get(key, 0) + enemy["NumDefeated"]
    return {
        "file": path.name,
        "savedAt": saved_at,
        "ball": [entry["NumObtained"] for entry in rows(save["HeroStats"])],
        "passive": [entry["NumObtained"] for entry in rows(save["PassiveStats"])],
        "enemies": defeated,
        "characters": [c["Type"] for c in rows(save["Chars"]) if c["IsUnlocked"]],
        "levels": [level["Type"] for level in levels if level["DidComplete"]],
        "wins": [[[char for char, best in enumerate(rows(level["BestDifficultyByChar"])) if best > 0] for level in playthrough] for playthrough in playthroughs],
        "firstEnemies": [f"{level['Type']}:{enemy['Type']}" for level in levels for enemy in rows(level["EnemyData"]) if enemy["NumDefeated"]],
        "totals": {
            **dict(zip(("gold", "wheat", "wood", "stone", "crystals"), rows(save["TotalResources"]))),
            "kills": save["NumKills"],
            "expansions": sum(chunk["IsPurchased"] for column in rows(save["BaseChunks"]) for chunk in rows(column)) - 1,
        },
    }


def build_handler(save_path):
    live = LiveRun()

    def progress():
        path = save_path or find_save()
        return {**read_progress(path, path.stat().st_mtime), "unlocked": steam_achievements.read_unlocked()}

    def data():
        return {**DATA, "hasIcons": ICONS.is_dir(), "hasSkin": (ICONS / "font-cloak.ttf").is_file()}

    routes = {"/live": live.read, "/progress": progress, "/data": data}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path in routes:
                try:
                    status, value = 200, routes[self.path]()
                except Exception as error:
                    status, value = 500, {"error": f"{type(error).__name__}: {error}"}
                self.reply(status, "application/json", json.dumps(value).encode())
            elif file := self.find_file():
                self.reply(200, TYPES[file.suffix], file.read_bytes(), "max-age=3600" if file.parent == ICONS else "no-store")
            else:
                self.reply(404, "text/plain", b"Not found")

        def find_file(self):
            match = re.fullmatch(r"/(icons/)?([a-z0-9-]+\.(?:html|css|js|png|ttf))", "/index.html" if self.path == "/" else self.path)
            file = match and (ICONS if match[1] else HERE / "web") / match[2]
            return file if file and file.is_file() else None

        def reply(self, status, content_type, body, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse lets two trackers share one port


class ServerV6(Server):
    address_family = socket.AF_INET6  # Windows tries ::1 first for localhost, and waits 2 s if nothing listens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, help="save file to read (default: the newest save slot)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    try:
        handler = build_handler(args.save)
        server = Server(("127.0.0.1", args.port), handler)
        server_v6 = ServerV6(("::1", args.port), handler)
    except OSError:
        parser.exit(1, f"Port {args.port} is in use. Close the other tracker, or use --port.\n")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Tracker is running at {url} (press Ctrl+C to stop)")
    if not (ICONS / "font-cloak.ttf").is_file():
        print("To show the icons and the style of the game, run: python -m pip install UnityPy fonttools, then python extract_icons.py")
    if not args.no_browser:
        webbrowser.open(url)
    threading.Thread(target=server_v6.serve_forever, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
