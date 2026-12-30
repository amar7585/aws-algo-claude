"""
Risk Manager - AWS Lambda function

THE ONE RISK MANAGER, IN FRONT OF strategy-manager (Amar 2026-11-22: "it will be new lambda function which
will connect strategy manager so it can check the open position and prevent duplicate entry or execute
correct function like entry or exit function also risk manager can prevent execution of stratergy manager
flow if kill switch activated"):

    intraday-fno-poller -> pattern-recorder --(Event: each alert once, then the tick)--> THIS
    THIS --(Event: the same payload + `run`)--> strategy-manager --(Event, context v4)--> the playbooks

On every alert and tick it reads algo.risk_control and today's algo.position_master, and:
  * KILL SWITCH ON (the session it was set in, else the next): closes every open or watching position itself,
    through order-manager (KILL SWITCH EXIT, one message each), and does NOT invoke strategy-manager -
    no playbook runs. Data capture is untouched.
  * otherwise decides each playbook's mode (rules.py): entry_exit / exit_only / force_exit - the hard rules
    (no new trade after 15:00, the 15:15 time exit, the limits) - and hands the payload on with `run`.

It writes no table. It places no order. The playbooks keep their own entry and exit strategies and close
their own positions on its instruction (so a stop or target inside the 15:10 candle still comes first).

FAIL LOUDLY: a failure here means strategy-manager is not invoked and no playbook runs that tick - the safe
side for entries; the next tick's playbook run catches up the missed steps of open trades (a missed ENTRY is not
taken late - 2026-12-03). error-notifier reports it.

ONE OPEN TRADE PER PLAYBOOK (Amar 2026-12-12, "we are going to implement that"; it replaced 2026-12-03's "only the
playbook holding a trade runs"): a playbook holding a position (or a sweep watching for its re-entry) manages it and
opens no other; the other playbook still runs and may open its own - rules.build_run / rules.holders.

OFF ON AN EXPIRY DAY (Amar 2026-12-26, "Yes, deploy it"): on the day the nearest option contract expires the trend and the
sweep get no run (config.OFF_ON_EXPIRY_DAY, rules.is_expiry_day); the 5 EMA short runs as on any other day.

THE DAILY-LOSS LIMIT IN OPTION RUPEES (Amar 2026-11-28, build plan approved): it reads the session's paper
option rows (algo.option_paper_position, written by order-manager) and, while any option is open, makes ONE
batched Dhan quote (a data read - no order, no static IP) to mark them live; a quote failure raises, so that
tick invokes no playbook (the next tick catches up).

OUR TABLE AGAINST DHAN (Amar 2026-12-30: "it should recociliate open position with table"): on every tick of a day with a real
Dhan order, the units our table has open are compared with the units Dhan holds, before the daily loss is judged. A trade sold in
the Dhan app is closed in the record at its own price; any other difference is an alert and no new real trade - reconcile.py.

A MINUTE PLAYBOOK ASKS (Amar 2026-12-29, the expiry-day gamma blast): it runs every minute on its own clock, so it is not
in the 5-minute chain. Before a buy, and every minute while it holds, it calls this function SYNCHRONOUSLY with
{"source": "minute-playbook", "ask": "entry" | "holding", ...} and gets the answer back (rules.answer): the same kill
switch, control row, positions, daily loss and hard rules, judged at that minute. Nothing is invoked and nothing is closed
here for a question; the playbook sells its own trade through order-manager. No answer = it does not buy.

Modules:
    rules.py     the decision (pure)
    db.py        the reads (control, positions, holidays, the paper options)
    reconcile.py  a real trade in our table against Dhan's own position (2026-12-30)
    dhan.py      the one batched quote of the open options; the account's positions and order book (reads)
    params.py    the Dhan token and client id (auth-dhan-broker's /algo/dhan/token)
    ordermgr.py  the synchronous call to order-manager (kill-switch closes, SOLD OUTSIDE)
    config.py    the run version, the playbook lists, the hard-rule times
"""

import functools
import json
import logging
import time

import boto3
from neon_access import connect, ist_datetime, ist_midnight_epoch, read_neon_connection_string

import confidence
import db
import ordermgr
import reconcile
import rules
from config import (ALERT_PLAYBOOKS, ALERT_SOURCE, ASK_VERSION, INVOCATION_TYPE, MAX_ASK_AGE_SECONDS, MAX_PAYLOAD_BYTES,
                    MINUTE_PLAYBOOKS, MINUTE_SOURCE, OFF_ON_EXPIRY_DAY, STRATEGY_MANAGER_FUNCTION, TICK_PLAYBOOKS, TICK_SOURCE)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
_lambda = {}


def read_event(event):
    if not isinstance(event, dict):
        raise ValueError(f"expected pattern-recorder's payload object, got {type(event).__name__}")
    source = event.get("source")
    if source not in (TICK_SOURCE, ALERT_SOURCE):
        raise ValueError(f"source {source!r} - risk-manager takes pattern-recorder's alerts and ticks only")
    if "run" in event:
        raise ValueError("the payload already carries `run` - risk-manager must be the only one to add it")
    inst = event.get("instrument")
    if not isinstance(inst, dict) or not inst.get("security_id") or not inst.get("instrument_type"):
        raise ValueError("payload carries no usable `instrument`")
    bars = event.get("index_bars")
    if not isinstance(bars, list) or not bars:
        raise ValueError("payload carries no `index_bars` - the marks and the hard-rule clock need today's closed candles")
    return source, inst, sorted(bars, key=lambda b: int(b["ts"]))


def invoke_manager(payload, client=None):
    lam = client or _lambda.setdefault("c", boto3.client("lambda"))
    body = json.dumps(payload, default=float).encode()
    if len(body) > MAX_PAYLOAD_BYTES:
        raise RuntimeError(f"payload {len(body)} bytes exceeds the {MAX_PAYLOAD_BYTES} async limit")
    resp = lam.invoke(FunctionName=STRATEGY_MANAGER_FUNCTION, InvocationType=INVOCATION_TYPE, Payload=body)
    if resp.get("StatusCode") not in (200, 202) or resp.get("FunctionError"):
        raise RuntimeError(f"invoking {STRATEGY_MANAGER_FUNCTION} returned {resp.get('StatusCode')} {resp.get('FunctionError')}")


def make_dhan():
    """A Dhan data client on auth-dhan-broker's token (read from SSM only when an open option needs a mark)."""
    from dhan import DhanClient
    from params import read_client_id, read_token_record
    record = read_token_record()
    return DhanClient(record["access_token"], read_client_id(record))


def option_marks(options, dhan_factory=make_dhan):
    """ONE batched live quote of every open paper option (2026-11-28) - none when no option is open. Raises on failure."""
    open_ = [o for o in options if int(o["open_units"]) > 0]
    if not open_:
        return {}
    by_seg = {}
    for o in open_:
        by_seg.setdefault(o["exchange_segment"], []).append(o["option_security_id"])
    client = dhan_factory()
    marks = {}
    for seg, ids in by_seg.items():
        marks.update(client.last_prices(seg, ids))
    return marks


def decide(event, now, conn, send=None, dhan_factory=make_dhan):
    """The whole decision on an open connection (closed by the caller). Returns (summary, payload_or_None, closes). `send` carries
    a SOLD OUTSIDE to order-manager."""
    source, inst, bars = read_event(event)
    dhan_factory = functools.cache(dhan_factory)        # one client, so one token read, for the whole run
    session_start = ist_midnight_epoch(ist_datetime(bars[-1]["ts"]).date())
    control = db.read_control(conn, now)
    holidays = db.read_holidays(conn)
    positions = db.read_positions(conn, inst, session_start)
    prev_close = rules.previous_session_close(session_start, holidays)

    def options_of(rows):
        return db.read_options(conn, [p["position_id"] for p in rows if p["status"] != rules.REFUSED])

    def against_dhan(options):
        orders = db.read_live_orders(conn, session_start) if source == TICK_SOURCE else []
        return reconcile.check(orders, positions, options, bars, now, dhan_factory, send or ordermgr.send_soon)

    if rules.kill_switch_on(control, prev_close):
        closes = rules.kill_switch_closes(positions, bars)
        if not closes:          # order-manager looks at Dhan before each of these sales; with none left, is anything left there?
            against_dhan(options_of(positions))
        return {"kill_switch": True, "control_set_at": control["set_at"], "positions": len(positions),
                "closing": len(closes)}, None, closes
    expiry_day = rules.is_expiry_day(event.get("snapshot"), session_start)
    # The daily-loss limit in option rupees: the session's paper option rows + live marks of the open ones.
    options = options_of(positions)
    found = against_dhan(options)       # first, so that a trade sold in the Dhan app counts with its own result
    if found.reread:
        positions = db.read_positions(conn, inst, session_start)
        options = options_of(positions)
    marks = option_marks(options, dhan_factory)
    a = rules.assess(positions, bars, control, options, marks)
    # The trend confidence score (2026-12-01; VWAP and lots by score 2026-12-09): per side, at the newest candle.
    # It changes no mode; the trend playbook sizes its entry with the side's `lots`.
    conf = confidence.score(bars, event.get("daily"), event.get("snapshot"))
    run = rules.build_run(source, a, positions, TICK_PLAYBOOKS, ALERT_PLAYBOOKS, conf, expiry_day, found.blocked, found.left_out)
    payload = dict(event, run=run)
    summary = {"kill_switch": False, "control_set_at": control["set_at"], "assessment": a, "confidence": conf,
               "holding": run["holding"], "expiry_day": expiry_day,
               "modes": {k: v["mode"] + (f" ({v['force']})" if v.get("force") else "") for k, v in run["playbooks"].items()}}
    return summary, payload, []


def read_ask(event, now):
    """A minute playbook's question. Anything missing, unknown or old RAISES: the playbook then gets no answer and does not buy."""
    if event.get("ask_version") != ASK_VERSION:
        raise ValueError(f"ask_version {event.get('ask_version')!r} but this function is written against v{ASK_VERSION}")
    if event.get("playbook") not in MINUTE_PLAYBOOKS:
        raise ValueError(f"{event.get('playbook')!r} is not a minute playbook here ({MINUTE_PLAYBOOKS})")
    if event.get("ask") not in ("entry", "holding"):
        raise ValueError(f"unknown question {event.get('ask')!r}")
    inst, minute, price = event.get("instrument"), event.get("minute_ts"), event.get("index_price")
    if not isinstance(inst, dict) or not inst.get("security_id") or not inst.get("instrument_type"):
        raise ValueError("the question carries no usable `instrument`")
    if not isinstance(minute, int) or isinstance(minute, bool) or not price or float(price) <= 0:
        raise ValueError(f"the question needs minute_ts and index_price, got {minute!r} and {price!r}")
    if abs(now - minute) > MAX_ASK_AGE_SECONDS:
        raise ValueError(f"the question is about a minute {now - minute} s away - refused")
    session_start = ist_midnight_epoch(ist_datetime(minute).date())
    if event.get("session_start") != session_start:
        raise ValueError(f"session_start {event.get('session_start')!r} is not IST midnight of minute_ts {minute}")
    return event["ask"], event["playbook"], inst, session_start, minute, float(price)


def decide_ask(event, now, conn, dhan_factory=make_dhan):
    """The answer on an open connection: the same reads and rules.assess as a 5-minute run, at the minute asked about."""
    ask, playbook, inst, session_start, minute, price = read_ask(event, now)
    control = db.read_control(conn, now)
    if rules.kill_switch_on(control, rules.previous_session_close(session_start, db.read_holidays(conn))):
        return rules.kill_switch_answer(ask, playbook)
    positions = db.read_positions(conn, inst, session_start)
    options = db.read_options(conn, [p["position_id"] for p in positions if p["status"] != rules.REFUSED])
    # A 5-minute candle is named by its START and judged at its close, so the state AT this minute is that of a candle
    # that started five minutes earlier: 15:00 stops new trades and 15:15 is the time exit, exactly.
    bars = [{"ts": minute - 300, "close": price}]
    return rules.answer(ask, playbook, positions, rules.assess(positions, bars, control, options, option_marks(options, dhan_factory)))


def answer_ask(event):
    started = time.monotonic()
    conn = connect(read_neon_connection_string())
    try:
        out = decide_ask(event, int(time.time()), conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    logger.info("QUESTION %s from %s at %s: allow %s, force %s, why %s in %.2fs", out["ask"], out["playbook"],
                ist_datetime(event["minute_ts"]).strftime("%Y-%m-%d %H:%M"), out["allow"], out["force"], out["why"] or "-",
                time.monotonic() - started)
    return out


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    if isinstance(event, dict) and event.get("source") == MINUTE_SOURCE:
        return answer_ask(event)
    started = time.monotonic()
    now = int(time.time())
    conn = connect(read_neon_connection_string())
    try:
        summary, payload, closes = decide(event, now, conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    stamp = ist_datetime(int(sorted(event["index_bars"], key=lambda b: int(b["ts"]))[-1]["ts"])).strftime("%Y-%m-%d %H:%M")
    if summary["kill_switch"]:
        answers = [ordermgr.send(s) for s in closes]
        logger.info("%s: KILL SWITCH ON (row set_at %s) - %d position(s) closed %s; strategy-manager NOT invoked",
                    stamp, summary["control_set_at"], len(closes), [a["result"] for a in answers])
        summary["results"] = [a["result"] for a in answers]
    else:
        invoke_manager(payload)
        a = summary["assessment"]
        c = summary["confidence"]
        conf_txt = (f" | confidence long {c['long']['score']:+d} ({c['long']['lots']} lots) short {c['short']['score']:+d} "
                    f"({c['short']['lots']} lots) (structure {c['long']['structure']}, levels {c['long']['levels']} / "
                    f"{c['short']['levels']}, index {c['long']['index_close']} vwap {c['long']['index_vwap']}, "
                    f"future {c['long']['fut_close']} vwap {c['long']['fut_vwap']})") if c else ""
        lots_txt = f", room {a['room']:+,.0f} rupees max {a['max_lots']} lots" if a.get("max_lots") is not None else ""
        held = summary["holding"]
        held_txt = f", holding {', '.join(held)} - one open trade per playbook" if held else ""
        exp_txt = f", EXPIRY DAY: {', '.join(OFF_ON_EXPIRY_DAY)} off" if summary["expiry_day"] else ""
        logger.info("%s %s: %s | open %d, trades %d, pnl %+.1f point-lots, option %+.0f rupees%s%s%s%s%s%s -> %s", stamp,
                    event.get("source"), summary["modes"], a["open"], a["trades"], a["pnl_point_lots"], a["option_rupees"],
                    lots_txt, f", force {a['force']}" if a["force"] else "",
                    f", why: {'; '.join(a['why'])}" if a["why"] else "", held_txt, exp_txt, conf_txt, STRATEGY_MANAGER_FUNCTION)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 2)
    return summary
