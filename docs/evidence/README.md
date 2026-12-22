# Evidence (local only)

Screenshots, the official FAQ snapshot, and live run logs are intentionally not
redistributed here because they contain third-party game artwork, support text,
or live account activity.

Keep local evidence in this directory. To run `tests/test_vision.py` you will
need these capture files under `docs/evidence/frames/` (along with local
templates in `uno_bot/templates/`):

| File | What it exercises |
|---|---|
| `hand-7cards-gowild.png` | 7-card GO WILD hand + top blue 5 |
| `hand-7cards-wild3-9-skip.jpg` | Regression hand with wild, 3, live 9, skip, +2, reverse, +2 |
| `stack-prompt-top-draw2.jpg` | Top red Draw 2 (center-symbol template) + 7-card hand |
| `wild4-challenge-prompt.jpg` | Wild +4 challenge prompt ("NO / Draw Cards") |
| `result-win.png` | Result screen detection |

The shipped tests skip the vision class automatically until these files and
templates exist. Engine and strategy tests (`tests/test_engine.py`) run without
any assets.
