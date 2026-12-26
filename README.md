# IIT Pokerbots 2026: team BonaByte

Our poker bots for IIT Pokerbots 2026, where we finished **6th**. Built by Krish Jain and Prayansh Gupta.

The competition had two games, both heads-up (one bot against one other) over 1,000 hands with a strict thinking-time limit.

| Game | Twist | Final bot |
|---|---|---|
| Sneak Peek Hold'em (round 1) | After the flop, both players bid to see one of the opponent's cards; the winner pays the loser's bid | [sneak-peek-holdem/bots/final.py](sneak-peek-holdem/bots/final.py) |
| Anaconda Hold'em (finals) | Seven private cards and no board; players pass each other 3, then 2, then 1 card, betting in between | [anaconda-holdem/bots/final.py](anaconda-holdem/bots/final.py) |

## Run a match

Use Python 3.12: the `eval7` version the engines need did not install on 3.13.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cd sneak-peek-holdem   # or anaconda-holdem
python engine.py       # add --small_log for shorter logs
```

This plays our final bot against the organisers' example bot. To change the players, edit the file names in that game's `config.py`. Logs go to `logs/`.

## Folders

```text
sneak-peek-holdem/  and  anaconda-holdem/
├── engine.py       plays a match
├── config.py       chooses the two bots
├── BOT_GUIDE.md    organisers' guide to the bot interface
├── bots/           our bots, practice opponents and the pkbot package they import
└── tools/          scripts that build the lookup tables, and a log viewer
docs/               strategy slides
```

## Sneak Peek Hold'em

- **Before the flop:** decisions come from a table of win probabilities for all 169 starting hands, which costs almost no time. [generate_equities.py](sneak-peek-holdem/tools/generate_equities.py) builds such a table by simulation.
- **The auction:** a card is worth most when the result is uncertain, so the bid is `4 × p × (1 − p) × pot × scale`, where `p` is our win probability. `scale` starts at 0.7 and adjusts to win about half the auctions.
- **After the flop:** win probability comes from up to 100 simulated deals, with fewer as the clock runs down. On the river, if we have seen an opponent card, the bot checks all 44 possible second cards instead.
- **Betting:** the estimate is lowered for large bets, dangerous boards and lost auctions. The bot calls only if what is left beats the pot odds plus a margin for the share of our stack at risk.

The [slides](docs/strategy-slides.pdf) explain this strategy in more detail.

| Bot | What changed |
|---|---|
| `v1_monte_carlo.py` | Win probability from a few simulated deals |
| `v2_chen_preflop.py` | Starting hands rated with the Chen formula |
| `v3_street_strategies.py` | Separate flop, turn and river play after winning the auction |
| `v6_opponent_model.py` | Win-probability table before the flop, bids that adapt, tracks how often the opponent folds |
| `final.py` | Tuned after more matches |
| `example.py` | Organisers' example bot |

Versions 4 and 5 were not kept.

To look through a match hand by hand, run `streamlit run tools/log_viewer.py` and upload a `.log` file from `logs/`.

## Anaconda Hold'em

- **Passing cards:** the bot tries every possible pass (35, 21 and 7 options in the three rounds, with a shortcut in the second). It balances the strength of the cards it keeps against how useful the passed cards are to the opponent.
- **Betting:** the best five-card hand is converted to an approximate percentile among random seven-card hands. The bot raises the maximum with roughly the top 18% and calls when the percentile clears a limit that rises with the price.
- **Bluffing:** it bluffs half the pot with middling hands, but only after seeing the opponent respond to at least 15 raises and fold often enough for the bluff to pay.

| Bot | What changed |
|---|---|
| `v1_sampled_percentiles.py` | Hand strength looked up among 100,000 sampled hands |
| `v2_all_tiebreakers.py` | Compact table by hand type that counts every tiebreaker card |
| `v3_tuned_thresholds.py` | New limits for folding, betting and raising |
| `v4_all_in_aware.py` | Keeps its best hand once it is all-in, calls big bets differently |
| `v5_pot_odds_calls.py` | Calls based on the price, raises the maximum with strong hands |
| `v6_bluffing.py` | Bluffs when the opponent folds often enough, remembers scores of hands it has already seen |
| `final.py` | Same strategy, without storing hand scores |
| `opponent_caller.py` | Practice bot: always checks or calls |
| `opponent_maniac.py` | Practice bot: always raises the maximum |
| `opponent_punisher.py` | Practice bot: goes all-in with strong hands, otherwise plays safe |
| `example.py` | Organisers' example bot |

`v1` and `v5` read [percentile_table.py](anaconda-holdem/bots/percentile_table.py). To rebuild it, run `python tools/generate_percentiles.py > bots/percentile_table.py`.

## Local results

Ten 1,000-hand matches per pairing, swapping seats each match, with the final bots:

| Game | Opponent | Matches won | Average chips won per match |
|---|---|---|---|
| Sneak Peek | Organisers' example bot | 10/10 | 86,175 |
| Anaconda | Organisers' example bot | 10/10 | 2,166,326 |
| Anaconda | `opponent_caller.py` | 10/10 | 2,267,464 |

These are simple opponents, so the results show that the bots work, not how strong they are against other teams. The tournament placing is the better measure.

## Credits

The engines, `pkbot`, the bot guides and the example bots come from the organisers: [Sneak Peek](https://github.com/iitpokerbots/bot-engine-2026) and [Anaconda](https://github.com/iitpokerbots/anaconda-poker-2026). We changed only the config files, the log file name and an unreachable error handler in the Sneak Peek engine, and shortened its example bot's comments.
