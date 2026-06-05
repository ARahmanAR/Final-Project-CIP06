# Sky Relic Runner

An original Temple Run-style 3D endless runner made with Python and Ursina. The player runs forward automatically, switches lanes, jumps, slides, collects coins, avoids hazards, and tries to beat a locally saved high score.

## Architecture

- `GameManager`: Owns game state, speed, score, restart, pause, and high-score saving.
- `PlayerController`: Handles lane movement, jumping, sliding, and player visuals.
- `TrackManager`: Builds and recycles road segments for endless movement.
- `ObstacleManager`: Spawns fair single-lane hazards and checks collisions.
- `CoinManager`: Spawns collectible coin lines and awards score.
- `UIManager`: Shows HUD, start screen, pause screen, and game-over screen.

The game uses moving world objects while the player stays near a fixed camera position. This keeps collision math simple and avoids huge coordinates during long runs.

## Requirements

- Python 3.10 or newer recommended
- Ursina Engine

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Or install Ursina directly:

```bash
python -m pip install ursina
```

## Run

```bash
python main.py
```

## Controls

- `A` / `Left Arrow`: move left
- `D` / `Right Arrow`: move right
- `Space`: jump
- `S` / `Down Arrow`: slide
- `Esc`: pause / resume
- `R`: restart after game over or while paused

## Customization

- Change starting speed: edit `START_SPEED` in `main.py`.
- Change maximum speed: edit `MAX_SPEED`.
- Change lane spacing: edit `LANE_WIDTH`.
- Change obstacle frequency: edit `min_spawn_delay`, `max_spawn_delay`, and the difficulty delay formula in `ObstacleManager.update`.
- Change coin value: edit `COIN_VALUE`.
- Change score pacing: edit `SCORE_PER_SECOND`.
- Add sound effects: create these optional files: `sounds/jump.wav`, `sounds/coin.wav`, `sounds/hit.wav`, `sounds/game_over.wav`.

## Troubleshooting

- `Ursina is required`: run `python -m pip install ursina`.
- Window opens black or crashes: update graphics drivers and try `python -m pip install --upgrade ursina panda3d`.
- `pip` installs into the wrong Python: use `python -m pip ...` instead of plain `pip`.
- macOS blocks the graphics window: run from Terminal or PyCharm and allow Python permissions if prompted.
- High score does not save: check that the project folder is writable. The score file is `high_score.json`.

## How To Split Into Modules Later

- Move `SoundBoard` into `audio.py`.
- Move `PlayerController` into `player.py`.
- Move `TrackManager`, `ObstacleManager`, `Obstacle`, `CoinManager`, and `Coin` into `world.py`.
- Move `UIManager` into `ui.py`.
- Keep `GameManager`, global `update`, and global `input` in `main.py`.

## Upgrade Ideas

1. Add turning paths and curved track sections.
2. Add power-ups such as coin magnet, shield, and score multiplier.
3. Replace shape placeholders with original low-poly character and environment models.
4. Add animated player states for run, jump, slide, stumble, and crash.
5. Add missions, distance milestones, difficulty zones, and a main menu settings screen.
