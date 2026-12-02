# Terminal of Empires — Persian & Pixel-Terminal Edition

[فارسی](README-fa.md) · [Persian Python bot tutorial](TUTORIAL-fa.md)

**Terminal of Empires** is a turn-based strategy game in which players build an empire, expand their territory, harvest resources, fortify borders, and fight by programming their own Python bots.

This repository is a community fork of [fisadev/terminal_of_empires](https://github.com/fisadev/terminal_of_empires). It keeps the original game rules and bot API while adding a Persian localization and an optional pixel-art renderer that runs **inside the terminal**.

> The `--graphics` option selects the terminal pixel renderer. It does not open a separate Pygame/SDL window.

![Original game demo](./demo.gif)

## What this fork adds

### Persian and English interface

- English remains the default language.
- Use `--lang fa` for Persian labels, game messages, action results, and match summaries.
- Use `python toe.py --help-fa` for the Persian command-line help.
- `i18n.py` keeps translated game messages in one place. The game action names, module names, class names, and bot API values remain English so existing bots continue to work.

### Pixel-art map in the terminal

Run the game with `--graphics` to use the pixel renderer:

```bash
python toe.py --graphics --lang fa \
  --players "saleh:aggressive,enemy:defensive" \
  --width 40 --height 20
```

The renderer:

- draws the battlefield without `G`, `F`, `S`, or `C` letters or tile glyphs;
- uses small hand-authored pixel sprites for land, farms, forts, and castles;
- fills owned land with a solid team-coloured tint instead of a glowing outline or halo;
- uses a small team-coloured banner pixel on owned structures;
- shows the current turn, map size, player resources, territory, buildings, selected tile, and recent action results;
- adapts the visible map and pixel scale to the terminal size;
- supports True Color terminals and falls back to the 256-colour palette when True Color is unavailable.

Each game tile is rasterized as a small pixel sprite. The default fitted view uses up to 3×3 pixels per tile; zoom can increase the sprite detail up to 6×6. The renderer packs two vertically adjacent pixels into one terminal character cell using ANSI colour and the Unicode upper-half block. The map itself contains no alphabetic terrain symbols.

**No Pygame, SDL, or extra Python package is required for this terminal pixel renderer.** It uses Python's standard POSIX terminal facilities. The pixel interface currently expects an interactive Linux/POSIX terminal (TTY), not a redirected log or non-interactive pipe.

### Recent action feed

The pixel interface includes a recent-actions panel. The game loop forwards each player's action result to the UI through an optional `add_event` hook; this does not change the bot API or the game rules.

## Installation

Python 3.10 or newer is recommended. Use a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

For improved Persian glyph shaping in terminals that need it, install the optional packages:

```bash
python -m pip install arabic-reshaper python-bidi
```

These two packages are optional. The renderer can still start without them, but Persian joining and right-to-left ordering may depend on the terminal/font when they are absent.

A True Color terminal is recommended. The renderer detects common True Color terminal settings and has a 256-colour fallback. Use a UTF-8 terminal with an appropriate monospace font.

## Playing

### Classic terminal interface

```bash
python toe.py --lang fa \
  --players "saleh:aggressive,enemy:defensive" \
  --width 40 --height 20
```

### Pixel-art terminal interface

```bash
python toe.py --graphics --lang fa \
  --players "saleh:aggressive,enemy:defensive" \
  --width 40 --height 20 \
  --ui-turn-delay 0.15
```

The `--graphics` flag name is kept for compatibility with the fork's earlier graphical-interface experiment. In the current version it selects the pixel renderer **inside the terminal**; it does not create a graphical desktop window. Do not combine `--graphics` with `--no-ui`.

### Headless matches and tournaments

Run a match without either interface:

```bash
python toe.py --lang fa --no-ui \
  --players "saleh:aggressive,enemy:defensive" \
  --max-turns 200
```

Repeat a match and collect a scoreboard:

```bash
python toe.py --lang en --no-ui \
  --players "alice:aggressive,bob:defensive" \
  --max-turns 200 --repeat 10
```

When `--max-turns` is reached, all players that still have a castle remain alive and may be listed as co-winners. A match ends earlier when only one player remains alive.

### Help and options

```bash
python toe.py --help       # Click help (English)
python toe.py --help-fa    # Persian help
```

Useful options:

| Option | Description |
|---|---|
| `--players` | Comma-separated `name:bot_type` entries; required to start a match |
| `--width`, `--height` | Map dimensions |
| `--lang en\|fa` | Interface and game-message language; defaults to English |
| `--graphics` | Pixel-art renderer inside the terminal |
| `--no-ui` | Run without a user interface; cannot be combined with `--graphics` |
| `--ui-turn-delay` | Delay between displayed turns, in seconds |
| `--turn-timeout` | Maximum time allowed for a bot to return an action |
| `--max-turns` | Maximum number of turns |
| `--repeat` | Run the match repeatedly and print a scoreboard |
| `--log-path` | Path for the match log; defaults to `./toe.log` |
| `--debug` | Run bot logic in debug mode and expose errors for troubleshooting |
| `--ignore-bans` | Ignore the dangerous-bot ban list |

### Pixel renderer controls

| Key | Action |
|---|---|
| `W` / `A` / `S` / `D` | Pan the map |
| Arrow keys | Select/inspect a tile |
| `+` / `-` | Increase/decrease pixel zoom |
| `F` | Fit/reset the map view |
| `Q` or `Esc` | Quit the match view |

The terminal UI uses the alternate screen and restores the terminal cursor and input mode when it exits.

## Game rules

Each player starts with one castle and zero resources. A player is eliminated after losing all of their castles.

### World and ownership

The game world is a dictionary keyed by `Position(x, y)` objects. Each value is a `Terrain(structure, owner)` object:

- `owner` is `"mine"` from the current bot's point of view, `None` for neutral land, or the name of another player;
- `structure` is one of `"land"`, `"farm"`, `"fort"`, or `"castle"`.

The `Position` type is a named tuple with `x` and `y` attributes.

### Structures

| Structure | Effect |
|---|---|
| Land | Empty terrain; produces no resources and provides no defense |
| Farm | Produces 5 resources each time its owner harvests; easy to conquer |
| Fort | Strong defense; protects adjacent land and farms; produces no resources |
| Castle | Protects adjacent land and farms and produces 5 resources per harvest; losing all castles eliminates a player |

### Actions and costs

Every bot action must be a two-item tuple or list: `(action_type, position)`.

| Action | Cost / result |
|---|---|
| `"harvest"` | Each owned farm and castle produces 5 resources. Position is ignored; use `None`. |
| `"conquer"` land | 1 resource |
| `"conquer"` farm | 2 resources |
| `"conquer"` adjacent-protected land/farm | 25 resources when an adjacent fort or castle belongs to the target's owner |
| `"conquer"` fort | 50 resources |
| `"conquer"` castle | 100 resources |
| `"farm"` | Build on owned terrain; costs 5 resources |
| `"fort"` | Build on owned terrain; costs 25 resources |
| `"castle"` | Build on owned terrain; costs 75 resources |

Conquest is only possible onto a tile adjacent horizontally or vertically to the player's territory; diagonal adjacency does not count. A successful conquest replaces the target structure with owned land. Structures can be replaced by building another structure on the same owned tile.

The engine also applies a castle density limit (`TILES_PER_CASTLE_LIMIT = 50`): after a player already has a castle, another castle can only be built when the player's owned-tile-to-castle ratio is greater than 50.

## Writing a bot

Create a Python module in `bots/` that defines a `BotLogic` class with a `turn()` method. The game calls that method once per bot turn.

```python
from game import Position

class BotLogic:
    def turn(self, map_size, my_resources, world):
        # Example: harvest resources.
        return "harvest", None
```

The method receives:

- `map_size`: a `Position` named tuple. Read its dimensions as `map_size.x` and `map_size.y`;
- `my_resources`: the bot's current resource count;
- `world`: a dictionary mapping `Position(x, y)` keys to `Terrain(structure, owner)` values.

The method must return a two-item tuple/list such as `("harvest", None)` or `("conquer", Position(10, 20))`. Returning `None` by itself is **not** a valid action. The action identifiers must stay in English: `harvest`, `conquer`, `farm`, `fort`, and `castle`.

The built-in example bots are:

- `passive`
- `pacifist`
- `aggressive`
- `defensive`
- `super_random`

See [TUTORIAL-fa.md](TUTORIAL-fa.md) for the Persian step-by-step bot-development guide.

## Remote players

Bots can run on separate machines. Start a player server on the machine hosting the bot:

```bash
python player_server.py --player alice:alice_bot
```

Then include that machine's IP address as a player in the match command on the other machine:

```bash
python toe.py --players "bob:bobs_bot,alice:192.0.2.10"
```

Replace the example address with the host's reachable IP address and make sure the required network port is reachable.

## Logs

Each match writes detailed action and result messages to `toe.log` by default. Change the location with `--log-path`. The log can be inspected while a match is running.

## Project layout

```text
.
├── bots/                  # Example and user-written Python bots
├── game.py                # Game rules and engine
├── toe.py                 # Command-line entry point and UI selection
├── ui.py                  # Classic terminal interface
├── terminal_pixel_ui.py   # Pixel-art terminal renderer (--graphics)
├── i18n.py                # Persian/English game-message translations
├── README.md              # English documentation
├── README-fa.md           # Persian documentation
└── TUTORIAL-fa.md         # Persian bot-development tutorial
```

## Fork and attribution

- Original project: [fisadev/terminal_of_empires](https://github.com/fisadev/terminal_of_empires)
- This fork: [SalehHamrahi/terminal_of_empires](https://github.com/SalehHamrahi/terminal_of_empires)

This fork builds on the original project and preserves its MIT license and attribution. Keep the upstream `LICENSE` file and its copyright notice when redistributing this fork. New fork-specific documentation and interface changes are maintained separately from the original project history.
