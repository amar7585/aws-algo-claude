"""
The trend confidence score - and, since 2026-12-09, the trend's lots. PURE.

Amar 2026-11-30: market structure is a confirmation, never the decider; it gives a CONFIDENCE score for the trend,
and later the lot size may follow it ("for now it is only fixed lot size"). The score lives here, in risk-manager,
for every playbook ("yes in risk manager"). Measured on the trend playbook's trades (pattern-recorder/replay/out/
confidence-score-2026-11-30/, git-ignored): of the five inputs measured, only structure (and levels) went with better
trades, so the score is built on those two ("Yes, structure base"); breadth, volume and the candle patterns are
parked until the re-measure after 2026-12-11. Built record-only on 2026-12-01 ("build righ away"): the score is
handed to every playbook in `run`, carried on each ENTRY, stored by order-manager and shown in the entry message.

2026-12-09 (Amar, after the 12-08 13:40 long below VWAP): "add vwap check to trend entry ... in both index as well
as future use vwamp and allocate it in confidance score as well", then "change that based on confidance score ...
low agains the odd trade is 1 lot netral will have 2 full confidance will have 3 lots" - "Option 2". So VWAP joins
the score, and each side carries the LOTS its score gives. The trend playbook sizes its entry with them (still cut
by the daily-loss room); the sweep keeps its 3 lots. Nothing else changes - no mode, no limit.

2026-12-26 (Amar: "its not a trading indicator it is just a extra confirmation to increase the confidance score", "dont
change rules just add +1 confidance score in existing trade thats it"): price MOVING AWAY from VWAP on the side adds +1.
The lots rule is unchanged, so only a trade that already scored +2 gets a different size (2 -> 3 lots). The two numbers
that define "moving away" below are the measured definition, not Amar's own (journal topic vwap-behaviour).

Per side (long / short), at the newest closed candle of the run:
  structure  the agreed 28 Nov clear-swing walk on today's index 5-min candles (a swing counts only once price
             breaks the extreme it came from, and its pullback is at least the session's average candle range so
             far). The newest confirmation decides: a new high after a clear pullback whose low is above the
             previous swing low = "up"; the mirror = "down"; a new extreme from a lower low / higher high = "mixed";
             none yet = "none". +1 when it agrees with the side, -1 against, 0 mixed / none.
  levels     ORH, PDH and the call wall broken on the newest close (a short: ORL, PDL, the put wall). The wall is
             left out when the snapshot has none (before the first 15-min row). +1 all broken, 0 two of three,
             -1 fewer.
  vwap       the newest candle's index close against the index's session VWAP, and the future's close against the
             future's session VWAP (pattern-recorder puts `vwap`, `fut_close`, `fut_vwap` on every candle). +1 when
             both are on the side (above for a long, below for a short), -1 when both are against, 0 when they
             split (or one is missing / exactly on its VWAP).
  away       price moving away from the INDEX's session VWAP, the side's way: the close is more than AWAY_CANDLES
             average candles (the session's mean high-low so far) beyond it, and further the side's way than the close
             AWAY_LOOKBACK candles earlier. +1 when so, else 0 - it never takes a point away.
  score      structure + levels + vwap + away (-3 .. +4).
  lots       Option 2: +3 or more -> 3 lots (full confidence); 0 .. +2 -> 2 (neutral); -3 .. -1 -> 1 (against).

Before the opening range is complete (three candles 09:15-09:25) there is no score (None). Candles without the VWAP
fields RAISE: they mean a pattern-recorder older than this code, and a score without its VWAP part would size wrong.
"""

SWING_K = 1.0
FULL_LOTS = 3          # score +3 or more (Amar 2026-12-09, "Option 2")
NEUTRAL_LOTS = 2       # score 0 .. +2
AGAINST_LOTS = 1       # score -3 .. -1
VWAP_FIELDS = ("vwap", "fut_close", "fut_vwap")
AWAY_CANDLES = 1.0     # moving away (2026-12-26): the close is more than this many average candles beyond the VWAP ...
AWAY_LOOKBACK = 3      # ... and further the side's way than this many candles earlier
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


def lots_for(score_value):
    """Option 2 (Amar 2026-12-09): +3 or more -> 3 lots, 0 .. +2 -> 2, below 0 -> 1."""
    if score_value >= 3:
        return FULL_LOTS
    return NEUTRAL_LOTS if score_value >= 0 else AGAINST_LOTS


def _vwap_side(close, vwap, up):
    """+1 when `close` is on the side of `vwap` (above for a long), -1 against, 0 on it or unknown."""
    if close is None or vwap is None or close == vwap:
        return 0
    return 1 if (close > vwap) == up else -1


def moving_away(bars, vwap, up):
    """1 when price is moving away from the index's session VWAP on this side, else 0. "Average candle" = the mean
    high-low of the session's closed candles so far, as in walk()."""
    if vwap is None:
        return 0
    avg = sum(b["high"] - b["low"] for b in bars) / len(bars)
    close, before = bars[-1]["close"], bars[-1 - min(AWAY_LOOKBACK, len(bars) - 1)]["close"]
    gap, move = (close - vwap, close - before) if up else (vwap - close, before - close)
    return 1 if gap > AWAY_CANDLES * avg and move > 0 else 0


def score(bars, daily, snapshot):
    """{"at": newest candle ts, "long": {...}, "short": {...}} or None before the opening range is complete.
    `bars` = today's closed index candles (dicts with ts/open/high/low/close and pattern-recorder's
    vwap/fut_close/fut_vwap), any order."""
    raw = sorted(bars, key=lambda b: int(b["ts"]))
    bars = [{"ts": int(b["ts"]), **{k: float(b[k]) for k in ("open", "high", "low", "close")}} for b in raw]
    orb = [b for b in bars if SESSION_OPEN_MINUTE <= _minute(b["ts"]) < ORB_END_MINUTE]
    if len(orb) != 3 or not bars or _minute(bars[-1]["ts"]) < ORB_END_MINUTE:
        return None
    missing = [k for k in VWAP_FIELDS if k not in raw[-1]]
    if missing:
        raise ValueError(f"the newest index candle carries no {missing} - pattern-recorder must hand over the VWAPs "
                         f"(2026-12-09) before this code can score")
    orh, orl = max(b["high"] for b in orb), min(b["low"] for b in orb)
    close = bars[-1]["close"]
    idx_vwap, fut_close, fut_vwap = (_num(raw[-1][k]) for k in VWAP_FIELDS)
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
        vi, vf = _vwap_side(close, idx_vwap, up), _vwap_side(fut_close, fut_vwap, up)
        s_vw = 1 if (vi == 1 and vf == 1) else (-1 if (vi == -1 and vf == -1) else 0)
        s_aw = moving_away(bars, idx_vwap, up)
        total = s_st + s_lv + s_vw + s_aw
        out[side] = {"score": total, "structure": state, "s_structure": s_st, "levels": f"{n}/{len(lv)}",
                     "s_levels": s_lv, "vwap": f"{(vi == 1) + (vf == 1)}/2", "s_vwap": s_vw, "s_away": s_aw,
                     "index_close": close, "index_vwap": idx_vwap, "fut_close": fut_close, "fut_vwap": fut_vwap,
                     "lots": lots_for(total)}
    return out
