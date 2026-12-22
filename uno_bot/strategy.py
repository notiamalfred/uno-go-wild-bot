"""Heuristic decision policy for GO WILD.

The strategy simulates every legal play on a copy of the game state and scores
the resulting position. It is intentionally conservative about coin risk and
team play; see docs/RULES.md §6.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cards import Card, Color, Kind
from .engine import GameState, IllegalMove


@dataclass
class Decision:
    action: str  # "play" | "draw" | "stack_draw" | "pass" | "wait"
    card_index: int | None = None
    card: Card | None = None
    color: Color | None = None
    call_uno: bool = False
    reason: str = ""


class Strategy:
    def __init__(self, *, wild_hold_penalty: float = 0.8, urgency_seconds: float = 15.0) -> None:
        self.wild_hold_penalty = wild_hold_penalty
        self.urgency_seconds = urgency_seconds

    # ------------------------------------------------------------------ public
    def choose(
        self,
        state: GameState,
        player: int | None = None,
        *,
        time_left: float | None = None,
        partner_colors: dict[Color, float] | None = None,
    ) -> Decision:
        if player is None:
            player = state.current_player
        if state.ended or player != state.current_player:
            return Decision("wait", reason="not my turn / game ended")

        hand = state.hands[player]
        urgent = time_left is not None and time_left <= self.urgency_seconds
        call_uno = len(hand) in (1, 2) and not state.uno_called[player]

        legal_cards = state.legal_plays(player)
        if not legal_cards:
            if state.pending is not None and state.can_draw(player):
                return Decision("stack_draw", call_uno=call_uno, reason="take stack penalty")
            if state.drawn_by == player:
                return Decision("pass", call_uno=call_uno, reason="drawn card unplayable")
            if state.can_draw(player):
                return Decision("draw", call_uno=call_uno, reason="no legal play")
            return Decision("wait", call_uno=call_uno, reason="no action available")

        best: tuple[float, Decision] | None = None
        seen: set[int] = set()
        for idx, card in enumerate(hand):
            if card not in legal_cards:
                continue
            # Duplicate cards are equivalent for scoring; keep the first copy.
            marker = hash(card)
            if marker in seen:
                continue
            seen.add(marker)
            color_options = self._color_options(card)
            for color in color_options:
                sim = state.copy()
                try:
                    sim.play(player, card, chosen_color=color, allow_illegal_wild4=False)
                except IllegalMove:
                    continue
                score = self._score(
                    sim,
                    state,
                    player,
                    card,
                    color,
                    time_left=time_left,
                    urgent=urgent,
                    partner_colors=partner_colors,
                )
                dec = Decision(
                    "play",
                    card_index=idx,
                    card=card,
                    color=color,
                    call_uno=call_uno,
                    reason=f"score={score:.1f}",
                )
                if best is None or score > best[0]:
                    best = (score, dec)

        if best is None:
            # Every legal play was rejected by the simulator (should not happen
            # for legal_cards); fall back to drawing/passing if allowed.
            if state.pending is not None and state.can_draw(player):
                return Decision("stack_draw", call_uno=call_uno, reason="fallback draw")
            if state.can_draw(player):
                return Decision("draw", call_uno=call_uno, reason="fallback draw")
            return Decision("pass", call_uno=call_uno, reason="fallback pass")
        return best[1]

    def should_challenge_wild4(self, *, evidence_illegal: bool = False) -> bool:
        """Default: decline challenges unless the caller has strong evidence."""
        return bool(evidence_illegal)

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _color_options(card: Card) -> list[Color | None]:
        if card.kind is Kind.DOUBLE_DISCARD_ALL:
            return list(card.colors)
        if card.is_wild:
            return list(Color)
        return [None]

    def _score(
        self,
        post: GameState,
        pre: GameState,
        player: int,
        card: Card,
        chosen_color: Color | None,
        *,
        time_left: float | None,
        urgent: bool,
        partner_colors: dict[Color, float] | None,
    ) -> float:
        if post.ended:
            if post.is_same_side(player, post.winner if post.winner is not None else -1):
                bonus = sum(
                    post.hand_points(p) for p in range(post.n_players)
                    if not post.is_same_side(player, p)
                )
                return 1_000_000.0 + bonus
            return -1_000_000.0

        hand = post.hands[player]
        score = 0.0

        # Card points left in hand: primary cost (especially near timeout).
        points_weight = 6.0 if urgent else 1.2
        score -= points_weight * post.hand_points(player)
        cards_weight = 0.1 if urgent else 0.7
        score -= cards_weight * len(hand)

        # One card away is a strong position, provided UNO gets called.
        if len(hand) == 1:
            score += 20.0

        # Penalty stack aimed at the next player.
        if post.pending is not None and post.pending.last_by == player:
            total = post.pending.total
            if post.is_partner(player, post.current_player):
                score -= 14.0 * total
            else:
                score += 7.0 * total

        # Skip/reverse/team consequences not represented by pending.
        if pre.pending is None:
            if card.kind is Kind.SKIP:
                skipped = pre.next_player(player)
                score += -25.0 if pre.is_partner(player, skipped) else 5.0
            elif card.kind is Kind.REVERSE and pre.n_players > 2:
                new_next = (player - pre.direction) % pre.n_players
                # Partners sit opposite; reversing normally sends turn to an
                # opponent. Reward that; never pass initiative to partner via
                # Reverse if a plain alternative exists (handled by small term).
                score += -4.0 if pre.is_partner(player, new_next) else 1.5

        # Color fit: keep playing the color we are long in.
        if chosen_color is not None:
            fit = sum(
                1.0 + 0.015 * c.points
                for c in hand
                if c.covers_color(chosen_color)
            )
            score += 1.4 * min(fit, 6.0)
            if partner_colors:
                score += 2.0 * partner_colors.get(chosen_color, 0.0)

        # Discard All bonus per extra card shed.
        extra = 0
        if card.kind is Kind.DISCARD_ALL and card.color is not None:
            extra = sum(1 for c in pre.hands[player] if c is not card and c.color is card.color)
        elif card.kind is Kind.DOUBLE_DISCARD_ALL:
            extra = sum(1 for c in pre.hands[player] if c is not card and c.color in card.colors)
        if extra:
            score += 4.0 * extra

        # Wild conservation: keep flexible wilds while the hand is still big,
        # unless we are in the endgame or under time pressure.
        if card.is_wild and len(pre.hands[player]) > 2 and not urgent:
            score -= self.wild_hold_penalty * 4.0

        # Stack insurance: prefer keeping at least one +2/+4 while others can
        # still attack, unless this play wins or gets us to one card.
        stack_kinds = (Kind.DRAW2, Kind.WILD_DRAW4, Kind.WILD_DRAW6)
        if not urgent and len(hand) > 1 and card.kind in stack_kinds:
            had = sum(1 for c in pre.hands[player] if c.kind in stack_kinds)
            still = sum(1 for c in hand if c.kind in stack_kinds)
            if had >= 1 and still == 0:
                score -= 2.5

        return score
