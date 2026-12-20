"""
The 5 EMA short - the rules (Amar 2026-12-17 .. 12-20). PURE: candles and levels in, a candidate or an exit out.

    setup    a closed 5-min candle whose LOW is above the 5 EMA, near the 15-min high / low, PDH or PDL
    entry    short at the CLOSE of the first later candle that trades below the setup candle's low
    SL       the setup candle's high; a close already at or above it is no trade
    target   1:2
    again    every valid short is taken, also at a level that stopped one out earlier

A newer setup candle replaces the one waiting. A setup whose low trades is used up, whether or not it could be taken.
The 15-min high / low count from the 09:30 candle on (the range is complete then), PDH / PDL all day.
There is no time rule, trade count or loss limit here: the risk manager owns those.
"""

from config import CANDLE_INTERVAL_SECONDS, EMA_PERIOD, LAST_LIVE_MINUTE, NEAR_PCT, TARGET_R

IST_OFFSET_SECONDS = 19800
OPEN_MINUTE, RANGE_DONE_MINUTE = 9 * 60 + 15, 9 * 60 + 30
NAMES = {"orh": "15-MIN HIGH", "orl": "15-MIN LOW", "pdh": "PDH", "pdl": "PDL"}


def ist_minute(ts):
    return ((int(ts) + IST_OFFSET_SECONDS) % 86400) // 60


def clock(ts):
    m = ist_minute(ts)
    return f"{m // 60:02d}:{m % 60:02d}"


def ema_values(warmup, bars):
    """The 5 EMA at each of today's candles, run on from the earlier candles as a chart does."""
    k, e, out = 2 / (EMA_PERIOD + 1), None, []
    for b in list(warmup) + list(bars):
        e = b["close"] if e is None else e + k * (b["close"] - e)
        out.append(e)
    return out[len(warmup):]


def levels(bars, daily):
    """The four levels. RAISES when one cannot be placed - a setup must never be judged on a missing level."""
    if not isinstance(daily, dict) or daily.get("pd_high") is None or daily.get("pd_low") is None:
        raise RuntimeError("no daily read with pd_high / pd_low - PDH / PDL cannot be placed")
    if daily.get("stale"):
        raise RuntimeError(f"the daily read for trade_date {daily.get('trade_date')} is stale - "
                           f"its PDH / PDL would be an older session's")
    first = [b for b in bars if ist_minute(b["ts"]) < RANGE_DONE_MINUTE]
    if [ist_minute(b["ts"]) for b in first] != [OPEN_MINUTE, OPEN_MINUTE + 5, OPEN_MINUTE + 10]:
        raise RuntimeError(f"the 15-min range is incomplete: candles at {[clock(b['ts']) for b in first]}")
    return {"orh": max(b["high"] for b in first), "orl": min(b["low"] for b in first),
            "pdh": float(daily["pd_high"]), "pdl": float(daily["pd_low"])}


def near_levels(setup, lv):
    out = []
    for name, px in lv.items():
        if name in ("orh", "orl") and ist_minute(setup["ts"]) < RANGE_DONE_MINUTE:
            continue
        band = px * NEAR_PCT / 100
        if setup["low"] - band <= px <= setup["high"] + band:
            out.append(name)
    return out


def broken_setup(bars, emas):
    """(setup candle, its EMA) whose low the NEWEST candle trades below, or None."""
    waiting = None
    for b, e in zip(bars[:-1], emas[:-1]):
        if waiting is not None and b["low"] < waiting[0]["low"]:
            waiting = None
        if b["low"] > e:
            waiting = (b, e)
    return waiting if waiting is not None and bars[-1]["low"] < waiting[0]["low"] else None


def evaluate(bars, emas, daily):
    """The newest candle: {"status": "none" | "stand_down" | "candidate", ...}."""
    hit = broken_setup(bars, emas)
    if hit is None:
        return {"status": "none"}
    setup, ema = hit
    new = bars[-1]
    lv = levels(bars, daily)
    near = near_levels(setup, lv)
    if not near:
        return {"status": "stand_down", "reason": f"the {clock(setup['ts'])} setup is not near the 15-min high / low, PDH or PDL"}
    entry, stop = round(new["close"], 2), round(setup["high"], 2)
    if entry >= stop:
        return {"status": "stand_down", "reason": f"the {clock(new['ts'])} candle closed {entry:.2f}, at or above the SL {stop:.2f}"}
    risk = round(stop - entry, 2)
    return {"status": "candidate", "entry_ts": int(new["ts"]), "entry": entry, "stop": stop, "risk": risk,
            "target": round(entry - TARGET_R * risk, 2), "near": near, "levels": lv, "setup_ts": int(setup["ts"]),
            "setup_low": setup["low"], "setup_ema": ema}


def exit_step(bars, entry_ts, stop, target):
    """The candle that ended the trade: {kind STOP | TARGET, candle_ts, price}, or None while it is open. Read from the
    candle after the entry through the 15:10 candle. A candle that touches both is a STOP; a candle that opens beyond
    either fills at its open."""
    if not any(int(b["ts"]) == int(entry_ts) for b in bars):
        raise RuntimeError(f"the entry candle {clock(entry_ts)} is not in today's candles")
    for b in bars:
        if int(b["ts"]) <= int(entry_ts) or ist_minute(b["ts"]) > LAST_LIVE_MINUTE:
            continue
        if b["high"] >= stop:
            return {"kind": "STOP", "candle_ts": int(b["ts"]), "price": round(max(b["open"], stop), 2)}
        if b["low"] <= target:
            return {"kind": "TARGET", "candle_ts": int(b["ts"]), "price": round(min(b["open"], target), 2)}
    return None


def closed_at(ts):
    return int(ts) + CANDLE_INTERVAL_SECONDS
