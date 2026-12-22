import unittest

from uno_bot.cards import (
    Card,
    Color,
    Kind,
    discard_all,
    double_discard_all,
    draw2,
    num,
    reverse,
    skip,
    standard_deck,
    time_balloon,
    wild,
    wild_draw4,
    wild_draw6,
    wild_punch,
    wild_reverse_draw4,
    wild_trick,
)
from uno_bot.engine import GameOptions, GameState, IllegalMove, PendingStack
from uno_bot.strategy import Strategy

R, Y, G, B = Color.RED, Color.YELLOW, Color.GREEN, Color.BLUE


def state(hands, top=None, color=None, cur=0, direction=1, teams=None, draw=None, opts=None):
    return GameState(
        hands=[list(h) for h in hands],
        top=top,
        current_color=color,
        current_player=cur,
        direction=direction,
        teams=teams,
        draw_pile=list(draw or []),
        options=opts or GameOptions(),
    )


class CardAndMatchingTests(unittest.TestCase):
    def test_points(self):
        self.assertEqual(num(R, 7).points, 7)
        self.assertEqual(skip(R).points, 20)
        self.assertEqual(draw2(R).points, 20)
        self.assertEqual(discard_all(R).points, 20)
        self.assertEqual(wild().points, 50)
        self.assertEqual(wild_draw4().points, 50)
        self.assertEqual(wild_punch().points, 50)
        self.assertEqual(double_discard_all(R, B).points, 20)

    def test_standard_deck_is_108(self):
        self.assertEqual(len(standard_deck()), 108)

    def test_matching_color_number_symbol(self):
        st = state([[num(R, 5), num(B, 7), num(G, 5), skip(R), wild()], [num(Y, 1)]], top=num(B, 5), color=B)
        legal = st.legal_plays(0)
        self.assertIn(num(R, 5), legal)   # number match
        self.assertIn(num(B, 7), legal)   # color match
        self.assertIn(num(G, 5), legal)   # number match
        self.assertNotIn(skip(R), legal)  # neither color nor symbol
        self.assertIn(wild(), legal)

    def test_wild4_legality(self):
        st = state([[wild_draw4(), num(B, 2)], [num(R, 1)]], top=num(B, 9), color=B)
        self.assertFalse(st.wild4_is_legal(0))
        self.assertEqual(st.legal_plays(0), [num(B, 2)])
        with self.assertRaises(IllegalMove):
            st.play(0, wild_draw4(), chosen_color=R)
        # Legal once no active-color card remains.
        st2 = state([[wild_draw4(), num(R, 2)], [num(R, 1)]], top=num(B, 9), color=B)
        self.assertTrue(st2.wild4_is_legal(0))
        self.assertIn(wild_draw4(), st2.legal_plays(0))


class EffectTests(unittest.TestCase):
    def test_skip_advances_two(self):
        st = state([[skip(R), num(B, 9)], [num(B, 1)], [num(B, 2)], [num(B, 3)]], top=num(R, 4), color=R)
        st.play(0, skip(R))
        self.assertEqual(st.current_player, 2)

    def test_reverse_four_players(self):
        st = state([[reverse(R), num(B, 9)], [num(B, 1)], [num(B, 2)], [num(B, 3)]], top=num(R, 4), color=R)
        st.play(0, reverse(R))
        self.assertEqual(st.direction, -1)
        self.assertEqual(st.current_player, 3)

    def test_reverse_two_players_acts_like_skip(self):
        st = state([[reverse(R), num(B, 1)], [num(B, 2)]], top=num(R, 4), color=R)
        st.play(0, reverse(R))
        self.assertEqual(st.current_player, 0)
        self.assertEqual(st.direction, -1)

    def test_wild_sets_color(self):
        st = state([[wild(), num(B, 1)], [num(B, 2)]], top=num(R, 4), color=R)
        st.play(0, wild(), chosen_color=G)
        self.assertEqual(st.current_color, G)
        self.assertEqual(st.current_player, 1)

    def test_discard_all_dumps_color_and_ignores_actions(self):
        st = state(
            [[discard_all(R), num(R, 9), skip(R), num(B, 3), wild()], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 5),
            color=R,
        )
        st.play(0, discard_all(R))
        self.assertEqual(st.hands[0], [num(B, 3), wild()])
        # Actions on discarded cards did not trigger: next is player 1.
        self.assertEqual(st.current_player, 1)
        self.assertIsNone(st.pending)
        self.assertEqual(st.current_color, R)

    def test_discard_all_can_win(self):
        st = state([[discard_all(R), skip(R), num(R, 9)], [num(B, 1)]], top=num(R, 5), color=R)
        st.play(0, discard_all(R))
        self.assertTrue(st.ended)
        self.assertEqual(st.winner, 0)

    def test_double_discard_all(self):
        st = state(
            [[double_discard_all(R, B), num(R, 5), num(B, 5), num(G, 5), wild()], [num(Y, 1)]],
            top=num(R, 2),
            color=R,
        )
        st.play(0, double_discard_all(R, B), chosen_color=B)
        self.assertEqual(st.hands[0], [num(G, 5), wild()])
        self.assertEqual(st.current_color, B)

    def test_time_balloon_and_wild_trick(self):
        st = state(
            [[time_balloon(R), wild_trick()], [num(R, 1)], [num(R, 2)], [num(R, 3)]],
            top=num(R, 9),
            color=R,
            draw=[num(B, 1), num(B, 2), num(B, 3), num(B, 4)],
        )
        st.play(0, time_balloon(R))
        self.assertEqual(st.balloons, 1)
        st.current_player = 0
        st.hands[0] = [wild_trick(), num(R, 7)]
        st.top = num(R, 9)
        st.current_color = R
        st.play(0, wild_trick(), chosen_color=Y)
        self.assertTrue(st.jack_in_box)
        n = st.pop_balloons(extra_pops=1, player=1)
        self.assertEqual(n, 4)
        self.assertEqual(len(st.hands[1]), 5)


class StackingTests(unittest.TestCase):
    def test_draw2_stacks_and_must_stack(self):
        hands = [
            [draw2(R), num(Y, 9)],
            [draw2(G), wild_draw4(), num(B, 1)],
            [num(Y, 1)],
            [num(Y, 2)],
        ]
        draw = [num(B, i % 10) for i in range(12)]
        st = state(hands, top=num(R, 3), color=R, draw=draw)
        st.play(0, draw2(R))
        self.assertIsNotNone(st.pending)
        self.assertEqual(st.pending.total, 2)
        self.assertEqual(st.current_player, 1)
        # Facing +2 with both +2 and +4: priority rule allows only +2.
        self.assertEqual(st.stack_options(1), [draw2(G)])
        self.assertEqual(st.legal_plays(1), [draw2(G)])
        self.assertFalse(st.can_draw(1))
        with self.assertRaises(IllegalMove):
            st.play(1, wild_draw4(), chosen_color=R)
        # Stacking +2 makes total 4 and passes to player 2.
        st.play(1, draw2(G))
        self.assertEqual(st.pending.total, 4)
        self.assertEqual(st.current_player, 2)
        # Player 2 has no stack card -> must draw the whole 4.
        self.assertEqual(st.legal_plays(2), [])
        self.assertTrue(st.can_draw(2))
        st.draw_pending(2)
        self.assertEqual(len(st.hands[2]), 5)
        self.assertIsNone(st.pending)
        self.assertEqual(st.current_player, 3)

    def test_draw2_accepts_wild4_when_no_draw2(self):
        st = state([[draw2(R), num(Y, 9)], [wild_draw4(), num(G, 1)], [num(Y, 1)], [num(Y, 2)]], top=num(R, 3), color=R)
        st.play(0, draw2(R))
        self.assertEqual(st.stack_options(1), [wild_draw4()])
        st.play(1, wild_draw4(), chosen_color=B)
        self.assertEqual(st.pending.kind, Kind.WILD_DRAW4)
        self.assertEqual(st.pending.total, 6)
        self.assertEqual(st.current_color, B)

    def test_draw4_only_answered_by_draw4(self):
        st = state(
            [[wild_draw4(), num(Y, 9)], [draw2(G), wild_draw4(), wild_punch()], [num(Y, 1)], [num(Y, 2)]],
            top=num(R, 3),
            color=R,
            draw=[num(B, 1)] * 8,
        )
        st.play(0, wild_draw4(), chosen_color=R)
        opts = st.stack_options(1)
        self.assertIn(wild_draw4(), opts)
        self.assertIn(wild_punch(), opts)
        self.assertNotIn(draw2(G), opts)
        st.play(1, wild_draw4(), chosen_color=G)
        self.assertEqual(st.pending.total, 8)
        self.assertEqual(st.current_player, 2)
        st.draw_pending(2)
        self.assertEqual(len(st.hands[2]), 9)

    def test_wild_punch_reflects_stack_to_attacker(self):
        st = state(
            [[draw2(R), num(B, 1)], [wild_punch(), num(Y, 1)], [num(Y, 2)], [num(Y, 3)]],
            top=num(R, 3),
            color=R,
            draw=[num(B, 5), num(B, 6)],
        )
        st.play(0, draw2(R))
        # P1 has wild punch; it is a legal stack response.
        self.assertEqual(st.stack_options(1), [wild_punch()])
        st.play(1, wild_punch(), chosen_color=G)
        self.assertIsNone(st.pending)
        self.assertEqual(st.direction, -1)
        self.assertEqual(st.current_color, G)
        self.assertEqual(len(st.hands[0]), 1 + 2)  # original num(B,1) + 2 drawn
        self.assertEqual(st.current_player, 3)     # P0 drew & lost turn; next in -dir is P3

    def test_wild_punch_as_plain_wild(self):
        st = state([[wild_punch(), num(B, 1)], [num(B, 2)]], top=num(R, 4), color=R)
        st.play(0, wild_punch(), chosen_color=Y)
        self.assertEqual(st.current_color, Y)
        self.assertIsNone(st.pending)
        self.assertEqual(st.current_player, 1)

    def test_wild_draw6_stacking(self):
        st = state(
            [[wild_draw6(), num(Y, 9)], [wild_draw6(), num(R, 1)], [num(Y, 1)], [num(Y, 2)]],
            top=num(R, 3),
            color=R,
            draw=[num(B, 1)] * 12,
        )
        st.play(0, wild_draw6(), chosen_color=B)
        self.assertEqual(st.pending.total, 6)
        self.assertEqual(st.stack_options(1), [wild_draw6()])
        st.play(1, wild_draw6(), chosen_color=B)
        self.assertEqual(st.pending.total, 12)
        st.draw_pending(2)
        self.assertEqual(len(st.hands[2]), 13)


class UnoAndDrawTests(unittest.TestCase):
    def test_uno_call_prevents_catch(self):
        st = state([[num(R, 5), num(B, 3)], [num(B, 1)], [num(B, 2)], [num(B, 3)]], top=num(R, 9), color=R)
        self.assertTrue(st.call_uno(0))
        st.play(0, num(R, 5))
        self.assertEqual(len(st.hands[0]), 1)
        self.assertFalse(st.vulnerable[0])
        self.assertFalse(st.catch_player(1, 0))
        self.assertEqual(len(st.hands[0]), 1)

    def test_missed_uno_can_be_caught_for_two(self):
        st = state(
            [[num(R, 5), num(B, 3)], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
            draw=[num(G, 1), num(G, 2)],
        )
        st.play(0, num(R, 5))
        self.assertTrue(st.vulnerable[0])
        self.assertTrue(st.catch_player(1, 0))
        self.assertEqual(len(st.hands[0]), 3)
        self.assertFalse(st.vulnerable[0])

    def test_draw_then_play_only_drawn_card(self):
        drawn = num(R, 4)
        st = state(
            [[num(B, 1)], [num(B, 2)]],
            top=num(R, 9),
            color=R,
            draw=[drawn, num(G, 5)],
        )
        cards = st.draw_voluntary(0)
        self.assertEqual(cards, [drawn])
        self.assertEqual(st.drawn_card, drawn)
        self.assertEqual(st.legal_plays(0), [drawn])
        with self.assertRaises(IllegalMove):
            st.play(0, num(B, 1))
        self.assertFalse(st.can_draw(0))
        st.play(0, drawn)
        self.assertEqual(st.current_player, 1)

    def test_draw_unplayable_auto_passes(self):
        st = state([[num(B, 1)], [num(B, 2)]], top=num(R, 9), color=R, draw=[num(G, 5), num(G, 6)])
        st.draw_voluntary(0)
        self.assertTrue(st.finish_draw_if_stuck())
        self.assertEqual(st.current_player, 1)

    def test_jack_in_box_adds_three_on_draw(self):
        st = state(
            [[num(B, 1)], [num(B, 2)]],
            top=num(R, 9),
            color=R,
            draw=[wild_trick(), num(G, 1), num(G, 2), num(G, 3), num(G, 4), num(G, 5)],
        )
        # Simulate Wild Trick already on the pile.
        st.jack_in_box = True
        cards = st.draw_voluntary(0)
        self.assertEqual(len(cards), 4)
        self.assertEqual(len(st.hands[0]), 5)
        self.assertEqual(st.drawn_card, cards[0])
        self.assertFalse(st.jack_in_box)


class EndAndScoringTests(unittest.TestCase):
    def test_go_out_wins(self):
        st = state([[num(R, 5)], [num(B, 1)], [num(B, 2)], [num(B, 3)]], top=num(R, 9), color=R)
        st.play(0, num(R, 5))
        self.assertTrue(st.ended)
        self.assertEqual(st.winner, 0)
        self.assertEqual(st.finish_order[0], 0)

    def test_timeout_lowest_points_wins(self):
        st = state(
            [[wild(), num(R, 1)], [num(B, 1)], [num(B, 9), num(B, 8)], [num(B, 5)]],
            top=num(R, 9),
            color=R,
        )
        w = st.end_by_timeout()
        self.assertEqual(w, 1)  # 1 point beats 5, 17, 51
        self.assertTrue(st.ended_by_timeout)

    def test_timeout_2v2_team_totals(self):
        teams = {0: 0, 1: 1, 2: 0, 3: 1}
        st = state(
            [[num(R, 8)], [num(B, 5)], [num(R, 1)], [num(B, 1)]],
            top=num(R, 9),
            color=R,
            teams=teams,
        )
        w = st.end_by_timeout()
        self.assertEqual(st.winning_team, 1)  # team1 = 5+1=6 < team0 = 8+1=9
        self.assertEqual(st.team_of(w), 1)

    def test_coin_delta_zero_sum_single(self):
        st = state(
            [[num(R, 5)], [num(B, 1), num(B, 2)], [num(B, 3)], [wild()]],
            top=num(R, 9),
            color=R,
        )
        st.play(0, num(R, 5))
        deltas = [st.estimated_coin_delta(p, 4) for p in range(4)]
        self.assertEqual(sum(deltas), 0)
        self.assertEqual(deltas[0], (3 + 3 + 50) * 4)
        self.assertEqual(deltas[3], -50 * 4)


    def test_coin_delta_2v2_verified_formula(self):
        teams = {0: 0, 1: 1, 2: 0, 3: 1}
        st = state(
            [[num(R, 5)], [num(B, 4), num(B, 1)], [num(R, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
            teams=teams,
        )
        st.play(0, num(R, 5))
        # Losing team (1,3) has 5 + 3 = 8 points; each loser pays 8*2 = 16,
        # each winner receives 16: two winners +32, two losers -32 = zero-sum.
        deltas = [st.estimated_coin_delta(p, 2) for p in range(4)]
        self.assertEqual(deltas, [16, -16, 16, -16])
        self.assertEqual(sum(deltas), 0)

    def test_wild4_challenge_penalties(self):
        st = state([[wild_draw4()], [num(R, 1)]], top=num(R, 9), color=R, draw=[num(B, 1)] * 12)
        # Played legally: holder had no red card.
        st.play(0, wild_draw4(), chosen_color=B)
        self.assertTrue(st.last_wild4_legal)
        self.assertEqual(st.challenge_wild4(1, 0), 6)
        self.assertEqual(st.challenge_wild4(1, 0, legal=False), 4)


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.s = Strategy()

    def test_draw_when_no_legal_play(self):
        st = state([[num(B, 1)], [num(B, 2)]], top=num(R, 9), color=R, draw=[num(G, 5)])
        d = self.s.choose(st, 0)
        self.assertEqual(d.action, "draw")

    def test_takes_stack_when_no_stack_card(self):
        st = state([[num(B, 1)], [num(B, 2)]], top=num(R, 3), color=R, draw=[num(G, 5)] * 4)
        st.pending = PendingStack(kind=Kind.DRAW2, total=2, last_by=1)
        st.current_player = 0
        d = self.s.choose(st, 0)
        self.assertEqual(d.action, "stack_draw")

    def test_calls_uno_at_two_cards(self):
        st = state(
            [[num(R, 5), num(B, 3)], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
        )
        d = self.s.choose(st, 0)
        self.assertEqual(d.action, "play")
        self.assertTrue(d.call_uno)

    def test_plays_discard_all_over_single_card(self):
        hand = [discard_all(R), num(R, 1), num(R, 7), skip(R), num(B, 3), num(Y, 2)]
        st = state(
            [hand, [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
        )
        d = self.s.choose(st, 0)
        self.assertEqual(d.card, discard_all(R))

    def test_wild_color_choice_majority(self):
        hand = [wild(), num(R, 1), num(R, 2), num(R, 3), num(B, 4), num(G, 5)]
        st = state([hand, [num(B, 1)], [num(B, 2)], [num(B, 3)]], top=num(Y, 9), color=Y)
        d = self.s.choose(st, 0)
        self.assertEqual(d.card, wild())
        self.assertEqual(d.color, R)

    def test_2v2_skip_opponent_next_is_good(self):
        teams = {0: 0, 1: 1, 2: 0, 3: 1}  # partner of P0 is P2
        st = state(
            [[skip(R), num(R, 5)], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
            teams=teams,
        )
        d = self.s.choose(st, 0)
        # P1 (next, an opponent) is skipped, so partner P2 gets the turn.
        self.assertEqual(d.card, skip(R))

    def test_2v2_avoids_skipping_partner_when_partner_is_next(self):
        teams = {0: 0, 3: 0, 1: 1, 2: 1}  # partner of P0 is P3
        st = state(
            [[skip(R), num(R, 5)], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
            teams=teams,
            direction=-1,  # P0 -> P3 (partner) is next
            cur=0,
        )
        d = self.s.choose(st, 0)
        self.assertEqual(d.card, num(R, 5))

    def test_2v2_draw2_targets_opponent_not_partner(self):
        teams = {0: 0, 3: 0, 1: 1, 2: 1}
        st = state(
            [[draw2(R), num(R, 5)], [num(B, 1)], [num(B, 2)], [num(B, 3)]],
            top=num(R, 9),
            color=R,
            teams=teams,
            direction=-1,  # next is partner P3
        )
        d = self.s.choose(st, 0)
        self.assertEqual(d.card, num(R, 5))

    def test_facing_stack_uses_draw2_over_wild4(self):
        teams = {0: 0, 2: 0, 1: 1, 3: 1}  # P1 faces stack; next P2 is opponent
        st = state(
            [[draw2(R), num(Y, 9)], [draw2(G), wild_draw4()], [num(Y, 1)], [num(Y, 2)]],
            top=num(R, 3),
            color=R,
            teams=teams,
        )
        st.play(0, draw2(R))
        d = self.s.choose(st, 1)
        self.assertEqual(d.card, draw2(G))

    def test_wild_punch_reflect_when_stack_aimed_at_opponent(self):
        teams = {0: 0, 2: 0, 1: 1, 3: 1}
        st = state(
            [[draw2(R), num(Y, 9)], [wild_punch(), num(Y, 1)], [num(Y, 2)], [num(Y, 3)]],
            top=num(R, 3),
            color=R,
            teams=teams,
            draw=[num(B, 5), num(B, 6)],
        )
        st.play(0, draw2(R))
        d = self.s.choose(st, 1)
        self.assertEqual(d.card, wild_punch())
        self.assertIsNotNone(d.color)


if __name__ == "__main__":
    unittest.main()
