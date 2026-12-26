from pkbot.actions import ActionFold, ActionCall, ActionRaise, ActionPass
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot

from typing import List, Tuple
from itertools import combinations
from collections import Counter, deque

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
    return (RANK_MAP[card_str[0]], SUIT_MAP[card_str[1]])

def parse_hand(hand_strs: List[str]) -> List[Tuple[int, int]]:
    return [parse_card(c) for c in hand_strs]

def card_to_string(card: Tuple[int, int]) -> str:
    return REV_RANK_MAP[card[0]] + REV_SUIT_MAP[card[1]]

def hand_to_strings(cards: List[Tuple[int, int]]) -> List[str]:
    return [card_to_string(c) for c in cards]


# ==========================================
# MODULE 2: Hand Evaluator
# ==========================================

def evaluate_5(cards: List[Tuple[int, int]]) -> Tuple:
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    rank_counts = Counter(ranks)

    counts = sorted(rank_counts.values(), reverse=True)
    unique_ranks = sorted(rank_counts.keys(), reverse=True)

    is_flush = len(set(suits)) == 1
    is_straight = False
    straight_high = 0

    if len(unique_ranks) == 5:
        if unique_ranks[0] - unique_ranks[4] == 4:
            is_straight = True
            straight_high = unique_ranks[0]
        elif unique_ranks == [14, 5, 4, 3, 2]:
            is_straight = True
            straight_high = 5

    if is_straight and is_flush:
        return (8, straight_high)
    if counts[0] == 4:
        quad_rank = [r for r, c in rank_counts.items() if c == 4][0]
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (7, quad_rank, kicker)
    if counts[0] == 3 and counts[1] == 2:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        return (6, trip_rank, pair_rank)
    if is_flush:
        return (5, *ranks)
    if is_straight:
        return (4, straight_high)
    if counts[0] == 3:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (3, trip_rank, *kickers)
    if counts[0] == 2 and counts[1] == 2:
        pairs = sorted([r for r, c in rank_counts.items() if c == 2], reverse=True)
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (2, pairs[0], pairs[1], kicker)
    if counts[0] == 2:
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (1, pair_rank, *kickers)
    return (0, *ranks)


def best_hand_from_n(cards: List[Tuple[int, int]]) -> Tuple[Tuple, List[Tuple[int, int]]]:
    if len(cards) < 5:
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
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    rank_counts = Counter(ranks)

    score = 0
    count_vals = list(rank_counts.values())
    if 4 in count_vals:
        score += 10000
    elif 3 in count_vals:
        score += 5000
    elif count_vals.count(2) == 2:
        score += 2000
    elif count_vals.count(2) == 1:
        score += 1000

    suit_counts = Counter(suits)
    max_suited = max(suit_counts.values()) if suit_counts else 0
    if max_suited == 4:
        score += 3000
    elif max_suited == 3:
        score += 500

    unique_ranks = sorted(rank_counts.keys(), reverse=True)
    if len(unique_ranks) == 4:
        gaps = unique_ranks[0] - unique_ranks[-1]
        if gaps == 3:
            score += 1500
        elif gaps == 4:
            score += 800

    for r in ranks:
        score += r * 10

    return score


# ==========================================
# MODULE 4: Card Threat Scorer
# ==========================================

def single_card_threat(card: Tuple[int, int]) -> int:
    rank = card[0]
    threat = rank * 5
    connector_bonus = {
        2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 6,
        9: 6, 10: 5, 11: 4, 12: 3, 13: 2, 14: 1
    }
    threat += connector_bonus.get(rank, 0) * 8
    return threat

def set_threat(cards: List[Tuple[int, int]]) -> int:
    if not cards:
        return 0
    base = sum(single_card_threat(c) for c in cards)
    if len(cards) > 1:
        suits = [c[1] for c in cards]
        unique_suits = len(set(suits))
        if unique_suits == 1:
            base += 500 if len(cards) == 3 else 150
        elif unique_suits == 2 and len(cards) == 3:
            base += 150
        ranks = sorted([c[0] for c in cards])
        gaps = [ranks[i + 1] - ranks[i] for i in range(len(ranks) - 1)]
        if gaps:
            if max(gaps) <= 2:
                base += 300
            elif max(gaps) <= 4:
                base += 100
        rank_counts = Counter([c[0] for c in cards])
        max_count = max(rank_counts.values())
        if max_count == 2:
            base += 400
        if max_count == 3:
            base += 1500
    return base


# ==========================================
# MODULE 5: Percentile Estimator
# ==========================================

HAND_DIST = {
    0: (0.000, 0.174),
    1: (0.174, 0.612),
    2: (0.612, 0.847),
    3: (0.847, 0.895),
    4: (0.895, 0.941),
    5: (0.941, 0.971),
    6: (0.971, 0.997),
    7: (0.997, 0.999),
    8: (0.999, 1.000),
}

def estimate_percentile(score_tuple: Tuple) -> float:
    category = score_tuple[0]
    base, ceiling = HAND_DIST[category]
    span = ceiling - base
    tiebreakers = score_tuple[1:]
    if not tiebreakers:
        return base + span * 0.5
    total_weight = 0.0
    weighted_sum = 0.0
    weight = 1.0
    for tb in tiebreakers:
        normalised = max(0.0, min(1.0, (tb - 2) / 12.0))
        weighted_sum += normalised * weight
        total_weight += weight
        weight /= 14.0
    fraction = weighted_sum / total_weight
    return base + span * fraction

def score_to_float(score_tuple: Tuple) -> float:
    result = score_tuple[0] * 1_000_000
    for i, t in enumerate(score_tuple[1:]):
        result += t * (10 ** (4 - i))
    return result



class ManiacBot(BaseBot):
    """Always raises the absolute maximum. Passes worst cards."""

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        street = current_state.street
        
        # --- Give Worst Cards Logic ---
        if street in ['TriplePass', 'DoublePass', 'SinglePass']:
            hand_tuples = parse_hand(current_state.my_hand)
            sorted_indices = sorted(range(7), key=lambda i: hand_tuples[i][0])
            
            if street == 'TriplePass':
                return ActionPass(sorted_indices[:3])
            elif street == 'DoublePass':
                return ActionPass(sorted_indices[:2])
            elif street == 'SinglePass':
                return ActionPass([sorted_indices[0]])
            else:
                return ActionFold()  # Ensure a valid action is always returned

        # --- Hyper-Aggressive Betting Logic ---
        else:
            if current_state.can_act(ActionRaise):
                _, max_raise = current_state.raise_bounds
                return ActionRaise(max_raise)
            if current_state.can_act(ActionCall):
                return ActionCall()
            if current_state.can_act(ActionCheck):
                return ActionCheck()
            return ActionFold()
        
if __name__ == '__main__':
    run_bot(ManiacBot(), parse_args())