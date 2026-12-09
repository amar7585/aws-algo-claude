"""
The strategy-manager hand-off for a v2 alert (plan v3: the manager is triggered
by v2 alerts only).

Asynchronous (Event): a slow playbook must not sit inside this function's
timeout. UNSET MEANS OFF: with no STRATEGY_MANAGER_FUNCTION_NAME nothing is
invoked. A configured invoke that does not land RAISES - a detected alert that
never reached the manager is a silent hole.

The manager routes a trend day (detection.day_trend up/down) to the trend
playbooks and routes nothing else (the sweep runs on every tick); day_trend and
regime live on the 15-min sentiment row. So the payload carries the latest 15-min snapshot (measurement + judgement
merged, as pattern-detector sent it), the daily read, the instrument, the alert
as `detection`, and - since 2026-11-09 - today's CLOSED index candles up to this
tick as `index_bars`: a playbook judging a 5-min alert cannot use candle_5min,
which the loader refreshes only every 15 minutes. About 75 candles x 5 numbers,
a few KB against the 256 KB async limit.

VWAP ON EVERY CANDLE (Amar 2026-12-09, "add vwap check to trend entry ... in both
index as well as future use vwamp and allocate it in confidance score as well"):
each handed-over index candle also carries `vwap` (the index's session VWAP
through that candle), `fut_close` and `fut_vwap` (the near-month future's close
on the same candle and its session VWAP through it). Session VWAP = the sum of
(high + low + close) / 3 x volume over today's closed candles from 09:15, over
their volume; None while that volume is 0, and fut_close None when the future
has no candle at that time. Computed here once, so the trend playbook's entry
check and the risk manager's confidence score read the same numbers. About 8
numbers a candle, still a few KB.
"""

import json
import logging

import boto3

from config import STRATEGY_MANAGER_FUNCTION_NAME, TICK_SOURCE

logger = logging.getLogger()

_lambda = None


def _vwaps(bars):
    """{ts: session VWAP through that candle} over `bars` (dicts with ts/high/low/close/volume, today's closed candles)."""
    pv = vol = 0.0
    out = {}
    for b in sorted(bars, key=lambda b: int(b["ts"])):
        v = float(b.get("volume") or 0)
        pv += (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3.0 * v
        vol += v
        out[int(b["ts"])] = round(pv / vol, 2) if vol > 0 else None
    return out


def bars_with_vwap(index_bars, fut_bars):
    """Today's closed index candles as handed over: ts/open/high/low/close + vwap, fut_close, fut_vwap (2026-12-09).
    The future's VWAP at an index candle is its VWAP through the newest future candle at or before it."""
    idx_vwap = _vwaps(index_bars)
    fut = sorted(fut_bars or [], key=lambda b: int(b["ts"]))
    fut_vwap_by_ts = _vwaps(fut)
    fut_close = {int(b["ts"]): float(b["close"]) for b in fut}
    out, j, fv = [], 0, None
    for b in sorted(index_bars, key=lambda b: int(b["ts"])):
        ts = int(b["ts"])
        while j < len(fut) and int(fut[j]["ts"]) <= ts:
            fv = fut_vwap_by_ts[int(fut[j]["ts"])]
            j += 1
        out.append(dict({k: b[k] for k in ("ts", "open", "high", "low", "close")},
                        vwap=idx_vwap[ts], fut_close=fut_close.get(ts), fut_vwap=fv))
    return out


def manager_payload(instrument, snapshot, daily, event, day_trend, rules_version, index_bars, fut_bars):
    return {
        "source": "pattern-recorder",
        "instrument": instrument,
        "snapshot": snapshot,
        "daily": daily,
        "index_bars": bars_with_vwap(index_bars, fut_bars),
        "detection": {
            "rules_version": rules_version,
            "day_trend": day_trend,
            "family": event["family"],
            "subtype": event["subtype"],
            "direction": event["direction"],
            "trigger_ts": event["trigger_ts"],
            "trigger_close": event["trigger_close"],
            "level": event["level"],
            "level_price": event["level_price"],
            "level_strike": event["level_strike"],
            "other_levels": event["other_levels"],
            "candles": event["candles"],
            "vol_z": event["vol_z"],
            "rvol_tod": event["rvol_tod"],
        },
    }


def tick_payload(instrument, snapshot, daily, index_bars, snapshot_ts, closed_by, fut_bars):
    """
    The every-tick hand-off (2026-11-14): no alert, just this tick - the latest
    15-min row, the daily read and today's CLOSED index candles (with their VWAPs,
    2026-12-09). The manager recognises it by `source` and sends it to its TICK_PLAYBOOKS.
    """
    return {
        "source": TICK_SOURCE,
        "instrument": instrument,
        "snapshot": snapshot,
        "daily": daily,
        "index_bars": bars_with_vwap(index_bars, fut_bars),
        "tick": {"snapshot_ts": int(snapshot_ts), "closed_by": int(closed_by)},
    }


def invoke_manager(payload, client=None):
    """Invoke strategy-manager (Event); raises unless Lambda answers 202."""
    global _lambda
    if not STRATEGY_MANAGER_FUNCTION_NAME:
        raise RuntimeError("invoke_manager called with no STRATEGY_MANAGER_FUNCTION_NAME set")
    client = client or _lambda or boto3.client("lambda")
    _lambda = _lambda or client
    response = client.invoke(
        FunctionName=STRATEGY_MANAGER_FUNCTION_NAME,
        InvocationType="Event",
        Payload=json.dumps(payload, default=float).encode(),
    )
    status = response.get("StatusCode")
    if status != 202:
        raise RuntimeError(
            f"invoking {STRATEGY_MANAGER_FUNCTION_NAME} returned StatusCode {status} - "
            f"an alert was sent but no strategy was reached")
    logger.info("alert dispatched to %s", STRATEGY_MANAGER_FUNCTION_NAME)
