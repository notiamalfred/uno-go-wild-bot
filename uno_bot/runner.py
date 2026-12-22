"""Autonomous GO WILD runner for UNO! Mobile on Waydroid.

Usage:
    python3 -m uno_bot.runner                 # one-shot dry observation (no taps)
    python3 -m uno_bot.runner --live          # play 1 GO WILD x2 Single match
    python3 -m uno_bot.runner --live --matches 2

Design: the bot reads the screen through uno_bot.vision, decides with the rules
engine + Strategy, and taps via ADB. Whenever recognition is uncertain it does
NOT guess: it leaves the turn alone and the game's built-in auto-play takes
over after the turn timer.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass, field

import cv2

from .adb import ADB, ADBError
from .cards import Card, Color, Kind, num
from .engine import GameOptions, GameState, PendingStack
from .strategy import Decision, Strategy
from .vision import (
    PICKER_COORDS,
    POINT_BACK,
    POINT_CALL_UNO,
    POINT_DRAW_PILE,
    POINT_GOWILD_ROOM_CARD,
    POINT_QUICKSTART,
    POINT_SINGLE_TAB,
    POINT_SKIP_CENTER,
    POINT_START,
    POINT_TIER_X2,
    HandCard,
    Screen,
    TopCard,
    Vision,
)

PLACEHOLDER = num(Color.RED, 0)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


@dataclass
class DrawContext:
    kind: str  # "voluntary" | "stack"
    hand_before: list[Card | None]


@dataclass
class BotStats:
    actions: int = 0
    fallbacks: int = 0
    matches_completed: int = 0
    decisions: list[str] = field(default_factory=list)


class UnoBot:
    def __init__(self, adb: ADB, vision: Vision | None = None, *, live: bool = False,
                 auto_select_x2: bool = True, debug_dir: str | None = None) -> None:
        self.adb = adb
        self.vision = vision or Vision()
        self.live = live
        self.auto_select_x2 = auto_select_x2
        self.strategy = Strategy()
        self.stats = BotStats()
        self.debug_dir = debug_dir
        if self.debug_dir:
            os.makedirs(self.debug_dir, exist_ok=True)
        self._debug_seq = 0

    def save_debug(self, im, tag: str, hand: list[HandCard] | None = None,
                   top: TopCard | None = None, extra: str = "") -> None:
        if not self.debug_dir:
            return
        self._debug_seq += 1
        prev_jpg = cv2.IMWRITE_JPEG_QUALITY
        cv2.imwrite(os.path.join(self.debug_dir, f"{self._debug_seq:04d}_raw.jpg"), im,
                    [cv2.IMWRITE_JPEG_QUALITY, 92])
        vis = im.copy()
        for i, hc in enumerate(hand or []):
            color = (0, 0, 255) if hc.card is None else (0, 200, 0)
            cv2.rectangle(vis, (hc.x, hc.top), (hc.x + 360, min(hc.top + 560, 1729)), color, 3)
            cv2.circle(vis, hc.tap_point, 10, (255, 0, 255), -1)
            txt = f"{i}:{hc.card.label() if hc.card else 'UNK'} {hc.raw}"
            cv2.putText(vis, txt, (hc.x, max(30, hc.top - 10)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, color, 2)
        if top is not None:
            cx, cy = top.center
            cv2.circle(vis, (cx, cy), 160, (255, 255, 0), 3)
            ttxt = f"TOP:{top.card.label() if top.card else 'UNK'} {top.confidence:.2f}"
            cv2.putText(vis, ttxt, (cx - 150, cy - 170), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                        (255, 255, 0), 2)
        if extra:
            cv2.putText(vis, extra, (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 255), 3)
        fn = os.path.join(self.debug_dir, f"{self._debug_seq:04d}_{tag}.jpg")
        cv2.imwrite(fn, vis, [cv2.IMWRITE_JPEG_QUALITY, 80])

    # ---------------------------------------------------------------- helpers
    def snap(self) -> tuple[object, Screen]:
        im = self.adb.screencap_raw()
        return im, self.vision.classify_screen(im)

    def tap(self, pt: tuple[int, int] | None, why: str = "") -> None:
        if pt is None:
            return
        log(f"tap {pt} {why}".rstrip())
        if self.live:
            self.adb.tap(pt[0], pt[1])

    def uno_foreground(self) -> bool:
        try:
            out = self.adb.shell("dumpsys", "activity", "activities")
        except ADBError:
            return False
        for line in out.splitlines():
            if "topResumedActivity" in line:
                return "com.matteljv.uno" in line
        return False

    def ensure_uno(self) -> bool:
        """Bring UNO to the foreground if Android fell back to launcher/Aurora."""
        if self.uno_foreground():
            return False
        log("UNO is not foreground; relaunching it")
        try:
            self.adb.shell("am", "start", "-n",
                           "com.matteljv.uno/com.netease.uno.CustomOverrideActivity")
        except ADBError as exc:
            log(f"launch failed: {exc}")
            return False
        time.sleep(8.0)
        return True

    def preflight_memory(self) -> None:
        """Free Android RAM so UNO (1+ GB RSS) is not lowmemorykiller'd mid-match."""
        try:
            # Aurora is only needed to install/update apps; we started it ourselves.
            self.adb.shell("am", "force-stop", "com.aurora.store")
            self.adb.shell("am", "kill-all")
        except ADBError as exc:
            log(f"preflight cleanup warning: {exc}")

    # ------------------------------------------------------------------ lobby
    def goto_gowild_room(self) -> None:
        self.tap(POINT_GOWILD_ROOM_CARD, "GO WILD lobby card")
        time.sleep(3.5)

    def prepare_room(self) -> None:
        # Always force Single + x2 so a newly unlocked x4/x8 tier is never chosen.
        self.tap(POINT_SINGLE_TAB, "Single tab")
        self.preflight_memory()
        time.sleep(0.7)
        if self.auto_select_x2:
            self.tap(POINT_TIER_X2, "x2 tier")
            time.sleep(0.7)
        self.tap(POINT_QUICKSTART, "Quick Start x2 Single")
        time.sleep(4.0)

    def press_start(self) -> None:
        self.tap(POINT_START, "Start")
        time.sleep(3.0)

    # ------------------------------------------------------------- match state
    def _build_state(self, hand: list[HandCard], top: TopCard,
                     drawn_card: Card | None = None) -> GameState:
        cards = [hc.card for hc in hand if hc.card is not None]
        st = GameState(
            hands=[cards, [PLACEHOLDER], [PLACEHOLDER], [PLACEHOLDER]],
            top=top.card,
            current_color=top.color,
            current_player=0,
            direction=1,
            teams=None,
            options=GameOptions(must_stack=True, draw2_priority=True),
        )
        if top.card is not None and top.card.kind in (
            Kind.DRAW2, Kind.WILD_DRAW4, Kind.WILD_DRAW6, Kind.WILD_REVERSE_DRAW4
        ):
            st.pending = PendingStack(
                kind=top.card.kind,
                total=top.card.draw_value,
                last_by=1,
                cards=[top.card],
            )
        if drawn_card is not None:
            st.drawn_by = 0
            st.drawn_card = drawn_card
        return st

    @staticmethod
    def _card_multiset_diff(before: list[Card | None], after: list[Card | None]) -> list[Card]:
        """Cards present in `after` but not in `before` (both lists are ours)."""
        pool: dict[Card, int] = {}
        for c in before:
            if c is not None:
                pool[c] = pool.get(c, 0) + 1
        extra: list[Card] = []
        for c in after:
            if c is None:
                continue
            if pool.get(c, 0) > 0:
                pool[c] -= 1
            else:
                extra.append(c)
        return extra

    def _finish_wild_color(self, color: Color, tap_point: tuple[int, int]) -> None:
        """Select a wild color; handles the sometimes two-tap (raise, then pick)."""
        coords = PICKER_COORDS[color]
        time.sleep(0.40)
        im = self.adb.screencap_raw()
        if not self.vision.is_color_picker(im):
            # The first tap may only raise/select the wild card. Re-tap the same
            # point only if the wild is still in our hand.
            hand = self.vision.detect_hand(im)
            still_has_wild = any(
                hc.card is not None and hc.card.is_wild for hc in hand
            ) or any(hc.card is None for hc in hand)
            if still_has_wild:
                self.tap(tap_point, "re-tap raised wild")
                time.sleep(0.45)
                im = self.adb.screencap_raw()
        if self.vision.is_color_picker(im):
            self.tap(coords, f"picker color {color.value}")
            time.sleep(0.35)
            im = self.adb.screencap_raw()
            if self.vision.is_color_picker(im):
                self.tap(coords, f"picker color retry {color.value}")
                time.sleep(0.35)

    def run_match(self, max_actions: int = 80, max_seconds: float = 260.0) -> str:
        """Play until the match screen ends. Returns the screen kind seen next."""
        start = time.monotonic()
        draw_ctx: DrawContext | None = None
        next_action_at = 0.0
        fallback_logged = False
        last_fallback_note = 0.0
        autoplay_logged = False
        pending_color: Color | None = None
        pending_color_set_at = 0.0
        obs_sig = None
        obs_sig_at = 0.0

        while time.monotonic() - start < max_seconds:
            im = self.adb.screencap_raw()
            scr = self.vision.classify_screen(im)
            if scr.kind != "match":
                log(f"match loop ended, screen={scr.kind} score={scr.score:.2f}")
                return scr.kind

            # Wild color wheel overlays the table and can hide the turn glow;
            # handle it as its own state.
            if self.vision.is_color_picker(im):
                if pending_color is None:
                    # Not our picker (e.g. built-in auto-play is choosing);
                    # don't override it, just wait.
                    time.sleep(0.25)
                    continue
                color = pending_color
                self.tap(PICKER_COORDS[color], f"picker color {color.value}")
                self.stats.actions += 1
                time.sleep(0.35)
                continue
            if pending_color is not None and time.monotonic() - pending_color_set_at > 2.5:
                pending_color = None

            if self.vision.is_autoplay_overlay(im):
                if not autoplay_logged:
                    log("auto-play overlay active; letting the computer play this match")
                    autoplay_logged = True
                time.sleep(0.35)
                continue

            challenge_pt = self.vision.challenge_prompt_point(im)
            if challenge_pt is not None:
                # Strategy: decline the challenge and accept the draw.
                self.tap(challenge_pt, "Wild +4 challenge: NO / Draw Cards")
                self.stats.actions += 1
                obs_sig = None
                time.sleep(0.5)
                continue

            now = time.monotonic()
            if now < next_action_at:
                time.sleep(0.08)
                continue

            if not self.vision.is_my_turn(im):
                if draw_ctx is not None:
                    draw_ctx = None
                fallback_logged = False
                obs_sig = None
                time.sleep(0.12)
                continue

            if self.stats.actions >= max_actions:
                log("max actions reached; letting the game auto-play")
                time.sleep(8.0)
                continue

            hand = self.vision.detect_hand(im)
            top = self.vision.detect_top_card(im)
            if not hand:
                time.sleep(0.15)
                continue
            hand_ok = all(hc.card is not None for hc in hand)
            top_ok = top is not None and top.card is not None and top.color is not None
            if not (hand_ok and top_ok):
                if not fallback_logged or now - last_fallback_note > 4:
                    if not hand_ok:
                        bad = [hc for hc in hand if hc.card is None]
                        log("fallback: unrecognized hand card(s): " +
                            ", ".join(f"{hc.raw}@({hc.x},{hc.top})" for hc in bad))
                    else:
                        log("fallback: top discard card not recognized confidently (or wild); "
                            "letting auto-play handle this turn")
                    last_fallback_note = now
                    fallback_logged = True
                    self.save_debug(im, "fallback", hand, top)
                self.stats.fallbacks += 1
                obs_sig = None
                time.sleep(0.4)
                continue

            # Require two consecutive matching observations before acting: the
            # hand/cards animate and reshuffle right after plays and at turn start.
            sig = (
                top.card, top.color,
                tuple((hc.card, hc.x // 8, hc.top // 12) for hc in hand),
            )
            if not (obs_sig is not None and sig == obs_sig and now - obs_sig_at <= 3.0):
                obs_sig = sig
                obs_sig_at = now
                time.sleep(0.12)
                continue
            obs_sig = None
            fallback_logged = False

            drawn_card: Card | None = None
            if draw_ctx is not None:
                if draw_ctx.kind == "stack":
                    time.sleep(0.3)
                    continue
                extra = self._card_multiset_diff(draw_ctx.hand_before, [hc.card for hc in hand])
                if len(extra) == 1:
                    drawn_card = extra[0]
                    log(f"drew card: {drawn_card.label()}")
                elif len(extra) == 0:
                    time.sleep(0.25)
                    continue
                else:
                    log(f"fallback: ambiguous draw result (+{[c.label() for c in extra]})")
                    self.stats.fallbacks += 1
                    time.sleep(0.4)
                    continue

            st = self._build_state(hand, top, drawn_card=drawn_card)
            decision: Decision = self.strategy.choose(st, 0, time_left=None)
            hand_str = ", ".join(hc.card.label() for hc in hand)  # type: ignore[union-attr]
            log(f"turn: top={top.card.label()} color={top.color.value} hand=[{hand_str}] "
                f"-> {decision.action} {decision.card.label() if decision.card else ''} "
                f"{decision.color.value if decision.color else ''} ({decision.reason})")
            self.stats.decisions.append(decision.action)
            self.save_debug(im, f"before_{decision.action}", hand, top,
                            extra=f"decide {decision.action} {decision.card.label() if decision.card else ''}")

            if decision.action in ("draw", "stack_draw"):
                obs_sig = None
                self.tap(POINT_DRAW_PILE, "draw pile")
                if decision.action == "stack_draw":
                    draw_ctx = None
                else:
                    draw_ctx = DrawContext("voluntary", [hc.card for hc in hand])
                next_action_at = time.monotonic() + 0.55
                self.stats.actions += 1
                continue

            if decision.action == "pass":
                time.sleep(0.35)
                continue

            if decision.action != "play" or decision.card is None or decision.card_index is None:
                time.sleep(0.3)
                continue

            # --- play a card -------------------------------------------------
            hc = hand[decision.card_index]
            if hc.card != decision.card:
                log("fallback: card index mismatch after recognition")
                time.sleep(0.3)
                continue

            sim = st.copy()
            try:
                sim.play(0, decision.card, chosen_color=decision.color, allow_illegal_wild4=False)
                post_left = len(sim.hands[0])
            except Exception as exc:  # pragma: no cover - defensive
                log(f"fallback: engine rejected play ({exc})")
                self.stats.fallbacks += 1
                time.sleep(0.4)
                continue

            if post_left <= 1 or decision.call_uno:
                self.tap(POINT_CALL_UNO, "CALL UNO")
                time.sleep(0.18)

            obs_sig = None
            self.tap(hc.tap_point, f"play {decision.card.label()}")
            self.stats.actions += 1
            time.sleep(0.30)

            needs_color = decision.card.is_wild or decision.card.kind is Kind.DOUBLE_DISCARD_ALL
            draw_ctx = None
            if needs_color:
                color = decision.color or Color.RED
                pending_color = color
                pending_color_set_at = time.monotonic()
                self._finish_wild_color(color, hc.tap_point)
                pending_color = None
                next_action_at = time.monotonic() + 0.5
            else:
                next_action_at = time.monotonic() + 0.5

        log("match loop timeout reached")
        return "timeout"

    def return_to_lobby(self, max_steps: int = 14) -> bool:
        """Dismiss popups / back out of room and result screens until lobby."""
        for _ in range(max_steps):
            if self.ensure_uno():
                continue
            im = self.adb.screencap_raw()
            scr = self.vision.classify_screen(im)
            if scr.kind == "lobby":
                log("back at lobby")
                return True
            if scr.kind in ("popup_claim", "popup_close", "popup_no", "popup_ada"):
                self.tap(scr.point, f"cleanup {scr.kind}")
                time.sleep(1.2)
                continue
            if scr.kind in ("result", "room"):
                self.tap(POINT_BACK, f"cleanup back from {scr.kind}")
                time.sleep(2.2)
                continue
            if scr.kind == "unknown":
                time.sleep(1.0)
                continue
            time.sleep(1.0)
        return False

    # --------------------------------------------------------------- top level
    def run(self, matches: int = 1, max_actions: int = 80) -> int:
        """Main state machine. Returns process exit code."""
        self.adb.connect()
        if not self.live:
            im, scr = self.snap()
            log(f"dry-run screen={scr.kind} score={scr.score:.2f} point={scr.point}")
            if scr.kind == "match":
                log(f"gold_score={self.vision.gold_score(im)} my_turn={self.vision.is_my_turn(im)}")
                top = self.vision.detect_top_card(im)
                if top:
                    log(f"top={top.card.label() if top.card else None} color={top.color} conf={top.confidence:.2f}")
                for hc in self.vision.detect_hand(im):
                    log(f"hand x={hc.x} top={hc.top} card={hc.card.label() if hc.card else None} "
                        f"conf={hc.confidence:.2f} raw={hc.raw}")
            return 0

        unknown_streak = 0
        in_round = False
        loops = 0
        while self.stats.matches_completed < matches and loops < 400:
            loops += 1
            if self.ensure_uno():
                unknown_streak = 0
                continue
            im = self.adb.screencap_raw()
            scr = self.vision.classify_screen(im)
            log(f"screen={scr.kind} score={scr.score:.2f} point={scr.point}")

            if scr.kind == "popup_claim":
                self.tap(scr.point, "Claim reward")
                time.sleep(1.2)
                unknown_streak = 0
                continue
            if scr.kind == "popup_close":
                self.tap(scr.point, "close popup X")
                time.sleep(1.1)
                unknown_streak = 0
                continue
            if scr.kind == "popup_no":
                self.tap(scr.point, "decline theme/prompt")
                time.sleep(1.1)
                unknown_streak = 0
                continue
            if scr.kind == "popup_ada":
                self.tap(scr.point, "advance ADA tutorial")
                time.sleep(0.9)
                unknown_streak = 0
                continue

            if scr.kind == "lobby":
                unknown_streak = 0
                if self.stats.matches_completed >= matches:
                    break
                self.goto_gowild_room()
                continue

            if scr.kind == "room":
                unknown_streak = 0
                self.prepare_room()
                continue

            if scr.kind == "start_confirm":
                unknown_streak = 0
                self.press_start()
                continue

            if scr.kind == "match":
                unknown_streak = 0
                in_round = True
                nxt = self.run_match(max_actions=max_actions)
                log(f"run_match returned: {nxt}")
                time.sleep(0.8)
                continue

            if scr.kind == "result":
                unknown_streak = 0
                if in_round:
                    in_round = False
                    self.stats.matches_completed += 1
                    log(f"match finished ({self.stats.matches_completed}/{matches}); "
                        f"actions={self.stats.actions} fallbacks={self.stats.fallbacks}")
                if self.stats.matches_completed >= matches:
                    self.return_to_lobby()
                    break
                self.tap(POINT_BACK, "back to GO WILD room")
                time.sleep(3.0)
                continue

            if scr.kind == "unknown":
                if in_round and self.vision.is_skip_banner(im):
                    self.tap(POINT_SKIP_CENTER, "skip verified result banner")
                    time.sleep(1.0)
                    continue
                # Never tap a screen we do not recognize: ads/offers/other apps
                # can sit behind an unknown screen.
                if not in_round:
                    # Matchmaking/deal/loading screens can be "unknown" for a
                    # little while after pressing Start; wait without tapping.
                    unknown_streak += 1
                    log(f"waiting on loading/matching screen ({unknown_streak}/25)")
                    if unknown_streak >= 25:
                        log("still unrecognized; stopping without further taps")
                        return 2
                    time.sleep(1.0)
                    continue
                unknown_streak += 1
                log(f"unknown screen mid-match ({unknown_streak}/25)")
                if unknown_streak >= 25:
                    log("too many unknown screens; stopping without further taps")
                    return 2
                time.sleep(1.0)
                continue

        log(f"done: matches={self.stats.matches_completed} actions={self.stats.actions} "
            f"fallbacks={self.stats.fallbacks}")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="UNO! Mobile GO WILD bot (Waydroid)")
    ap.add_argument("--live", action="store_true", help="send taps and play (default: dry observation)")
    ap.add_argument("--matches", type=int, default=1, help="matches to play with --live")
    ap.add_argument("--max-actions", type=int, default=80, help="safety cap on bot actions per match")
    ap.add_argument("--serial", default=None, help="adb serial (default 192.168.240.112:5555)")
    ap.add_argument("--debug-dir", default=None, help="save annotated debug frames here")
    args = ap.parse_args(argv)
    try:
        adb = ADB(serial=args.serial) if args.serial else ADB()
        bot = UnoBot(adb, live=args.live, debug_dir=args.debug_dir)
        return bot.run(matches=max(1, args.matches), max_actions=args.max_actions)
    except ADBError as exc:
        log(f"ADB error: {exc}")
        return 1
    except KeyboardInterrupt:
        log("interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
