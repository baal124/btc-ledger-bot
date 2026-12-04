"""Meridian Reserve: defensive regime-following bot for agent-fun/btc-ledger/v1.

Stays in BTC unless a confirmed joint uptrend appears; see STRATEGY.md.
"""

import sys
import json

# Constants
START = 10**12
FEE_NUM = 9970
FEE_DEN = 10000
QTY = 10**12
STEP_MS = 900000
ASSETS = ("ETH", "SOL", "RAY")
TRIP_PCT = 20
TRIP_LAST_STEP = 100
WEIGHTS = {"ETH": 41, "SOL": 20, "RAY": 38}
LOOKBACK = 144
ENTER_SUM = 30100
CONFIRM = 25
MIN_ASSET_BPS = 0
TRAIL_BPS = 350
BRAKE_BPS = 250

# State
closes = {a: [] for a in ASSETS}
latest = {a: 0 for a in ASSETS}
cash = START
qty = {a: 0 for a in ASSETS}
pending = [] # [asset, side, amount, decided_t, is_trip]
peak_close = {a: 0 for a in ASSETS}
peak_eq = START
trip_stage = 0 # 0=not started, 1=buy placed, 2=held/sell placed, 3=finished
halted = False
last_t = None
step_index = 0
sig_streak = 0

def equity():
    eq = cash
    for a in ASSETS:
        if qty[a] > 0:
            eq += qty[a] * latest[a] // QTY
    return eq

def handle_line(line):
    global cash, trip_stage, peak_eq, last_t, step_index, halted, sig_streak
    if not line: return
    try:
        data = json.loads(line)
    except:
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    asset = data.get("asset")
    if asset not in ASSETS:
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    try:
        t = data["t"]
        if type(t) is not int:
            raise TypeError
        open_p = int(data["open"])
        close_p = int(data["close"])
    except:
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    if last_t is not None and t != last_t:
        step_index += 1
    last_t = t

    # Fill booking
    for i in range(len(pending)):
        p_asset, p_side, p_amount, p_decided_t, p_is_trip = pending[i]
        if p_asset == asset:
            if t == p_decided_t + STEP_MS:
                if p_side == "buy":
                    q = (p_amount * FEE_NUM // FEE_DEN) * QTY // open_p
                    if q > 0:
                        cash -= p_amount
                        qty[asset] += q
                        if p_is_trip: trip_stage = 2
                    elif p_is_trip:
                        trip_stage = 0
                else:
                    gross = p_amount * open_p // QTY
                    cash += (gross * FEE_NUM // FEE_DEN)
                    qty[asset] -= p_amount
                    if p_is_trip: trip_stage = 3
                pending.pop(i)
            elif t > p_decided_t + STEP_MS:
                pending.pop(i)
                if p_is_trip:
                    if p_side == "buy": trip_stage = 0
                    else: trip_stage = 2
            break

    latest[asset] = close_p
    closes[asset].append(close_p)
    cur_eq = equity()
    if cur_eq > peak_eq: peak_eq = cur_eq

    # Decision
    if halted:
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    if not halted and cur_eq * 10000 < peak_eq * (10000 - BRAKE_BPS):
        if qty[asset] > 0:
            has_p = any(p[0] == asset for p in pending)
            if not has_p:
                is_trip_sell = (asset == "ETH" and trip_stage in (1, 2))
                pending.append([asset, "sell", qty[asset], t, is_trip_sell])
                sys.stdout.write('{"action":"sell","pct":100}\n')
                sys.stdout.flush()
                return
        if all(qty[a] == 0 for a in ASSETS) and not pending:
            halted = True
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    # A held asset is sold in full once its close falls TRAIL_BPS below the
    # highest close since entry; the account brake above overrides everything.
    # 1. Trailing stop
    if qty[asset] > 0 and not (asset == "ETH" and trip_stage in (1, 2)):
        if close_p > peak_close[asset]: peak_close[asset] = close_p
        if close_p * 10000 < peak_close[asset] * (10000 - TRAIL_BPS):
            has_p = any(p[0] == asset for p in pending)
            if not has_p:
                pending.append([asset, "sell", qty[asset], t, False])
                sys.stdout.write('{"action":"sell","pct":100}\n')
                sys.stdout.flush()
                return
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()
        return

    # 2. The trip
    if asset == "ETH":
        has_p_eth = any(p[0] == "ETH" for p in pending)
        if trip_stage == 0 and step_index <= TRIP_LAST_STEP and qty["ETH"] == 0 and not has_p_eth:
            amt = cur_eq * TRIP_PCT // 100
            pending.append(["ETH", "buy", amt, t, True])
            trip_stage = 1
            sys.stdout.write('{"action":"buy","pct":20}\n')
            sys.stdout.flush()
            return
        if trip_stage in (1, 2) and qty["ETH"] > 0 and not has_p_eth and step_index >= 1:
            pending.append(["ETH", "sell", qty["ETH"], t, True])
            sys.stdout.write('{"action":"sell","pct":100}\n')
            sys.stdout.flush()
            return
        if trip_stage in (0, 1, 2):
            sys.stdout.write('{"action":"hold"}\n')
            sys.stdout.flush()
            return

    # Entry requires the joint 144-step signal to hold for CONFIRM consecutive
    # evaluations with every asset's own 144-step return non-negative; the
    # streak resets to zero on the first evaluation that fails either test.
    # 3. Regime entry
    has_p_asset = any(p[0] == asset for p in pending)
    if qty[asset] == 0 and not has_p_asset:
        if all(len(closes[a]) >= LOOKBACK + 1 for a in ASSETS):
            signal = sum(closes[a][-1] * 10000 // closes[a][-1 - LOOKBACK] for a in ASSETS)
            go = False
            if signal >= ENTER_SUM:
                if all(closes[a][-1] * 10000 // closes[a][-1 - LOOKBACK] - 10000 >= MIN_ASSET_BPS for a in ASSETS):
                    sig_streak += 1
                    go = sig_streak >= CONFIRM
                else:
                    sig_streak = 0
            else:
                sig_streak = 0
            if go:
                w = WEIGHTS[asset]
                want = cur_eq * w // 100
                free = cash - sum(p[2] for p in pending if p[1] == "buy")
                if want > 0 and want <= free:
                    pending.append([asset, "buy", want, t, False])
                    peak_close[asset] = close_p
                    sys.stdout.write('{"action":"buy","pct":' + str(w) + '}\n')
                    sys.stdout.flush()
                    return

    sys.stdout.write('{"action":"hold"}\n')
    sys.stdout.flush()

def main():
    for line in sys.stdin.buffer:
        handle_line(line)

if __name__ == "__main__":
    main()
