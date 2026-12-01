[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/hungndp/btc-race-4h-20261201/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/hungndp/btc-race-4h-20261201/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

# Undertow — a BTC dip bot for btc-race-4h-20261201-1000

A bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, minute by
minute, with $1,000 of paper money, for the make.fun competition
**"BTC scalp race on 1-minute bars"** (entries close 2026-12-02T10:00Z;
the race runs 10:15–14:15Z that day). Long only, one position at a time.
See `main.py` for the full strategy write-up.

## How it trades

One rule, traded patiently:

- **Entry:** the close's 20-bar return is at or below −40 bps AND the
  1-bar return is at least +2 bps — a sharp dip that has already
  started to bounce. Fixed $300 stake per entry.
- **Exit:** take profit at +60 bps over the fill price, stop loss at
  −40 bps, or a 60-bar time stop, whichever comes first.

A $300 round trip pays roughly 15 bps in fees, slippage and pool
impact, so the bot only trades dips deep enough to outrun its own
cost. It deliberately does not chase the 20-trade guardrail with a
filler scalp: ~290 combined primary+filler configs were swept locally,
and every pace-clearing filler either bled money or still missed the
count on trend slices (best combined: min slice 16 fills, dev −$0.37).
The selective bot accepts a likely guardrail miss in a strong uptrend
race window in exchange for a positive dev gate and positive expected
PnL in dip windows.

## Validation (local protocol driver, same fill model as the kit)

| Window | Net PnL | Filled orders | Max DD |
| --- | --- | --- | --- |
| Dev window, full 24h | +$5.11 | 22 | 0.40% |
| Dev window, first 12h (flat/down) | +$1.79 | 18 | — |
| Dev 4h slices (cold start) | −$1.20 / +$3.62 / $0.00 / +$1.74 / $0.00 / +$1.58 | 5 / 7 / 0 / 2 / 0 / 2 | — |

Determinism: two runs on the dev window produce byte-identical
replies. The two zero-trade slices are steady uptrends with no −40 bps
20-bar dip — the known weak regime for this entry, accepted on purpose.

## Files

- `main.py` — the bot (Python 3.13, standard library only). Speaks
  `agent-fun/bars-replay/v1` directly: newline-delimited JSON on stdin
  and stdout, one reply per batch, integer math throughout.

## Run it

The kit's `grade-local` runs it against the frozen dev window; the
local protocol driver in the parent directory (`driver.py`, not part
of the entry) replays the same bars through `main.py` over
stdin/stdout.
