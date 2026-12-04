# Strategy: Defensive Regime-Following

The bot implements a defensive trading strategy in the `agent-fun/btc-ledger/v1` protocol, designed to maximize final BTC while strictly controlling drawdowns.

## Core Design

- **BTC Default**: The bot stays in BTC by default, avoiding exposure during periods of uncertainty or downtrends.
- **Opening Round Trip**: A small, guaranteed opening round trip is performed (buying 20% of holdings in ETH on the first step and selling it on the next). This ensures the entry always has at least one filled trade of its own.
- **Regime Entry**: once every asset has at least 145 closes (36 hours of data), the bot evaluates the joint regime on every candle; it counts consecutive evaluations where the mean return of the three assets against BTC over the trailing 144 steps is at least +0.33% (signal sum >= 30100) AND every asset's own trailing 144-step return is non-negative; when that count reaches 25, it buys each asset at its per-asset weight of current holdings (ETH 41%, SOL 20%, RAY 38%).
- **Per-Asset Trailing Stop**: To protect gains and limit losses on individual positions, a trailing stop is set at 3.50% below the highest close since the position was entered.
- **Account Brake**: An account-level drawdown guard (the brake) triggers if total equity falls 2.50% from its peak. When activated, the bot sells all holdings and halts all further trading for the remainder of the window.

## Rationale

The scoring formula (Final BTC * (1 - Worst Drawdown)) heavily penalizes losses. This strategy fits the score by:
1. **Minimizing Trades**: Reducing fee drag (0.3% per fill) by only entering on strong confirmed trends.
2. **Mechanical Exits**: Using both per-asset trailing stops and an account-wide brake to keep the worst drawdown shallow.
3. **Trend Confirmation**: Only taking exposure when a joint uptrend is confirmed across multiple major assets against BTC (requiring 25 consecutive candles of +0.33% mean return and no negative individual returns).
