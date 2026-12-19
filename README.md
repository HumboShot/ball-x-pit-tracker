# BALL x PIT encyclopedia tracker

This program shows which encyclopedia entries are still missing, and how to get them.
It reads the save file of the game. It never writes to the save file.

## Start

You need Windows and Python 3.9 or later. There are no other dependencies.

1. Double-click `start.bat`, or run `python tracker.py`.
2. The tracker opens in your browser.
3. Keep the page open while you play. It reads the save again every 5 seconds.

The game writes the save at certain moments only. New items show after the next save.

Options:

- `--save PATH` reads a specified save file. The default is the save slot with the newest change.
- `--port N` uses a different port. The default is 8765.
- `--no-browser` does not open the browser.

## Pages

- **Next runs** shows the balls that you can make now, and the missing passives for each character.
- **Balls** and **Passives** show all recipes and their status.
- **Enemies** shows the enemies of each level.

## How it decides that an entry is done

- A ball or passive is done when its `NumObtained` value in the save is more than 0.
- An enemy is done when its `NumDefeated` value for that level is more than 0.
- The Decoy enemy cannot be killed. Its count can stay at 0. Look in the game to check this entry.

## Files

- `odin_save.py` reads the save format (Odin Serializer binary).
- `data.json` contains the recipes, characters, levels, and enemies of game version 1.308.
- `tracker.py` is the local web server.
- `index.html` is the page.

A game update can add items. `data.json` then needs an update too.

## Credits

- [Ultimate Guide of Evolutions](https://steamcommunity.com/sharedfiles/filedetails/?id=3749789365) by Slyfield.
  This guide is the model for the tracker and the source of the character requirements. No images or text from it are in this repository.
- [Risen Ballbylon Encyclopedia help](https://steamcommunity.com/sharedfiles/filedetails?id=3839351735) is the source of the Lucky Coin requirement.
- The recipes and names come from the data files of the installed game.
