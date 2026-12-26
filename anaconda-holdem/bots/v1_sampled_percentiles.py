from bisect import bisect
from typing import List, Tuple
from itertools import combinations
from collections import Counter, deque
from itertools import combinations

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionPass
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import bisect
from percentile_table import PERCENTILE_TABLE

TABLE_LENGTH = len(PERCENTILE_TABLE)

# ==========================================
# MODULE 1: Card Representation & Utilities
# ==========================================

RANK_MAP = {str(r): r for r in range(2, 10)}
RANK_MAP.update({'T': 10, 'J': 11, 'Q': 12, 'K': 13, 'A': 14})
REV_RANK_MAP = {v: k for k, v in RANK_MAP.items()}

SUIT_MAP = {'c': 0, 'd': 1, 'h': 2, 's': 3}
REV_SUIT_MAP = {v: k for k, v in SUIT_MAP.items()}

def parse_card(card_str: str) -> Tuple[int, int]:
    """Converts a string like 'Ah' to a tuple (14, 2)."""
    return (RANK_MAP[card_str[0]], SUIT_MAP[card_str[1]])

def parse_hand(hand_strs: List[str]) -> List[Tuple[int, int]]:
    """Converts a list of card strings to tuples."""
    return [parse_card(c) for c in hand_strs]

def card_to_string(card: Tuple[int, int]) -> str:
    """Converts a tuple (14, 2) back to 'Ah'."""
    return REV_RANK_MAP[card[0]] + REV_SUIT_MAP[card[1]]

def hand_to_strings(cards: List[Tuple[int, int]]) -> List[str]:
    """Converts a list of card tuples to strings."""
    return [card_to_string(c) for c in cards]


# ==========================================
# MODULE 2: Hand Evaluator
# ==========================================

def evaluate_5(cards: List[Tuple[int, int]]) -> Tuple:
    """
    Evaluates exactly 5 cards and returns a comparable tuple.
    Format: (Category, Tiebreaker1, Tiebreaker2, ...)
    Higher tuples indicate stronger hands.
    """
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    rank_counts = Counter(ranks)
    
    counts = sorted(rank_counts.values(), reverse=True)
    unique_ranks = sorted(rank_counts.keys(), reverse=True)
    
    is_flush = len(set(suits)) == 1
    
    is_straight = False
    straight_high = 0
    
    # Check for Straight
    if len(unique_ranks) == 5:
        if unique_ranks[0] - unique_ranks[4] == 4:
            is_straight = True
            straight_high = unique_ranks[0]
        # Wheel straight (A, 5, 4, 3, 2)
        elif unique_ranks == [14, 5, 4, 3, 2]:
            is_straight = True
            straight_high = 5

    # 8: Straight Flush
    if is_straight and is_flush:
        return (8, straight_high)
    
    # 7: Four of a Kind
    if counts[0] == 4:
        quad_rank = [r for r, c in rank_counts.items() if c == 4][0]
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (7, quad_rank, kicker)
    
    # 6: Full House
    if counts[0] == 3 and counts[1] == 2:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        return (6, trip_rank, pair_rank)
    
    # 5: Flush
    if is_flush:
        return (5, *ranks)
    
    # 4: Straight
    if is_straight:
        return (4, straight_high)
    
    # 3: Three of a Kind
    if counts[0] == 3:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (3, trip_rank, *kickers)
    
    # 2: Two Pair
    if counts[0] == 2 and counts[1] == 2:
        pairs = sorted([r for r, c in rank_counts.items() if c == 2], reverse=True)
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (2, pairs[0], pairs[1], kicker)
    
    # 1: One Pair
    if counts[0] == 2:
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (1, pair_rank, *kickers)
    
    # 0: High Card
    return (0, *ranks)

def best_hand_from_n(cards: List[Tuple[int, int]]) -> Tuple[Tuple, List[Tuple[int, int]]]:
    """
    Given N cards (typically 5, 6, or 7), returns the best 5-card combination score
    and the 5 cards that make up that hand.
    """
    if(len(cards) < 5):
        raise ValueError("Need at least 5 cards to evaluate best hand.")
    
    best_score = (-1,)
    best_combo = None

    for combo in combinations(cards, 5):
        score = evaluate_5(list(combo))
        if score > best_score:
            best_score = score
            best_combo = list(combo)
    
    if best_combo is None:
        raise ValueError("Failed to find a best hand combination.")
            
    return best_score, best_combo 


# ==========================================
# MODULE 3: Partial Hand Scorer
# ==========================================

def partial_score(cards: List[Tuple[int, int]]) -> int:
    """
    Heuristically scores a 4-card subset to determine its potential
    as a foundation before receiving exchange cards.
    """
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    rank_counts = Counter(ranks)
    
    score = 0
    
    # Multiples
    counts = rank_counts.values()
    if 4 in counts: score += 10000
    if 3 in counts: score += 5000
    if list(counts).count(2) == 2: score += 2000
    if list(counts).count(2) == 1: score += 1000
        
    # Flush Potential
    suit_counts = Counter(suits)
    max_suited = max(suit_counts.values()) if suit_counts else 0
    if max_suited == 4: score += 3000
    if max_suited == 3: score += 500
        
    # Straight Potential
    unique_ranks = sorted(rank_counts.keys(), reverse=True)
    if len(unique_ranks) == 4:
        gaps = unique_ranks[0] - unique_ranks[-1]
        if gaps == 3: score += 1500  # Open-ended
        if gaps == 4: score += 800   # Inside draw
            
    # Raw card strength
    for r in ranks:
        score += r * 10
        
    return score


# ==========================================
# MODULE 4: Card Threat Scorer
# ==========================================

def single_card_threat(card: Tuple[int, int]) -> int:
    """Scores how dangerous a single card is to give to the opponent."""
    rank = card[0]
    threat = rank * 5
    
    connector_bonus = {
        2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 6, 
        9: 6, 10: 5, 11: 4, 12: 3, 13: 2, 14: 1
    }
    threat += connector_bonus.get(rank, 0) * 8
    return threat

def set_threat(cards: List[Tuple[int, int]]) -> int:
    """
    Scores how dangerous a SET of cards is to give away, 
    accounting for synergies (suitedness, connectivity, pairs).
    """
    if not cards:
        return 0
        
    base = sum(single_card_threat(c) for c in cards)
    
    # Synergies only apply if we are passing > 1 card
    if len(cards) > 1:
        suits = [c[1] for c in cards]
        unique_suits = len(set(suits))
        
        if unique_suits == 1:
            base += 500 if len(cards) == 3 else 150
        elif unique_suits == 2 and len(cards) == 3:
            base += 150
            
        ranks = sorted([c[0] for c in cards])
        gaps = [ranks[i+1] - ranks[i] for i in range(len(ranks)-1)]
        
        if gaps:
            if max(gaps) <= 2: base += 300
            elif max(gaps) <= 4: base += 100
            
        rank_counts = Counter([c[0] for c in cards])
        max_count = max(rank_counts.values())
        if max_count == 2: base += 400
        if max_count == 3: base += 1500
        
    return base





# ==========================================
# MODULE 8: Fast Percentile Estimator
# ==========================================

def estimate_percentile(score_tuple: Tuple) -> float:
    """
    Instantly maps a hand score tuple to an approximate global percentile.
    Avoids the 5-10 second overhead of computing 1,000,000 hands at runtime.
    """
    # Category -> (Base Percentile, Max Percentile)
    # bisect_left finds the exact index where score_tuple would be inserted 
    # to maintain the sorted order. 
    # That index is exactly the number of hands mathematically weaker than yours!
    weaker_hands_count = bisect.bisect_left(PERCENTILE_TABLE, score_tuple)
    
    return weaker_hands_count / TABLE_LENGTH


def score_to_float(score_tuple: Tuple) -> float:
    """Fallback float converter for specific arithmetic comparisons."""
    result = score_tuple[0] * 1_000_000
    for i, t in enumerate(score_tuple[1:]):
        if i < 4:
            result += t * (10 ** (4 - i))
    return result


# ==========================================
# MODULE 6: Opponent Model Data Structures
# ==========================================

class OpponentProfile:
    def __init__(self):
        self.rounds_observed = 0
        self.showdowns_seen = 0
        self.r1_aggression = 0.0
        self.bet_credibility = 0.5  # Start neutral
        self.recent_bet_vs_strength = deque(maxlen=50)


class RoundState:
    def __init__(self):
        self.our_hand_tuples = []
        self.give_1_indices = []
        self.give_2_indices = []
        self.give_3_indices = []
        
        # Track what we keep to diff and find out what we received
        self.kept_after_ex1 = []
        self.kept_after_ex2 = []
        
        self.opp_strength_estimate = 0.5


# ==========================================
# MODULE 10: Main Bot Class
# ==========================================

class Player(BaseBot):
    def __init__(self) -> None:
        self.profile = OpponentProfile()
        self.round_state = RoundState()

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        # Reset round state for the new hand
        self.round_state = RoundState()
        self.round_state.our_hand_tuples = parse_hand(current_state.my_hand)

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        self.profile.rounds_observed += 1
        
        # If we reached showdown, opponent's cards are revealed
        if current_state.opp_hand:
            self.profile.showdowns_seen += 1
            opp_final_tuples = parse_hand(current_state.opp_hand)
            opp_score, _ = best_hand_from_n(opp_final_tuples)
            opp_strength = estimate_percentile(opp_score)
            
            # Simple credibility update: Did they bet big with a strong hand?
            if current_state.opp_wager > 40:
                if opp_strength > 0.70:
                    self.profile.bet_credibility = min(1.0, self.profile.bet_credibility + 0.05)
                else:
                    self.profile.bet_credibility = max(0.0, self.profile.bet_credibility - 0.05)

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        street = current_state.street
        hand_tuples = parse_hand(current_state.my_hand)
        
        # ==========================================
        # MODULE 5A: Exchange 1 (Give 3)
        # ==========================================
        if street == 'TriplePass':
            # Step 1: Evaluate our starting 7 cards to see if we already have a monster
            current_score, _ = best_hand_from_n(hand_tuples)
            current_percentile = estimate_percentile(current_score)
            
            # Default weights
            w1 = 1.0  # Self preservation
            w2 = 0.4  # Threat reduction
            w3 = 0.0  # Deception
            
            # DECEPTION OVERRIDE (The Bluff Strategy)
            # If we have a monster hand (>80th percentile), we have >50 rounds of data, 
            # and the opponent is playing predictably (credibility > 0.7)
            if game_info.round_num > 50 and self.profile.bet_credibility > 0.7 and current_percentile > 0.80:
                w3 = 1.5  # Activate deception weight
                
            best_score = float('-inf')
            best_indices = [0, 1, 2]
            
            for indices in combinations(range(7), 3):
                give_3 = [hand_tuples[i] for i in indices]
                keep_4 = [hand_tuples[i] for i in range(7) if i not in indices]
                
                self_score = partial_score(keep_4)
                threat = set_threat(give_3)
                
                # Deception signal: The raw threat of the cards we are passing.
                # When w3 > 0, we are actively trying to maximize this to look scary.
                deception_signal = sum(single_card_threat(c) for c in give_3)
                
                # Composite score with w3 added:
                composite = (w1 * self_score) - (w2 * threat) + (w3 * deception_signal)
                
                if composite > best_score:
                    best_score = composite
                    best_indices = list(indices)
            
            self.round_state.kept_after_ex1 = [hand_tuples[i] for i in range(7) if i not in best_indices]
            return ActionPass(best_indices)

        # ==========================================
        # MODULE 5B: Exchange 2 (Give 2)
        # ==========================================
        elif street == 'DoublePass':
            # Dynamic update: what did we receive?
            received = [c for c in hand_tuples if c not in self.round_state.kept_after_ex1]
            if len(received) == 3:
                # Interpret opponent's give (Module 6 Inference)
                give_strength = set_threat(received)
                if give_strength > 120:  # Very high threat cards received
                    self.round_state.opp_strength_estimate = 0.7 * self.profile.bet_credibility
            
            # Find the best 5-card core from our new 7 cards
            score, core_5 = best_hand_from_n(hand_tuples)
            buffer_2_indices = [i for i, c in enumerate(hand_tuples) if c not in core_5]
            
            # Fallback if core logic leaves us with wrong counts
            if len(buffer_2_indices) != 2:
                buffer_2_indices = [0, 1] 

            give_2_indices = buffer_2_indices
            give_2_cards = [hand_tuples[i] for i in give_2_indices]
            
            # Verify threat limit
            if set_threat(give_2_cards) > 150:
                # Find safer alternative
                best_comp = float('-inf')
                for indices in combinations(range(7), 2):
                    give_cand = [hand_tuples[i] for i in indices]
                    keep_cand = [hand_tuples[i] for i in range(7) if i not in indices]
                    
                    s_score, _ = best_hand_from_n(keep_cand)
                    comp = score_to_float(s_score) - 0.4 * set_threat(give_cand)
                    
                    if comp > best_comp:
                        best_comp = comp
                        give_2_indices = list(indices)

            self.round_state.kept_after_ex2 = [hand_tuples[i] for i in range(7) if i not in give_2_indices]
            return ActionPass(give_2_indices)

        # ==========================================
        # MODULE 5C: Exchange 3 (Give 1)
        # ==========================================
        elif street == 'SinglePass':
            best_comp = float('-inf')
            best_idx = 0
            
            for i in range(7):
                give_cand = [hand_tuples[i]]
                keep_cand = [hand_tuples[j] for j in range(7) if j != i]
                
                score, _ = best_hand_from_n(keep_cand)
                threat = single_card_threat(give_cand[0])
                comp = score_to_float(score) - 0.4 * threat
                
                if comp > best_comp:
                    best_comp = comp
                    best_idx = i
                    
            return ActionPass([best_idx])

        # ==========================================
        # MODULE 7: Betting Logic
        # ==========================================
        elif street.startswith('Betting'):
            hand_score, _ = best_hand_from_n(hand_tuples)
            hand_percentile = estimate_percentile(hand_score)
            
            # Adjust strength based on opponent model
            p_opp_strong = self.round_state.opp_strength_estimate
            adjusted_percentile = hand_percentile * (1 - 0.3 * p_opp_strong)
            
            cost_to_call = current_state.cost_to_call
            pot = current_state.pot
            pot_odds = cost_to_call / (pot + cost_to_call) if cost_to_call > 0 else 0
            
            FOLD_THRESHOLD = 0.25
            CALL_THRESHOLD = 0.50
            RAISE_THRESHOLD = 0.75

            # Facing a bet
            if cost_to_call > 0:
                if adjusted_percentile < FOLD_THRESHOLD and pot_odds > adjusted_percentile:
                    if current_state.can_act(ActionFold):
                        return ActionFold()
                elif adjusted_percentile < RAISE_THRESHOLD:
                    if current_state.can_act(ActionCall):
                        return ActionCall()
                else:
                    if current_state.can_act(ActionRaise):
                        min_raise, max_raise = current_state.raise_bounds
                        # Scale raise size by how good our hand is
                        fraction = (adjusted_percentile - RAISE_THRESHOLD) / (1.0 - RAISE_THRESHOLD)
                        raise_amt = min_raise + fraction * (max_raise - min_raise)
                        raise_amt = max(min_raise, min(int(raise_amt), max_raise))
                        return ActionRaise(raise_amt)
                    elif current_state.can_act(ActionCall):
                        return ActionCall()

            # No bet to call (First to act or checked to us)
            else:
                if adjusted_percentile < CALL_THRESHOLD:
                    if current_state.can_act(ActionCheck):
                        return ActionCheck()
                else:
                    if current_state.can_act(ActionRaise):
                        min_raise, max_raise = current_state.raise_bounds
                        fraction = (adjusted_percentile - CALL_THRESHOLD) / (1.0 - CALL_THRESHOLD)
                        bet_amt = pot * (0.5 + fraction * 1.5)
                        bet_amt = max(min_raise, min(int(bet_amt), max_raise))
                        return ActionRaise(bet_amt)
            
            # Fallback safe action
            if current_state.can_act(ActionCheck): return ActionCheck()
            if current_state.can_act(ActionCall): return ActionCall()
            return ActionFold()

        # Fallback for unexpected states
        if current_state.can_act(ActionCheck): return ActionCheck()
        if current_state.can_act(ActionCall): return ActionCall()
        return ActionFold()

if __name__ == '__main__':
    run_bot(Player(), parse_args())

