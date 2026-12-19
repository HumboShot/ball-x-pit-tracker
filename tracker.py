"""BALL x PIT encyclopedia tracker. Reads the save file and shows what is still missing."""
import argparse
import json
import re
import socket
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import odin_save
from live_run import LiveRun

HERE = Path(__file__).resolve().parent
SAVE_DIR = Path.home() / "AppData/LocalLow/Kenny Sun/BALL x PIT"
DATA = json.loads((HERE / "data.json").read_text(encoding="utf-8"))


def find_save():
    saves = [p for p in SAVE_DIR.glob("meta*.yankai") if re.fullmatch(r"meta\d+\.yankai", p.name)]
    if not saves:
        raise FileNotFoundError(f"No save file found in {SAVE_DIR}")
    return max(saves, key=lambda p: p.stat().st_mtime)


def rows(node):
    return node.get("$items", []) if node else []


def read_progress(path):
    save = odin_save.load(path)
    levels = rows(save["LvlData"])
    defeated = {}
    for group in [levels] + [rows(group) for group in rows(save["NGPlusLvlData"])]:
        for level in group:
            for enemy in rows(level["EnemyData"]):
                key = f"{level['Type']}:{enemy['Type']}"
                defeated[key] = defeated.get(key, 0) + enemy["NumDefeated"]
    return {
        "file": path.name,
        "savedAt": path.stat().st_mtime,
        "ball": [entry["NumObtained"] for entry in rows(save["HeroStats"])],
        "passive": [entry["NumObtained"] for entry in rows(save["PassiveStats"])],
        "enemies": defeated,
        "characters": [c["Type"] for c in rows(save["Chars"]) if c["IsUnlocked"]],
        "levels": [level["Type"] for level in levels if level["DidComplete"]],
    }


def build_handler(save_path):
    live = LiveRun()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self.reply(200, "text/html", (HERE / "index.html").read_bytes())
            elif self.path == "/advice.js":
                self.reply(200, "text/javascript", (HERE / "advice.js").read_bytes())
            elif self.path == "/live":
                try:
                    self.reply_json(200, live.read())
                except Exception as error:
                    self.reply_json(500, {"error": f"{type(error).__name__}: {error}"})
            elif self.path == "/data":
                self.reply_json(200, {**DATA, "hasIcons": (HERE / "icons").is_dir(), "hasSkin": (HERE / "icons/font-cloak.ttf").is_file()})
            elif re.fullmatch(r"/icons/[a-z0-9-]+\.(png|ttf)", self.path) and (HERE / self.path[1:]).is_file():
                self.reply(200, "image/png" if self.path.endswith("png") else "font/ttf", (HERE / self.path[1:]).read_bytes(), "max-age=3600")
            elif self.path == "/progress":
                try:
                    self.reply_json(200, read_progress(save_path or find_save()))
                except Exception as error:
                    self.reply_json(500, {"error": f"{type(error).__name__}: {error}"})
            else:
                self.reply(404, "text/plain", b"Not found")

        def reply_json(self, status, value):
            self.reply(status, "application/json", json.dumps(value).encode())

        def reply(self, status, content_type, body, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", content_type if content_type.startswith(("image/", "font/")) else f"{content_type}; charset=utf-8")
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
    if not (HERE / "icons/font-cloak.ttf").is_file():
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
