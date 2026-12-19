"""Copies the item, enemy, and character icons from the installed game to the icons folder.

This script needs UnityPy: python -m pip install UnityPy
"""
import argparse
import json
import re
import struct
import winreg
from pathlib import Path

import UnityPy

HERE = Path(__file__).resolve().parent
ASSETS = ["globalgamemanagers.assets", "resources.assets", "sharedassets1.assets"]
NAME_AT = 28  # every MonoBehaviour starts with 28 bytes of header, then its name
GUID = re.compile(r"[0-9a-f]{32}")


def find_game():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
        steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    libraries = re.findall(r'"path"\s+"(.+?)"', (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8"))
    for library in libraries:
        game = Path(library.replace("\\\\", "\\")) / "steamapps/common/BALLxPIT"
        if game.is_dir():
            return game
    raise SystemExit("BALL x PIT was not found. Use --game to give its folder.")


def align(offset):
    return (offset + 3) & ~3


def int32(raw, offset):
    return struct.unpack_from("<i", raw, offset)[0]


def skip_bytes(raw, offset):
    return align(offset + 4 + int32(raw, offset))


def after_odin_data(raw):
    """Return the offset after the name and the Odin Serializer block of a SerializedScriptableObject."""
    offset = skip_bytes(raw, NAME_AT) + 4
    offset = skip_bytes(raw, offset)
    return offset + 4 + 12 * int32(raw, offset) + 28


def strings(raw):
    """Yield (offset, text) for everything that looks like a serialized string."""
    offset = NAME_AT
    while offset < len(raw) - 4:
        size = int32(raw, offset)
        text = raw[offset + 4:offset + 4 + size] if 2 < size < 400 else b""
        if text and len(text) == size and all(byte >= 32 and byte != 127 for byte in text):
            yield offset, text.decode("utf-8", "replace")
            offset = skip_bytes(raw, offset)
        else:
            offset += 4


def item_icon(raw):
    icon = after_odin_data(raw)
    offset = icon + 12
    offset += 4 + 16 * int32(raw, offset)  # IconColorList
    for _ in range(3):  # Name, Desc, Slug
        offset = skip_bytes(raw, offset)
    offset += 16 + 12 * int32(raw, offset + 12)  # IsInGame, MinVersion, DLCVersion, Evolutions
    return int32(raw, offset), icon


def character_icon(raw):
    offset = after_odin_data(raw)
    return int32(raw, offset), offset + 16


def enemy_icons(raw):
    """Yield (display name, icon offset) for each level variant of an enemy."""
    found = list(strings(raw))
    slug = next(i for i, (_, text) in enumerate(found) if text.startswith("lvl_"))
    for (before_at, before), (offset, text) in zip(found[slug:], found[slug + 1:]):
        if not GUID.fullmatch(text):
            has_prefab = GUID.fullmatch(before) and before_at == offset - 68
            yield text, offset - (104 if has_prefab else 72)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, help="folder of the game (default: find it with Steam)")
    data_dir = (parser.parse_args().game or find_game()) / "Balls_Data"
    data = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
    wanted = {f"{i['kind']}-{i['id']}" for i in data["items"]} | {f"character-{c['id']}" for c in data["characters"]}
    enemies = {(e["id"], e["name"]): f"enemy-{e['level']}-{e['id']}" for e in data["enemies"]}
    wanted |= set(enemies.values())

    env = UnityPy.load(*(str(data_dir / name) for name in ASSETS))
    objects = {(o.assets_file.name, o.path_id): o for o in env.objects}

    def follow(source, raw, offset):
        file_id, path_id = struct.unpack_from("<iq", raw, offset)
        name = source.assets_file.externals[file_id - 1].name if file_id else source.assets_file.name
        return objects.get((name, path_id))

    out = HERE / "icons"
    out.mkdir(exist_ok=True)
    saved = set()

    def save(name, source, raw, offset):
        if name in wanted:
            follow(source, raw, offset).read().image.save(out / f"{name}.png")
            saved.add(name)

    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        script = follow(obj, raw, 16)
        kind = script.read().m_ClassName if script else None
        if kind in ("HeroInfo", "PassiveInfo"):
            item_id, offset = item_icon(raw)
            save(f"{'ball' if kind == 'HeroInfo' else 'passive'}-{item_id}", obj, raw, offset)
        elif kind == "CharInfo":
            character_id, offset = character_icon(raw)
            save(f"character-{character_id}", obj, raw, offset)
        elif kind == "GridPieceInfo":
            enemy_id = int32(raw, skip_bytes(raw, NAME_AT) + 40)
            for name, offset in enemy_icons(raw):
                save(enemies.get((enemy_id, name)), obj, raw, offset)

    print(f"Saved {len(saved)} icons to {out}")
    if wanted - saved:
        print("Not found:", ", ".join(sorted(wanted - saved)))


if __name__ == "__main__":
    main()
