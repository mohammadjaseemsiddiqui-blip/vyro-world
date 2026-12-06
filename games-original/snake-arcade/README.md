# Snake Arcade

Original VYRO WORLD game, built from scratch by WS-C (6 Dec 2026) in vanilla HTML/CSS/JS (canvas). No libraries, no copied assets, no external requests.

## Play

Open `index.html` in any browser (or play from the platform listing page). Press Start, then steer with arrow keys / WASD, swipe on the canvas, or the on-screen buttons.

## Rules

- Eat the red food: +10 points, snake grows by one segment, speed increases slightly.
- Hitting a wall or your own tail ends the game. Reversing directly into yourself is blocked.
- High score is saved in `localStorage` on this device only (`brand-best-snake-arcade`).
- Pause button pauses/resumes; Space/Enter starts (or restarts after game over).

## Test evidence (6 Dec 2026)

- `node --check` on the inline script: PASS.
- Headless play-through (jsdom harness with canvas 2d-context stub via beforeParse, /tmp/wsc-test/test-snake.cjs + test-snake-eat2.cjs, 6 Dec 2026): 12/12 checks PASS (load, start, wall collision → game over, restart resets score/length, pause/resume, on-screen buttons) + 3/3 eating checks PASS on a test copy with food placed deterministically ahead of the snake (score 0 → 10, length 3 → 4). Honest limit: in the shipped file food spawns randomly, so eating was verified on the deterministic test copy, not by chance in the random soak (25 s random-steering soak never reached the food — 6 games, max score 0).
- Touch: swipe handling on the canvas + on-screen direction buttons; keyboard via arrow keys/WASD.

## Status

Playable. Not "live" on any public site — this is a local file until the owner approves deployment.
