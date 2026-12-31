"""
Strategy: 5 EMA short - AWS Lambda function

A short when price stretches above the 5 EMA at one of the four levels and the next candle closes below that candle's low
(five_ema.py has the rules), while more of the Nifty 50 stocks are down than up (breadth.py). No target: the SL trails.
Amar 2026-12-20: its own playbook, all four levels, 1 lot. 2026-12-31: his own rule and the advance / decline count.

TRIGGER. strategy-manager (context v4), asynchronously, on every 5-min tick, as a TICK playbook. The risk manager
decides whether and when it runs and owns every limit; this function only checks the newest candle for a trade:
  * holding its position: a close above the SL, the risk manager's forced exit, or a lower SL;
  * flat: the candle before the newest one was an alert and the newest one closed below its low -> the stocks are counted
    -> an ENTRY, or REJECTED when the risk manager allows no entry, the count speaks against it, or it could not be read.
A missed tick's exit or SL move is caught up on the next one; a missed entry is not taken late.

READS   only when it is flat: the previous session's 5-min candles (algo.candle_5min); at a candidate also the Nifty 50 roster
        (algo.index_constituents), the Dhan token (SSM) and one live quote of the 50 stocks. The rest is in the context.
WRITES  nothing itself: every step goes to order-manager, which records it and sends the message.
FAILS LOUDLY: anything missing or inconsistent raises. The one exception is the stocks' count: without it there is no trade,
said at ERROR and on the phone, because a retry a minute later would be too late to buy.
"""

import logging
import time

from neon_access import connect, read_neon_connection_string

import breadth
import db
import five_ema as rules
import ordermgr
import params
import record
from config import (CANDLE_INTERVAL_SECONDS, EXPECTED_CONTEXT_VERSION, ORDER_MANAGER_FUNCTION, ROSTER_INDEX, ROSTER_SIZE,
                    TELEGRAM_ENABLED, TICK_SOURCE, WARMUP_BARS)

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
    sent = [(s["kind"], _send(s)) for s in (record.step_signal(row, bars, run) for row in run["positions"]) if s is not None]
    return {"status": "holding", "positions": len(run["positions"]), "steps": sent}


def read_count(conn):
    """(the stocks' count, why it takes no short) - either can be None. NEVER raises: no count = no trade."""
    started = time.monotonic()
    try:
        members = db.roster(conn, ROSTER_INDEX, ROSTER_SIZE)
        token = params.read_token_record()
        n = breadth.count(members, breadth.quotes(members, token["access_token"], params.read_client_id(token)))
    except Exception as exc:  # noqa: BLE001 - reported at ERROR (error-notifier) and on the phone as a skipped trade
        logger.error("the advance / decline count could not be read - no trade is taken without it", exc_info=True)
        return None, f"no trade: the advance / decline count could not be read ({str(exc)[:160]})"
    logger.info("Nifty 50 now: %s, read in %.2fs", n, time.monotonic() - started)
    return n, breadth.refusal(n)


def _look(event, run, bars):
    if run["mode"] == "force_exit" and run["force"] == "TIME EXIT":
        return {"status": "day over"}
    conn = connect(read_neon_connection_string())
    try:
        warmup = db.candles_before(conn, event["instrument"], record.session_start(bars[-1]["ts"]), CANDLE_INTERVAL_SECONDS,
                                   WARMUP_BARS)
        c = rules.evaluate(bars, rules.ema_values(warmup, bars), event.get("daily"))
        if c["status"] != "candidate":
            return c
        sig = record.opening(c, event["instrument"], run, lambda: read_count(conn))
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return {"status": sig["kind"], "result": _send(sig), "near": c["near"], "alert": rules.clock(c["alert_ts"]),
            "entry": c["entry"], "stop": c["stop"], "key": sig["signal_key"], "why": sig.get("refused_reason")}


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    started = time.monotonic()
    event, run, bars = read_event(event or {})
    # `holding` without a position row = a late or retried older tick: the newer tick follows that trade.
    out = _follow(run, bars) if run["holding"] else _look(event, run, bars)
    logger.info("%s candle, mode %s%s: %s in %.2fs", rules.clock(bars[-1]["ts"]), run["mode"],
                f" ({run['force']})" if run.get("force") else "", out, time.monotonic() - started)
    return out
