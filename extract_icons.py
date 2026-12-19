"""Copies the icons, the menu frames, and the fonts from the installed game to the icons folder.

This script needs two packages: python -m pip install UnityPy fonttools
"""
import argparse
import json
import re
import struct
import winreg
from pathlib import Path

import UnityPy
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from PIL import ImageStat

HERE = Path(__file__).resolve().parent
ASSETS = ["globalgamemanagers.assets", "resources.assets", "sharedassets1.assets"]
NAME_AT = 28  # every MonoBehaviour starts with 28 bytes of header, then its name
FRAMES = [
    "background_pattern", "backing_panel", "button_grid_default", "button_grid_highlighted", "button_simple_default",
    "button_simple_hover", "button_simple_pressed", "checkbox_backing", "checkbox_x", "settings_fill", "settings_slider_backing",
]
FONTS = {"cloak": (16, 12), "kingdom": (20, 16)}  # name: (size in pixels, ascent in pixels)
PIXEL = 64  # font units for one pixel
GLYPH_SIZE, CHARACTER_SIZE = 52, 16  # sizes of the TextMesh Pro table entries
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


def longest_table(raw, size, is_entry):
    """Return the offsets of the longest row of entries that look correct."""
    best = []
    for start in range(0, len(raw) - size, 4):
        table = []
        for offset in range(start, len(raw) - size, size):
            if not is_entry(offset):
                break
            table.append(offset)
        if len(table) > len(best):
            best = table
    return best


def build_font(name, raw, atlas, path):
    """Make a TrueType font from a pixel font of TextMesh Pro. Each row of pixels becomes a rectangle."""
    size, ascent = FONTS[name]
    glyph_table = longest_table(raw, GLYPH_SIZE, lambda at: struct.unpack_from("<f", raw, at + 40)[0] == 1
                                and all(0 <= value <= atlas.width for value in struct.unpack_from("<4i", raw, at + 24)))
    characters = longest_table(raw, CHARACTER_SIZE, lambda at: int32(raw, at) == 1
                               and struct.unpack_from("<f", raw, at + 12)[0] == 1 and 0 < int32(raw, at + 4) < 0x10000)
    pixels = atlas.getchannel("A").load()
    glyphs, widths = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (size * PIXEL // 2, 0)}
    for at in glyph_table:
        index, _, _, left, top, advance, x, y, width, height = struct.unpack_from("<I5f4i", raw, at)
        pen = TTGlyphPen(None)
        for row in range(height):
            line = [pixels[x + column, atlas.height - y - height + row] for column in range(width)]
            column = 0
            while column < width:
                end = column
                while end < width and line[end] > 127:
                    end += 1
                if end > column:
                    x0, x1 = (int(left) + column) * PIXEL, (int(left) + end) * PIXEL
                    y1 = (int(top) - row) * PIXEL
                    pen.moveTo((x0, y1 - PIXEL))
                    pen.lineTo((x0, y1))
                    pen.lineTo((x1, y1))
                    pen.lineTo((x1, y1 - PIXEL))
                    pen.closePath()
                column = end + 1
        glyphs[f"g{index}"] = pen.glyph()
        widths[f"g{index}"] = (int(advance * PIXEL), int(left) * PIXEL)
    unicode_map = {int32(raw, at + 4): f"g{int32(raw, at + 8)}" for at in characters}
    font = FontBuilder(size * PIXEL, isTTF=True)
    font.setupGlyphOrder(list(glyphs))
    font.setupCharacterMap({code: glyph for code, glyph in unicode_map.items() if glyph in glyphs})
    font.setupGlyf(glyphs)
    font.setupHorizontalMetrics(widths)
    font.setupHorizontalHeader(ascent=ascent * PIXEL, descent=(ascent - size) * PIXEL)
    font.setupNameTable({"familyName": name, "styleName": "Regular"})
    font.setupOS2(sTypoAscender=ascent * PIXEL, sTypoDescender=(ascent - size) * PIXEL, usWinAscent=ascent * PIXEL, usWinDescent=(size - ascent) * PIXEL)
    font.setupPost()
    font.save(path)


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

    fonts, atlases = {}, {}
    for obj in env.objects:
        if obj.type.name == "Sprite" and obj.peek_name() in FRAMES:
            sprite = obj.read()
            red, _, blue, _ = ImageStat.Stat(sprite.image.convert("RGBA")).mean
            if red > blue:  # some frames also have a blue version with the same name
                sprite.image.save(out / f"ui-{sprite.m_Name.replace('_', '-')}.png")
        elif obj.type.name == "Texture2D" and obj.peek_name() in [f"{name} Atlas" for name in FONTS]:
            atlases[obj.peek_name().split()[0]] = obj.read().image
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        script = follow(obj, raw, 16)
        kind = script.read().m_ClassName if script else None
        if kind == "TMP_FontAsset":
            fonts[raw[NAME_AT + 4:NAME_AT + 4 + int32(raw, NAME_AT)].decode()] = raw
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

    for name in FONTS:
        build_font(name, fonts[name], atlases[name], out / f"font-{name}.ttf")

    print(f"Saved {len(saved)} icons, the menu frames, and the fonts to {out}")
    if wanted - saved:
        print("Not found:", ", ".join(sorted(wanted - saved)))


if __name__ == "__main__":
    main()
