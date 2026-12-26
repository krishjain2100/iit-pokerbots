import streamlit as st
import pandas as pd
import re

def parse_logs(log_text):
    """Parses the raw text log into a structured list of dictionaries, including step-by-step actions."""
    if not log_text.strip():
        return []

    # Split the log into blocks starting with "Round #"
    round_blocks = re.split(r'(?=Round #\d+)', log_text.strip())
    round_blocks = [b for b in round_blocks if b.startswith('Round #')]
    
    parsed_data = []
    
    for block in round_blocks:
        data = {
            'round_num': None,
            'player_chips': {},
            'hands': {},
            'flop': None,
            'turn': None,
            'river': None,
            'auction_reveals': [],
            'awards': {},
            'actions': {
                'Pre-Flop': [],
                'Auction': [],
                'Flop': [],
                'Turn': [],
                'River': [],
                'Showdown': []
            }
        }
        
        # 1. Macro Information Extraction (Cards, Chips, Awards)
        round_match = re.search(r'Round #(\d+), ([\w_]+) \(([-\d]+)\), ([\w_]+) \(([-\d]+)\)', block)
        if round_match:
            data['round_num'] = int(round_match.group(1))
            data['player_chips'][round_match.group(2)] = int(round_match.group(3))
            data['player_chips'][round_match.group(4)] = int(round_match.group(5))
            
        hands_matches = re.findall(r'([\w_]+) received \[([\w\s]+)\]', block)
        for player, cards in hands_matches:
            data['hands'][player] = cards
            
        flop_match = re.search(r'Flop \[([\w\s]+)\]', block)
        turn_match = re.search(r'Turn \[([\w\s]+)\]', block)
        river_match = re.search(r'River \[([\w\s]+)\]', block)
        
        if flop_match: data['flop'] = flop_match.group(1)
        if turn_match: data['turn'] = turn_match.group(1)
        if river_match: data['river'] = river_match.group(1)
            
        auction_matches = re.findall(r'([\w_]+) won the auction and was revealed \[([\w\s]+)\]', block)
        for winner, card in auction_matches:
            data['auction_reveals'].append({'winner': winner, 'card_revealed': card})
            
        awards_matches = re.findall(r'([\w_]+) awarded ([-\d]+)', block)
        for player, amount in awards_matches:
            data['awards'][player] = int(amount)
            
        # 2. Step-by-Step Action Timeline Extraction
        current_phase = 'Pre-Flop'
        flop_counter = 0
        
        for line in block.strip().split('\n'):
            line = line.strip()
            if not line: continue
            
            # Determine Phase Transitions
            if line.startswith('Flop ['):
                flop_counter += 1
                if flop_counter == 1:
                    current_phase = 'Auction'
                else:
                    current_phase = 'Flop'
                continue
            elif line.startswith('Turn ['):
                current_phase = 'Turn'
                continue
            elif line.startswith('River ['):
                current_phase = 'River'
                continue
            elif 'shows [' in line or 'awarded' in line:
                current_phase = 'Showdown'
                
            # Capture Actions
            action_keywords = ['posts', 'calls', 'checks', 'bets', 'folds', 'raises', 'bids', 'won the auction', 'shows', 'awarded']
            if any(kw in line for kw in action_keywords):
                if 'received [' not in line: # Skip card dealing lines to keep it clean
                    data['actions'][current_phase].append(line)
                    
        parsed_data.append(data)
        
    return parsed_data

# --- STREAMLIT UI ---
st.set_page_config(page_title="Sneakpeek Poker Visualizer", layout="wide")
st.title("🃏 Sneakpeek Hold'em Visualizer")

st.markdown("Upload a `.log` file or paste your game logs below to generate a dashboard.")

uploaded_log = st.file_uploader("Upload Log File (.log)", type=["log"])
raw_logs = ""

if uploaded_log is not None:
    raw_logs = uploaded_log.getvalue().decode("utf-8", errors="replace")
else:
    raw_logs = st.text_area("Log Input", height=150)

if raw_logs:
    rounds_data = parse_logs(raw_logs)
    
    if not rounds_data:
        st.warning("No rounds detected. Please check the log format.")
    else:
        # --- SECTION 1: MACRO STATS (THE GRAPH) ---
        st.header("📈 Match Overview")
        
        chart_data = []
        for r in rounds_data:
            row = {'Round': r['round_num']}
            for player, chips in r['player_chips'].items():
                row[player] = chips
            chart_data.append(row)
            
        df = pd.DataFrame(chart_data).set_index('Round')
        st.line_chart(df)
        
        # --- SECTION 2: MICRO STATS (THE ROUND REPLAY) ---
        st.header("🔍 Round Replay")
        
        round_numbers = [r['round_num'] for r in rounds_data]
        selected_round_num = st.select_slider("Select a Round to Inspect", options=round_numbers)
        
        r_data = next((r for r in rounds_data if r['round_num'] == selected_round_num), None)
        
        if r_data:
            players = list(r_data['player_chips'].keys())
            if len(players) == 2:
                p1, p2 = players[0], players[1]
                
                col1, col2, col3 = st.columns([1, 1, 1])
                
                with col1:
                    st.subheader(f"👤 {p1}")
                    st.write(f"**Starting Chips:** {r_data['player_chips'].get(p1, 0)}")
                    st.write(f"**Hole Cards:** `{r_data['hands'].get(p1, 'Folded/Unknown')}`")
                    st.metric("Net Round Profit", r_data['awards'].get(p1, 0))
                    
                with col2:
                    st.subheader("🃏 The Board")
                    if r_data['flop']: st.info(f"**Flop:** `{r_data['flop']}`")
                    else: st.write("No Flop")
                    
                    if r_data['turn']: st.warning(f"**Turn:** `{r_data['turn']}`")
                    if r_data['river']: st.error(f"**River:** `{r_data['river']}`")
                        
                    st.markdown("---")
                    st.subheader("👁️ Auction Results")
                    if r_data['auction_reveals']:
                        for reveal in r_data['auction_reveals']:
                            st.success(f"**{reveal['winner']}** saw opponent's `{reveal['card_revealed']}`")
                    else:
                        st.write("No auction occurred.")
                        
                with col3:
                    st.subheader(f"👤 {p2}")
                    st.write(f"**Starting Chips:** {r_data['player_chips'].get(p2, 0)}")
                    st.write(f"**Hole Cards:** `{r_data['hands'].get(p2, 'Folded/Unknown')}`")
                    st.metric("Net Round Profit", r_data['awards'].get(p2, 0))

                # --- NEW SECTION: ACTION TIMELINE ---
                st.markdown("---")
                st.subheader("⏱️ Action Timeline")
                
                phases = ["Pre-Flop", "Auction", "Flop", "Turn", "River", "Showdown"]
                
                # Create columns so the timeline doesn't take up too much vertical space
                timeline_cols = st.columns(len([p for p in phases if r_data['actions'][p]]))
                col_idx = 0
                
                for phase in phases:
                    if r_data['actions'][phase]:
                        with timeline_cols[col_idx]:
                            st.markdown(f"**{phase}**")
                            for action in r_data['actions'][phase]:
                                # Assign icons for easier visual scanning
                                icon = "🔹"
                                if "bets" in action or "raises" in action: icon = "🔥"
                                elif "checks" in action: icon = "✊"
                                elif "calls" in action: icon = "⚖️"
                                elif "folds" in action: icon = "🏳️"
                                elif "bids" in action: icon = "💰"
                                elif "won" in action: icon = "👁️"
                                
                                st.write(f"{icon} {action}")
                        col_idx += 1