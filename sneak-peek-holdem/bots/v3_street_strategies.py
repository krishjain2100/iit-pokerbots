#  This has Prayansh's updated post-flop strat and Krish's chen preflop
import random
import statistics

from pkbot.actions import ActionBid, ActionCall, ActionCheck, ActionFold, ActionRaise
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot
from pkbot.states import GameInfo, PokerState
from treys import Card, Evaluator

# Normalized Chen Thresholds
CHEN_PREMIUM = 0.85   # AA, KK, QQ, JJ, AKs (Always Raise/3-bet)
CHEN_STRONG = 0.70    # TT-88, AQs, KQs, etc. (Raise or call strong raises)
CHEN_PLAYABLE = 0.50  # Low pairs, ATs, JTs (Open or call small raises)
CHEN_MIN_DEFENSE = 0.35 # Marginal hands (K9s, Qs) to defend blinds

class Player(BaseBot):
    def __init__(self) -> None:
        '''Called when a new game starts. Called exactly once.'''
        self.evaluator = Evaluator()
        deck_strings = [r + s for r in '23456789TJQKA' for s in 'cdhs']
        self.full_deck = [Card.new(c) for c in deck_strings]

        # will be filled at on_hand_start for each hand
        self.hand_strength_map = {}

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        """
        Precompute Chen formula scores for the 169 canonical hand types,
        then normalize them into [0,1] and store in self.hand_strength_map.
        This runs at the start of each hand as requested.
        """
        # Rank characters in descending order for canonical keys (high first)
        ranks = ['A', 'K', 'Q', 'J', 'T', '9', '8', '7', '6', '5', '4', '3', '2']

        # Chen base values for the high card (per Chen formula)
        chen_base = {
            'A': 10.0, 'K': 8.0, 'Q': 7.0, 'J': 6.0, 'T': 5.0,
            '9': 4.5, '8': 4.0, '7': 3.5, '6': 3.0, '5': 2.5,
            '4': 2.0, '3': 1.5, '2': 1.0
        }

        def chen_raw_score(r_high: str, r_low: str, suited: bool) -> float:
            """
            Compute raw Chen score for a canonical hand defined by r_high >= r_low.
            Implements the Chen rules (pair doubling, suited bonus, gap penalties, connector bonus).
            """
            # base = value of the higher rank
            score = chen_base[r_high]

            # pair rule
            if r_high == r_low:
                score *= 2.0
                if score < 5.0:
                    score = 5.0
                return score

            # suited bonus
            if suited:
                score += 2.0

            # compute gap: number of ranks between them
            # e.g., AK gap=0, AQ gap=1 (one rank between)
            # We'll use index positions in ranks list to compute gap.
            idx_h = ranks.index(r_high)
            idx_l = ranks.index(r_low)
            # gap_count = number of ranks strictly between high and low
            gap_count = abs(idx_h - idx_l) - 1

            # apply gap penalties
            if gap_count == 0:
                penalty = 0
            elif gap_count == 1:
                penalty = 1
            elif gap_count == 2:
                penalty = 2
            elif gap_count == 3:
                penalty = 4
            else:
                penalty = 5
            score -= penalty

            # straight/connector bonus: if gap_count <= 1 AND high rank < Q (i.e., high < 'Q' means high rank index >= 2)
            # In Chen formula: add +1 when gap <=1 and both ranks below Q (i.e., r_high < Q)
            # That equates to r_high not in {'A','K','Q'} or specifically numeric check: r_high < 'Q'.
            # We'll follow the earlier spec: gap <= 1 and r_high < 'Q' (i.e., r_high in T..2).
            if gap_count <= 1:
                high_rank_index = ranks.index(r_high)
                # r_high < 'Q' means r_high is T or below in our ranks ordering
                # In ranks list, index of 'Q' is 2.
                if high_rank_index >= 2:  # index 0=A,1=K,2=Q,... so >=2 means Q or lower; but Chen asks both < Q, so we require >2
                    # For the original rule we want r_high < Q (strict), so index >=3 (i.e., 'J' or lower)
                    # To match classical Chen: "both cards < Q" -> r_high <= J (index >=3)
                    # Use index >=3 for J and below.
                    if high_rank_index >= 3:
                        score += 1.0
                else:
                    # if r_high is 'Q' or better, do not apply bonus
                    pass

            # floor at 0
            if score < 0.0:
                score = 0.0

            return score

        # Build raw score table
        raw_scores = {}
        # pairs
        for r in ranks:
            key = r + r
            raw_scores[key] = chen_raw_score(r, r, suited=False)

        # offsuit and suited non-pairs: only r_high > r_low combinations
        for i, r_high in enumerate(ranks):
            for r_low in ranks[i + 1:]:
                # canonical key uses higher rank first, e.g., 'AK'
                key_s = r_high + r_low + 's'
                key_o = r_high + r_low + 'o'
                raw_scores[key_s] = chen_raw_score(r_high, r_low, suited=True)
                raw_scores[key_o] = chen_raw_score(r_high, r_low, suited=False)

        # Normalize raw_scores by blending linear and percentile normalization.
        # This reduces lower-end crowding while preserving Chen ordering.
        values = list(raw_scores.values())
        min_v = min(values)
        max_v = max(values)
        span = max_v - min_v if max_v != min_v else 1.0

        # Percentile normalization (with tie handling by average rank)
        sorted_items = sorted(raw_scores.items(), key=lambda kv: kv[1])
        n = len(sorted_items)
        rank_norm = {}
        i = 0
        while i < n:
            j = i
            score_value = sorted_items[i][1]
            while j + 1 < n and sorted_items[j + 1][1] == score_value:
                j += 1
            avg_rank = (i + j) / 2.0
            percentile = avg_rank / (n - 1) if n > 1 else 0.0
            for hand_key, _ in sorted_items[i:j + 1]:
                rank_norm[hand_key] = percentile
            i = j + 1

        # Higher alpha gives a more even spread across 169 hand classes.
        alpha = 0.70

        self.hand_strength_map = {}
        for k, v in raw_scores.items():
            linear = (v - min_v) / span
            normalized = alpha * rank_norm[k] + (1.0 - alpha) * linear
            # clamp for safety
            if normalized < 0.0:
                normalized = 0.0
            if normalized > 1.0:
                normalized = 1.0
            self.hand_strength_map[k] = normalized

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def calculate_ehs(self, my_cards, board_cards, opp_cards=None, iterations=30):
        """
        Calculates EHS. If opp_cards are provided (won auction), they are 
        fixed in the opponent's hand during the simulation.
        """
        my_treys = [Card.new(c) for c in my_cards]
        board_treys = [Card.new(c) for c in board_cards]
        opp_treys = [Card.new(c) for c in opp_cards] if opp_cards else []
        
        known_cards = my_treys + board_treys + opp_treys

        remaining_deck = [c for c in self.full_deck if c not in known_cards]
        wins = 0.0
        
        # Determine how many cards are missing
        cards_needed_for_board = 5 - len(board_cards)
        cards_needed_for_opp = 2 - len(opp_treys)
        total_to_draw = cards_needed_for_opp + cards_needed_for_board
        
        for _ in range(iterations):
            # Draw all necessary unknown cards at once
            drawn_cards = random.sample(remaining_deck, total_to_draw) if total_to_draw > 0 else []
            
            # Reconstruct the opponent's hand (revealed cards + random cards if needed)
            opp_hole = opp_treys + drawn_cards[:cards_needed_for_opp]
            
            # The rest of the drawn cards complete the board
            future_board = board_treys + drawn_cards[cards_needed_for_opp:]
            
            # Now future_board will ALWAYS contain exactly 5 cards
            my_score = self.evaluator.evaluate(future_board, my_treys)
            opp_score = self.evaluator.evaluate(future_board, opp_hole)
            
            if my_score < opp_score:  # Lower score is better in treys
                wins += 1.0
            elif my_score == opp_score:
                wins += 0.5
                
        return wins / iterations
    
    def safe_raise(self, current_state, pot_fraction=0.75):
        """Calculates raise bounds safely using Pot Size fractions, NOT total stack fractions."""
        if current_state.can_act(ActionRaise):
            min_r, max_r = current_state.raise_bounds
            
            # Calculate a pot-sized bet based on current wagers
            pot = current_state.pot
            call_amt = current_state.cost_to_call
            
            # Target raise = what we need to call + a fraction of the theoretical new pot
            raise_amt = int(current_state.my_wager + call_amt + ((pot + call_amt) * pot_fraction))
            
            # Strict clamping to prevent engine violations
            raise_amt = max(min_r, min(raise_amt, max_r))
            return ActionRaise(raise_amt)
            
        elif current_state.can_act(ActionCall):
            return ActionCall()
        elif current_state.can_act(ActionCheck):
            return ActionCheck()
        return ActionFold() 

    # ---------------------------
    # helper: canonicalize hole cards -> 169-key
    # ---------------------------
    def canonical_hand_key(self, hole_cards):
        """
        Convert two cards like ['As','Kd'] into canonical 169-key string:
        - pairs: 'AA', '77', ...
        - suited: 'AKs'
        - offsuit: 'AKo'
        high rank always first.
        """
        # handle card format: 'As', 'Td', etc.
        r1, s1 = hole_cards[0][0], hole_cards[0][1] 
        r2, s2 = hole_cards[1][0], hole_cards[1][1]
        # order by rank using rank order string
        rank_order = '23456789TJQKA'
        v1 = rank_order.index(r1)
        v2 = rank_order.index(r2)
        if v1 == v2:
            return r1 + r2  # '77' etc.

        suited = s1 == s2

        # pick high first (index larger means higher rank)
        if v1 > v2:
            high, low = r1, r2
        else:
            high, low = r2, r1
        return high + low + ('s' if suited else 'o')


    def pre_flop_strat(self, current_state: PokerState):
        # hand_key = self.canonical_hand_key(current_state.my_hand)
        # score = self.hand_strength_map.get(hand_key, 0.0)
        
        # amount_to_call = current_state.cost_to_call
        
        # # --- BIG BLIND STRATEGY ---
        # if current_state.is_bb:
        #     # If everyone limped (amount_to_call is 0)
        #     if amount_to_call == 0:
        #         if score >= CHEN_STRONG:
        #             return self.safe_raise(current_state, pot_fraction=1.0) # Punish limpers
        #         return ActionCheck() # See flop for free

        #     # If there was a raise
        #     if score >= CHEN_PREMIUM:
        #         return self.safe_raise(current_state, pot_fraction=1.2) # 3-bet
        #     if score >= CHEN_STRONG:
        #         return ActionCall()
        #     if score >= CHEN_PLAYABLE and amount_to_call <= 60: # Call moderate raises
        #         return ActionCall()
        #     if score >= CHEN_MIN_DEFENSE and amount_to_call <= 30: # Defend vs min-raise
        #         return ActionCall()
            
        #     return ActionFold()

        # # --- SMALL BLIND STRATEGY ---
        # else:
        #     # First to act (amount_to_call is 10, because we put in 10 and BB is 20)
        #     if amount_to_call <= 10: 
        #         if score >= CHEN_STRONG:
        #             return self.safe_raise(current_state, pot_fraction=0.75)
        #         if score >= CHEN_PLAYABLE:
        #             return ActionCall() # Complete the SB
        #         return ActionFold()

        #     # If BB or someone else raised over our SB
        #     if score >= CHEN_PREMIUM:
        #         return self.safe_raise(current_state, pot_fraction=1.2)
        #     if score >= CHEN_STRONG and amount_to_call <= 100:
        #         return ActionCall()
        #     if score >= CHEN_PLAYABLE and amount_to_call <= 40:
        #         return ActionCall()

        #     return ActionFold()
        if current_state.can_act(ActionCheck):
            return ActionCheck()
        elif current_state.can_act(ActionCall):
            return ActionCall()
        else:
            return ActionFold()
        
    
    
    def auction_strat(self, current_state):
        # my_cards = current_state.my_hand
        # board = current_state.board
        # ehs = self.calculate_ehs(my_cards, board, iterations=40)

        # u_offense = max(0, 1 - ((ehs - 0.55) / 0.45)**2)
        # u_defense = ehs

        # m_texture = 0.8
        # ranks = sorted(['23456789TJQKA'.find(c[0]) for c in board])
        # suits = [c[1] for c in board]
        
        # if any(suits.count(s) >= 2 for s in set(suits)):
        #     m_texture = 1.3
        # elif (max(ranks) - min(ranks)) <= 4:
        #     m_texture = 1.3

        # calculated_bid = current_state.pot * (0.35 * u_offense + 0.15 * u_defense) * m_texture
        
        # # Ensure bid isn't completely 0 if we have decent cards
        # if ehs > 0.50 and calculated_bid < 1:
        #     calculated_bid = 1.0

        final_bid = int(max(0, min(1500, current_state.my_chips)))
        return ActionBid(final_bid)
    
        
    def post_auction_win_strat_flop(self, current_state):
        """
        Flop: board has 3 cards.
        Known (6): my_hole(2) + board(3) + revealed_opp_card(1)
        Remaining deck: 52 - 6 = 46
        → 46 possibilities for opp 2nd card
        → For each: sample RUNOUTS_PER_OPP turn+river combos (not all 990)
        → Total: 46 × 25 = 1,150 evaluations → 46 EHS values  (fits in 2s)
        """
        RUNOUTS_PER_OPP = 30  # tune up/down: higher = more accurate, slower

        my_treys    = [Card.new(c) for c in current_state.my_hand]
        board_treys = [Card.new(c) for c in current_state.board]        # 3 cards
        rev_card    = Card.new(current_state.opp_revealed_cards[0])

        known     = set(my_treys + board_treys + [rev_card])
        remaining = [c for c in self.full_deck if c not in known]       # 46 cards

        all_ehs = []
        for opp_second in remaining:
            runout_deck = [c for c in remaining if c != opp_second]     # 45 cards

            wins = ties = 0
            for _ in range(RUNOUTS_PER_OPP):
                turn_card, river_card = random.sample(runout_deck, 2)
                future_board = board_treys + [turn_card, river_card]
                my_score  = self.evaluator.evaluate(future_board, my_treys)
                opp_score = self.evaluator.evaluate(future_board, [rev_card, opp_second])
                if   my_score < opp_score:  wins += 1
                elif my_score == opp_score: ties += 1

            all_ehs.append((wins + 0.5 * ties) / RUNOUTS_PER_OPP)

        mean_ehs = statistics.mean(all_ehs)
        std_ehs = statistics.stdev(all_ehs)

        # ── Fixed thresholds ────────────────────────────
        # Flop: 2 streets remaining, std penalised hardest
        pot_odds = (current_state.cost_to_call /
                    (current_state.pot + current_state.cost_to_call)
                    if current_state.pot + current_state.cost_to_call > 0 else 0)

        if mean_ehs >= 0.65 and std_ehs <= 0.20:
            return self.safe_raise(current_state, pot_fraction=0.85)

        if mean_ehs >= 0.65 and std_ehs <= 0.35:
            return self.safe_raise(current_state, pot_fraction=0.50)

        if mean_ehs >= 0.65:
            return self.safe_raise(current_state, pot_fraction=0.30)

        if mean_ehs >= 0.50:
            if current_state.can_act(ActionCall) and mean_ehs >= pot_odds:
                return ActionCall()
            return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

        return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()



    def post_auction_win_strat_turn(self, current_state):
        """
        Turn: board has 4 cards.
        Known (7): my_hole(2) + board(4) + revealed_opp_card(1)
        Remaining deck: 52 - 7 = 45
        → 45 possibilities for opp 2nd card
        → For each: enumerate 44 river cards
        → Total: 45 × 44 = 1,980 evaluations → 45 EHS values
        """

        my_treys    = [Card.new(c) for c in current_state.my_hand]
        board_treys = [Card.new(c) for c in current_state.board]        # 4 cards
        rev_card    = Card.new(current_state.opp_revealed_cards[0])

        known     = set(my_treys + board_treys + [rev_card])
        remaining = [c for c in self.full_deck if c not in known]       # 45 cards

        all_ehs = []
        for opp_second in remaining:
            runout_deck = [c for c in remaining if c != opp_second]     # 44 cards

            wins = ties = total = 0
            for river_card in runout_deck:
                future_board = board_treys + [river_card]
                my_score  = self.evaluator.evaluate(future_board, my_treys)
                opp_score = self.evaluator.evaluate(future_board, [rev_card, opp_second])
                if   my_score < opp_score:  wins += 1
                elif my_score == opp_score: ties += 1
                total += 1

            all_ehs.append((wins + 0.5 * ties) / total)

        mean_ehs = statistics.mean(all_ehs)
        std_ehs  = statistics.stdev(all_ehs)

        # ── Fixed thresholds ────────────────────────────
        # Turn: 1 street remaining, std moderately penalised
        pot_odds = (current_state.cost_to_call /
                    (current_state.pot + current_state.cost_to_call)
                    if current_state.pot + current_state.cost_to_call > 0 else 0)

        if mean_ehs >= 0.65 and std_ehs <= 0.20:
            return self.safe_raise(current_state, pot_fraction=0.75)

        if mean_ehs >= 0.65 and std_ehs <= 0.35:
            return self.safe_raise(current_state, pot_fraction=0.45)

        if mean_ehs >= 0.65:
            return self.safe_raise(current_state, pot_fraction=0.25)

        if mean_ehs >= 0.50:
            if current_state.can_act(ActionCall) and mean_ehs >= pot_odds:
                return ActionCall()
            return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

        return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()


    def post_auction_win_strat_river(self, current_state):
        """
        River: board is complete (5 cards).
        Known (8): my_hole(2) + board(5) + revealed_opp_card(1)
        Remaining deck: 52 - 8 = 44
        → 44 possibilities for opp 2nd card
        → No runout — single evaluation per possibility
        → Total: 44 evaluations → 44 EHS values (each 0.0, 0.5, or 1.0)
        """
        my_treys    = [Card.new(c) for c in current_state.my_hand]
        board_treys = [Card.new(c) for c in current_state.board]        # 5 cards
        rev_card    = Card.new(current_state.opp_revealed_cards[0])

        known     = set(my_treys + board_treys + [rev_card])
        remaining = [c for c in self.full_deck if c not in known]       # 44 cards

        all_ehs = []
        for opp_second in remaining:
            my_score  = self.evaluator.evaluate(board_treys, my_treys)
            opp_score = self.evaluator.evaluate(board_treys, [rev_card, opp_second])
            if   my_score < opp_score:  all_ehs.append(1.0)
            elif my_score == opp_score: all_ehs.append(0.5)
            else:                       all_ehs.append(0.0)

        mean_ehs = statistics.mean(all_ehs)
        std_ehs  = statistics.stdev(all_ehs)

        # ── Fixed thresholds ────────────────────────────
        # River: no cards coming, std penalised least (hand is final)
        # std here measures polarisation: high std = crushing some, losing to others
        pot_odds = (current_state.cost_to_call /
                    (current_state.pot + current_state.cost_to_call)
                    if current_state.pot + current_state.cost_to_call > 0 else 0)

        if mean_ehs >= 0.65 and std_ehs <= 0.25:
            return self.safe_raise(current_state, pot_fraction=0.70)

        if mean_ehs >= 0.65 and std_ehs <= 0.40:
            return self.safe_raise(current_state, pot_fraction=0.40)

        if mean_ehs >= 0.65:
            return self.safe_raise(current_state, pot_fraction=0.20)

        if mean_ehs >= 0.50:
            if current_state.can_act(ActionCall) and mean_ehs >= pot_odds:
                return ActionCall()
            return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

        return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

    def post_auction_loss_strat(self, current_state):
        my_cards = current_state.my_hand
        board = current_state.board
        
        # Opponent cards unknown, so we don't pass them
        ehs = self.calculate_ehs(my_cards, board, iterations=40)
        
        total_pot = current_state.pot + current_state.cost_to_call
        pot_odds = current_state.cost_to_call / total_pot if total_pot > 0 else 0

        if current_state.street == 'river':
            if ehs >= 0.85: 
                return self.safe_raise(current_state, pot_fraction=0.7)
            elif ehs > (pot_odds + 0.1) and current_state.can_act(ActionCall): # Added safety margin to odds
                return ActionCall()
            else: 
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()
        else:
            if ehs >= 0.80:
                return self.safe_raise(current_state, pot_fraction=0.6)
            elif ehs >= max(0.45, pot_odds): 
                return ActionCall() if current_state.can_act(ActionCall) else ActionCheck()
            else:
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

    
    def get_move(self, game_info: GameInfo, current_state: PokerState) -> ActionFold | ActionCall | ActionCheck | ActionRaise | ActionBid:
        street = current_state.street
        if street in ['pre-flop', 'preflop']:
            return self.pre_flop_strat(current_state)

        if street == 'auction':
            return self.auction_strat(current_state)

        if street == 'flop':
            if current_state.opp_revealed_cards:
                return self.post_auction_win_strat_flop(current_state)
            return self.post_auction_loss_strat(current_state)
        
        if street == 'turn':
            if current_state.opp_revealed_cards:
                return self.post_auction_win_strat_turn(current_state) 
            return self.post_auction_loss_strat(current_state)
        
        if street == 'river':
            if current_state.opp_revealed_cards:
                return self.post_auction_win_strat_river(current_state)
            return self.post_auction_loss_strat(current_state)
        
        return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

if __name__ == '__main__':
    run_bot(Player(), parse_args())




