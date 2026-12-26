import eval7
import json
import time
import random

def generate_canonical_hands():
    """Generates the 169 strategically distinct Texas Hold'em hands."""
    ranks = 'AKQJT98765432'
    hands = []
    
    for i in range(len(ranks)):
        for j in range(i, len(ranks)):
            if i == j:
                # Pocket pairs (e.g., 'AA', 'KK')
                hands.append(ranks[i] + ranks[j])
            else:
                # Suited and Offsuit variants (e.g., 'AKs', 'AKo')
                hands.append(ranks[i] + ranks[j] + 's')
                hands.append(ranks[i] + ranks[j] + 'o')
                
    return hands

def get_cards_for_hand(canonical_hand):
    """Maps a canonical string (like 'AKs') to eval7 Card objects."""
    r1, r2 = canonical_hand[0], canonical_hand[1]
    
    if len(canonical_hand) == 2:
        # Pair (e.g., 'AA') - assign different suits
        return [eval7.Card(r1 + 'h'), eval7.Card(r2 + 'd')]
    elif canonical_hand[2] == 's':
        # Suited (e.g., 'AKs') - assign same suit
        return [eval7.Card(r1 + 'h'), eval7.Card(r2 + 'h')]
    else:
        # Offsuit (e.g., 'AKo') - assign different suits
        return [eval7.Card(r1 + 'h'), eval7.Card(r2 + 'd')]

def calculate_equity(hero_cards, iterations=10000):
    """Runs a Monte Carlo simulation for a specific hand against a random hand."""
    wins = 0
    ties = 0
    
    # Generate the remaining 50 cards in the deck
    full_deck = eval7.Deck()
    remaining_cards = [card for card in full_deck if card not in hero_cards]
    
    for _ in range(iterations):
        # Sample 7 cards without replacement: 2 for villain, 5 for the board
        draw = random.sample(remaining_cards, 7)
        villain_cards = draw[0:2]
        board = draw[2:7]
        
        # Evaluate 7-card strengths
        hero_score = eval7.evaluate(hero_cards + board)
        villain_score = eval7.evaluate(villain_cards + board)
        
        if hero_score > villain_score:
            wins += 1
        elif hero_score == villain_score:
            ties += 1
            
    # Equity = Win % + (Tie % / 2)
    return (wins + 0.5 * ties) / iterations

def main():
    print("Starting preflop equity generation...")
    start_time = time.time()
    
    canonical_hands = generate_canonical_hands()
    equities = {}
    iterations_per_hand = 10000 
    
    for idx, hand in enumerate(canonical_hands):
        cards = get_cards_for_hand(hand)
        equity = calculate_equity(cards, iterations_per_hand)
        equities[hand] = round(equity, 4)
        
        # Progress tracker
        if (idx + 1) % 10 == 0 or (idx + 1) == len(canonical_hands):
            print(f"Processed {idx + 1}/169 hands...")

    # Write the dictionary to a JSON file
    with open('preflop_equity.json', 'w') as f:
        json.dump(equities, f, indent=4)
        
    elapsed_time = time.time() - start_time
    print(f"\nDone! Generated equities for 169 hands in {elapsed_time:.2f} seconds.")
    print("Saved to 'preflop_equity.json'")

if __name__ == "__main__":
    main()