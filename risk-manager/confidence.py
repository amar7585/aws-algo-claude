"""
The trend confidence score - RECORD ONLY. PURE.

Amar 2026-11-30: market structure is a confirmation, never the decider; it gives a CONFIDENCE score for the trend,
and later the lot size may follow it ("for now it is only fixed lot size"). The score lives here, in risk-manager,
for every playbook ("yes in risk manager"). Measured on the trend playbook's trades (pattern-recorder/replay/out/
confidence-score-2026-11-30/, git-ignored): of the five inputs measured, only structure (and levels) went with better
trades, so the score is built on those two ("Yes, structure base"); breadth, volume and the candle patterns are
parked until the re-measure after 2026-12-11. Built record-only on 2026-12-01 ("build righ away"): the score is
handed to every playbook in `run`, carried on each ENTRY, stored by order-manager and shown in the entry message.
IT CHANGES NOTHING ELSE - no lot, no mode, no limit.

Per side (long / short), at the newest closed candle of the run:
  structure  the agreed 28 Nov clear-swing walk on today's index 5-min candles (a swing counts only once price
             breaks the extreme it came from, and its pullback is at least the session's average candle range so
             far). The newest confirmation decides: a new high after a clear pullback whose low is above the
             previous swing low = "up"; the mirror = "down"; a new extreme from a lower low / higher high = "mixed";
             none yet = "none". +1 when it agrees with the side, -1 against, 0 mixed / none.
  levels     ORH, PDH and the call wall broken on the newest close (a short: ORL, PDL, the put wall). The wall is
             left out when the snapshot has none (before the first 15-min row). +1 all broken, 0 two of three,
             -1 fewer.
  score      structure + levels (-2 .. +2).

Before the opening range is complete (three candles 09:15-09:25) there is no score (None).
"""

SWING_K = 1.0
SESSION_OPEN_MINUTE = 9 * 60 + 15
ORB_END_MINUTE = 9 * 60 + 30


def _minute(ts):
    return ((int(ts) + 19800) % 86400) // 60


def walk(bars, up, k=SWING_K):
    """The confirmed clear swings, oldest first: [{"j", "swing", "swing_j", "ok"}]. For `up`, swing LOWS confirmed by a
    new session high (ok = the low is above the previous swing low, or the session low before the high it broke);
    the mirror for a short."""
    ext = ext_j = bounce = bounce_j = prev = None
    rng_sum, out = 0.0, []
    for j, b in enumerate(bars):
        if ext is None:
            ext, ext_j = (b["high"] if up else b["low"]), j
        elif (b["high"] > ext) if up else (b["low"] < ext):
            avg = rng_sum / j
            if bounce is not None and ((ext - bounce) if up else (bounce - ext)) >= k * avg - 1e-9:
                ref = prev if prev is not None else (min(x["low"] for x in bars[:ext_j + 1]) if up
                                                     else max(x["high"] for x in bars[:ext_j + 1]))
                out.append({"j": j, "swing": bounce, "swing_j": bounce_j, "ok": (bounce > ref) if up else (bounce < ref)})
                prev = bounce
            ext, ext_j, bounce, bounce_j = (b["high"] if up else b["low"]), j, None, None
        else:
            v = b["low"] if up else b["high"]
            if bounce is None or ((v < bounce) if up else (v > bounce)):
                bounce, bounce_j = v, j
        rng_sum += b["high"] - b["low"]
    return out


def structure_state(bars):
    ups, dns = walk(bars, True), walk(bars, False)
    u, d = (ups[-1] if ups else None), (dns[-1] if dns else None)
    if u is None and d is None:
        return "none"
    if d is None or (u is not None and u["j"] > d["j"]):
        return "up" if u["ok"] else "mixed"
    if u is None or d["j"] > u["j"]:
        return "down" if d["ok"] else "mixed"
    return "mixed"


def _num(x):
    return None if x is None else float(x)


def score(bars, daily, snapshot):
    """{"at": newest candle ts, "long": {...}, "short": {...}} or None before the opening range is complete.
    `bars` = today's closed index candles (dicts with ts/open/high/low/close), any order."""
    bars = sorted(({"ts": int(b["ts"]), **{k: float(b[k]) for k in ("open", "high", "low", "close")}} for b in bars),
                  key=lambda b: b["ts"])
    orb = [b for b in bars if SESSION_OPEN_MINUTE <= _minute(b["ts"]) < ORB_END_MINUTE]
    if len(orb) != 3 or not bars or _minute(bars[-1]["ts"]) < ORB_END_MINUTE:
        return None
    orh, orl = max(b["high"] for b in orb), min(b["low"] for b in orb)
    close = bars[-1]["close"]
    state = structure_state(bars)
    daily = daily or {}
    snapshot = snapshot or {}
    out = {"at": bars[-1]["ts"]}
    for side, up in (("long", True), ("short", False)):
        lv = [orh if up else orl, _num(daily.get("pd_high" if up else "pd_low")),
              _num(snapshot.get("near_max_oi_call" if up else "near_max_oi_put"))]
        lv = [x for x in lv if x is not None]
        n = sum(1 for x in lv if (close > x if up else close < x))
        s_lv = 1 if n == len(lv) else (0 if (len(lv) == 3 and n == 2) else -1)
        s_st = 1 if state == ("up" if up else "down") else (-1 if state == ("down" if up else "up") else 0)
        out[side] = {"score": s_st + s_lv, "structure": state, "s_structure": s_st, "levels": f"{n}/{len(lv)}",
                     "s_levels": s_lv}
    return out
