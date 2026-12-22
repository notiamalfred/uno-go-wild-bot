"""Card model for UNO! Mobile GO WILD.

Point values follow the Mattel163 settlement explanation used by the game:
numbers = face value, action cards = 20, wilds = 50. Double Discard All and the
Wild Weekend-only cards are modelled as action/wild respectively pending live
verification (see docs/RULES.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class Color(str, Enum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"
    BLUE = "blue"


class Kind(str, Enum):
    NUMBER = "number"
    SKIP = "skip"
    REVERSE = "reverse"
    DRAW2 = "draw2"
    WILD = "wild"
    WILD_DRAW4 = "wild_draw4"
    DISCARD_ALL = "discard_all"
    DOUBLE_DISCARD_ALL = "double_discard_all"
    WILD_PUNCH = "wild_punch"
    TIME_BALLOON = "time_balloon"
    WILD_TRICK = "wild_trick"
    # Wild Weekend Plus / event variants (not part of the permanent ruleset).
    WILD_DRAW6 = "wild_draw6"
    WILD_REVERSE_DRAW4 = "wild_reverse_draw4"


_COLOR_REQUIRED = {
    Kind.NUMBER,
    Kind.SKIP,
    Kind.REVERSE,
    Kind.DRAW2,
    Kind.DISCARD_ALL,
}
_COLOR_FORBIDDEN = {
    Kind.WILD,
    Kind.WILD_DRAW4,
    Kind.WILD_PUNCH,
    Kind.WILD_DRAW6,
    Kind.WILD_REVERSE_DRAW4,
}
_ACTION_KINDS = {
    Kind.SKIP,
    Kind.REVERSE,
    Kind.DRAW2,
    Kind.DISCARD_ALL,
    Kind.DOUBLE_DISCARD_ALL,
    Kind.TIME_BALLOON,
    Kind.WILD_TRICK,
}
_WILD_POINT_KINDS = {
    Kind.WILD,
    Kind.WILD_DRAW4,
    Kind.WILD_PUNCH,
    Kind.WILD_DRAW6,
    Kind.WILD_REVERSE_DRAW4,
}
DRAW_VALUES = {
    Kind.DRAW2: 2,
    Kind.WILD_DRAW4: 4,
    Kind.WILD_DRAW6: 6,
    Kind.WILD_REVERSE_DRAW4: 4,
}


@dataclass(frozen=True)
class Card:
    kind: Kind
    color: Color | None = None
    value: int | None = None
    # Only used by DOUBLE_DISCARD_ALL: the two colors printed on the card.
    colors: tuple[Color, ...] = ()

    def __post_init__(self) -> None:
        if self.kind is Kind.NUMBER:
            if self.color is None or not isinstance(self.value, int) or not 0 <= self.value <= 9:
                raise ValueError("Number card needs a color and value 0..9")
        elif self.value is not None:
            raise ValueError("Only number cards carry a value")

        if self.kind in _COLOR_REQUIRED and self.color is None:
            raise ValueError(f"{self.kind.value} needs a color")
        if self.kind in _COLOR_FORBIDDEN and self.color is not None:
            raise ValueError(f"{self.kind.value} is wild and must not have a color")

        if self.kind is Kind.DOUBLE_DISCARD_ALL:
            if self.color is not None:
                raise ValueError("Double Discard All uses colors=, not color=")
            if len(self.colors) != 2 or len(set(self.colors)) != 2:
                raise ValueError("Double Discard All needs exactly two distinct colors")
        elif self.colors:
            raise ValueError("colors= is only valid for Double Discard All")

    @property
    def is_wild(self) -> bool:
        """Wild-like card: always playable, needs a chosen color."""
        return self.color is None and self.kind is not Kind.DOUBLE_DISCARD_ALL

    @property
    def draw_value(self) -> int:
        return DRAW_VALUES.get(self.kind, 0)

    @property
    def points(self) -> int:
        if self.kind is Kind.NUMBER:
            assert self.value is not None
            return self.value
        if self.kind in _WILD_POINT_KINDS:
            return 50
        # Every other action/special card.
        return 20

    def covers_color(self, color: Color) -> bool:
        """True if this card counts as holding `color` (for Wild Draw 4 legality)."""
        return self.color is color or color in self.colors

    def with_color(self, color: Color | None) -> "Card":
        """Return a copy with a concrete color (used by template/vision mapping)."""
        if self.kind in _COLOR_FORBIDDEN:
            return self
        if self.kind is Kind.DOUBLE_DISCARD_ALL:
            return self
        return Card(self.kind, color=color, value=self.value)

    def label(self) -> str:
        if self.kind is Kind.NUMBER:
            return f"{self.color.value} {self.value}"  # type: ignore[union-attr]
        if self.kind is Kind.DOUBLE_DISCARD_ALL:
            return "double_discard_all(" + "+".join(c.value for c in self.colors) + ")"
        if self.color is not None:
            return f"{self.color.value} {self.kind.value}"
        return self.kind.value

    def __str__(self) -> str:  # pragma: no cover - debugging convenience
        return self.label()


# Convenience constructors -------------------------------------------------

def num(color: Color, value: int) -> Card:
    return Card(Kind.NUMBER, color=color, value=value)


def skip(color: Color) -> Card:
    return Card(Kind.SKIP, color=color)


def reverse(color: Color) -> Card:
    return Card(Kind.REVERSE, color=color)


def draw2(color: Color) -> Card:
    return Card(Kind.DRAW2, color=color)


def discard_all(color: Color) -> Card:
    return Card(Kind.DISCARD_ALL, color=color)


def double_discard_all(a: Color, b: Color) -> Card:
    return Card(Kind.DOUBLE_DISCARD_ALL, colors=(a, b))


def wild() -> Card:
    return Card(Kind.WILD)


def wild_draw4() -> Card:
    return Card(Kind.WILD_DRAW4)


def wild_punch() -> Card:
    return Card(Kind.WILD_PUNCH)


def time_balloon(color: Color | None = None) -> Card:
    return Card(Kind.TIME_BALLOON, color=color)


def wild_trick(color: Color | None = None) -> Card:
    return Card(Kind.WILD_TRICK, color=color)


def wild_draw6() -> Card:
    return Card(Kind.WILD_DRAW6)


def wild_reverse_draw4() -> Card:
    return Card(Kind.WILD_REVERSE_DRAW4)


def standard_deck(copies: int = 1) -> list[Card]:
    """Reference standard UNO deck (not the unpublished GO WILD composition)."""
    deck: list[Card] = []
    for _ in range(copies):
        for color in Color:
            deck.append(num(color, 0))
            for value in range(1, 10):
                deck.append(num(color, value))
                deck.append(num(color, value))
            for kind in (Kind.SKIP, Kind.REVERSE, Kind.DRAW2):
                deck.append(Card(kind, color=color))
                deck.append(Card(kind, color=color))
        for _ in range(4):
            deck.append(wild())
            deck.append(wild_draw4())
    return deck


def hand_points(hand: Iterable[Card]) -> int:
    return sum(card.points for card in hand)
