"""
Strategy: 5 EMA short - AWS Lambda function

A short when price stretches above the 5 EMA at one of the four levels and gives way (five_ema.py has the rules).
Amar 2026-12-20: its own playbook, paper, all four levels, target 1:2, 1 lot.

TRIGGER. strategy-manager (context v4), asynchronously, on every 5-min tick, as a TICK playbook. The risk manager
decides whether and when it runs and owns every limit; this function only checks the newest candle for a trade:
  * holding its position: the SL, the target, or the risk manager's forced exit;
  * flat: a setup broken by the newest candle -> an ENTRY, or REJECTED when the risk manager allows no entry.
A missed tick's exit is caught up on the next one; a missed entry is not taken late.

READS   the previous session's 5-min candles (algo.candle_5min), only when it is flat. Everything else is in the context.
WRITES  nothing itself: every step goes to order-manager, which records it and sends the message.
FAILS LOUDLY: anything missing or inconsistent raises.
"""

import logging
import time

from neon_access import connect, read_neon_connection_string

import db
import five_ema as rules
import ordermgr
import record
from config import (CANDLE_INTERVAL_SECONDS, EXPECTED_CONTEXT_VERSION, ORDER_MANAGER_FUNCTION, TELEGRAM_ENABLED, TICK_SOURCE,
                    WARMUP_BARS)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
MODES = ("entry_exit", "exit_only", "force_exit")


def read_event(event):
    if not isinstance(event, dict):
        raise RuntimeError(f"expected strategy-manager's context object, got {type(event).__name__}")
    if event.get("context_version") != EXPECTED_CONTEXT_VERSION:
        raise RuntimeError(f"context_version {event.get('context_version')!r} but this function is written against "
                           f"v{EXPECTED_CONTEXT_VERSION} - keys present: {sorted(event)}")
    if event.get("source") != TICK_SOURCE:
        raise RuntimeError(f"source {event.get('source')!r} - this playbook runs on ticks only")
    if not ORDER_MANAGER_FUNCTION:
        raise RuntimeError("ORDER_MANAGER_FUNCTION is unset - every entry and step goes through order-manager")
    if not isinstance(event.get("instrument"), dict):
        raise RuntimeError("context carries no `instrument` object")
    run = event.get("run")
    if not isinstance(run, dict) or run.get("mode") not in MODES:
        raise RuntimeError(f"context carries no valid `run` from the risk manager: {run!r}")
    if run["mode"] == "force_exit" and run.get("force") not in ("TIME EXIT", "DAILY LOSS EXIT"):
        raise RuntimeError(f"force_exit without a known reason: {run.get('force')!r}")
    if "max_lots" not in run or not isinstance(run.get("holding"), bool) or not isinstance(run.get("positions"), list):
        raise RuntimeError(f"the risk manager's run needs max_lots, holding and positions (run v2) - keys: {sorted(run)}")
    raw = event.get("index_bars")
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("context carries no `index_bars` - pattern-recorder must hand over today's closed index candles")
    bars = sorted(({"ts": int(b["ts"]), **{k: float(b[k]) for k in ("open", "high", "low", "close")}} for b in raw),
                  key=lambda b: b["ts"])
    return event, run, bars


def _send(sig):
    if not TELEGRAM_ENABLED and sig.get("message"):
        logger.info("WOULD SEND (shadow) %s: %s", sig["kind"], sig["message"].replace("\n", " | "))
        sig = dict(sig, message=None)
    a = ordermgr.send(sig)
    logger.info("order-manager: %s %s entry %s candle %s -> %s (%s)%s", sig["kind"], sig["direction"],
                rules.clock(sig["entry_ts"]), rules.clock(sig["candle_ts"]), a["result"], a.get("why"),
                " - message sent" if a.get("sent") else "")
    return a["result"]


def _follow(run, bars):
    sent = [(s["kind"], _send(s)) for s in (record.exit_signal(row, bars, run) for row in run["positions"]) if s is not None]
    return {"status": "holding", "positions": len(run["positions"]), "steps": sent}


def _look(event, run, bars):
    if run["mode"] == "force_exit" and run["force"] == "TIME EXIT":
        return {"status": "day over"}
    conn = connect(read_neon_connection_string())
    try:
        warmup = db.candles_before(conn, event["instrument"], record.session_start(bars[-1]["ts"]), CANDLE_INTERVAL_SECONDS,
                                   WARMUP_BARS)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    c = rules.evaluate(bars, rules.ema_values(warmup, bars), event.get("daily"))
    if c["status"] != "candidate":
        return c
    sig = record.opening(c, event["instrument"], run)
    return {"status": sig["kind"], "result": _send(sig), "near": c["near"], "setup": rules.clock(c["setup_ts"]),
            "entry": c["entry"], "stop": c["stop"], "target": c["target"], "why": sig.get("refused_reason")}


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    started = time.monotonic()
    event, run, bars = read_event(event or {})
    # `holding` without a position row = a late or retried older tick: the newer tick follows that trade.
    out = _follow(run, bars) if run["holding"] else _look(event, run, bars)
    logger.info("%s candle, mode %s%s: %s in %.2fs", rules.clock(bars[-1]["ts"]), run["mode"],
                f" ({run['force']})" if run.get("force") else "", out, time.monotonic() - started)
    return out
