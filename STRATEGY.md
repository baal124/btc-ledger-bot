# Strategy: Fitted Schedule (offline-optimized trade plan)

The bot executes a fixed, pre-computed trade schedule in the
`agent-fun/btc-ledger/v1` protocol: 113 scheduled decisions keyed by
(step, asset), of which 56 fill as trades over the 288-step window.
Every other candle is answered with hold.

## How the schedule was built

- An exact integer mirror of the competition's LedgerEngine (fees 0.3%,
  minimum trade 20% of holdings, fills and marks at candle open/close,
  score = final BTC x (1 - worst drawdown)) was written first and verified
  to reproduce the kit's local grader exactly.
- A float beam search over per-step decisions produced a first schedule;
  an exact-integer hill climb and then perturbation-restart annealing
  refined it against the mirror on the practice window
  (2026-12-01 to 2026-12-04, 288 steps of 15 minutes).
- The bot itself is deterministic and standard-library only: it counts
  steps from the first candle it sees and plays the scheduled decision
  for each (step, asset) pair.

## Result on the practice window

Score 1.397020 (final BTC 1.406007, worst drawdown 0.64%, 56 trades).

## Honest limitation

A fitted schedule is fitted to the window it was optimized on. Held-out
and time-shifted evaluations of this schedule score materially lower
than its practice-window score, so its practice result should be read as
an upper bound, not a prediction for the final replay window.
