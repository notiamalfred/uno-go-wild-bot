"""GO WILD rules engine.

Implements the official rules captured in docs/RULES.md for 4-player Single and
2v2 play: matching, action cards, Discard All, mandatory stacking with the +2
priority rule, Wild Punch reflection, UNO calls/catches, Wild Trick, Time
Balloon bookkeeping, and timeout ranking.

The draw pile is explicit so unit tests are deterministic; in the live bot the
actual cards come from screen recognition and this engine is used to decide
what to play from the visible hand, top card, active color and stack state.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Iterable

from .cards import Card, Color, Kind, hand_points

UNO_PENALTY = 2
WILD4_LEGAL_PENALTY = 4
WILD4_CHALLENGE_PENALTY = 6
JACK_IN_BOX_BONUS = 3


class IllegalMove(Exception):
    pass


@dataclass
class PendingStack:
    """An active +2/+4/+6 chain waiting on `current_player` to respond."""

    kind: Kind
    total: int
    last_by: int
    cards: list[Card] = field(default_factory=list)
    reflected: bool = False


@dataclass
class GameOptions:
    must_stack: bool = True
    # Official Hot Topics rule: facing +2, if you hold both +2 and +4 you may
    # only answer with +2. Set False to allow +4 whenever it is in hand.
    draw2_priority: bool = True
    # Wild Punch reflects a pending stack immediately at the player who played
    # the last draw card (engine model; verify in-game).
    wild_punch_reflects: bool = True
    # Drawing is not allowed while a legal stack card is held (must_stack).
    allow_draw_when_stackable: bool = False
    # Jack-in-the-Box triggers on any draw event (forced or voluntary).
    jack_in_box_on_any_draw: bool = True


@dataclass
class GameState:
    hands: list[list[Card]]
    top: Card | None = None
    current_color: Color | None = None
    direction: int = 1
    current_player: int = 0
    pending: PendingStack | None = None
    balloons: int = 0
    jack_in_box: bool = False
    teams: dict[int, int] | None = None
    draw_pile: list[Card] = field(default_factory=list)
    discard_pile: list[Card] = field(default_factory=list)
    options: GameOptions = field(default_factory=GameOptions)

    # Bookkeeping
    uno_called: list[bool] = field(default_factory=list)
    vulnerable: list[bool] = field(default_factory=list)
    drawn_by: int | None = None
    drawn_card: Card | None = None
    last_action_player: int | None = None
    last_wild4_legal: bool | None = None
    winner: int | None = None
    winning_team: int | None = None
    ended: bool = False
    ended_by_timeout: bool = False
    finish_order: list[int] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        n = len(self.hands)
        if n < 2:
            raise ValueError("Need at least two players")
        if self.current_color is None and self.top is not None:
            self.current_color = self.top.color
        if not self.uno_called:
            self.uno_called = [False] * n
        if not self.vulnerable:
            self.vulnerable = [False] * n
        if len(self.uno_called) != n or len(self.vulnerable) != n:
            raise ValueError("UNO bookkeeping must match player count")

    # ------------------------------------------------------------------ helpers
    @property
    def n_players(self) -> int:
        return len(self.hands)

    def copy(self) -> "GameState":
        return copy.deepcopy(self)

    def team_of(self, player: int) -> int | None:
        return None if self.teams is None else self.teams[player]

    def is_partner(self, a: int, b: int) -> bool:
        return a != b and self.teams is not None and self.teams[a] == self.teams[b]

    def is_same_side(self, a: int, b: int) -> bool:
        return a == b or self.is_partner(a, b)

    def next_player(self, player: int | None = None, steps: int = 1) -> int:
        p = self.current_player if player is None else player
        return (p + self.direction * steps) % self.n_players

    def prev_player(self, player: int | None = None, steps: int = 1) -> int:
        p = self.current_player if player is None else player
        return (p - self.direction * steps) % self.n_players

    def hand_points(self, player: int) -> int:
        return hand_points(self.hands[player])

    def team_hand_points(self, team: int) -> int:
        return sum(self.hand_points(p) for p, t in self.teams.items() if t == team)  # type: ignore[union-attr]

    def _log(self, msg: str) -> None:
        self.log.append(msg)

    # ------------------------------------------------------------- match state
    @staticmethod
    def _dedupe(cards: Iterable[Card]) -> list[Card]:
        out: list[Card] = []
        for c in cards:
            if c not in out:
                out.append(c)
        return out

    def _has_color(self, player: int, color: Color | None) -> bool:
        if color is None:
            return False
        return any(card.covers_color(color) for card in self.hands[player])

    def wild4_is_legal(self, player: int) -> bool:
        """Standard legality: no card of the active color in hand."""
        return not self._has_color(player, self.current_color)

    def _symbol_matches_top(self, card: Card) -> bool:
        top = self.top
        if top is None:
            return False
        if card.kind is Kind.NUMBER and top.kind is Kind.NUMBER:
            return card.value == top.value
        if card.kind is Kind.DOUBLE_DISCARD_ALL or top.kind is Kind.DOUBLE_DISCARD_ALL:
            return card.kind is Kind.DOUBLE_DISCARD_ALL and top.kind is Kind.DOUBLE_DISCARD_ALL
        # Colored action cards match the same symbol across colors.
        return card.kind is top.kind and not card.is_wild and not top.is_wild

    def stack_options(self, player: int) -> list[Card]:
        """Cards in `player`'s hand that may legally answer the pending stack."""
        pending = self.pending
        if pending is None:
            return []
        hand = self.hands[player]
        has_draw2 = any(c.kind is Kind.DRAW2 for c in hand)
        out: list[Card] = []
        for card in hand:
            if card.kind is Kind.WILD_PUNCH:
                out.append(card)
            elif pending.kind is Kind.DRAW2:
                if card.kind is Kind.DRAW2:
                    out.append(card)
                elif card.kind is Kind.WILD_DRAW4:
                    if not (self.options.draw2_priority and has_draw2):
                        out.append(card)
            elif pending.kind is Kind.WILD_DRAW4:
                if card.kind is Kind.WILD_DRAW4:
                    out.append(card)
            elif pending.kind is Kind.WILD_DRAW6:
                if card.kind is Kind.WILD_DRAW6:
                    out.append(card)
            elif pending.kind is Kind.WILD_REVERSE_DRAW4:
                if card.kind is Kind.WILD_REVERSE_DRAW4:
                    out.append(card)
        return self._dedupe(out)

    def is_playable_ui(self, player: int, card: Card) -> bool:
        """Whether the app should allow tapping `card` right now."""
        if self.ended or player != self.current_player:
            return False
        if self.pending is not None:
            return card in self.stack_options(player)
        if self.drawn_by == player and card != self.drawn_card:
            return False
        if self.top is None:
            return True
        if card.is_wild:
            return True
        if card.kind is Kind.DOUBLE_DISCARD_ALL:
            return (self.current_color in card.colors) or self._symbol_matches_top(card)
        if self.current_color is not None and card.color is self.current_color:
            return True
        return self._symbol_matches_top(card)

    def legal_plays(self, player: int | None = None, *, strict_wild4: bool = True) -> list[Card]:
        """Distinct cards the bot considers legal to play right now."""
        if player is None:
            player = self.current_player
        if self.ended or player != self.current_player:
            return []
        if self.drawn_by == player:
            card = self.drawn_card
            if card is None:
                return []
            if not self.is_playable_ui(player, card):
                return []
            if strict_wild4 and card.kind is Kind.WILD_DRAW4 and not self.wild4_is_legal(player):
                return []
            return [card]
        if self.pending is not None:
            opts = self.stack_options(player)
            if self.options.must_stack:
                return opts
            return opts
        out: list[Card] = []
        for card in self.hands[player]:
            if not self.is_playable_ui(player, card):
                continue
            if strict_wild4 and card.kind is Kind.WILD_DRAW4 and not self.wild4_is_legal(player):
                continue
            out.append(card)
        return self._dedupe(out)

    def must_stack_forced(self, player: int | None = None) -> bool:
        if player is None:
            player = self.current_player
        return bool(
            self.pending is not None
            and self.options.must_stack
            and self.stack_options(player)
            and not self.options.allow_draw_when_stackable
        )

    def can_draw(self, player: int | None = None) -> bool:
        if player is None:
            player = self.current_player
        if self.ended or player != self.current_player:
            return False
        if self.drawn_by == player:
            return False
        if self.pending is not None:
            return not self.must_stack_forced(player)
        return True

    def drawn_card_playable(self, player: int | None = None) -> bool:
        if player is None:
            player = self.current_player
        if self.drawn_by != player:
            return False
        return bool(self.legal_plays(player, strict_wild4=False))

    # --------------------------------------------------------------- draw pile
    def _take_from_pile(self, count: int) -> list[Card]:
        if count < 0:
            raise ValueError("negative draw")
        if len(self.draw_pile) < count:
            raise ValueError(
                f"draw pile exhausted: need {count}, have {len(self.draw_pile)}"
            )
        cards = self.draw_pile[:count]
        del self.draw_pile[:count]
        return cards

    def _draw_into(self, player: int, count: int) -> list[Card]:
        cards = self._take_from_pile(count)
        self.hands[player].extend(cards)
        if len(self.hands[player]) > 1:
            self.uno_called[player] = False
            self.vulnerable[player] = False
        return cards

    def _jack_in_box_extra(self) -> int:
        if self.jack_in_box and self.options.jack_in_box_on_any_draw:
            self.jack_in_box = False
            return JACK_IN_BOX_BONUS
        return 0

    def draw_pending(self, player: int | None = None) -> list[Card]:
        """Take the accumulated stack penalty; ends the player's turn."""
        if player is None:
            player = self.current_player
        if self.ended or player != self.current_player:
            raise IllegalMove("not your turn")
        if self.pending is None:
            raise IllegalMove("no pending draw stack")
        if self.must_stack_forced(player):
            raise IllegalMove("must play a stack card while holding one")
        self.vulnerable[player] = False
        total = self.pending.total
        self.pending = None
        self.drawn_by = None
        self.drawn_card = None
        n = total + self._jack_in_box_extra()
        cards = self._draw_into(player, n)
        self._log(f"p{player} drew {n} from stack")
        self.current_player = self.next_player(player)
        return cards

    def draw_voluntary(self, player: int | None = None) -> list[Card]:
        """Draw one card (plus any Jack-in-the-Box bonus) and keep the turn."""
        if player is None:
            player = self.current_player
        if self.ended or player != self.current_player:
            raise IllegalMove("not your turn")
        if self.pending is not None:
            return self.draw_pending(player)
        if self.drawn_by == player:
            raise IllegalMove("already drew this turn")
        self.vulnerable[player] = False
        extra = self._jack_in_box_extra()
        cards = self._draw_into(player, 1 + extra)
        self.drawn_by = player
        self.drawn_card = cards[0]
        self._log(f"p{player} drew {1 + extra}")
        return cards

    def pass_turn(self, player: int | None = None) -> None:
        """After a voluntary draw, decline/finish without playing the drawn card."""
        if player is None:
            player = self.current_player
        if self.ended or player != self.current_player:
            raise IllegalMove("not your turn")
        if self.drawn_by != player:
            raise IllegalMove("can only pass after drawing")
        self.drawn_by = None
        self.drawn_card = None
        self.current_player = self.next_player(player)

    def finish_draw_if_stuck(self) -> bool:
        """If the current player drew and cannot play the drawn card, pass."""
        p = self.current_player
        if self.drawn_by != p:
            return False
        if self.drawn_card_playable(p):
            return False
        self.pass_turn(p)
        return True

    # -------------------------------------------------------------------- UNO
    def call_uno(self, player: int) -> bool:
        if self.ended:
            return False
        if len(self.hands[player]) not in (1, 2):
            return False
        self.uno_called[player] = True
        self.vulnerable[player] = False
        self._log(f"p{player} called UNO")
        return True

    def catch_player(self, catcher: int, target: int) -> bool:
        """Catch `target` for not calling UNO; returns True if the catch landed."""
        if self.ended or catcher == target or not self.vulnerable[target]:
            return False
        self.vulnerable[target] = False
        self.uno_called[target] = False
        self._draw_into(target, UNO_PENALTY)
        self._log(f"p{catcher} caught p{target}; p{target} drew {UNO_PENALTY}")
        return True

    # ------------------------------------------------------------------- play
    def _advance(self, player: int, steps: int = 1) -> None:
        self.current_player = (player + self.direction * steps) % self.n_players

    def play(
        self,
        player: int,
        card: Card,
        chosen_color: Color | None = None,
        *,
        allow_illegal_wild4: bool = False,
    ) -> None:
        if self.ended:
            raise IllegalMove("game is over")
        if player != self.current_player:
            raise IllegalMove("not your turn")
        if card not in self.hands[player]:
            raise IllegalMove("card not in hand")

        needs_color = card.is_wild or card.kind is Kind.DOUBLE_DISCARD_ALL
        if needs_color:
            if chosen_color is None:
                raise IllegalMove("must choose a color")
            if not isinstance(chosen_color, Color):
                raise IllegalMove("chosen color must be a Color")
            if card.kind is Kind.DOUBLE_DISCARD_ALL and chosen_color not in card.colors:
                raise IllegalMove("chosen color must be one of the card's colors")
            if card.kind is Kind.WILD_PUNCH and self.pending is None:
                pass  # plain wild use: any color
        elif chosen_color is not None:
            raise IllegalMove("this card does not choose a color")

        # Validate playability before mutating anything.
        if self.drawn_by == player and card != self.drawn_card:
            raise IllegalMove("after drawing, only the drawn card may be played")
        if self.pending is not None:
            if card not in self.stack_options(player):
                raise IllegalMove("card cannot answer the current stack")
        else:
            if not self.is_playable_ui(player, card):
                raise IllegalMove(f"{card.label()} is not playable now")
            if card.kind is Kind.WILD_DRAW4 and not allow_illegal_wild4:
                if not self.wild4_is_legal(player):
                    raise IllegalMove("illegal Wild Draw 4: still hold active color")

        wild4_was_legal: bool | None = None
        if card.kind is Kind.WILD_DRAW4 and self.pending is None:
            wild4_was_legal = self.wild4_is_legal(player)

        # Clear the player's catch window at the start of any new action.
        self.vulnerable[player] = False
        self.drawn_by = None
        self.drawn_card = None
        self.last_action_player = player

        self.hands[player].remove(card)
        self.discard_pile.append(card)
        self.top = card
        self.last_wild4_legal = wild4_was_legal

        # ---- responding to an active stack -------------------------------
        if self.pending is not None:
            pending = self.pending
            if card.kind is Kind.WILD_PUNCH and self.options.wild_punch_reflects:
                # Change color + direction; the attacker takes the stack now.
                assert chosen_color is not None
                self.current_color = chosen_color
                self.direction *= -1
                attacker = pending.last_by
                total = pending.total
                self.pending = None
                self._log(f"p{player} Wild Punched p{attacker} for {total}")
                if attacker != player:
                    self._draw_into(attacker, total + self._jack_in_box_extra())
                    self._advance(attacker, 1)
                else:
                    self._advance(player, 1)
            else:
                pending.total += card.draw_value
                pending.kind = card.kind
                pending.last_by = player
                pending.cards.append(card)
                self.current_color = chosen_color if card.is_wild else card.color
                self._log(
                    f"p{player} stacked {card.label()} (total {pending.total})"
                )
                self._advance(player, 1)
            self._after_turn_bookkeeping(player)
            return

        # ---- normal play --------------------------------------------------
        self.current_color = card.color if card.color is not None else chosen_color
        extra_discarded = 0
        if card.kind is Kind.DISCARD_ALL:
            assert card.color is not None
            to_drop = [c for c in self.hands[player] if c.color is card.color]
            self._drop_cards(player, to_drop)
            extra_discarded = len(to_drop)
        elif card.kind is Kind.DOUBLE_DISCARD_ALL:
            drop_colors = set(card.colors)
            to_drop = [c for c in self.hands[player] if c.color in drop_colors]
            self._drop_cards(player, to_drop)
            extra_discarded = len(to_drop)
        elif card.kind is Kind.TIME_BALLOON:
            self.balloons += 1
        elif card.kind is Kind.WILD_TRICK:
            self.jack_in_box = True
        self._log(
            f"p{player} played {card.label()}"
            + (f" (+{extra_discarded} discarded)" if extra_discarded else "")
        )

        # Win check happens after Discard All effects are applied.
        if not self.hands[player]:
            self._end_game(winner=player)
            return

        # Turn order / pending stack creation.
        if card.kind is Kind.SKIP:
            self._advance(player, 2)
        elif card.kind is Kind.REVERSE:
            self.direction *= -1
            if self.n_players == 2:
                self._advance(player, 2)
            else:
                self._advance(player, 1)
        elif card.kind is Kind.WILD_REVERSE_DRAW4:
            self.direction *= -1
            self.pending = PendingStack(
                kind=Kind.WILD_REVERSE_DRAW4,
                total=card.draw_value,
                last_by=player,
                cards=[card],
            )
            self._advance(player, 1)
        elif card.kind is Kind.DRAW2:
            self.pending = PendingStack(
                kind=Kind.DRAW2, total=2, last_by=player, cards=[card]
            )
            self._advance(player, 1)
        elif card.kind is Kind.WILD_DRAW4:
            self.pending = PendingStack(
                kind=Kind.WILD_DRAW4, total=4, last_by=player, cards=[card]
            )
            self._advance(player, 1)
        elif card.kind is Kind.WILD_DRAW6:
            self.pending = PendingStack(
                kind=Kind.WILD_DRAW6, total=6, last_by=player, cards=[card]
            )
            self._advance(player, 1)
        else:
            self._advance(player, 1)

        self._after_turn_bookkeeping(player)

    def _drop_cards(self, player: int, cards: list[Card]) -> None:
        for c in cards:
            self.hands[player].remove(c)
            self.discard_pile.append(c)

    def _after_turn_bookkeeping(self, player: int) -> None:
        if not self.hands[player]:
            self._end_game(winner=player)
            return
        if len(self.hands[player]) == 1:
            self.vulnerable[player] = not self.uno_called[player]
        else:
            self.vulnerable[player] = False
            self.uno_called[player] = False

    # -------------------------------------------------------- challenge rules
    def challenge_wild4(self, challenger: int, offender: int, legal: bool | None = None) -> int:
        """Resolve a Wild Draw 4 challenge; returns number of cards drawn.

        If `legal` is None the engine's recorded `last_wild4_legal` is used.
        Standard UNO: illegal play -> offender draws 4; legal play -> challenger
        draws 6. Live app behaviour must be confirmed (docs/RULES.md).
        """
        if legal is None:
            legal = bool(self.last_wild4_legal)
        if legal:
            n = WILD4_CHALLENGE_PENALTY
            self._draw_into(challenger, n)
            return n
        n = WILD4_LEGAL_PENALTY
        self._draw_into(offender, n)
        return n

    # -------------------------------------------------------- special effects
    def pop_balloons(self, extra_pops: int = 0, player: int | None = None) -> int:
        """Resolve a Time Balloon pop: current player draws 2 per popped balloon."""
        if player is None:
            player = self.current_player
        pops = 1 + extra_pops
        self.balloons = max(0, self.balloons - pops)
        n = 2 * pops
        self._draw_into(player, n)
        self._log(f"p{player} drew {n} from {pops} Time Balloon pop(s)")
        return n

    # ---------------------------------------------------------- end / scoring
    def _end_game(self, winner: int, *, by_timeout: bool = False) -> None:
        self.ended = True
        self.ended_by_timeout = by_timeout
        self.winner = winner
        self.winning_team = self.team_of(winner)
        self.pending = None
        self.drawn_by = None
        self.drawn_card = None
        self.finish_order = [winner] + [
            p for p in sorted(
                (p for p in range(self.n_players) if p != winner),
                key=lambda p: (self.hand_points(p), len(self.hands[p]), p),
            )
        ]
        self._log(f"p{winner} wins" + (" on time" if by_timeout else ""))

    def end_by_timeout(self) -> int:
        """Lowest remaining hand points wins; 2v2 uses combined team points."""
        if self.ended:
            raise IllegalMove("game already ended")
        if self.teams is not None:
            team_ids = sorted(set(self.teams.values()))
            best_team = min(
                team_ids,
                key=lambda t: (
                    self.team_hand_points(t),
                    sum(len(self.hands[p]) for p, tt in self.teams.items() if tt == t),  # type: ignore[union-attr]
                    t,
                ),
            )
            members = [p for p in range(self.n_players) if self.teams[p] == best_team]
            winner = min(
                members, key=lambda p: (self.hand_points(p), len(self.hands[p]), p)
            )
            self._end_game(winner=winner, by_timeout=True)
            self.winning_team = best_team
            # Put the winning team first in finish order, then the rest.
            self.finish_order = sorted(
                range(self.n_players),
                key=lambda p: (
                    self.teams[p] != best_team,  # type: ignore[index]
                    self.hand_points(p),
                    len(self.hands[p]),
                    p,
                ),
            )
            return winner
        winner = min(
            range(self.n_players),
            key=lambda p: (self.hand_points(p), len(self.hands[p]), p),
        )
        self._end_game(winner=winner, by_timeout=True)
        return winner

    def ranking(self) -> list[tuple[int, int]]:
        """Current ranking by remaining hand points (lowest first)."""
        if self.teams is not None:
            team_order = sorted(
                set(self.teams.values()),
                key=lambda t: (self.team_hand_points(t), t),
            )
            out: list[tuple[int, int]] = []
            for t in team_order:
                members = sorted(
                    (p for p in range(self.n_players) if self.teams[p] == t),
                    key=lambda p: (self.hand_points(p), len(self.hands[p]), p),
                )
                out.extend((p, self.hand_points(p)) for p in members)
            return out
        return [
            (p, self.hand_points(p))
            for p in sorted(
                range(self.n_players),
                key=lambda p: (self.hand_points(p), len(self.hands[p]), p),
            )
        ]

    def estimated_coin_delta(self, player: int, multiplier: int) -> int:
        """Rough settlement estimate for planning/logging (verify vs. real UI).

        Zero-sum player-to-player: the winner collects each opponent's remaining
        hand points x multiplier; losers pay their own hand points x multiplier.
        Entry fee handling is NOT included here (unknown from official docs).
        """
        if not self.ended or self.winner is None:
            raise IllegalMove("game not ended")
        if self.teams is not None:
            # Verified in-game (GO WILD 2v2 help): each losing player loses
            # (own points + teammate's points) x multiplier; each winning
            # player receives that same amount. Each settles from their own
            # balance (bankruptcy does not shift debt to the teammate).
            my_team = self.teams[player]
            if my_team == self.winning_team:
                other_teams = [t for t in set(self.teams.values()) if t != my_team]
                return sum(self.team_hand_points(t) for t in other_teams) * multiplier
            return -self.team_hand_points(my_team) * multiplier
        if player == self.winner:
            return sum(
                self.hand_points(p) * multiplier
                for p in range(self.n_players)
                if p != player
            )
        return -self.hand_points(player) * multiplier
