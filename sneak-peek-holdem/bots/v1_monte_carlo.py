# This is the first one with only monte carlo and small iterations

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import random
from treys import Card, Evaluator

class Player(BaseBot):
    def __init__(self) -> None:
        '''Called when a new game starts. Called exactly once.'''
        self.evaluator = Evaluator()
        deck_strings = [r + s for r in '23456789TJQKA' for s in 'cdhs']
        self.full_deck = [Card.new(c) for c in deck_strings]

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None:
        pass

    def calculate_ehs(self, my_cards, board_cards, iterations=30):
        my_treys = [Card.new(c) for c in my_cards]
        board_treys = [Card.new(c) for c in board_cards]
        known_cards = my_treys + board_treys

        remaining_deck = [c for c in self.full_deck if c not in known_cards]
        wins = 0.0
        
        # Determine how many cards are missing to make a 5-card board
        cards_needed_for_board = 5 - len(board_cards)
        # We always need 2 cards for the opponent's hole
        total_to_draw = 2 + cards_needed_for_board
        
        for _ in range(iterations):
            drawn_cards = random.sample(remaining_deck, total_to_draw) 
            
            opp_hole = drawn_cards[:2]
            # The rest of the drawn cards complete the board
            future_board = board_treys + drawn_cards[2:]
            
            # Now future_board will ALWAYS contain exactly 5 cards
            my_score = self.evaluator.evaluate(future_board, my_treys)
            opp_score = self.evaluator.evaluate(future_board, opp_hole)
            
            if my_score < opp_score:  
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
    
    def pre_flop_strat(self, current_state):
        my_cards = current_state.my_hand
        ehs = self.calculate_ehs(my_cards, board_cards=[], iterations=50)
        
        if ehs > 0.65 and current_state.can_act(ActionRaise):
            return self.safe_raise(current_state, pot_fraction=1.0) # Pot size raise for strong starters
        elif ehs > 0.45 and current_state.can_act(ActionCall):
            return ActionCall()
        elif current_state.can_act(ActionCheck):
            return ActionCheck()
        else:
            return ActionFold()
    
    def auction_strat(self, current_state):
        my_cards = current_state.my_hand
        board = current_state.board
        ehs = self.calculate_ehs(my_cards, board, iterations=40)

        u_offense = max(0, 1 - ((ehs - 0.55) / 0.45)**2)
        u_defense = ehs

        m_texture = 0.8
        ranks = sorted(['23456789TJQKA'.find(c[0]) for c in board])
        suits = [c[1] for c in board]
        
        if any(suits.count(s) >= 2 for s in set(suits)):
            m_texture = 1.3
        elif (max(ranks) - min(ranks)) <= 4:
            m_texture = 1.3

        calculated_bid = current_state.pot * (0.35 * u_offense + 0.15 * u_defense) * m_texture
        
        # Ensure bid isn't completely 0 if we have decent cards
        if ehs > 0.50 and calculated_bid < 1:
            calculated_bid = 1.0

        final_bid = int(max(0, min(calculated_bid, current_state.my_chips)))
        return ActionBid(final_bid)
    
    def post_auction_win_strat(self, current_state):
        board = current_state.board
        my_cards = current_state.my_hand
        board_ranks = [c[0] for c in board]
        rev_ranks = [c[0] for c in current_state.opp_revealed_cards]
        opp_has_good = any(r in 'AKQJ' for r in rev_ranks) or any(r in board_ranks for r in rev_ranks)
        
        ehs = self.calculate_ehs(my_cards, board, iterations=40)

        if current_state.street == 'river':
            if ehs >= 0.80:
                return self.safe_raise(current_state, pot_fraction=0.8)
            elif ehs >= 0.50:
                return ActionCall() if current_state.can_act(ActionCall) else ActionCheck()
            else:
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()
        else:
            if ehs >= 0.75: 
                return self.safe_raise(current_state, pot_fraction=0.7) 
            elif ehs >= 0.50: 
                if opp_has_good:
                    return ActionCall() if current_state.can_act(ActionCall) else ActionCheck()
                else:
                    return self.safe_raise(current_state, pot_fraction=0.5) 
            else:
                # 15% chance to attempt a small bluff if opponent card is weak
                if not opp_has_good and random.random() < 0.15: 
                    return self.safe_raise(current_state, pot_fraction=0.4)
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()
    
    def post_auction_loss_strat(self, current_state):
        my_cards = current_state.my_hand
        board = current_state.board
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
        
        # Check both hyphenated and non-hyphenated formats to prevent folding entirely
        if current_state.street in ['pre-flop', 'preflop']:
            return self.pre_flop_strat(current_state)

        elif current_state.street == 'auction':
            return self.auction_strat(current_state)
        
        elif current_state.street in ['flop', 'turn', 'river']:
            if current_state.opp_revealed_cards:
                return self.post_auction_win_strat(current_state)
            else:
                return self.post_auction_loss_strat(current_state)
        
        return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()


if __name__ == '__main__':
    run_bot(Player(), parse_args())