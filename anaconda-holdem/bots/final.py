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
    # Base 100 prevents high-rank tiebreakers (like an Ace=14) 
    # from overflowing and overriding higher priority tiebreaker categories.
    result = score_tuple[0] * 10_000_000_000
    for i, t in enumerate(score_tuple[1:]):
        result += t * (100 ** (4 - i))
    return float(result)


# ==========================================
# MODULE 6: Opponent Model
# ==========================================

# Minimum number of raise observations before we trust the fold-rate estimate.
MIN_BLUFF_SAMPLES = 15

class OpponentProfile:
    def __init__(self):
        self.rounds_observed = 0
        self.showdowns_seen = 0

        # Estimate of the minimum percentile the opponent bets with.
        # Starts at 0.80 (assume opponent is a tight-aggressive bot).
        self.opp_bet_threshold: float = 0.80
        self.recent_bet_vs_strength: deque = deque(maxlen=50)

        # Fold-to-raise tracking.
        # raise_faced  : number of times opponent faced our raise
        # raise_folded : number of those times they folded
        self.raise_faced: int = 0
        self.raise_folded: int = 0

    @property
    def fold_to_raise_rate(self) -> float | None:
        """Opponent's empirical fold-to-raise frequency.
        Returns None when we have too few samples to trust the estimate."""
        if self.raise_faced < MIN_BLUFF_SAMPLES:
            return None
        return self.raise_folded / self.raise_faced

    def bluff_is_profitable(self, bluff_raise: int, pot: int) -> bool:
        """
        A bluff raise of `bluff_raise` into `pot` is profitable when:
            fold_rate > bluff_raise / (pot + bluff_raise)
        i.e. we need the opponent to fold often enough to recover the raise cost.
        We add a 5% safety margin so we only bluff when it's clearly +EV.
        """
        ftr = self.fold_to_raise_rate
        if ftr is None:
            return False   # Not enough data — don't bluff yet.
        break_even = bluff_raise / (pot + bluff_raise)
        return ftr > break_even + 0.05

    def record_raise_outcome(self, opp_folded: bool) -> None:
        self.raise_faced += 1
        if opp_folded:
            self.raise_folded += 1

    def update_on_showdown(self, opp_final_hand: List[str], opp_wagered_big: bool):
        opp_tuples = parse_hand(opp_final_hand)
        opp_score, _ = best_hand_from_n(opp_tuples)
        opp_percentile = estimate_percentile(opp_score)
        self.showdowns_seen += 1
        if opp_wagered_big:
            # The opponent bet big — update our estimate of their betting floor.
            self.recent_bet_vs_strength.append(opp_percentile)
            if len(self.recent_bet_vs_strength) >= 5:
                self.opp_bet_threshold = (
                    0.7 * self.opp_bet_threshold
                    + 0.3 * min(self.recent_bet_vs_strength)
                )


class RoundState:
    def __init__(self):
        self.our_starting_hand: List[Tuple[int, int]] = []
        self.our_hand_tuples: List[Tuple[int, int]] = []
        self.given_in_ex1: List[Tuple[int, int]] = []
        self.kept_after_ex1: List[Tuple[int, int]] = []
        self.opp_wagered_big: bool = False
        # Did we raise at any point this hand?
        self.we_raised: bool = False


# ==========================================
# MODULE 7: Main Bot Class
# ==========================================

class Player(BaseBot):
    def __init__(self) -> None:
        self.profile = OpponentProfile()
        self.round_state = RoundState()

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        self.round_state = RoundState()
        self.round_state.our_hand_tuples = parse_hand(current_state.my_hand)
        self.round_state.our_starting_hand = list(self.round_state.our_hand_tuples)

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        self.profile.rounds_observed += 1

        # If we raised this hand, record whether the opponent folded.
        # They folded if there was no showdown and we won the pot. No showdown
        # and a loss means that we folded to a later bet.
        if self.round_state.we_raised:
            opp_folded = not current_state.opp_hand and current_state.payoff > 0
            self.profile.record_raise_outcome(opp_folded)

        if current_state.opp_hand:
            self.profile.update_on_showdown(
                current_state.opp_hand,
                self.round_state.opp_wagered_big,
            )

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        street = current_state.street
        hand_tuples = parse_hand(current_state.my_hand)

        # ==========================================
        # EXCHANGE 1: Give 3 cards (TriplePass)
        # ==========================================
        if street == 'TriplePass':
            best_score = -1
            best_indices = [0, 1, 2]

            for indices in combinations(range(7), 3):
                give_3 = [hand_tuples[i] for i in indices]
                keep_4 = [hand_tuples[i] for i in range(7) if i not in indices]
                composite = 1.0 * partial_score(keep_4) - 0.4 * set_threat(give_3)
                if composite > best_score:
                    best_score = composite
                    best_indices = list(indices)

            self.round_state.given_in_ex1 = [hand_tuples[i] for i in best_indices]
            self.round_state.kept_after_ex1 = [
                hand_tuples[i] for i in range(7) if i not in best_indices
            ]
            return ActionPass(best_indices)

        # ==========================================
        # EXCHANGE 2: Give 2 cards (DoublePass)
        # ==========================================
        elif street == 'DoublePass':
            score, core_5 = best_hand_from_n(hand_tuples)
            core_set = set(core_5)
            buffer_indices = [i for i, c in enumerate(hand_tuples) if c not in core_set]

            if len(buffer_indices) == 2:
                give_2_indices = buffer_indices
            else:
                best_comp = -1
                give_2_indices = [0, 1]
                for indices in combinations(range(7), 2):
                    give_cand = [hand_tuples[i] for i in indices]
                    keep_cand = [hand_tuples[i] for i in range(7) if i not in indices]
                    s_score, _ = best_hand_from_n(keep_cand)
                    comp = score_to_float(s_score) - 0.4 * set_threat(give_cand)
                    if comp > best_comp:
                        best_comp = comp
                        give_2_indices = list(indices)

            # Safety: if selected cards are highly synergistic, do full search.
            give_2_cards = [hand_tuples[i] for i in give_2_indices]
            if set_threat(give_2_cards) > 150:
                best_comp = -1
                for indices in combinations(range(7), 2):
                    give_cand = [hand_tuples[i] for i in indices]
                    keep_cand = [hand_tuples[i] for i in range(7) if i not in indices]
                    s_score, _ = best_hand_from_n(keep_cand)
                    comp = score_to_float(s_score) - 0.4 * set_threat(give_cand)
                    if comp > best_comp:
                        best_comp = comp
                        give_2_indices = list(indices)

            return ActionPass(give_2_indices)

        # ==========================================
        # EXCHANGE 3: Give 1 card (SinglePass)
        # ==========================================
        elif street == 'SinglePass':
            best_comp = -1
            best_idx = 0
            for i in range(7):
                keep_cand = [hand_tuples[j] for j in range(7) if j != i]
                score, _ = best_hand_from_n(keep_cand)
                threat = single_card_threat(hand_tuples[i])
                comp = score_to_float(score) - 0.4 * threat
                if comp > best_comp:
                    best_comp = comp
                    best_idx = i
            return ActionPass([best_idx])

        # ==========================================
        # BETTING LOGIC
        # ==========================================
        elif street.startswith('Betting'):
            hand_score, _ = best_hand_from_n(hand_tuples)
            hand_percentile = estimate_percentile(hand_score)

            cost_to_call = current_state.cost_to_call
            pot = current_state.pot

            # Threshold for genuine value raises (monsters only).
            RAISE_THRESHOLD = 0.82
            # Semi-bluff window: hands with real equity if called, but not
            # strong enough to value-raise. Bluffing with pure air is -EV
            # because we still lose the pot when called.
            BLUFF_MIN = 0.35
            BLUFF_MAX = 0.65

            if cost_to_call > 0:
                # Opponent has bet or raised into us.
                # Do NOT bluff-raise over their bet — we'd need a very high fold
                # rate and they've already shown initiative/strength.
                pot_odds = cost_to_call / (pot + cost_to_call)

                # Required percentile scales with pot odds.
                required_percentile = min(0.90, pot_odds + 0.37)

                if hand_percentile < required_percentile:
                    if current_state.can_act(ActionFold):
                        return ActionFold()
                    if current_state.can_act(ActionCheck):
                        return ActionCheck()
                    return ActionCall()

                # Strong enough — value raise if monster, else call.
                if hand_percentile >= RAISE_THRESHOLD:
                    if current_state.can_act(ActionRaise):
                        _, max_raise = current_state.raise_bounds
                        self.round_state.we_raised = True
                        self.round_state.opp_wagered_big = True
                        return ActionRaise(max_raise)
                    return ActionCall()

                return ActionCall() if current_state.can_act(ActionCall) else ActionCheck()

            else:
                # No cost to act — opponent checked or we are first to act.

                # ---- Value bet ----
                if hand_percentile >= RAISE_THRESHOLD:
                    if current_state.can_act(ActionRaise):
                        _, max_raise = current_state.raise_bounds
                        self.round_state.we_raised = True
                        return ActionRaise(max_raise)

                # ---- Bluff ----
                # Only attempt when:
                #   1. Hand is in the semi-bluff window (has equity if called)
                #   2. We have enough fold-rate observations to trust the data
                #   3. A half-pot raise is mathematically profitable given
                #      the opponent's observed fold-to-raise frequency
                elif BLUFF_MIN <= hand_percentile <= BLUFF_MAX:
                    if current_state.can_act(ActionRaise):
                        min_raise, max_raise = current_state.raise_bounds
                        # Use a half-pot bluff — cheaper, needs lower fold rate.
                        bluff_size = max(min_raise, min(int(pot * 0.5), max_raise))
                        if self.profile.bluff_is_profitable(bluff_size, pot):
                            self.round_state.we_raised = True
                            return ActionRaise(bluff_size)

                # ---- Check behind ----
                if current_state.can_act(ActionCheck):
                    return ActionCheck()
                return ActionCall() if current_state.can_act(ActionCall) else ActionFold()

        # Fallback.
        if current_state.can_act(ActionCheck):
            return ActionCheck()
        if current_state.can_act(ActionCall):
            return ActionCall()
        return ActionFold()


if __name__ == '__main__':
    run_bot(Player(), parse_args())
