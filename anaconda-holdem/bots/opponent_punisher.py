import random
from itertools import combinations
from typing import Counter, List, Tuple

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionPass
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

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

def estimate_percentile(score_tuple: Tuple) -> float:
    category = score_tuple[0]
    dist = {
        0: (0.000, 0.174), 1: (0.174, 0.612), 2: (0.612, 0.847),
        3: (0.847, 0.895), 4: (0.895, 0.941), 5: (0.941, 0.971),
        6: (0.971, 0.997), 7: (0.997, 0.999), 8: (0.999, 1.000)
    }
    base, ceiling = dist.get(category, (0.0, 0.0))
    if len(score_tuple) > 1:
        rank_fraction = (score_tuple[1] - 2) / 12.0
    else:
        rank_fraction = 0
    return base + (ceiling - base) * rank_fraction

def score_to_float(score_tuple: Tuple) -> float:
    result = score_tuple[0] * 1_000_000
    for i, t in enumerate(score_tuple[1:]):
        if i < 4:
            result += t * (10 ** (4 - i))
    return result

class PunisherPlayer(BaseBot):
    def __init__(self) -> None:
        pass

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        street = current_state.street
        hand_tuples = parse_hand(current_state.my_hand)

        # ==========================================
        # DEFENSIVE STARVATION EXCHANGES
        # ==========================================
        if street == 'TriplePass':
            best_score = float('-inf')
            best_indices = [0, 1, 2]
            for indices in combinations(range(7), 3):
                give_3 = [hand_tuples[i] for i in indices]
                keep_4 = [hand_tuples[i] for i in range(7) if i not in indices]
                
                # Punisher cares more about starving the opponent (Threat weight 0.7)
                comp = partial_score(keep_4) - 0.7 * set_threat(give_3)
                if comp > best_score:
                    best_score = comp
                    best_indices = list(indices)
            return ActionPass(best_indices)

        elif street == 'DoublePass':
            best_score = float('-inf')
            best_indices = [0, 1]
            for indices in combinations(range(7), 2):
                give_2 = [hand_tuples[i] for i in indices]
                keep_5 = [hand_tuples[i] for i in range(7) if i not in indices]
                
                s_score, _ = best_hand_from_n(keep_5)
                comp = score_to_float(s_score) - 0.7 * set_threat(give_2)
                if comp > best_score:
                    best_score = comp
                    best_indices = list(indices)
            return ActionPass(best_indices)

        elif street == 'SinglePass':
            best_score = float('-inf')
            best_idx = 0
            for i in range(7):
                keep_6 = [hand_tuples[j] for j in range(7) if j != i]
                score, _ = best_hand_from_n(keep_6)
                
                comp = score_to_float(score) - 0.7 * single_card_threat(hand_tuples[i])
                if comp > best_score:
                    best_score = comp
                    best_idx = i
            return ActionPass([best_idx])

        # ==========================================
        # THE "MAX VALUE" EXPLOIT BETTING
        # ==========================================
        elif street.startswith('Betting'):
            hand_score, _ = best_hand_from_n(hand_tuples)
            percentile = estimate_percentile(hand_score)
            
            cost_to_call = current_state.cost_to_call
            
            # EXPLOIT: If we have a monster, shove ALL-IN. The original bot will call it.
            if percentile > 0.80:
                if current_state.can_act(ActionRaise):
                    _, max_raise = current_state.raise_bounds
                    return ActionRaise(max_raise)
                elif current_state.can_act(ActionCall):
                    return ActionCall()
                    
            # If we don't have a monster, play extremely safe.
            if cost_to_call > 0:
                # The original bot only bets/raises when it thinks it's strong.
                # Since we don't have >0.80, we just fold to avoid variance.
                if percentile > 0.65 and cost_to_call < current_state.pot:
                    return ActionCall() if current_state.can_act(ActionCall) else ActionFold()
                return ActionFold() if current_state.can_act(ActionFold) else ActionCheck()
            
            else:
                # Checked to us, and we don't have a monster. Check it back.
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionCall()

        # Fallback
        if current_state.can_act(ActionCheck): return ActionCheck()
        if current_state.can_act(ActionCall): return ActionCall()
        return ActionFold()

if __name__ == '__main__':
    run_bot(PunisherPlayer(), parse_args())