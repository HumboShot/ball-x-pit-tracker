# BALL x PIT encyclopedia tracker

This program shows which encyclopedia entries and achievements are still missing, and how to get them.
It also reads the current run from the memory of the game, and suggests what to pick.
It only reads. It never changes the save file or the game.

This is an unofficial fan tool. The developer and the publisher of BALL x PIT did not make or approve it. Use it at your own risk.

## Start

You need Windows, the Steam version of the game, and Python 3.9 or later. There are no other dependencies.
The tracker was tested with Python 3.14 and game version 1.308.

1. Double-click `start.bat`, or run `python tracker.py`.
2. The tracker opens in your browser.
3. Keep the page open while you play. It reads the save again every 5 seconds.

While the game runs, new balls and passives show at once.
Enemies, characters, and levels come from the save file, so they show after the next save.

## Icons and game style

The tracker can show the icons, menu frames, and fonts of the game. The repository does not contain them, because they belong to the game. You can copy them from your installed game:

1. Run `python -m pip install UnityPy fonttools`.
2. Run `python extract_icons.py`.

Do this again after a game update that adds items. The tracker also works without them, in a plain style.

## Options

- `--save PATH` reads a specified save file. The default is the save slot with the newest change.
- `--port N` uses a different port. The default is 8765.
- `--no-browser` does not open the browser.

## Pages

- **Live run** shows the choices on screen, the items to look for, the items that you hold, and the missing entries in reach.
  It plays a high sound when a choice is a new entry, or the last ingredient of a missing entry.
  It plays a short, softer sound when a choice is on the **Items to look for** list, but is not the last ingredient.
  It plays a lower, longer sound when a new path opens: a missing evolution needs one more item or less, and you have the slots for it.
  Each path plays one time in a run. To hear all three sounds, turn the **Sound** box off and on.
  The sounds work on all pages of the tracker, also while the game hides the browser.
  Click the page one time after you open it, because browsers block sound before that. The **Sound** box turns all of them off.
  The tracker opens this page when a run starts. When the run ends, it opens **Next runs**, unless you chose a different page.
  If **Next runs** is empty, it opens **Achievements** instead.
- **Next runs** shows the balls that you can make now, and the missing passives for each character.
- **Balls** and **Passives** show all recipes and their status.
- **Enemies** shows the enemies of each level.
- **Achievements** shows the achievements of the base game and the DLC. The nearest ones are first.
  For a level achievement, it shows the characters that did not win the level yet.
  It leaves out The False Messiah, because the achievements need only 30 of the 31 characters. The game still counts a win with this character.

## How it decides that an entry is done

- A ball or passive is done when its `NumObtained` value in the save is more than 0.
- An enemy is done when its `NumDefeated` value for that level is more than 0.

## How it decides that an achievement is done

The tracker reads the unlocked achievements from the local files of the Steam client. It sends nothing to Steam, and it needs no login.
If more than one Steam account played the game on this PC, it uses the account with the newest file.
Steam does not always update this file at once. The tracker then shows **Reached in the save, not yet in Steam**.

The progress comes from the save file. These rules come from the code of the game:

- "Complete a level with 10 or 30 characters" counts the wins of one playthrough. New Game+ wins do not add to normal wins. The tracker uses the playthrough with the most wins.
- "Complete every level with a character" counts the 8 base levels. A win in any playthrough counts.
- "Risen Scholar" counts only the enemies that you defeated in the first playthrough.

Some achievements show no progress, for example the blueprints and the houses, because the save does not contain the exact number.

## How it ranks the choices

The ranking is for the encyclopedia only. It does not know which choice makes the run stronger.

1. An item that you never had.
2. The last ingredient of a missing entry.
3. A level for an ingredient that you hold.
4. A step toward a missing entry that needs more ingredients.

On the fuser screen, it ranks the evolutions that the game offers. It warns you when an evolution uses an ingredient of a different missing entry.
It ignores entries that you cannot get in this run, for example when they need a different character.
It does not count fused balls as ingredients.

### Items to look for

This list shows up to 8 basic items for the current run. It includes only items that you can get with your characters, and entries that fit in your free slots.
An item is higher in the list when it helps more missing entries, and when those entries need fewer other items.

The game offers some passives only while you hold a certain other item. The game does not show these rules. They come from its code:

| Passive | You must hold |
|---|---|
| Midnight Oil | A ball that burns, for example Burn |
| Frozen Spike | A ball that freezes, for example Freeze |
| Cursed Elixir | A ball that poisons, for example Poison |
| Kiss of Death | A ball that charms, for example Charm |
| Silver Blindfold | A ball that blinds, for example Light |
| Voodoo Doll | A ball that curses: Phantom, Sacrifice, Incubus, Banshee, or Misfortune |
| Traitor's Cowl | Healer's Effigy, Stone Effigy, or Archer's Effigy |
| Artificial Heart, Ghostly Shield | One of these three effigies, Golden Bull, or Cursed Elixir |

The list then shows the item that you must get first. A fused ball counts for each ball in it.
Some characters also block certain passives. The tracker does not know these rules.

### Full slots

The game offers no new balls or passives when the slots for them are full. The **Live run** page shows the used slots, and marks the missing entries that this affects:

- **Keep 1 slot free**: one more item that is not an ingredient blocks this entry.
- **First fuse or evolve other balls**, or **First evolve other passives**: the slots are full, but you can free one.
- **Needs 2 slots**: you have a free slot, but not enough of them.
- **Missed in this run**: the slots are full, and nothing that you hold can free one.

A choice shows a warning when it takes a slot that a missing entry needs.

## Files

- `odin_save.py` reads the save format (Odin Serializer binary).
- `data.json` contains the recipes, characters, levels, enemies, and achievements of game version 1.308.
- `game_memory.py` finds objects in the game memory by class name and field name.
- `live_run.py` reads the current run.
- `extract_icons.py` copies the icons, frames, and fonts from the installed game to the `icons` folder.
- `steam_achievements.py` reads the unlocked achievements from the files of the Steam client.
- `tracker.py` is the local web server.
- `web/` contains the page: `index.html`, `style.css`, `app.js` for the pages, and `advice.js` for the ranking.

A game update can add items. `data.json` then needs an update too.
A new Unity version can change the memory layout. Then only the Live run page stops working.

## Credits

- The code was written with Claude Opus 5.5, an AI model from Anthropic, in Claude Code.
- [Ultimate Guide of Evolutions](https://steamcommunity.com/sharedfiles/filedetails/?id=3749789365) by Slyfield.
  This guide is the model for the tracker and the source of the character requirements. No images or text from it are in this repository.
- [Risen Ballbylon Encyclopedia help](https://steamcommunity.com/sharedfiles/filedetails?id=3839351735) is the source of the Lucky Coin requirement.
- The recipes and names come from the data files of the installed game.

## License

The code has the [MIT license](LICENSE). The names and other content of the game belong to their owners.
