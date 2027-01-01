"""Reads the current run of BALL x PIT from the memory of the running game."""
import threading
import time

import game_memory

CLASSES = ["GameMgr", "BattleSaveData", "LevelUpUI", "UpgradeMgr", "MetaSaveData", "BuildingMgr"]
PICK_STATES = (2, 4, 6, 7)  # GameState: kLevelUp, kPickTreasure, kBonusBall, kBonusPassive
FUSER = 1  # LevelUpType: kFuser
DOUBLE_PASSIVES, DOUBLE_BALLS = 14, 22  # CharProp: The Hoary Hoarder and The Ballbearer
KINDS = {"HeroInfo": "ball", "PassiveInfo": "passive"}
CHOICE_SIZE = 32  # size of the UpgradeChoice struct
CHOICE_INFO, CHOICE_IS_NEW = 16, 24
RESCAN_SECONDS = 5


class LiveRun:
    def __init__(self):
        self.lock = threading.Lock()
        self.game = None
        self.scanned_at = -RESCAN_SECONDS

    def read(self):
        with self.lock:
            try:
                return self.read_run() if self.connect() else {"status": "closed"}
            except (OSError, ValueError, KeyError) as error:
                # An object can disappear while it is read. The next request tries again.
                return {"status": "busy", "error": f"{type(error).__name__}: {error}"}

    def connect(self):
        can_scan = time.monotonic() - self.scanned_at >= RESCAN_SECONDS
        if self.game and (not self.game.is_running() or (can_scan and len(self.game.classes) < len(CLASSES))):
            self.game.close()
            self.game = None
        if not self.game and can_scan and (pid := game_memory.find_process("Balls.exe")):
            self.scanned_at = time.monotonic()
            try:
                self.game = game_memory.Game(pid, CLASSES)
            except LookupError:
                return False  # the game still starts
        return bool(self.game)

    def read_run(self):
        game = self.game
        result = {"status": "menu"}
        meta = game.static_ref("MetaSaveData", "I")
        if meta:
            result["counts"] = {
                "ball": self.obtained(meta, "HeroStats"),
                "passive": self.obtained(meta, "PassiveStats"),
            }
        manager = game.static_ref("GameMgr", "I")
        run = game.static_ref("BattleSaveData", "I")
        # Unity clears m_CachedPtr when it destroys an object, so this is 0 after a run ends.
        buildings = game.static_ref("BuildingMgr", "I")
        if not (manager and run and buildings and game.ref(manager, "m_CachedPtr") and game.ref(run, "CurChar")):
            return result

        result.update(
            status="run",
            level=self.number(run, "CurLevel"),
            characters=self.characters(run),
            balls=[self.held(entry) for entry in game.array(game.ref(run, "Heroes")) if entry],
            passives=[self.held(entry) for entry in game.array(game.ref(run, "Passives")) if entry],
            slots=self.slots(run, buildings),
            screen=None,
        )
        ui = game.static_ref("LevelUpUI", "I")
        if ui and self.number(manager, "CurState") in PICK_STATES:
            fuser = self.number(ui, "Type") == FUSER
            result["screen"] = "fuser" if fuser else "choices"
            result["options"] = self.choices(ui, "_availMerges" if fuser else "_choices")
        return result

    def number(self, obj, field):
        return self.game.int32(self.game.at(obj, field))

    def obtained(self, meta, field):
        return [self.number(entry, "NumObtained") for entry in self.game.array(self.game.ref(meta, field))]

    def characters(self, run):
        game = self.game
        ids = [self.number(game.ref(run, "CurChar"), "Type")]
        manager = game.static_ref("UpgradeMgr", "I")
        if manager:
            ids += [self.number(info, "Type") for info in game.array(game.ref(manager, "ComboChars")) if info]
        return list(dict.fromkeys(ids))

    def slots(self, run, buildings):
        """Same rules as StatUtl.GetMaxHeroes and StatUtl.GetMaxPassives in the game."""
        game = self.game
        balls, passives = self.number(buildings, "NumBallSlots"), self.number(buildings, "NumPassiveSlots")
        props = game.array(game.ref(game.ref(run, "CurChar"), "_hasProp"), "?")
        if props[DOUBLE_BALLS]:
            return {"ball": balls * 2, "passive": 0}
        if props[DOUBLE_PASSIVES]:
            return {"ball": 2, "passive": passives - 2 + balls}
        return {"ball": balls, "passive": passives}

    def held(self, entry):
        game = self.game
        combined = game.ref(entry, "CombinedHeroes")
        fused_with = game.array(combined, "i") if combined else []
        return {
            "id": self.number(entry, "Type"),
            "level": self.number(entry, "Lvl"),
            "fused": bool(fused_with),
            "fusedWith": fused_with,
        }

    def choices(self, ui, field):
        game = self.game
        entries = game.ref(ui, field)
        count, items = self.number(entries, "_size"), game.ref(entries, "_items")
        result = []
        for index in range(min(count, 100)):
            choice = items + 0x20 + index * CHOICE_SIZE
            info = game.pointer(choice + CHOICE_INFO)
            kind = KINDS.get(game.class_name(info)) if info else None
            result.append({
                "kind": kind,
                "id": self.number(info, "Type") if kind else None,
                "isNew": game.read(choice + CHOICE_IS_NEW, 1) != b"\0",
            })
        return result
