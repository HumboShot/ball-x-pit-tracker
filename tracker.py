"""BALL x PIT encyclopedia tracker. Reads the save file and shows what is still missing."""
import argparse
import json
import re
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import odin_save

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
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self.reply(200, "text/html", (HERE / "index.html").read_bytes())
            elif self.path == "/data":
                self.reply_json(200, DATA)
            elif self.path == "/progress":
                try:
                    self.reply_json(200, read_progress(save_path or find_save()))
                except Exception as error:
                    self.reply_json(500, {"error": f"{type(error).__name__}: {error}"})
            else:
                self.reply(404, "text/plain", b"Not found")

        def reply_json(self, status, value):
            self.reply(status, "application/json", json.dumps(value).encode())

        def reply(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, help="save file to read (default: the newest save slot)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), build_handler(args.save))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Tracker is running at {url} (press Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
