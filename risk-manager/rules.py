"""
The risk manager's decision - PURE: (the control row, today's positions, the newest candles) -> the run block.

Amar 2026-11-22 / 11-23. The hard rules live here, for every playbook; the playbooks keep their own
entry and exit strategies (stop, target, exit conditions) and close their own positions:

  kill switch    on for the session it was set in, else the next session (set outside session hours);
                 every open or watching position is closed here, and no playbook runs
  15:00          no new trade on a candle closing at or after 15:00 (exit only)
  time exit      from the 15:10 candle (the 15:16 tick): every holder gets force_exit("TIME EXIT") and
                 closes at that candle's close AFTER its own stop / target on it
  limits         max open, max trades per day, daily loss; NULL = off. The daily loss is in OPTION RUPEES since
                 2026-11-28 (Amar: "Option rupees", "₹20,000"): the paper option record's cash + open options at
                 their live marks, against daily_loss_limit_rupees - it replaced the point-lot check. A breach =
                 force_exit("DAILY LOSS EXIT") and no new trade for the rest of the day
                 One playbook's own trades per day (2026-12-20, config.MAX_TRADES_PER_PLAYBOOK: the 5 EMA short 3): at its
                 limit THAT playbook gets exit_only, the others are not touched
  last entry     (2026-12-31, config.LAST_ENTRY_CLOSE: the 5 EMA short 12:00) on a candle closing after it THAT playbook gets no
                 run: no trade, no REJECTED message. One holding a trade keeps following it, exit_only
  expiry day     (2026-12-26, config.OFF_ON_EXPIRY_DAY: the trend and the sweep) on the day the nearest option contract
                 expires those playbooks get no run at all: no trade, no REJECTED message. One holding a trade keeps
                 following it, exit_only. The day comes from the snapshot's near_expiry_ts, never from the weekday
  modes          entry_exit | exit_only (with why) | force_exit (with the reason; no entries either)
  one trade      ONE OPEN TRADE PER PLAYBOOK (Amar 2026-12-12: "yes measure one open trade per playbook" ->
                 "we are going to implement that" -> "ok then go ahead"; it replaced the 2026-12-03 rule "only the
                 playbook holding a trade runs"). A playbook with a position OPEN - or a sweep WATCHING for its one
                 re-entry - manages that trade and opens no other: an alert playbook is not invoked on an alert
                 while it holds, and a holder's block says `holding: true`, so an idea of its own with no position
                 is skipped (no row, no message). The OTHER playbook still runs and may open its own trade - so the
                 trend and the sweep can each hold one at the same time, never two of one playbook. The limits above
                 still apply on top, to all of today's trades together.

A TICK playbook (the sweep) gets a mode on every tick. An ALERT playbook (trend) gets a mode on its alert
(unless it holds a trade), and on a tick only while it holds a position - then never entry_exit (it enters only
on alerts), and with its position rows, so it needs no database. Every block carries `holding` (True only when
THAT playbook holds a trade).
"""

import datetime
import decimal

from config import (ASK_VERSION, LAST_ENTRY_CLOSE, MAX_TRADES_PER_PLAYBOOK, MINUTE_PLAYBOOKS, NO_NEW_TRADE_FROM_CLOSE,
                    OFF_ON_EXPIRY_DAY, RUN_VERSION, SESSION_CLOSE, TICK_SOURCE, TIME_EXIT_CANDLE)

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
OPEN, WATCHING, CLOSED, REFUSED = "OPEN", "WATCHING", "CLOSED", "REFUSED"
TIME_EXIT, DAILY_LOSS_EXIT, KILL_SWITCH_EXIT = "TIME EXIT", "DAILY LOSS EXIT", "KILL SWITCH EXIT"
ENTRY_EXIT, EXIT_ONLY, FORCE_EXIT = "entry_exit", "exit_only", "force_exit"


def _t(ts):
    return datetime.datetime.fromtimestamp(int(ts), IST)


def _f(x):
    return float(x) if isinstance(x, decimal.Decimal) else x


def previous_session_close(session_start, holidays):
    """15:30 IST of the trading day before the session (weekends and `holidays` skipped)."""
    d = _t(session_start).date() - datetime.timedelta(days=1)
    while d.weekday() >= 5 or d in holidays:
        d -= datetime.timedelta(days=1)
    return int(datetime.datetime.combine(d, SESSION_CLOSE, IST).timestamp())


def kill_switch_on(control, prev_close):
    """On for this session: the row in force says on, and it was set after the previous session's close."""
    return bool(control["kill_switch"]) and int(control["set_at"]) > int(prev_close)


def is_expiry_day(snapshot, session_start):
    """True when the nearest option contract expires today: the 15-min snapshot's near_expiry_ts (the expiry date at
    00:00 IST, from Dhan's own expiry list) is this session's midnight. Missing RAISES - whether the trend and the sweep
    may run must never be a guess."""
    expiry = (snapshot or {}).get("near_expiry_ts")
    if expiry is None:
        raise RuntimeError("the snapshot carries no near_expiry_ts - cannot tell whether today is an expiry day")
    return int(expiry) == int(session_start)


def balance(p):
    return (p["buy_qty"] - p["sell_qty"]) if p["position_type"] == "LONG" else (p["sell_qty"] - p["buy_qty"])


def option_rupees(options, marks):
    """The day's paper-option result in rupees: cash so far (received - paid - estimated charges) + every open option
    at its live mark. A missing mark for an open option RAISES (a limit must never be judged on a guess)."""
    total = 0.0
    for o in options:
        total += float(o["sell_value"]) - float(o["buy_value"]) - float(o["charges_est"])
        if int(o["open_units"]) > 0:
            px = (marks or {}).get(str(o["option_security_id"]))
            if px is None:
                raise RuntimeError(f"no live mark for the open option {o['trading_symbol']} ({o['option_security_id']})")
            total += int(o["open_units"]) * float(px)
    return total


def assess(positions, bars, control, options=(), marks=None):
    """The day's state at the newest closed candle, and what it allows."""
    newest = bars[-1]
    close = float(newest["close"])
    live = [p for p in positions if p["status"] in (OPEN, WATCHING)]
    open_ = [p for p in positions if p["status"] == OPEN]
    trades = [p for p in positions if p["status"] != REFUSED]
    realised = sum(float(p["realized_profit"]) / int(p["lot_size"]) for p in trades)
    marked = sum(balance(p) * (1 if p["position_type"] == "LONG" else -1) * (close - float(p["open_avg"])) / int(p["lot_size"])
                 for p in open_)
    pnl = realised + marked                                    # index points x lots - for the log only since 2026-11-28
    # THE DAILY-LOSS LIMIT IS IN OPTION RUPEES (Amar 2026-11-28: "Option rupees", "₹20,000"). It replaced the point-lot
    # check: the day's paper-option result (cash + open options at their live marks) against daily_loss_limit_rupees.
    rupees = option_rupees(options, marks)
    limit = control.get("daily_loss_limit_rupees")
    limit = None if limit is None else float(limit)
    loss_hit = limit is not None and (rupees <= -limit or any(p.get("exit_reason") == DAILY_LOSS_EXIT for p in positions))
    candle_close = _t(int(newest["ts"]) + 300).time()
    time_exit = _t(int(newest["ts"])).time() >= TIME_EXIT_CANDLE
    why = []
    if candle_close >= NO_NEW_TRADE_FROM_CLOSE:
        why.append("no new trade after 15:00")
    mo, mt = control.get("max_open"), control.get("max_trades_per_day")
    if mo is not None and len(open_) >= int(mo):
        why.append(f"max open positions {len(open_)}/{int(mo)}")
    if mt is not None and len(trades) >= int(mt):
        why.append(f"max trades per day {len(trades)}/{int(mt)}")
    if loss_hit:
        why.append(f"daily loss limit ₹{limit:,.0f} hit (option ₹{rupees:+,.0f})")
    # LOTS BY THE DAILY-LOSS ROOM (Amar 2026-12-02: "Cut lots"). room = the limit + the day's option result; a new entry
    # or re-entry may take room // loss_per_lot_rupees lots (the playbook takes at most its own 3). 0 = no entry.
    # Off (None) when either value is NULL. The DAILY LOSS EXIT above is unchanged.
    per_lot = control.get("loss_per_lot_rupees")
    per_lot = None if per_lot is None else float(per_lot)
    room = max_lots = None
    if limit is not None and per_lot is not None:
        room = limit + rupees
        max_lots = max(0, int(room // per_lot))
        if max_lots == 0 and not loss_hit:
            why.append(f"daily loss room ₹{room:,.0f} < one lot ₹{per_lot:,.0f}")
    force = TIME_EXIT if time_exit else (DAILY_LOSS_EXIT if loss_hit else None)
    return {"newest_ts": int(newest["ts"]), "close": close, "open": len(open_), "live": len(live), "trades": len(trades),
            "pnl_point_lots": round(pnl, 2), "option_rupees": round(rupees, 2), "loss_hit": loss_hit, "force": force,
            "why": why, "room": None if room is None else round(room, 2), "max_lots": max_lots}


def _rows(positions, playbook, newest_ts):
    """This playbook's open / watching positions AS OF the tick's newest candle. A late or retried older tick
    (Lambda's async retry, an out-of-order delivery) reads today's rows now, and may see a position entered on a
    later candle - one its candles cannot follow, so it is left out (the newer tick follows it)."""
    keep = ("position_id", "playbook", "signal_key", "session_start", "security_id", "instrument_type", "exchange_segment",
            "trading_symbol", "position_type", "entry_ts", "lot_size", "buy_qty", "sell_qty", "open_avg", "stop_loss",
            "tsl_stop_loss", "t1_target", "target", "risk_pts", "status", "realized_profit", "t1_booked_ts", "reentry_ts",
            "closed_ts", "exit_reason", "last_update")
    return [{k: _f(p.get(k)) for k in keep} for p in positions
            if p["playbook"] == playbook and p["status"] in (OPEN, WATCHING) and int(p["entry_ts"]) <= int(newest_ts)]


def holders(positions, known):
    """The playbooks holding a trade (2026-12-03; per playbook since 2026-12-12): a position OPEN, or a sweep WATCHING
    for its one re-entry. Read from ALL of today's live rows - a late or retried older tick must not see a playbook as
    flat while a newer trade of its own is open. A holder this function cannot route RAISES: no playbook could follow
    its trade."""
    held = sorted({p["playbook"] for p in positions if p["status"] in (OPEN, WATCHING)})
    unknown = [fn for fn in held if fn not in known]
    if unknown:
        raise RuntimeError(f"open position(s) of {unknown}, not a tick, alert or minute playbook here - no playbook could follow "
                           f"them, and while they are open no other playbook may run")
    return held


def build_run(source, a, positions, tick_playbooks, alert_playbooks, confidence=None, expiry_day=False, blocked=None, left_out=()):
    """The run block: {"version", "kill_switch", "assessment", "holding", "playbooks": {name: {"mode", "force", "why",
    "positions", "holding", "confidence", "max_lots"}}}. `confidence` (confidence.score(), 2026-12-01; VWAP and the
    side's `lots` since 2026-12-09) is handed to every playbook as it is; a playbook carries its side on an ENTRY made
    on that candle, and the trend playbook sizes that entry with the side's lots (still cut to `max_lots`). It
    changes no mode.

    ONE OPEN TRADE PER PLAYBOOK (2026-12-12, replacing 2026-12-03's "only the holder runs"): a tick playbook is in
    the block on every tick; an alert playbook on an alert only while it holds nothing, and on a tick only while it
    holds a position. `holding` is True for a playbook in holders() - it manages its own trade and opens no other -
    and False for the rest, which may open one of their own.

    `expiry_day` (is_expiry_day(), 2026-12-26): the OFF_ON_EXPIRY_DAY playbooks are left out, except one that holds a
    trade - it follows it and enters nothing.

    `blocked` {playbook: why} and `left_out` (reconcile.check(), 2026-12-30) come from the comparison with Dhan: a blocked playbook
    enters nothing and follows its trade as always; one whose trade was just closed there gets no run, as after its own exit."""
    if a["force"]:
        base = {"mode": FORCE_EXIT, "force": a["force"], "why": "; ".join(a["why"]) or a["force"]}
    elif a["why"]:
        base = {"mode": EXIT_ONLY, "force": None, "why": "; ".join(a["why"])}
    else:
        base = {"mode": ENTRY_EXIT, "force": None, "why": ""}
    # A minute playbook's trade is known here and counted in the limits, but it follows itself, minute by minute.
    held = holders(positions, list(tick_playbooks) + list(alert_playbooks) + list(MINUTE_PLAYBOOKS))
    playbooks = {}
    newest = a["newest_ts"]
    if source == TICK_SOURCE:
        for fn in tick_playbooks:                       # every tick: its own trade, or a new one when it holds none
            playbooks[fn] = dict(base, positions=_rows(positions, fn, newest))
        for fn in alert_playbooks:
            mine = _rows(positions, fn, newest)
            if mine:   # an alert playbook follows its positions on a tick; it never enters on one
                m = base if base["mode"] == FORCE_EXIT else {"mode": EXIT_ONLY, "force": None, "why": base["why"] or "exit mode"}
                playbooks[fn] = dict(m, positions=mine)
    else:
        for fn in alert_playbooks:
            if fn in held:                              # 2026-12-12: it holds a trade - no second one of its own
                continue
            playbooks[fn] = dict(base, positions=_rows(positions, fn, newest))
    for fn, limit in MAX_TRADES_PER_PLAYBOOK.items():   # 2026-12-20: its own trades per day; it still follows an open one
        n = sum(p["playbook"] == fn and p["status"] != REFUSED for p in positions)
        if n >= limit and playbooks.get(fn, {}).get("mode") == ENTRY_EXIT:
            playbooks[fn].update(mode=EXIT_ONLY, why=f"max trades per day for this playbook {n}/{limit}")
    for fn, last in LAST_ENTRY_CLOSE.items():           # 2026-12-31: its entries are over; a trade it holds is still followed
        if _t(newest + 300).time() > last:
            if fn not in held:
                playbooks.pop(fn, None)
            elif playbooks.get(fn, {}).get("mode") == ENTRY_EXIT:
                playbooks[fn].update(mode=EXIT_ONLY, why=f"no new trade of this playbook after {last:%H:%M}")
    if expiry_day:                                      # 2026-12-26: off today; a trade it already holds is still followed
        for fn in OFF_ON_EXPIRY_DAY:
            if fn not in held:
                playbooks.pop(fn, None)
            elif playbooks.get(fn, {}).get("mode") == ENTRY_EXIT:
                playbooks[fn].update(mode=EXIT_ONLY, why="off on an expiry day")
    for fn, why in (blocked or {}).items():             # 2026-12-30: our table and Dhan do not agree
        if playbooks.get(fn, {}).get("mode") == ENTRY_EXIT:
            playbooks[fn].update(mode=EXIT_ONLY, why=why)
    for fn in left_out:
        if fn not in held:
            playbooks.pop(fn, None)
    for fn in playbooks:
        playbooks[fn]["holding"] = fn in held           # 2026-12-12: per playbook - its own idea with no position is skipped
        playbooks[fn]["confidence"] = confidence
        playbooks[fn]["max_lots"] = a["max_lots"]       # run v2 (2026-12-02): None = the lots-by-room rule is off
    return {"version": RUN_VERSION, "kill_switch": False, "assessment": a, "holding": held, "playbooks": playbooks}


def answer(ask, playbook, positions, a):
    """The answer to a MINUTE playbook's question (Amar 2026-12-29), on the same state and limits as every 5-minute run.
    "entry"   -> allow True only when nothing speaks against a new trade: 15:00, max open, trades a day, the daily loss, the
                 loss room of one lot, this playbook's own limit if it has one, and no trade of its own open
    "holding" -> force = the reason it must get out now (TIME EXIT, DAILY LOSS EXIT), or None = keep it"""
    why = list(a["why"])
    if ask == "entry":
        if any(p["playbook"] == playbook and p["status"] in (OPEN, WATCHING) for p in positions):
            why.append("this playbook already holds a trade")
        limit = MAX_TRADES_PER_PLAYBOOK.get(playbook)
        n = sum(p["playbook"] == playbook and p["status"] != REFUSED for p in positions)
        if limit is not None and n >= limit:
            why.append(f"max trades per day for this playbook {n}/{limit}")
        if a["force"] and not why:
            why.append(a["force"])
    return {"ask_version": ASK_VERSION, "ask": ask, "playbook": playbook, "allow": ask == "entry" and not why, "force": a["force"],
            "why": "; ".join(why), "max_lots": a["max_lots"], "open": a["open"], "trades": a["trades"], "option_rupees": a["option_rupees"]}


def kill_switch_answer(ask, playbook):
    return {"ask_version": ASK_VERSION, "ask": ask, "playbook": playbook, "allow": False, "force": KILL_SWITCH_EXIT,
            "why": "the kill switch is on", "max_lots": 0, "open": None, "trades": None, "option_rupees": None}


def close_signal(kind, p, bars, text):
    """One close made by the risk manager itself, at the newest closed candle's close."""
    newest = bars[-1]
    return {"kind": kind, "playbook": p["playbook"], "signal_key": p["signal_key"],
            "instrument": {"security_id": p["security_id"], "instrument_type": p["instrument_type"],
                           "exchange_segment": p["exchange_segment"], "trading_symbol": p["trading_symbol"]},
            "session_start": int(p["session_start"]), "entry_ts": int(p["entry_ts"]),
            "direction": "long" if p["position_type"] == "LONG" else "short",
            "candle_ts": max(int(newest["ts"]), int(p["last_update"])), "price": round(float(newest["close"]), 2), "message": text}


def kill_switch_closes(positions, bars, playbook_names=None):
    """The KILL SWITCH EXIT signals for every open or watching position, at the newest closed candle's close."""
    newest = bars[-1]
    close = round(float(newest["close"]), 2)
    out = []
    for p in positions:
        if p["status"] not in (OPEN, WATCHING):
            continue
        direction = "long" if p["position_type"] == "LONG" else "short"
        text = (f"KILL SWITCH - {p['playbook']} {direction.upper()} closed at {close:.2f} "
                f"({_t(int(newest['ts']) + 300).strftime('%Y-%m-%d %H:%M')})\n"
                f"entry {float(p['open_avg']):.2f}, {balance(p)} units; the database kill switch is on - no playbook runs "
                f"for the rest of the session\nfrom: risk manager")
        out.append(close_signal(KILL_SWITCH_EXIT, p, bars, text))
    return out
