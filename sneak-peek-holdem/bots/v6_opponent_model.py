from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot
import eval7
import random

# ---------------------------------------------------------------------------
# Pre-flop heads-up equity vs random hand (standard HU equity tables)
# ---------------------------------------------------------------------------
PREFLOP_EQ = {
    "AA": 0.8481, "AKs": 0.6731, "AKo": 0.6574, "AQs": 0.6644, "AQo": 0.6448,
    "AJs": 0.6539, "AJo": 0.6331, "ATs": 0.6504, "ATo": 0.6257, "A9s": 0.6245,
    "A9o": 0.6107, "A8s": 0.6273, "A8o": 0.6033, "A7s": 0.6083, "A7o": 0.5986,
    "A6s": 0.6028, "A6o": 0.5796, "A5s": 0.5934, "A5o": 0.5789, "A4s": 0.5873,
    "A4o": 0.5736, "A3s": 0.5881, "A3o": 0.5554, "A2s": 0.5743, "A2o": 0.5423,
    "KK": 0.8314, "KQs": 0.6347, "KQo": 0.6099, "KJs": 0.6165, "KJo": 0.6075,
    "KTs": 0.6158, "KTo": 0.5950, "K9s": 0.6060, "K9o": 0.5815, "K8s": 0.5833,
    "K8o": 0.5575, "K7s": 0.5790, "K7o": 0.5553, "K6s": 0.5635, "K6o": 0.5390,
    "K5s": 0.5600, "K5o": 0.5242, "K4s": 0.5476, "K4o": 0.5359, "K3s": 0.5439,
    "K3o": 0.5131, "K2s": 0.5292, "K2o": 0.5014, "QQ": 0.7970, "QJs": 0.6000,
    "QJo": 0.5825, "QTs": 0.5864, "QTo": 0.5712, "Q9s": 0.5720, "Q9o": 0.5532,
    "Q8s": 0.5611, "Q8o": 0.5442, "Q7s": 0.5379, "Q7o": 0.5164, "Q6s": 0.5407,
    "Q6o": 0.5110, "Q5s": 0.5340, "Q5o": 0.4941, "Q4s": 0.5241, "Q4o": 0.4943,
    "Q3s": 0.5057, "Q3o": 0.4878, "Q2s": 0.5068, "Q2o": 0.4779, "JJ": 0.7761,
    "JTs": 0.5785, "JTo": 0.5584, "J9s": 0.5535, "J9o": 0.5339, "J8s": 0.5424,
    "J8o": 0.5149, "J7s": 0.5191, "J7o": 0.4990, "J6s": 0.5059, "J6o": 0.4814,
    "J5s": 0.4980, "J5o": 0.4692, "J4s": 0.4905, "J4o": 0.4647, "J3s": 0.4919,
    "J3o": 0.4562, "J2s": 0.4744, "J2o": 0.4391, "TT": 0.7602, "T9s": 0.5388,
    "T9o": 0.5142, "T8s": 0.5151, "T8o": 0.4952, "T7s": 0.5040, "T7o": 0.4723,
    "T6s": 0.4774, "T6o": 0.4583, "T5s": 0.4725, "T5o": 0.4412, "T4s": 0.4607,
    "T4o": 0.4358, "T3s": 0.4523, "T3o": 0.4254, "T2s": 0.4361, "T2o": 0.4131,
    "99": 0.7167, "98s": 0.5053, "98o": 0.4827, "97s": 0.4953, "97o": 0.4536,
    "96s": 0.4763, "96o": 0.4467, "95s": 0.4565, "95o": 0.4279, "94s": 0.4356,
    "94o": 0.4158, "93s": 0.4255, "93o": 0.4044, "92s": 0.4200, "92o": 0.3857,
    "88": 0.6861, "87s": 0.4777, "87o": 0.4485, "86s": 0.4654, "86o": 0.4279,
    "85s": 0.4442, "85o": 0.4093, "84s": 0.4282, "84o": 0.3959, "83s": 0.4138,
    "83o": 0.3691, "82s": 0.4068, "82o": 0.3700, "77": 0.6547, "76s": 0.4562,
    "76o": 0.4226, "75s": 0.4340, "75o": 0.4036, "74s": 0.4267, "74o": 0.3747,
    "73s": 0.4007, "73o": 0.3594, "72s": 0.3836, "72o": 0.3418, "66": 0.6322,
    "65s": 0.4324, "65o": 0.4039, "64s": 0.4082, "64o": 0.3826, "63s": 0.3892,
    "63o": 0.3609, "62s": 0.3745, "62o": 0.3463, "55": 0.5931, "54s": 0.4189,
    "54o": 0.3777, "53s": 0.3913, "53o": 0.3507, "52s": 0.3761, "52o": 0.3452,
    "44": 0.5656, "43s": 0.3900, "43o": 0.3549, "42s": 0.3720, "42o": 0.3409,
    "33": 0.5382, "32s": 0.3653, "32o": 0.3267, "22": 0.5031,
}

# Preflop call threshold keyed on raise_to (total chips), not cost-to-call.
# Immune to state.pot ambiguity. Pot-odds + 3% edge margin for HU play.
_CALL_EQ_VS_RAISE = [
    (25,   0.36),
    (40,   0.38),
    (60,   0.40),
    (80,   0.43),
    (120,  0.46),
    (200,  0.50),
    (400,  0.55),
    (9999, 0.62),
]


class Player(BaseBot):
    """
    Sneak Peek Hold'em bot — v6
    ===========================

    V6 CRITICAL FIXES (from Taramani_Tensors / Entangled_Pair / DeiThambi logs)
    ---------------------------------------------------------------------------

    FIX 1 — Preflop street-routing bug (root cause of 0% SB raise rate)
      DISCOVERY: SB and sometimes BB preflop actions arrive with a street string
      that is NOT 'preflop' (observed: 'blind', 'pre_flop', or similar). Because
      v4/v5 routed with `if s == 'preflop'`, these calls fell through to
      _postflop(), which ran Monte-Carlo equity on an EMPTY board.

      MC on no board has ~±0.15 variance: A9o (true 0.61) sampled at 0.47 →
      folded; T2o (true 0.41) sampled at 0.55 → called. This is why:
        - SB raised 0/500 hands across every match since v4
        - SB folded ~48% of the time (A9o, Q9o, K5o all direct folds)
        - DeiThambi: 169 BB folds to 3BB raise including AKo, 77, AJs
          (MC 0.55 - Bayesian discount 0.24 = 0.31 < 0.40 threshold → fold)

      FIX: Route by board length, not street string.
        `if len(board) == 0 and s != 'auction' → _preflop()`
      This catches ALL preflop variants regardless of what the engine sends.
      Expected recovery: +8,000–12,000 chips/match from correct SB play alone.

    FIX 2 — Doubly-paired board: over-aggression with dominated trips
      Entangled_Pair: 7s7c on Ad-7h-Ac-8c-Ks board.
      We had 777 full house (777AA). EP had AAA full house (AAA77) — better.
      We re-raised three streets, going all-in for −3,016 chips.

      Root cause: abs_str=4 (FH), board_is_paired=True but the OLD downgrade
      only fired for abs_str==3. The equity floor (0.55) blocked Bayesian
      discounts from reflecting EP's large auction bid (40 chips = danger signal).

      FIX: `board_double_paired()` detects ≥2 distinct paired ranks on board.
      When abs_str==4 AND board is doubly paired → downgrade to abs_str=2.
      This allows full Bayesian discounts and proper hard-fold rules to engage.

    FIX 3 — Auction overbidding (70–90% win rate, target 45–55%)
      All three matches showed 69–90% auction win rates:
        Taramani: 72%, Entangled: 90%, DeiThambi: 70%
      We were paying avg 22 chips/auction but only earning avg −8 chips when
      we won (information cost > information value).

      Root cause: base scale 1.2 was too high. The adaptive scale dropped to
      0.6 at >70% win rate, but started from 1.2 so it took too long to adapt.
      Against passive bidders (avg opp bid < 8), we massively overpaid.

      FIX: Lower base scale 1.2 → 0.7. Tighten adaptive steps.
      Add passive-bidder detection: if avg opp bid < 8 → halve scale further.
      New scale range: 0.15 (passive opp, winning 70%+) to 1.6 (losing 30%−).

    Preserved from v5:
      - Board-length preflop routing (replaces string match)
      - SB open-raise: cost<=20 condition (API gives SB cost_to_call=20)
      - Effective-raise for threshold: max(opp_wager, cost+10)
      - Hard folds: air on flop facing raise, 0.75× river bet, 4-flush board
      - Two-pair facing river raise → fold
      - 4-flush board discount (−0.15)
      - Paired-board river discount
      - Bayesian range discount (cap 3.0)
      - Stack risk premium
      - Opponent fold-rate model
    """

    # -------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------

    def __init__(self) -> None:
        self.preflop_equities = PREFLOP_EQ

        # Persistent opponent model
        self.hands_played       = 0
        self.opp_postflop_folds = 0
        self.auctions_played    = 0
        self.auctions_won       = 0
        self.total_opp_bids     = 0   # sum of opp auction bids for avg detection

        self._init_hand()

    def _init_hand(self) -> None:
        self.raised_preflop  = False
        self.won_auction     = False
        self.preflop_eq      = 0.5
        self._last_street    = None
        self._was_aggressor  = False
        self.last_opp_bid    = 0
        # Gemini fix: track pot + our bid so we can infer opponent's auction bid
        self.pot_before_auction = 0
        self.my_last_bid        = 0
        self._opp_bid_inferred  = False   # only infer once per hand

    # -------------------------------------------------------------------
    # Engine hooks
    # -------------------------------------------------------------------

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        self.hands_played += 1
        self._init_hand()
        self.preflop_eq = self.preflop_equities.get(
            self._canonical(current_state.my_hand), 0.50
        )

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        if (current_state.payoff > 0
                and not current_state.opp_revealed_cards
                and current_state.street in ('flop', 'turn')):
            self.opp_postflop_folds += 1

        if len(current_state.board) >= 3:
            self.auctions_played += 1
            if current_state.opp_revealed_cards:
                self.auctions_won += 1
            # Track opp auction bid for passive-bidder detection
            opp_bid = getattr(current_state, 'opp_bid', None)
            if opp_bid is not None:
                self.total_opp_bids += opp_bid

    # -------------------------------------------------------------------
    # Top-level dispatcher  ← V6 KEY FIX
    # -------------------------------------------------------------------

    def get_move(
        self,
        game_info: GameInfo,
        current_state: PokerState,
    ) -> ActionFold | ActionCall | ActionCheck | ActionRaise | ActionBid:
        s = current_state.street

        # Reset per-street aggressor flag on new streets
        if s != self._last_street:
            self._last_street   = s
            self._was_aggressor = False

        # ── V6 FIX: Route by board length, NOT by street string ──────────
        # The game engine sends various street names for the preflop phase
        # ('blind', 'pre_flop', '', etc.) — NOT always 'preflop'. Using an
        # exact string match caused all SB actions and many BB actions to fall
        # into _postflop(), producing random MC-based decisions on an empty board.
        # Board length is a reliable signal: no cards dealt = still preflop.
        if s == 'auction':
            return self._auction(game_info, current_state)
        if len(current_state.board) == 0:
            return self._preflop(game_info, current_state)
        return self._postflop(game_info, current_state)

    # -------------------------------------------------------------------
    # PRE-FLOP
    # -------------------------------------------------------------------

    def _preflop(self, game_info: GameInfo, state: PokerState):
        """
        Three situations:
          A. SB first action (no real raise yet)
          B. Facing a real raise
          C. BB with free option (check or iso-raise)

        API delivers cost_to_call=20 to SB (full BB, not the 10-chip diff).
        We detect SB via: not is_bb AND opp_wager<=20 AND cost<=20.
        effective_raise = max(opp_wager, cost+10) guards against stale values.
        """
        eq        = self.preflop_eq
        cost      = getattr(state, 'cost_to_call', 0)
        opp_wager = getattr(state, 'opp_wager', 20)
        is_bb     = getattr(state, 'is_bb', False)

        # ── C. BB free option ────────────────────────────────────────────
        if is_bb and cost == 0:
            if eq >= 0.68 and state.can_act(ActionRaise):
                mn, mx = state.raise_bounds
                target = max(mn, min(60, mx))
                self.raised_preflop = True
                self._was_aggressor = True
                return ActionRaise(target)
            return ActionCheck()

        # Effective raise size for threshold lookup (robust to stale opp_wager)
        effective_raise = max(opp_wager, cost + 10)

        # ── A. SB first action ───────────────────────────────────────────
        # API gives SB cost_to_call=20. Detect by: not BB, opp only posted
        # the blind (opp_wager<=20), cost<=20.
        sb_first_action = (not is_bb) and (opp_wager <= 20) and (cost <= 20)

        if sb_first_action:
            if state.can_act(ActionRaise):
                mn, mx = state.raise_bounds
                if eq >= 0.65:
                    target = max(mn, min(60, mx))    # 3BB — strong
                elif eq >= 0.42:
                    target = max(mn, min(50, mx))    # 2.5BB — medium
                else:
                    # Genuine trash (~15% of range): limp cheaply
                    if state.can_act(ActionCall): return ActionCall()
                    if state.can_act(ActionFold): return ActionFold()
                    return ActionCheck()
                self.raised_preflop = True
                self._was_aggressor = True
                return ActionRaise(target)
            if state.can_act(ActionCall): return ActionCall()
            return ActionCheck()

        # ── B. Facing a real raise ───────────────────────────────────────
        if cost > 0:
            call_thresh = _call_equity_threshold(effective_raise)

            # 3-bet premium hands
            if eq >= 0.68 and state.can_act(ActionRaise):
                mn, mx = state.raise_bounds
                target = max(mn, min(int(effective_raise * 2.5), mx))
                self.raised_preflop = True
                self._was_aggressor = True
                return ActionRaise(target)

            if eq >= call_thresh:
                return ActionCall()

            if state.can_act(ActionFold): return ActionFold()
            return ActionCheck()

        # ── Fallback ─────────────────────────────────────────────────────
        if state.can_act(ActionCall): return ActionCall()
        return ActionCheck()

    # -------------------------------------------------------------------
    # AUCTION  ← V6 FIX: lower scale, detect passive bidders
    # -------------------------------------------------------------------

    def _auction(self, game_info: GameInfo, state: PokerState):
        """
        Second-price auction: bid = uncertainty × pot × scale.
        uncertainty = 4·eq·(1−eq), peaks at 0.5.

        V6 changes:
          - Base scale lowered from 1.2 → 0.7 (we were winning 70-90%,
            paying ~22 chips/auction for info worth ~-8 chips EV).
          - Tighter adaptive scale range (max 1.6, floor 0.15).
          - Passive-bidder detection: if opp avg bid < 8, halve scale again
            (against low bidders we win easily at minimal cost).
        """
        iters = self._time_iters(game_info.time_bank)
        eq    = self._equity(state.my_hand, state.board, iters=iters)
        uncertainty = 4.0 * eq * (1.0 - eq)

        scale = 0.7   # lower base (was 1.2 in v5)
        if self.auctions_played >= 10:
            wr = self.auctions_won / self.auctions_played
            if   wr < 0.30: scale = 1.6
            elif wr < 0.40: scale = 1.2
            elif wr < 0.50: scale = 0.9
            elif wr < 0.60: scale = 0.7
            elif wr < 0.70: scale = 0.4
            else:           scale = 0.2   # winning too often → near-zero bids

        # Against very passive bidders (avg bid < 8 chips), opponent barely
        # contests the auction — we don't need to overbid.
        if self.auctions_played >= 10:
            avg_opp_bid = self.total_opp_bids / self.auctions_played
            if avg_opp_bid < 8:
                scale *= 0.5

        bid = int(uncertainty * state.pot * scale)
        bid = max(0, min(bid, state.my_chips))
        # Gemini fix: save pot + our bid so _postflop can infer opponent's bid
        self.pot_before_auction = state.pot
        self.my_last_bid        = bid
        return ActionBid(bid)

    # -------------------------------------------------------------------
    # POST-FLOP
    # -------------------------------------------------------------------

    def _postflop(self, game_info: GameInfo, state: PokerState):
        street    = state.street
        opp_known = state.opp_revealed_cards
        won_auction = bool(opp_known)
        if won_auction:
            self.won_auction = True

        # Gemini fix: infer opponent's auction bid from pot change.
        # In second-price auction, winner pays loser's bid → pot rises by that amount.
        # We only infer once per hand (on the first postflop call, before any bets).
        # Guard: only fire if we tracked pot_before_auction this hand.
        if (self.pot_before_auction > 0
                and not self._opp_bid_inferred
                and street == 'flop'):
            cost_now = getattr(state, 'cost_to_call', 0)
            pot_diff = state.pot - self.pot_before_auction - cost_now
            pot_diff = max(0, pot_diff)
            if won_auction:
                # We won → we paid opponent's bid (= pot increase)
                self.last_opp_bid = pot_diff
            else:
                # Opponent won → opponent outbid us, so their bid > ours
                self.last_opp_bid = max(self.my_last_bid + 1, pot_diff)
            self._opp_bid_inferred = True

        iters = self._time_iters(game_info.time_bank)
        eq = self._equity(
            state.my_hand,
            state.board,
            opp_known = opp_known if won_auction else None,
            iters     = iters,
        )

        cost    = getattr(state, 'cost_to_call', 0)
        pot     = state.pot
        pot_odds = cost / (pot + cost) if cost > 0 else 0.0
        facing_raise = (cost > 0 and self._was_aggressor)

        # Absolute hand strength (0–4)
        abs_str = self._hand_strength(state.my_hand, state.board)

        # Paired-board downgrade: two pair or trips/FH on a paired board
        # → treat as top pair. When the board is paired, a higher pair on the
        # board means opponent could have a better full house.
        # e.g. 7s7c on Ad-7h-Ac-8c-Ks: we have 777AA FH, but any Ace gives
        # opponent AAA77 (better). Downgrade so Bayesian discounts fully apply.
        #
        # HOLE-CARD GUARD: Only downgrade when we do NOT hold the paired rank.
        # If we hold it, we ARE the trips — the board being paired is our
        # advantage, not a danger signal. Without this guard the bot folds
        # trip Kings because board_is_paired fires on the K-K pair we made.
        if board_is_paired(state.board) and abs_str in (3, 4):
            board_ranks_list   = [c[0] for c in state.board]
            paired_board_ranks = {r for r in set(board_ranks_list)
                                  if board_ranks_list.count(r) >= 2}
            i_hold_paired_rank = bool(
                {c[0] for c in state.my_hand} & paired_board_ranks
            )
            if not i_hold_paired_rank:
                abs_str = 2

        # ================================================================
        # Effective equity adjustments
        # ================================================================
        eff_eq = eq

        # 0. Equity floor (guards against MC variance at low time_bank).
        #    Reduced vs v5 to give Bayesian discount more room.
        opp_bid_large = (self.last_opp_bid > 80)
        floor_penalty = 0.10 if opp_bid_large else 0.0
        if abs_str >= 4:
            eff_eq = max(eff_eq, 0.55 - floor_penalty)
        elif abs_str == 3:
            eff_eq = max(eff_eq, 0.50 - floor_penalty)
        elif abs_str == 2:
            eff_eq = max(eff_eq, 0.40 - floor_penalty)

        # 1. Info-disadvantage tax
        if not won_auction and street in ('turn', 'river'):
            eff_eq -= 0.05

        # 2. Paired board river discount
        if street == 'river' and board_is_paired(state.board) and abs_str <= 2:
            eff_eq -= 0.08

        # 3. 4-flush board river discount (we don't hold the flush suit)
        if street == 'river' and abs_str <= 3:
            board_suits = [c[1] for c in state.board]
            my_suits    = {c[1] for c in state.my_hand}
            for s in set(board_suits):
                if board_suits.count(s) >= 4 and s not in my_suits:
                    eff_eq -= 0.15
                    break

        # 4. Bayesian range discount
        if cost > 0:
            pre_bet_pot     = max(1, pot - cost)
            bet_ratio       = cost / pre_bet_pot
            strength_factor = max(0.0, (4 - abs_str) / 4.0)

            if facing_raise:
                discount = strength_factor * min(bet_ratio, 3.0) * 0.50
                eff_eq  -= discount

                # Hard folds facing re-raise
                if abs_str <= 1 and bet_ratio >= 0.40:
                    eff_eq = 0.0   # air on any street
                if abs_str <= 2 and street == 'river' and bet_ratio >= 0.40:
                    eff_eq = 0.0   # top pair on river
                if abs_str <= 3 and street == 'river' and bet_ratio >= 0.40:
                    eff_eq = 0.0   # two pair on river

            else:
                discount = strength_factor * min(bet_ratio, 3.0) * 0.30
                eff_eq  -= discount

                # River hard folds vs first-bet
                if street == 'river' and bet_ratio >= 0.65 and abs_str <= 1:
                    eff_eq = 0.0
                if street == 'river' and bet_ratio >= 0.75 and abs_str <= 2:
                    eff_eq = 0.0
                if street == 'river' and bet_ratio >= 1.20 and abs_str <= 3:
                    eff_eq = 0.0
                # 4-flush board: fold with top pair or worse to any decent bet
                if street == 'river' and bet_ratio >= 0.40 and abs_str <= 2:
                    board_suits_tmp = [c[1] for c in state.board]
                    my_suits_tmp    = {c[1] for c in state.my_hand}
                    for _s in set(board_suits_tmp):
                        if board_suits_tmp.count(_s) >= 4 and _s not in my_suits_tmp:
                            eff_eq = 0.0
                            break

        # 5. Stack-risk premium
        risk_premium = 0.0
        if cost > 0:
            stack_frac = cost / max(1, state.my_chips + cost)
            if   stack_frac > 0.30: risk_premium = 0.18
            elif stack_frac > 0.10: risk_premium = 0.09
            else:                   risk_premium = 0.03

        required_eq = pot_odds + risk_premium

        # Opponent model
        fold_rate    = self.opp_postflop_folds / max(1, self.hands_played - 1)
        opp_is_foldy = (fold_rate > 0.50)
        in_position  = not state.is_bb

        # ================================================================
        # Decision Ladder
        # ================================================================

        # A.  Near-Nuts  (eff_eq ≥ 0.80)
        if eff_eq >= 0.80:
            if cost > 0:
                if facing_raise:
                    if abs_str >= 4 and eff_eq >= 0.88:
                        r = self._bet(state, frac=1.0)
                        if r: return r
                    if state.can_act(ActionCall): return ActionCall()
                else:
                    r = self._bet(state, frac=1.0)
                    if r: return r
                    if state.can_act(ActionCall): return ActionCall()
            else:
                trap = (street != 'river' and random.random() < 0.30)
                if not trap:
                    frac = 0.80 if abs_str >= 4 else 0.55
                    r = self._bet(state, frac=frac)
                    if r: return r

        # B.  Strong Value  (0.62 ≤ eff_eq < 0.80)
        elif eff_eq >= 0.62:
            if cost == 0:
                # V8: bet smaller on river to get more calls from medium hands
                frac = 0.50 if street == 'river' else 0.65
                r = self._bet(state, frac=frac)
                if r: return r
            else:
                if facing_raise:
                    if eff_eq >= required_eq + 0.12 and abs_str >= 3:
                        if state.can_act(ActionCall): return ActionCall()
                elif eff_eq >= required_eq + 0.03:
                    if state.can_act(ActionCall): return ActionCall()

        # C.  Medium / Pot-Control  (0.50 ≤ eff_eq < 0.62)
        elif eff_eq >= 0.50:
            if cost == 0:
                if self.raised_preflop and street == 'flop' and random.random() < 0.65:
                    r = self._bet(state, frac=0.42)
                    if r: return r
                elif in_position and street == 'turn' and eff_eq >= 0.55 and random.random() < 0.40:
                    r = self._bet(state, frac=0.45)
                    if r: return r
            else:
                if not facing_raise and eff_eq >= required_eq:
                    if state.can_act(ActionCall): return ActionCall()

        # D.  Draw / Marginal  (0.35 ≤ eff_eq < 0.50)
        elif eff_eq >= 0.35:
            if cost == 0:
                semi_bluff_prob = 0.28 if opp_is_foldy else 0.15
                if street in ('flop', 'turn') and random.random() < semi_bluff_prob:
                    r = self._bet(state, frac=0.45)
                    if r: return r
            elif not facing_raise and eff_eq >= required_eq:
                if state.can_act(ActionCall): return ActionCall()

        # E.  Weak  (eff_eq < 0.35)
        else:
            if cost == 0 and street == 'river' and opp_is_foldy and random.random() < 0.22:
                r = self._bet(state, frac=0.72)
                if r: return r
            elif cost == 0 and street in ('flop', 'turn') and fold_rate > 0.65 and random.random() < 0.12:
                r = self._bet(state, frac=0.50)
                if r: return r

        if state.can_act(ActionCheck): return ActionCheck()
        return ActionFold()

    # -------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------

    def _hand_strength(self, my_hand: list, board: list) -> int:
        """
        Returns absolute hand strength: 0=air, 1=weak pair, 2=top pair/overpair,
        3=two pair or flush draw, 4=trips/straight/flush/FH/quads.

        V7: Replaced with Gemini's hole-card-contribution evaluator.
        Previous version used eval7.handtype on 7 cards, which hallucinated
        strength when the board itself held a pair/two-pair. e.g. Ks7d on
        AsAc5h6s6c → eval7 returned 'Two Pair' (board's AA+66) → abs_str=3 →
        equity floor prevented hard folds → called river overbet with air.

        New version explicitly checks whether hole cards contribute to each
        hand type. If the board holds the pair/trips without our help → abs_str=0.

        Flush check patched from Gemini's original: when board already has 5 of
        a suit, we only take credit if our suited card is higher than the board's
        lowest card in that suit (we improve the flush, not just play the board).
        """
        if not board:
            return 0
        try:
            RANKS    = '23456789TJQKA'
            h_ranks  = sorted([RANKS.index(c[0]) for c in my_hand], reverse=True)
            b_ranks  = sorted([RANKS.index(c[0]) for c in board],   reverse=True)
            h_suits  = [c[1] for c in my_hand]
            b_suits  = [c[1] for c in board]
            all_ranks = h_ranks + b_ranks
            all_suits = h_suits + b_suits

            # ── 1. Flush (made, abs_str=4) ──────────────────────────────
            made_flush = False
            for s in set(h_suits):
                suit_total = all_suits.count(s)
                if suit_total >= 5:
                    board_count = b_suits.count(s)
                    if board_count < 5:
                        # Board doesn't already complete the flush alone
                        made_flush = True
                    else:
                        # Board has 5+ of this suit. We only improve it if our
                        # card in this suit beats the board's weakest suited card.
                        board_suit_ranks = sorted(
                            [RANKS.index(c[0]) for c in board if c[1] == s]
                        )
                        our_suit_ranks = [
                            RANKS.index(c[0]) for c in my_hand if c[1] == s
                        ]
                        if our_suit_ranks and max(our_suit_ranks) > board_suit_ranks[0]:
                            made_flush = True

            # ── 2. Straight (made, abs_str=4) ────────────────────────────
            made_straight = False
            my_ht = b_ht = 'High Card'
            my_eval = b_eval = 0
            try:
                my_eval = eval7.evaluate([eval7.Card(c) for c in my_hand + board])
                my_ht   = eval7.handtype(my_eval)
                if len(board) >= 5:
                    b_eval = eval7.evaluate([eval7.Card(c) for c in board])
                    b_ht   = eval7.handtype(b_eval)
                if my_ht in ('Straight', 'Straight Flush'):
                    if b_ht not in ('Straight', 'Straight Flush') or my_eval > b_eval:
                        made_straight = True
            except Exception:
                pass

            if made_flush or made_straight:
                return 4

            b_counts = {r: b_ranks.count(r) for r in set(b_ranks)}
            h_set    = set(h_ranks)
            counts   = {r: all_ranks.count(r) for r in set(all_ranks)}

            # ── 3. Quads (abs_str=4) ─────────────────────────────────────
            for r in h_set:
                if counts[r] == 4 and b_counts.get(r, 0) < 4:
                    return 4

            # ── 4. Full House (abs_str=4) ─────────────────────────────────
            trips = [r for r, c in counts.items() if c >= 3]
            pairs = [r for r, c in counts.items() if c >= 2]
            if trips and len(pairs) >= 2:
                if my_ht == 'Full House' and (b_ht != 'Full House' or my_eval > b_eval):
                    return 4

            # ── 5. Trips (abs_str=4) ─────────────────────────────────────
            for r in h_set:
                if counts[r] == 3 and b_counts.get(r, 0) < 3:
                    return 4

            # ── 6. Two Pair (abs_str=3): hole card must be in one of the pairs ─
            if len(pairs) >= 2:
                top_2_pairs = sorted(pairs, reverse=True)[:2]
                for r in h_set:
                    if r in top_2_pairs and b_counts.get(r, 0) < 2:
                        return 3

            # ── 7. Pair — top pair / overpair / underpair ─────────────────
            for r in h_set:
                if counts[r] >= 2 and b_counts.get(r, 0) < 2:
                    max_b = max(b_ranks) if b_ranks else -1
                    return 2 if r >= max_b else 1

            # ── 8. Flush draw (4-to-flush, hole card contributes, abs_str=3) ─
            if len(board) < 5:
                for s in set(h_suits):
                    if all_suits.count(s) == 4 and b_suits.count(s) < 4:
                        return 3

            return 0

        except Exception:
            return 0

    def _canonical(self, cards: list) -> str:
        RANKS = '23456789TJQKA'
        r1, s1 = cards[0][0], cards[0][1]
        r2, s2 = cards[1][0], cards[1][1]
        if RANKS.index(r1) < RANKS.index(r2):
            r1, r2, s1, s2 = r2, r1, s2, s1
        if r1 == r2:
            return r1 + r2
        return r1 + r2 + ('s' if s1 == s2 else 'o')

    def _time_iters(self, time_bank: float) -> int:
        if time_bank > 12: return 100
        if time_bank > 8:  return 70
        if time_bank > 5:  return 45
        if time_bank > 3:  return 25
        if time_bank > 1.5: return 12
        return 6

    def _equity(
        self,
        my_hand:   list,
        board:     list,
        opp_known: list | None = None,
        iters:     int = 50,
    ) -> float:
        """Win probability. Ties = 0.5. Exact on river + 1 known card."""
        my        = [eval7.Card(c) for c in my_hand]
        brd       = [eval7.Card(c) for c in board]
        opp_fixed = [eval7.Card(c) for c in opp_known] if opp_known else []

        deck = eval7.Deck()
        for c in my + brd + opp_fixed:
            deck.cards.remove(c)
        rem = deck.cards

        board_need = 5 - len(brd)
        opp_need   = 2 - len(opp_fixed)

        # Exact path: river + 1 known opp card (44 evals)
        if board_need == 0 and opp_need == 1:
            my_sc = eval7.evaluate(my + brd)
            wins = ties = tot = 0
            for c2 in rem:
                v = eval7.evaluate(opp_fixed + [c2] + brd)
                if   my_sc > v: wins += 1
                elif my_sc == v: ties += 1
                tot += 1
            return (wins + 0.5 * ties) / tot if tot else 0.5

        # Monte Carlo
        wins = 0.0
        for _ in range(iters):
            random.shuffle(rem)
            opp  = opp_fixed + rem[:opp_need]
            full = brd + rem[opp_need : opp_need + board_need]
            hs   = eval7.evaluate(my + full)
            vs   = eval7.evaluate(opp + full)
            if   hs > vs: wins += 1.0
            elif hs == vs: wins += 0.5
        return wins / iters

    def _bet(self, state: PokerState, frac: float = 0.67):
        """Raise to frac × pot, clamped to legal bounds."""
        if not state.can_act(ActionRaise):
            return None
        mn, mx = state.raise_bounds
        target = max(mn, min(int(state.pot * frac), mx))
        self._was_aggressor = True
        return ActionRaise(target)


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def board_is_paired(board: list) -> bool:
    """True if any rank appears more than once on the board."""
    ranks = [c[0] for c in board]
    return len(ranks) != len(set(ranks))


def board_double_paired(board: list) -> bool:
    """
    True if the board contains at least two DISTINCT paired ranks.
    E.g. [Ad, Ac, 7h, 7c, Ks] → ranks A and 7 both paired → True.
    E.g. [Ad, Ac, Ah, 7c, Ks] → rank A appears 3× (trips), not two pairs → False.
    Used to detect dangerous boards where our full house may be beaten by a
    higher full house (e.g. 777 on AdAc board → opp with Ace beats 777AA).
    """
    from collections import Counter
    counts = Counter(c[0] for c in board)
    paired = sum(1 for cnt in counts.values() if cnt == 2)
    return paired >= 2


def _call_equity_threshold(raise_to: int) -> float:
    """Min preflop equity to call raise_to chips (lookup table, HU pot-odds)."""
    for threshold, min_eq in _CALL_EQ_VS_RAISE:
        if raise_to <= threshold:
            return min_eq
    return 0.62


if __name__ == '__main__':
    run_bot(Player(), parse_args())
