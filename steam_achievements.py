"""Reads the unlocked achievements from the local files of the Steam client."""
import struct
import winreg
from functools import lru_cache
from pathlib import Path

APP_ID = 2062430
NODE, TEXT, END = 0, 1, 8
NUMBERS = {2: "<i", 3: "<f", 4: "<i", 6: "<i", 7: "<Q", 10: "<q"}


def parse(data):
    """Decode the binary KeyValues format of Valve."""
    pos = 0

    def text():
        nonlocal pos
        start, pos = pos, data.index(0, pos) + 1
        return data[start:pos - 1].decode(errors="replace")

    def node():
        nonlocal pos
        result = {}
        while pos < len(data):
            tag = data[pos]
            pos += 1
            if tag == END:
                break
            key = text()
            if tag == NODE:
                result[key] = node()
            elif tag == TEXT:
                result[key] = text()
            else:
                result[key] = struct.unpack_from(NUMBERS[tag], data, pos)[0]
                pos += struct.calcsize(NUMBERS[tag])
        return result

    return node()


def read_unlocked():
    """Return {achievement: unlock time} for the account that played last, or None without Steam data."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            folder = Path(winreg.QueryValueEx(key, "SteamPath")[0]) / "appcache/stats"
        schema = folder / f"UserGameStatsSchema_{APP_ID}.bin"
        accounts = {path: path.stat().st_mtime for path in folder.glob(f"UserGameStats_*_{APP_ID}.bin")}
        if not accounts:
            return None
        newest = max(accounts, key=accounts.get)
        return read_files(schema, schema.stat().st_mtime, newest, accounts[newest])
    except (OSError, ValueError, KeyError, struct.error):
        return None  # Steam can be absent, or can write the file at this moment


@lru_cache(maxsize=1)
def read_files(schema, schema_saved_at, account, account_saved_at):
    groups = parse(schema.read_bytes())[str(APP_ID)]["stats"]
    earned = parse(account.read_bytes())["cache"]
    return {
        achievement["name"]: earned[group]["AchievementTimes"][bit]
        for group, stat in groups.items()
        for bit, achievement in stat.get("bits", {}).items()
        if bit in earned.get(group, {}).get("AchievementTimes", {})
    }
