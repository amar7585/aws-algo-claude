"""
Trend positions through order-manager (P2b, Amar 2026-11-22 / 11-23). PURE.

ENTRY (an alert, entry_exit): the candidate becomes an ENTRY - the confidence score's lots (2026-12-09: +3 -> 3,
0..+2 -> 2, below 0 -> 1; cut further by the daily-loss room) at the trigger candle's close (the fill at the signal), stop_loss = the stop line (ORH / ORL), risk_pts = R, t1_target = entry + 2R - carrying the candidate text.
Outside entry_exit the same candidate is sent as REJECTED (its text headed REJECTED with the reason).

EXIT MODE (a tick, the risk manager passes this playbook's open positions in `run`, so it reads no database): for
each position the decided rule (exits.py) is re-derived from the stored entry, stop line and R over today's closed
candles, and only what order-manager does not have yet is sent - read, then catch up, like the sweep:
  * a step on a candle after the row's last applied one;
  * a step ON that candle only if its effect is not in the row (T1 booked there; a stop not yet at that level);
  * a closed position takes nothing more.
force_exit: after those steps, what is still OPEN closes - TIME EXIT at the 15:10 candle's close, DAILY LOSS EXIT
at the newest close.

Messages (the playbook's own text): T1 - 2 of 3 sold; STOP TO ENTRY (the first protected move); STOPPED (the range
close); TRAILED OUT / BREAK-EVEN (the protected stop); CLOSED AT 15:15; DAILY LOSS EXIT. Trail moves after the first
are stored (tsl_stop_loss) and NOT messaged (Amar 2026-11-23).
"""

import exits
from config import EARLY_PROTECT_K, SWING_K

LAST_LIVE_MINUTE = 15 * 60 + 10


def _clock(ts):
    m = ((int(ts) + 19800) % 86400) // 60
    return f"{m // 60:02d}:{m % 60:02d}"


def _stamp(ts):
    import datetime
    d = datetime.datetime.fromtimestamp(int(ts) + 19800, datetime.timezone.utc)
    return d.strftime("%Y-%m-%d %H:%M")


def side_confidence(run, side, trigger_ts):
    """The risk manager's confidence score for this side, read on the trigger candle: its dict with `at`, or None when
    the run carries none for that candle. In entry_exit it SIZES the entry (2026-12-09), so there it must be there
    and carry `lots` - else RAISES (a risk manager older than this code, or a score read on another candle)."""
    conf = run.get("confidence")
    if conf and int(conf["at"]) == int(trigger_ts):
        out = dict(conf["long" if side == "LONG" else "short"], at=int(conf["at"]))
    else:
        out = None
    if run["mode"] == "entry_exit":
        if out is None:
            raise RuntimeError(f"no confidence score on the trigger candle (run has {conf and conf.get('at')!r}, "
                               f"trigger {trigger_ts}) - the entry's lots follow it")
        if not isinstance(out.get("lots"), int) or isinstance(out.get("lots"), bool) or not 1 <= out["lots"] <= exits.LOTS:
            raise RuntimeError(f"the confidence score carries no usable `lots` ({out.get('lots')!r}) - "
                               f"risk-manager must be the 2026-12-09 code")
    return out


def entry_lots(run, side_conf=None):
    """The lots of a new ENTRY. Since 2026-12-09 (Amar, "Option 2") the confidence score's: +3 -> 3, 0..+2 -> 2,
    below 0 -> 1 (`side_conf["lots"]`, set by the risk manager) - and since 2026-12-02 ("Cut lots") never more than
    the risk manager's `max_lots` (the lots the daily-loss room covers; None = that rule is off). Outside entry_exit
    nothing is entered and the REJECTED record keeps the score's lots when there is a score, else the usual 3.
    entry_exit with 0 lots allowed breaks the risk manager's contract - RAISES."""
    if "max_lots" not in run:
        raise RuntimeError("the risk manager's run carries no `max_lots` (run v2) - this code needs it")
    base = exits.LOTS if side_conf is None else min(exits.LOTS, int(side_conf["lots"]))
    m = run["max_lots"]
    if run["mode"] != "entry_exit" or m is None:
        return base
    if not isinstance(m, int) or isinstance(m, bool) or m < 1:
        raise RuntimeError(f"entry_exit with max_lots {m!r} - the risk manager hands out exit_only when no lot fits")
    return min(base, m)


def opening_lots(row):
    """A stored position's lots as entered (units of its opening side / lot size) - fewer than 3 if they were cut."""
    units = float(row["buy_qty"] if row["position_type"] == "LONG" else row["sell_qty"])
    lots = units / float(row["lot_size"])
    if lots < 1 or abs(lots - round(lots)) > 1e-9:
        raise RuntimeError(f"position {row.get('position_id')}: {units} opening units is not a whole number of lots")
    return int(round(lots))


def entry_signal(candidate, detection, instrument, session_start, playbook, text, mode, why, lots=exits.LOTS):
    c = candidate
    up = c["side"] == "LONG"
    sg = 1 if up else -1
    R = float(c["risk"])
    t1 = c["entry"] + sg * exits.T1_RATIO * R
    sig = {"playbook": playbook,
           "signal_key": f"{detection['trigger_ts']}|{detection['family']}|{detection.get('subtype') or 'none'}|{detection['direction']}",
           "instrument": {k: str(instrument[k]) for k in ("security_id", "instrument_type", "exchange_segment", "trading_symbol")},
           "session_start": int(session_start), "entry_ts": int(c["trigger_ts"]), "candle_ts": int(c["trigger_ts"]),
           "direction": "long" if up else "short", "price": round(float(c["entry"]), 2), "lots": int(lots),
           "stop_loss": round(float(c["off_line"]), 2), "t1_target": round(t1, 2), "risk_pts": round(R, 2), "message": text}
    if mode != "entry_exit":
        sig.update(kind="REJECTED", refused_reason=why or mode, message=f"TREND PULLBACK REJECTED - {why or mode}\n{text}")
    else:
        sig["kind"] = "ENTRY"
    return sig


def _texts(row, s, side):
    word = "LONG" if side == "LONG" else "SHORT"
    e = float(row["open_avg"])
    st = _stamp(s["candle_ts"] + 300)
    k = s["kind"]
    if k == "T1":
        return (f"TREND T1 {word} - {st}\nT1 {s['price']:.2f} (entry + 2R) traded - {s['lots']} of {opening_lots(row)} "
                f"lots sold (entry {e:.2f})\n"
                f"the last lot: stop to entry at +1R, then trails on the previous 5-min candle\nfrom: trend playbook")
    if k == "STOP MOVE":
        if not s.get("first"):
            return None
        if s.get("early"):          # 2026-12-05: the early protect, before +1R
            return (f"TREND STOP TO ENTRY {word} - {st}\nprice moved {EARLY_PROTECT_K:g} average candles ({s['moved']:.1f} pts) "
                    f"its way - the stop is now {s['stop']:.2f} (entry {e:.2f}); until +1R it moves to a newer clear swing, "
                    f"then trails on the previous candle's {'low' if side == 'LONG' else 'high'}, never back past entry\n"
                    f"from: trend playbook")
        return (f"TREND STOP TO ENTRY {word} - {st}\nprice reached +1R - the stop is now {s['stop']:.2f} "
                f"(entry {e:.2f}); from the next candle it trails on the previous candle's "
                f"{'low' if side == 'LONG' else 'high'}, never back past entry\nfrom: trend playbook")
    if k == "STOP":
        return (f"TREND STOPPED {word} - {st}\na 5-min close back inside the 15-min range ({float(row['stop_loss']):.2f}) - "
                f"out at {s['price']:.2f} (entry {e:.2f})\nfrom: trend playbook")
    if k == "TRAIL":
        what = "BREAK-EVEN" if s.get("break_even") else "TRAILED OUT"
        return f"TREND {what} {word} - {st}\nthe protected stop traded - out at {s['price']:.2f} (entry {e:.2f})\nfrom: trend playbook"
    raise RuntimeError(f"no text for trend step {k}")


def _signal(row, s, text):
    side = row["position_type"]
    sig = {"kind": s["kind"], "playbook": row["playbook"], "signal_key": row["signal_key"],
           "instrument": {k: str(row[k]) for k in ("security_id", "instrument_type", "exchange_segment", "trading_symbol")},
           "session_start": int(row["session_start"]), "entry_ts": int(row["entry_ts"]),
           "direction": "long" if side == "LONG" else "short", "candle_ts": int(s["candle_ts"]), "message": text}
    if s["kind"] == "STOP MOVE":
        sig["stop_loss"] = s["stop"]
    else:
        sig["price"] = s["price"]
    if s["kind"] == "T1":
        sig["lots"] = s["lots"]
    return sig


def _applied(row, s):
    k, ts = s["kind"], int(s["candle_ts"])
    if k == "T1":
        return row.get("t1_booked_ts") is not None and int(row["t1_booked_ts"]) == ts
    if k == "STOP MOVE":
        cur = row.get("tsl_stop_loss")
        if cur is None:
            return False
        return float(cur) >= s["stop"] if row["position_type"] == "LONG" else float(cur) <= s["stop"]
    return row["status"] == "CLOSED"


def pending(row, bars, newest_ts, closing=False):
    """The signals for one stored position that order-manager does not have yet, oldest first.

    `closing` (a force_exit run, which closes what is still open at the newest candle): a stop move set by the newest
    candle is left out - it would apply only from the next candle, after that close.
    """
    if row["status"] != "OPEN":
        return []
    path = exits.steps(bars, int(row["entry_ts"]), row["position_type"], float(row["open_avg"]), float(row["stop_loss"]),
                       float(row["risk_pts"]), float(row["t1_target"]) if row.get("t1_target") is not None else None,
                       lots=opening_lots(row), early_k=EARLY_PROTECT_K, swing_k=SWING_K)
    last = int(row["last_update"])
    out = []
    for s in path:
        ts = int(s["candle_ts"])
        if ts < last or (ts == last and _applied(row, s)):
            continue
        if closing and s["kind"] == "STOP MOVE" and ts >= int(newest_ts):
            continue
        text = _texts(row, s, row["position_type"])
        if text and ts < int(newest_ts):
            # since 2026-11-25 a stop move is on the newest candle when on time, so it is tagged late like any step
            text += f"\n(late: this step was on the {_clock(ts)} candle)"
        out.append(_signal(row, s, text))
    return out


def forced_close(row, bars, force, why, status):
    """The close of a position still OPEN after this run's steps (force_exit)."""
    if status != "OPEN":
        return None
    if force == "TIME EXIT":
        bar = next((b for b in bars if ((int(b["ts"]) + 19800) % 86400) // 60 >= LAST_LIVE_MINUTE), bars[-1])
        word = "CLOSED AT 15:15"
        why_text = "the closing auction freezes the index at 15:15 - out"
    else:
        bar = bars[-1]
        word = "DAILY LOSS EXIT"
        why_text = f"the risk manager's daily loss limit: {why or force} - out"
    side = row["position_type"]
    px = round(float(bar["close"]), 2)
    text = (f"TREND {word} {'LONG' if side == 'LONG' else 'SHORT'} - {_stamp(int(bar['ts']) + 300)}\n{why_text} at {px:.2f} "
            f"(entry {float(row['open_avg']):.2f})\nfrom: trend playbook")
    return _signal(row, {"kind": force, "candle_ts": int(bar["ts"]), "price": px}, text)
