# UNO! Mobile — GO WILD bot (Waydroid)

An ADB + computer-vision bot that plays the **GO WILD** mode of UNO! Mobile
(`com.matteljv.uno`) inside Waydroid on Linux, backed by a tested rules engine
and a simulation-based strategy.

> **Disclaimer:** This is an unofficial hobby project, not affiliated with or
> endorsed by Mattel or Mattel Game Studios. Automating live online play can
> violate the game's Terms of Service and GO WILD is a coin-stake mode — use at
> your own discretion. The bot never spends real money, never submits ratings,
> and never taps purchase buttons.

## What it does

- Detects the current screen (lobby, GO WILD room, match, result, reward/ad
  popups) via OpenCV template matching.
- In a match: detects your turn from the golden avatar glow, reads your hand and
  the top discard card, runs the rules engine + strategy, calls UNO before going
  to ≤1 card, plays cards, answers stacks or draws, picks wild colors, declines
  Wild +4 challenges, and draws when stuck.
- Handles the **raise-then-pick** wild-card flow, the **Wild +4 challenge**
  prompt ("NO / Draw Cards"), the game's timeout auto-play overlay, and post-match
  result/reward/ interstitial-ad close controls.
- **Conservative fallback:** whenever the hand, top card, or screen is not
  recognized confidently, it does not guess or tap unknown screens — it leaves
  the turn to the game's built-in auto-play after the turn timer.

Tested configuration: Waydroid (Android 13, x86_64 GAPPS image) with `libhoudini`,
UNO! Mobile **v1.18.8765 (188765)**, Linux host, Python 3 with OpenCV. A live
end-to-end run completed a GO WILD ×2 Single match with active bot actions and
returned to the lobby; some turns fall back to the game's auto-play (see
Limitations).

## Repository contents and excluded assets

Included:

- `uno_bot/` — rules engine, strategy, vision, ADB transport, autonomous runner.
- `tests/` — 39 engine/strategy tests + 5 vision regression tests (vision tests
  skip until you provide local templates and frames).
- `docs/RULES.md` — researched and live-verified GO WILD rules reference.
- `tools/install_arm_translation.sh` — optional wrapper to install libhoudini /
  libndk through [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script)
  (not vendored; you must clone it yourself and review it).
- `tools/ui.py` — optional `/dev/uinput` pointer helper used to approve the ADB
  dialog on the host.

**Not included** (kept out for copyright, licensing, size, or privacy reasons):

- `uno_bot/templates/*.png` and `*.json` — glyph/UI crops derived from the game's
  card artwork and interface. See `uno_bot/templates/README.md` to build your own
  from screenshots of your own device.
- `docs/evidence/` — game screenshots, the official FAQ snapshot, and live run
  logs. See `docs/evidence/README.md`.
- APK/XAPK/APKM files, Android platform-tools, `waydroid_script`, and the
  proprietary libhoudini/libndk binaries (install those from their own sources).

## Setup

1. **Waydroid** running an Android 13 x86_64 image with GAPPS, with a Wayland
   session visible (`waydroid show-full-ui`). UNO! Mobile is arm64-only; on an
   x86_64 image you need an ARM translation layer. For example, clone
   `casualsnek/waydroid_script` to `third_party/waydroid_script` and run:

   ```bash
   sudo bash tools/install_arm_translation.sh libhoudini
   ```

   Read that third-party project and its licensing first; libhoudini/libndk are
   proprietary, personal-use components and are not distributed here.

2. **ADB**: install Android platform-tools (`adb`) on `PATH`, or unpack them to
   `tools/platform-tools/`. Authorize this host in Waydroid's "Allow USB
   debugging" dialog. The default serial is `192.168.240.112:5555` (override with
   `--serial`). Keep Waydroid's UI open; it otherwise freezes the container.

3. **UNO! Mobile**: install `com.matteljv.uno` on the Waydroid device (Play Store
   or an APK mirror such as Aurora Store) and complete the first-run login. GO
   WILD unlocks at 25 trophies; the bot expects the three-card lobby (Classic /
   GO WILD / Play With Friends). Sign in with your own account or a guest account.

4. **Python dependencies** (the runner uses `cv2` and `numpy`):

   ```bash
   python3 -m pip install -r requirements.txt
   ```

   `tools/ui.py` additionally needs the system `python-evdev` package.

5. **Vision templates**: place the locally generated template files in
   `uno_bot/templates/` as described in `uno_bot/templates/README.md`.

## Usage

```bash
python3 -m uno_bot.runner                # dry observation: prints screen state, no taps
python3 -m uno_bot.runner --live         # play 1 GO WILD x2 Single match
python3 -m uno_bot.runner --live --matches 2 --debug-dir /tmp/uno-bot-debug
```

`--live` explicitly selects **Single** and the **×2 tier** (30-coin entry) before
starting, even if higher multipliers are unlocked. The runner force-stops Aurora
Store and runs `am kill-all` before a match to reduce OOM risk (UNO can use
~1.2 GB RAM). It only taps verified controls: safe Close/Claim rewards, decline
buttons, the wild color wheel, cards, draw pile, CALL UNO, and the verified
"Tap to Skip" result banner.

## How it works

| File | Purpose |
|---|---|
| `uno_bot/cards.py` | Card model, GO WILD action/special kinds, point values |
| `uno_bot/engine.py` | Matching, Discard All, stacking priority, Wild Punch, UNO call/catch, Wild Trick, Time Balloon, timeout ranking, single/2v2 settlement estimate |
| `uno_bot/strategy.py` | Simulated play scoring: go out, shed high points, Discard All, stack choices, 2v2 partner awareness, majority-color wilds, stack insurance |
| `uno_bot/vision.py` | Hand detection (white borders + corner glyph masks + color), top-card recognition (oval-ring landmark + rotation-normalized center symbols + hole topology), screen state, turn glow, picker/challenge/banner/overlay detection |
| `uno_bot/adb.py` | Fast raw screencap transport (~0.45 s vs ~1.5 s PNG), taps, shell |
| `uno_bot/runner.py` | State machine, popup/ad handling, match loop, UNO/wild/challenge handling, safe fallbacks, memory & foreground recovery |
| `uno_bot/templates/` | Local glyph/UI templates (you supply the images) |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Without local templates/frames: **39 tests pass, 5 vision tests skip**.
With templates plus the frames listed in `docs/evidence/README.md` and OpenCV
installed: all **44 tests pass**.

## Known limitations

- **Wild/+4 (black) top discard cards** are not decoded (active color is not
  reliably readable from the face); the turn falls back to built-in auto-play.
- **Very large, tightly compressed hands** (many drawn cards, ~80 px overlap) are
  not segmented; fallback.
- Non-Draw-2 action-card top symbols are recognized only through corner-symbol
  templates; low-confidence reads fall back.
- Card animations can still cause an occasional retried tap; a two-stable-frames
  gate reduces this.
- Event/Room-only cards (Wild Punch, Time Balloon, Wild Trick, Double Discard All,
  Wild +6, etc.) are implemented in the engine but have no vision templates yet;
  if one appears in hand, the bot falls back.
- Only **Single** is automated; 2v2 rules/settlement are implemented and tested
  in the engine, but 2v2 lobby selection is not enabled.
- New seasonal popups/ads can appear; unknown screens cause a safe stop with no
  further taps.

## Safety & fair-use notes

- The bot never performs in-app purchases, never submits app-store ratings, and
  deliberately ignores "watch ad to claim" (TV icon) buttons.
- It does not tap unknown screens or ad creatives, only templated Close controls.
- Automating live multiplayer may breach the game's Terms of Service and could
  put your account at risk. GO WILD uses coin stakes; test with the lowest tier
  and only coins you are willing to lose.
