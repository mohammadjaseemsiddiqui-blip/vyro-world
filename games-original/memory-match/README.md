# Memory Match

Original VYRO WORLD game, built from scratch by WS-C (6 Dec 2026) in vanilla HTML/CSS/JS. No libraries, no copied assets, no external requests.

## Play

Open `index.html` in any browser (or play from the platform listing page). Click or tap a card to flip it; match all 8 pairs.

## Rules

- 8 pairs (🚀 🎮 ⚽ 🎵 🌟 🍕 🐱 🚗), shuffled every game.
- Flip two cards: a match stays face up; a mismatch flips back after 0.8 s.
- Score = moves + time. Best result (fewest moves, then fastest time) is saved in `localStorage` on this device only (`brand-best-memory-match`).

## Test evidence (6 Dec 2026)

- `node --check` on the inline script: PASS.
- Headless play-through (jsdom harness, /tmp/wsc-test/test-games.cjs, 6 Dec 2026): 9/9 checks PASS — 16 cards / 8 pairs dealt, matching pair stays matched, mismatch flips back after 0.8 s, completing all pairs shows the win message and saves the best to localStorage (`brand-best-memory-match`).
- Keyboard/touch: cards are real `<button>` elements (keyboard-focusable); tap works via click events.

## Status

Playable. Not "live" on any public site — this is a local file until the owner approves deployment.
