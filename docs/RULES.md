# UNO! Mobile — GO WILD mode: rules reference

Researched 2026-12-22 for the Go Wild automation bot. Target app version:
`com.matteljv.uno` **v1.18.8765 (188765)**, Android 13 (Waydroid).

Source hierarchy used below:

1. **Official FAQ API** — `https://mgs.mattel.com/wp-json/open/api/faq/list?gameId=UNO%20Global`
   (the data behind Mattel Game Studios' UNO support page; captured 2026-12-22
   for reference, not redistributed in this repository).
2. **Official UNO! site bulletins** — letsplayuno.com, including the original
   Go Wild announcement and the 2025-08-11 "Wild Weekend Upgrade" bulletin.
3. **Official store listing** — Google Play `com.matteljv.uno` (updated 2026-12-18).
4. **Community sources** (secondary; flagged where used) — Mattel UNO Fandom wiki,
   BlueStacks/KashKick guides, App Store developer replies.

Items marked **[verify in-game]** are not fully pinned down by official sources and
must be confirmed from the live UI before the bot relies on them.

---

## 1. What GO WILD is

- A permanent online 4-player room mode alongside Classic / Quick Play, selectable in
  **Single** (free-for-all) and **2v2** (teams) form. (Official FAQ: Shields entries.)
- **Two UNO decks** are used and there are **more Action cards** than standard UNO.
  (Official FAQ "What is Go Wild mode and how do I play?"; store listing: "house rules
  on, two-deck play, and free winnings up to 1000 times what you put in".)
- It is the mode where **Stacking** is on by default and the exclusive **Discard All**
  card appears. (Official FAQ; original announcement.)
- It is a **coin-stake mode**: coin results are settled **player-to-player**, and the
  lobby shows an **entry fee** in the bottom-right corner that varies by multiplier.
  You can win big or lose your stake. Never spend real money on it from the bot.
- Trophies: gained/lost based on current trophies and the match multiplier; first win
  of the day gives double trophies; trophy milestones are protected floors. (FAQ.)

### Multipliers (as of 2026)

- Since the **2025-08-11** bulletin: standard Go Wild during Wild Weekends keeps
  **4x–600x** multipliers; new **100x / 500x / 1000x** tiers host the rotating
  "Wild Weekend Plus" card rules.
- Store listing advertises "free winnings up to 1000 times what you put in".
- Older 2018 announcement (2x / 8x) is **obsolete**.
- The exact table shown in the lobby (4x, 8x, 20x, 40x, 80x, 200x, 600x, 1000x, …),
  the entry fee for each tier, and the player's current coin balance drive the bot's
  lobby selection. **[verify in-game]**

---

## 2. Match setup

- **4 players**, turns proceed to the next player in the current direction.
- In **2v2**, partners are a team (seating is opposite in standard 2v2); the team wins
  as soon as **either partner empties their hand**. (Store listing: "Help each other
  reduce your hand (or your partner's) to zero as quickly as possible to beat the
  other team"; community.)
- First player is chosen **randomly**. (Official FAQ.)
- Starting hand size and guaranteed cards vary by multiplier on Go Wild according to
  the community wiki (e.g. more starting cards/action cards at low multipliers, fewer
  at high multipliers). **[verify in-game]** — the bot reads its actual hand, so it
  does not depend on a fixed starting-hand assumption.
- Go Wild uses two decks; exact card multiplicities and how many extra action cards /
  Discard All cards are shuffled in are not published by Mattel. **[verify by
  observation]** — the rules engine keeps deck composition configurable.

---

## 3. Standard card effects (base UNO)

| Card | Effect |
|---|---|
| Number 0–9 (colored) | No action. Matches by color or number. |
| Skip (colored) | Next player loses their turn. With 2 players, the player acts again. |
| Reverse (colored) | Reverses turn order. With 2 players, acts like Skip. |
| Draw 2 (colored) | Next player must draw 2 and loses their turn — **unless Stacking applies (always on in Go Wild)**. Matches by color or symbol. |
| Wild | Player chooses the active color. Always playable. |
| Wild Draw 4 | Player chooses the active color; next player draws 4 and loses their turn — **unless Stacking / Wild Punch applies**. Standard legality: may only be played when the player holds **no card of the current active color**; an illegal play can be challenged. Go Wild FAQ mentions the challenge option. |

**Matching:** a colored card can be played if its color equals the active color, or it
has the same symbol/number as the top discard (colored action cards match by symbol
across colors). Wilds are always playable (subject to Wild Draw 4 legality/challenge).
The active color is the top card's color, or the chosen color after a Wild.

**UNO call:** When a player is about to go down to **1 card**, they must call "UNO"
(tap the UNO button) before/while playing the second-to-last card. If they finish
their turn with 1 card without calling, opponents get a short window to catch them;
if caught, the offender draws **2 cards**. (Official FAQ "How do I catch an opponent
for not calling UNO…" and "Why do I keep getting issued two cards even when I push the
UNO button?".) The bot should call UNO whenever it is about to reduce its hand to 1.
Catching opponents is optional for the bot (a good-play bonus, not required to play
legally).

**Wild Draw 4 challenge:** When a Wild Draw 4 is played on you, you can accept the
draw or challenge. If the play was illegal, the offender takes the penalty; if legal,
the challenger takes the penalty (standard UNO: 6 cards; exact app behavior
**[verify in-game]**). The bot defaults to not challenging unless it has strong
evidence the play was illegal.

---

## 4. GO WILD exclusive / special cards and rules

### 4.1 Discard All (colored; Go Wild exclusive)

- Play it to discard **every card in your hand of the color shown on the Discard All
  card**. (Official FAQ + original announcement.)
- Discarded cards are treated as **normal discards**: their actions do **not** trigger
  (a discarded Skip does not skip, a discarded Draw 2 does not draw, etc.).
  (Original announcement.)
- It counts as a colored action card for points (community: action = 20 points).
- If discarding those cards empties your hand, you win immediately.
- Playability: assumed to match the active color (or the same symbol on top);
  **[verify in-game]** whether it can be played on a differently-colored Discard All.

### 4.2 Stacking (always on in Go Wild)

Official FAQ, "What is Go Wild mode and how do I play?":

- If someone plays a **Draw 2**, you may stack a **Draw 2 or a Draw 4** on top of it.
- If someone plays a **Draw 4**, you may only stack another **Draw 4** on top.
- If the stack reaches you and you hold a stack card, **you must play a stack card**
  (you cannot opt to take the draw while holding a legal stack card).
- If you have no stack card, you draw cards equal to the **total accumulated** stack
  at once (e.g. +2 then +2 then +2 → 6 cards), and the stack ends.
- The stack continues around the table to each next player in turn order until someone
  cannot/does not stack. In 2v2 the stack can be passed to your partner — avoid
  dumping a penalty onto your partner if you have any alternative.

**Priority detail (official FAQ "What are the stacking rules for +2 and +4 cards?",
Hot Topics):**

- Facing **+2** and holding **both +2 and +4**: you may only respond with **+2**.
- Facing **+2** with **no +2 but a +4**: you may play the **+4**.
- Facing **+4**: only **+4** stacks.
- This "must use +2 if you have it" priority is stricter than the general Go Wild
  answer; the engine implements it behind a flag (`draw2_priority=True`) and the live
  UI will confirm which options the game actually enables. **[verify in-game]**

Stacking top card: once a +4 is stacked onto a +2, the pending consequence is the sum
of all draw values and the most recent stack card is on top (so the next responder
needs to satisfy the +4 rule). **[verify in-game]** — engine models it this way.

### 4.3 Wild Punch

Official FAQ: "Wild Punch is a wild card. When others play +2 or +4 on you, you can
use this card to change the color and direction, and your opponent will pick up cards
instead. When there is no +2 or +4, it can also be played as a Wild card to change the
color only."

- Normal use: acts as a plain Wild, changes color, turn passes.
- Response use: played in response to a +2/+4 chain instead of stacking; choose a
  color, direction reverses, and the pending draw is redirected back at the opponent
  who played the draw card. **[verify in-game]**: whether the penalty is then final for
  that opponent or can itself be re-stacked, and whether Wild Punch can respond to +6.
- Availability in regular Go Wild vs limited events/Room Mode: the 2025 bulletins refer
  to "Wild Punch Singles" events; the engine supports it whenever it appears on screen.
  **[verify in-game]**

### 4.4 Time Balloon

Official FAQ: "Time Balloon is an action card. When a Time Balloon is played, it will
slowly grow until the pressure is too much. When it pops, the current player draws 2
cards. If additional Time Balloons are played before the first one pops, a random
number of additional balloons will also pop. Each additional balloon that pops will
force the current player to draw 2 more cards."

- Delayed, real-time effect — whoever's turn it is when a balloon pops draws 2 per pop.
- Additional balloons played before the first pop can cause extra random pops.
- The bot cannot predict random pops; it must re-read its hand after any draw
  animation. **[verify in-game]** exact card color/points and timings.

### 4.5 Wild Trick

Official FAQ: "Wild Trick is an action card. When the card is played, Jack-in-the-Box
will appear on the draw pile. When a player needs to draw a card, the Jack-in-the-Box
will be triggered, and the player will draw an additional 3 cards. This card will be
available during Wild Wild Weekends, and can be unlocked in Room Mode."

- One-shot trap on the draw pile: the next draw event draws **+3 extra** cards.
- Engine default: triggers on the next draw event (voluntary draw or forced
  stack/balloon draw). **[verify in-game]** whether voluntary draws trigger it and
  whether multiple Wild Tricks stack.

### 4.6 Double Discard All

Official FAQ: "The Double Discard All is a special action card. When played, it lets
you discard all cards of the two colors shown on the card's face." Also in Play with
Friends / Room Mode.

- Discards all remaining cards of both shown colors (same "actions are lost" logic as
  Discard All). Which color becomes active afterwards: **[verify in-game]** (engine
  lets the player choose one of the two).

### 4.7 Wild Weekend / Wild Weekend Plus (limited-time variants)

- **Wild Weekends:** more action cards in Go Wild plus new rules; up to 600x coins.
- **Wild Weekend Plus** (started 2025-03-28 weekend, from official bulletins): weekly
  rotating rules at 100x / 500x / 1000x multipliers. First card: **Wild +6** (Wild
  Draw Six). Subsequent cards reported: Wild Reverse Draw 4 / Draw 6, Wild Discard
  All, Wild Reverse Punch, etc. (community wiki).
- These are event variants, not the permanent 4x–600x Go Wild ruleset. The bot reads
  the lobby and avoids event tiers unless explicitly enabled. The rules engine
  includes forward-compatible hooks for Wild Draw 6 (+6 stacks only with +6 by
  default assumption) but the live UI must confirm. **[verify in-game]**

### 4.8 Shields (risk protection)

Official FAQ:

- **Gold Shields** = Go Wild **Single**; **Green Shields** = Go Wild **2v2**.
- The number printed on the shield is the **multiplier** it applies to; it only works
  at that matching multiplier and mode.
- Apply it next to Start; a green checkmark confirms it is active. Shields are visible
  to other players.
- One shield = **one match**, consumed win or lose. If you lose while shielded you lose
  **no coins**; the winner is still paid in full by the system. If you win, you earn
  full coins. Obtained from the store, UNO Road, and events.
- Bot policy: never buy shields or coins; may optionally use a shield only if the user
  enables it and one is already owned at the chosen multiplier. **[verify in-game]**

---

## 5. End of match, timer, scoring, and settlement

- **Timer:** community sources (wiki / reviews, via Mattel163 replies) put Go Wild at
  roughly a **3-minute** match clock, with turn timeouts burning a rope under the
  active player. **[verify in-game]** exact duration and display.
- **If nobody empties their hand before time expires:** the player/team with the
  **lowest total remaining card points** wins (outright win pays more); tie-breaks
  **[verify in-game]**. Official FAQ has a separate "hand points" ranking answer that
  appears to belong to another event/mode (it speaks of negative hand points), so it
  is not used for Go Wild until observed.
- **Card point values** (Mattel163 reply via App Store / community):
  - Number cards = face value (0–9)
  - Action cards (Skip, Reverse, Draw 2, Discard All, Time Balloon, …) = **20**
  - Wilds (Wild, Wild Draw 4, Wild Punch, …) = **50**
- **Coin payout:** winnings/losses are based on the remaining hand's point values
  multiplied by the room multiplier (e.g. a 50-point Wild at 40x = 2,000 coins),
  minus the entry fee as displayed in the lobby. Exact net formula and cap
  **[verify in-game / settlement screen]**.
- **Player-to-player settlement:** the system does not collect or distribute coins;
  losers' coins go to winners. If an opponent is bankrupt, winners do not receive
  their full winnings. In 2v2 each player's coins are settled **independently** —
  you never cover a teammate's loss. (Official FAQ "Match Settlement Rules".)
- **Entry fee:** shown in the bottom-right of the lobby, varies by multiplier, taken
  into account before entering. **[verify in-game]** whether it is an upfront stake,
  a cap, or deducted at settlement.

---

## 6. Bot policy derived from the rules

1. **Never spend real money**: no purchases, no ads-for-coins if avoidable, no buying
   shields/coins. Only play with the account's existing coin balance.
2. **Stake safety**: default to the **lowest available Go Wild multiplier**, enforce a
   configurable `--min-coins-floor` (stop before dropping below it), `--max-matches`,
   and `--max-loss`. Start with a single dry-run/observe mode before letting the bot
   tap.
3. **Mode**: default **Single** (free-for-all) first; 2v2 support is team-aware
   (never Skip/Draw/stack onto partner if avoidable, set colors the partner uses).
4. **Stacking**: comply with the official must-stack rule; when facing +2 with both
   +2 and +4, the engine offers +2 first; hold one stack card as insurance when
   possible; stack onto opponents, never intentionally onto partner.
5. **UNO**: call UNO whenever the hand is about to drop to 1 card; never miss it.
6. **Timeout awareness**: near the clock, shed high-point cards (Wilds = 50, actions =
   20) even if it means drawing, and go out immediately when possible.
7. **Legality**: only play Wild Draw 4 as a Wild when no card of the active color is
   held (avoids challenge penalties); decline challenges unless evidence is strong.
8. **Risk notice**: automating live online play can violate Mattel's Terms of Service
   and/or get the account restricted, and Go Wild involves coin stakes. Use at your
   own discretion; the bot is intentionally observable and stoppable (Ctrl-C / kill).

---

## 7. Live-UI verification (2026-12-22, UNO! v1.18.8765)

Observed on Waydroid (Android 13 x86_64) with libhoudini, UNO! v1.18.8765:

- **Unlock gate:** a new guest starts with 500 coins. The GO WILD lobby card is
  hidden until **25 trophies**; at 16 trophies the tooltip read "Win 9 more
  trophies to unlock GoWild!". Once unlocked, GO WILD appears as the middle lobby
  card (Classic Mode / GO WILD / Play With Friends); the next unlock tooltip
  refers to UNO Cup.
- **Room layout:** GO WILD room has **Single** and **2v2** tabs.
  **×2** is selected/unlocked and shows "≥200" coins; ×4 is locked with "Win 13
  trophies to unlock" (45 total), ×8 with "Win 23" (55), ×20 with "Win 43" (75).
  The button reads "Quick Start Go Wild ×2 Single" / "×2 2v2".
- **Entry cost:** the confirmation screen ("GO WILD ×2", Start, shield slot with a
  buy "+", bottom-right "Cost: 30 coins") deducts **30 coins upfront** for ×2
  Single. The adjacent shield button is a purchase entry point — the bot must not
  tap it.
- **In-game Rules (verbatim):**
  - Stack: "+2 and Wild +4 cards can be stacked. +2 can only be stacked on +2. If
    a player has no card to stack on their turn, they must draw cards equal in
    number to the total value of stacked cards played. When stacking, cards with
    smaller stack value must be played first." (i.e. +2 before +4 when holding
    both; +4 only stacks on +2 when no +2 is held; +4 chains accept +4.)
  - Discard All: "With this card, you can discard all your cards of the same color
    in one turn." The card face icon is a fan of cards with an arrow; it appears
    as a colored card alongside normal action cards.
- **Points / winning:** numbers = face value, action cards = 20, Wild and Wild +4 =
  50; the UI shows them as negative hand points (e.g. -99 total). The player who
  empties their hand first, or has the **highest hand value** (i.e. lowest
  remaining points) when the 3:00 match clock expires, wins; other players are
  ranked by hand points. A per-turn timer runs ~15 s (rope/glow under the active
  avatar's cards), and a timed-out turn triggers the game's built-in auto-play
  ("Played by computer." / "Cancel", with banner "Time out. Next time your game
  will be played automatically."). The bot uses its own play; auto-play is only a
  safety fallback.
- **Starting hands observed:** Classic Single = 6 cards; GO WILD ×2 Single = 7
  cards. GO WILD hand included a Wild Draw 4, a Discard All, and several same-color
  cards; the live hand is 3D-rendered with upright, overlapping cards whose top-left
  index is visible.
- **Coin settlement — Single:** in-game help (Classic) says a loser loses their own
  hand points × multiplier (e.g. 90 × 2 = 180). Observed in a GO WILD ×2 Single
  win: the payout matched **sum(opponents' remaining hand points) × 2**, with the
  30-coin entry cost deducted upfront. Winners collect from opponents
  player-to-player.
- **Coin settlement — 2v2 (in-game help, verbatim):** "When defeated, in the 2v2
  Mode you will lose (YOUR POINTS + TEAMMATE'S POINTS) × MULTIPLIER coins." Example:
  at ×2 with 90 + 100 points, each of the two losers loses 380 coins; the winning
  team gains 380 coins each. Each player settles from their own balance (bankruptcy
  does not shift the debt to the teammate).
- **Trophies:** Classic win = +16 (first win of the day double), then +8; GO WILD ×2
  win = +10. GO WILD ×4 unlocks at 45 trophies.
- **Post-match flow:** WIN/LOSE screen with "Play Again" and back arrow; back arrow
  goes to the room screen, then the lobby. Reward popups (avatar/quick phrases/
  frames) require "Claim"; event promos (e.g. Shrek) require the "X". Daily quest
  "Play Matches 3/5" awards 100 coins on completion.


### Additional live-verified details (2026-12-22)

- **Wild +4 challenge prompt (UI text observed):** "Does <player> still have a
  <Color> card?" with buttons **NO / Draw Cards** and **YES / Challenge**, plus
  the note **"Correct +0, Wrong +6"**. The bot always picks **NO / Draw Cards**
  (accepts the 4-card draw rather than challenging).
- **Wild card input:** tapping a Wild/Wild+4 can first **raise/select** the card
  (the hand shifts and a neighboring card may be momentarily occluded); the color
  wheel then appears and the chosen color segment must be tapped. The bot handles
  both the single-tap and raise-then-pick flows and keeps the intended color.
- **Stack prompt:** when facing a +2 and holding a legal +2, the game visually
  raises/highlights the stack card at the end of the hand (observed with top red
  +2 and a raised blue +2). The engine also treats stacking as mandatory while a
  legal stack card is held.
- **Discard All live behavior:** playing a blue Discard All with several blue
  cards in hand discarded the other blue cards (including a blue number and a
  blue reverse with no effect triggered) and kept non-blue cards; later a red
  Discard All play brought the hand down to one card after calling UNO.
- **UNO reminder tutorial:** after calling UNO, a one-time banner can appear
  ("Hit the UNO button BEFORE playing your second-to-last card!") — it is
  informational and clears on its own.
- **Built-in auto-play:** after a turn times out, the banner "Time out. Next time
  your game will be played automatically." appears and the game's computer plays
  that turn (and subsequent timed-out turns). The bot uses this only as a
  fallback when screen recognition is uncertain, never as its primary play.
- **Ads / interstitials:** leaving the result screen can launch a Google Ads
  `AdActivity` with a "Close" button; startup also shows purchase/event popups.
  The bot only taps verified Close/Claim-free controls and never taps Buy or
  TV-icon "watch ad" claim buttons. It stops safely on unknown screens.
- **Memory:** UNO's RSS reached ~1.17 GB and Android's lowmemorykiller killed it
  mid-match once on this Waydroid setup. The runner now force-stops Aurora and
  runs `am kill-all` before starting a match.

## 8. Open questions to verify from the live game UI

- [x] Exact lobby options for Go Wild in v1.18.8765: Single vs 2v2, visible
      multipliers, entry fee display, starting coin balance for a fresh account.
- [x] Unlock requirement: 25 trophies; starting balance 500 coins.
- [x] Login: guest account works; age gate, EULA/privacy, notifications/permissions,
      profile name/avatar, then Classic unlock chain (3 Classic matches to 32 trophies).
      The 3-match quest gives 50 coins, the 3/5 quest 100 coins.
- [x] Active player = golden glowing avatar border + glowing hand; ~15 s turn timer;
      3:00 match clock. Turn timeout triggers built-in auto-play.
- [~] Facing +2 with a legal stack card raises/highlights that card; engine enforces must-stack.
- [ ] Stack resolution for +2 with both +2 and +4 (which buttons/options the app offers).
- [x] Wild Draw 4 challenge UI: NO/Draw Cards vs YES/Challenge, Correct +0 / Wrong +6; bot taps NO.
- [~] Discard All effect confirmed live (dumped blue cards; action effects ignored).
      Exact tap/UNO timing when dumping to one card still to confirm in bot test.
- [~] 3:00 clock and points rule confirmed in help; live timeout tie-break still to observe.
- [ ] Card-face visuals for every card in the Go Wild deck (for CV templates).
- [ ] Whether Wild Punch / Time Balloon / Wild Trick / Double Discard All appear in
      the standard 4x–600x tiers or only in event/Room/Weekend tiers (none seen in
      standard x2/x4 Single hands during testing).
- [ ] Exact settlement math and whether entry fee is upfront or deducted at the end.
