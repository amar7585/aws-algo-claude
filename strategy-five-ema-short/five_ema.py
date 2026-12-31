"""
The 5 EMA short - the rules (Amar's own setup, 2026-12-30 and 12-31). PURE: candles and levels in, a candidate or a step out.

    alert    a closed 5-min candle whose LOW is above the 5 EMA, near the 15-min high / low, PDH or PDL
    entry    the NEXT candle closes below the alert candle's low: short at that close. Any other next candle ends the alert
    SL       the alert candle's high, or a near level lying just above it. It counts on a 5-min CLOSE above it, not on a touch
    trail    no target: the SL moves down to each new swing high after the entry, never up

The advance / decline count (breadth.py) is read only when a candidate is here. Near = within 0.08% of the level.
The 15-min high / low count from the 09:30 candle on (the range is complete then), PDH / PDL all day.
There is no time rule, trade count or loss limit here: the risk manager owns those.
"""

from config import CANDLE_INTERVAL_SECONDS, EMA_PERIOD, LAST_LIVE_MINUTE, NEAR_PCT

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


def usable_levels(alert, lv):
    return {n: px for n, px in lv.items() if n not in ("orh", "orl") or ist_minute(alert["ts"]) >= RANGE_DONE_MINUTE}


def near_levels(alert, lv):
    band = NEAR_PCT / 100
    return [n for n, px in usable_levels(alert, lv).items() if alert["low"] - px * band <= px <= alert["high"] + px * band]


def stop_of(alert, lv):
    """(SL, the level it sits on or None): the alert candle's high, or the highest level lying just above it."""
    name, stop = None, alert["high"]
    for n, px in usable_levels(alert, lv).items():
        if alert["high"] < px <= alert["high"] + px * NEAR_PCT / 100 and px > stop:
            name, stop = n, px
    return round(stop, 2), name


def alert_candle(bars, emas):
    """(alert candle, its EMA) that the NEWEST candle confirms by closing below its low, or None."""
    if len(bars) < 2:
        return None
    a, b = bars[-2], bars[-1]
    if int(b["ts"]) - int(a["ts"]) != CANDLE_INTERVAL_SECONDS:
        raise RuntimeError(f"the candle before {clock(b['ts'])} is missing (the last one is {clock(a['ts'])})")
    return (a, emas[-2]) if a["low"] > emas[-2] and b["close"] < a["low"] else None


def evaluate(bars, emas, daily):
    """The newest candle: {"status": "none" | "stand_down" | "candidate", ...}."""
    hit = alert_candle(bars, emas)
    if hit is None:
        return {"status": "none"}
    alert, ema = hit
    new = bars[-1]
    lv = levels(bars, daily)
    near = near_levels(alert, lv)
    if not near:
        return {"status": "stand_down", "reason": f"the {clock(alert['ts'])} alert candle is not near the 15-min high / low, PDH or PDL"}
    entry = round(new["close"], 2)
    stop, on_level = stop_of(alert, lv)
    return {"status": "candidate", "entry_ts": int(new["ts"]), "entry": entry, "stop": stop, "stop_level": on_level,
            "risk": round(stop - entry, 2), "near": near, "levels": lv, "alert_ts": int(alert["ts"]),
            "alert_low": alert["low"], "alert_ema": ema}


def follow(bars, entry_ts, stop, stored=None):
    """The step the candles after the entry ask for, or None:
        {"kind": "STOP" | "TRAIL", "candle_ts", "price"}     a candle closed above the SL: out at that close (TRAIL = it had moved)
        {"kind": "STOP MOVE", "candle_ts", "stop", "swing_ts"}   the SL now, after the last swing high that lowered it
    A swing high = a candle after the entry candle whose high is above the highs of the candles on both sides. The right-hand
    candle completes it, and the new SL counts from the candle after that.
    The whole trade is read again on every tick, so a missed tick or a lost SL move changes nothing. `stored` = the SL in our
    table (None = never moved): it counts for the newest candle too, so a corrected candle can never raise an SL already set."""
    i = next((n for n, b in enumerate(bars) if int(b["ts"]) == int(entry_ts)), None)
    if i is None:
        raise RuntimeError(f"the entry candle {clock(entry_ts)} is not in today's candles")
    sl, move = float(stop), None
    for k in range(i + 1, len(bars)):
        b = bars[k]
        if ist_minute(b["ts"]) > LAST_LIVE_MINUTE:
            break
        now = min(sl, float(stored)) if stored is not None and k == len(bars) - 1 else sl
        if b["close"] > now:
            return {"kind": "TRAIL" if now < float(stop) else "STOP", "candle_ts": int(b["ts"]), "price": round(b["close"], 2), "stop": now}
        swing = bars[k - 1]
        if k - 1 > i and swing["high"] > bars[k - 2]["high"] and swing["high"] > b["high"] and round(swing["high"], 2) < sl:
            sl = round(swing["high"], 2)
            move = {"kind": "STOP MOVE", "candle_ts": int(b["ts"]), "stop": sl, "swing_ts": int(swing["ts"])}
    return move


def closed_at(ts):
    return int(ts) + CANDLE_INTERVAL_SECONDS
