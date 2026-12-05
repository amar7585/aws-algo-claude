"""
The trend trade after entry - the DECIDED rule, "Previous-candle trail" (Amar 2026-11-22). PURE.

    stop      a 5-min CLOSE back inside the 15-min range (the stop line: ORH for a long, ORL for a short) - the live
              stop, unchanged; out at that close
    T1        entry + 2R, R = entry - (stop line - the playbook's buffer); 2 of 3 lots sold there (Amar 2026-11-22:
              3 lots for both playbooks, 2 at T1 - "only the lot size you need to change")
    to entry  once price is 1R in favour (a TOUCH), the stop moves to entry from the next candle
    early     (2026-12-05, Amar "if market move one way then the nearest swing or entry point"; config EARLY_PROTECT_K)
              before that: once price has gone 1.5 x the session's average 5-min range its way, the stop moves to
              entry, then to each newer clear swing nearer to price; hit on a touch; from +1R as below
    trail     then the stop trails on the previous closed 5-min candle's low (high for a short), never back past
              entry; the protected stop is hit on a touch and fills at the candle's open if it opens through it
    order     within a candle: the protected stop first, then the range close, then T1, then the 1R test - so a
              candle that touches both the protected stop and T1 takes the stop
    15:10     the playbook does NOT close on its own at 15:10: the risk manager's time exit does, at the 15:10
              close, after these steps on that candle (the same price the replay used)

Replayed 2026-11-22 (trend-exits-2026-11-21/exits_grid.py, key edge|half|1R|prev5|2.0) on 166 candidates. This
port reproduces that replay trade for trade with half sold at T1, and P0's paths with 2 of 3 (checked before deploy).

steps() returns the record steps of one position through the newest candle, each on the candle whose CLOSE makes it
known: T1 / TRAIL / STOP on the candle that traded them; a stop move on the candle whose close set it (it applies
from the next one). The FIRST protected move carries the "stop to entry" message; later trail moves carry none.

A stop move is returned as soon as the candle that sets it is in `bars` (Amar 2026-11-25). Until then it came only
once the NEXT candle was in, so it went out one tick late: on 2026-11-25 the stop to entry set by the 10:55 candle
(known at 11:00) was sent at 11:07. The stops, prices and exits are unchanged - only when each move is known.
"""

T1_RATIO = 2.0
LOTS, T1_LOTS = 3, 2


def _ist_minute(ts):
    return ((int(ts) + 19800) % 86400) // 60


def t1_lots(lots):
    """Lots sold at T1: all but the last (Amar 2026-12-02, "Cut lots": 3 -> 2 as before, 2 -> 1, 1 -> none)."""
    return max(0, int(lots) - 1)


def swings(bars, up, k):
    """The clear swings of the session (the 11-28 definition, as risk-manager's confidence.walk): {index: swing} where
    the swing is confirmed. For a LONG (up True): swing LOWS - a pullback of at least k x the average 5-min range so far,
    confirmed when price makes a new session high. For a SHORT: swing HIGHS, confirmed by a new session low."""
    out, ext, bounce, rng_sum = {}, None, None, 0.0
    for j, b in enumerate(bars):
        if ext is None:
            ext = b["high"] if up else b["low"]
        elif (b["high"] > ext) if up else (b["low"] < ext):
            avg = rng_sum / j
            if bounce is not None and ((ext - bounce) if up else (bounce - ext)) >= k * avg - 1e-9:
                out[j] = bounce
            ext, bounce = (b["high"] if up else b["low"]), None
        else:
            v = b["low"] if up else b["high"]
            bounce = v if bounce is None else (min(bounce, v) if up else max(bounce, v))
        rng_sum += b["high"] - b["low"]
    return out


def steps(bars, entry_ts, side, entry, line, R, t1=None, lots=LOTS, early_k=None, swing_k=1.0):
    """
    [{kind, candle_ts, price, lots?, stop?, first?, early?, moved?}] after the entry candle, through the newest bar in
    `bars` (today's closed candles from 09:15, oldest first). `side` LONG / SHORT; `line` the stop line; `R` the risk;
    `t1` = T1 (entry + 2R if None); `lots` the position's lots (fewer than 3 when the daily-loss room cut them,
    2026-12-02). Ends at the exit, or open at the newest candle.

    `early_k` (2026-12-05, Amar "if market move one way then the nearest swing or entry point"; None = the rule before):
    once price has gone early_k x the session's average 5-min range (today's candles through this one) its way, the
    stop moves to entry from the next candle; until +1R it then moves to each newly confirmed clear swing
    (`swings(.., swing_k)`) nearer to price, never back. Hit on a touch, like the stop to entry. From +1R as before.
    """
    up = side == "LONG"
    sg = 1 if up else -1
    T1 = entry + sg * T1_RATIO * R if t1 is None else t1
    fav = lambda px: (px - entry) * sg  # noqa: E731
    i = next((n for n, b in enumerate(bars) if int(b["ts"]) == int(entry_ts)), None)
    if i is None:
        raise RuntimeError(f"the entry candle {entry_ts} is not in today's candles")
    conf = swings(bars, up, swing_k) if early_k is not None else {}
    rng = [b["high"] - b["low"] for b in bars]
    out = []
    lots, prot, P, hit, early = int(lots), False, None, False, None
    for j in range(i + 1, len(bars)):
        b = bars[j]
        lvl = P if prot else early          # the protected stop: the trail after +1R, else the early stop (if any)
        if lvl is not None and ((b["low"] <= lvl) if up else (b["high"] >= lvl)):
            px = min(lvl, b["open"]) if up else max(lvl, b["open"])
            out.append({"kind": "TRAIL", "candle_ts": int(b["ts"]), "price": round(px, 2), "lots": lots,
                        "break_even": lvl == entry})
            return out
        if not prot and ((b["close"] < line) if up else (b["close"] > line)):
            out.append({"kind": "STOP", "candle_ts": int(b["ts"]), "price": round(b["close"], 2), "lots": lots})
            return out
        if not hit and ((b["high"] >= T1) if up else (b["low"] <= T1)):
            hit = True
            n = t1_lots(lots)       # T1_LOTS (2) for the usual 3 lots; a 1-lot position sells nothing at T1
            if n:
                out.append({"kind": "T1", "candle_ts": int(b["ts"]), "price": round(T1, 2), "lots": n})
                lots -= n
        reached = not prot and fav(b["high"] if up else b["low"]) >= R - 1e-9
        if _ist_minute(b["ts"]) >= 15 * 60 + 10:
            return out      # the time exit is the risk manager's (at this candle's close)
        # The stop for the NEXT candle is known at this close - return it now, on this candle, not once the next
        # candle is in (until 2026-11-25 it was, so every move went out one tick late).
        moved_from, first = (P if prot else early), False
        if reached:
            # +1R: the live rule takes over - entry, or the early stop if that is already better
            prot, first = True, early is None
            P = entry if early is None else (max(entry, early) if up else min(entry, early))
        if prot:
            v = b["low"] if up else b["high"]
            if (v > P) if up else (v < P):
                P = v
            if P != moved_from:
                out.append({"kind": "STOP MOVE", "candle_ts": int(b["ts"]), "stop": round(P, 2), "first": first})
        elif early_k is not None:
            avg = sum(rng[:j + 1]) / (j + 1)
            new, moved = early, None
            if new is None and fav(b["high"] if up else b["low"]) >= early_k * avg - 1e-9:
                new, moved = entry, round(early_k * avg, 1)
            if new is not None and j in conf:
                s = conf[j]
                if ((s > new) if up else (s < new)) and ((s < b["close"]) if up else (s > b["close"])):
                    new = s
            if new != early:
                st = {"kind": "STOP MOVE", "candle_ts": int(b["ts"]), "stop": round(new, 2), "first": early is None,
                      "early": True}
                if moved is not None:
                    st["moved"] = moved
                out.append(st)
                early = new
    return out
