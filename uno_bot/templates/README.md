# Vision templates (local only)

The template images and JSON indexes are **not included** in this repository:
they are cropped from UNO! Mobile's card artwork and interface, which belong to
Mattel / Mattel Game Studios. Build your own from screenshots of your own game.

Expected files in this directory (all coordinates assume 2880×1729 landscape):

## Glyph masks

`glyphs.json` maps each class to a list of 48×64 grayscale PNG masks (white glyph
pixels on black). Classes and example filenames:

- digits `0`–`9`: `glyph_0_0.png` … `glyph_9_0.png` (digits 2, 7, 8 can have 2 variants)
- colored action corner glyphs: `reverse`, `skip`, `+2`, `discard_all`
- black-card corner glyphs: `+4`, `wild`

`top_glyphs.json` maps center-symbol templates used on the discard pile to
filenames, e.g. `"draw2_center": ["top_draw2_center_0.png"]`.

## UI button crops (BGR PNG)

- `gowild_card.png` — GO WILD lobby card (3-card lobby)
- `quickstart_btn.png` — Quick Start button in the GO WILD room
- `start_btn.png` — Start button on the confirm screen
- `call_uno.png` — CALL UNO button during a match
- `playagain_btn.png` — Play Again button on the result screen
- `claim_btn.png`, `claim_frame_btn.png` — green free-reward Claim buttons
- `rate_close.png` — white X close icon near the top-right of popups
- `offer_close.png`, `gift_close.png`, `buy_close.png` — close-X variants for
  purchase/event popups
- `no_btn.png` — "No" button (theme-change prompt)
- `ada_next.png` — ADA tutorial continue arrow
- `ad_close.png` — "Close" control on interstitial ads (bottom-left)
- `autoplay_cancel.png` — "Cancel" button on the "Played by computer" overlay
- `tap_to_skip.png` — "Tap to Skip" text below the post-match WIN/LOSE banner
- `challenge_no_btn.png` — "Draw Cards" button on the Wild +4 challenge prompt

Search regions and thresholds are defined in `BUTTON_SPECS` and the helper
methods in `uno_bot/vision.py`. Keep your own templates out of public commits;
the repository `.gitignore` already excludes files in this directory except
this README.
