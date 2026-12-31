"""
The signals for order-manager, and their messages. PURE.

ENTRY (entry_exit) or REJECTED (the risk manager allows no entry, or the advance / decline count speaks against a short) on the
newest candle; STOP MOVE / STOP / TRAIL / TIME EXIT / DAILY LOSS EXIT for the open position. `signal_key` carries the alert
candle, the level(s) and the count, e.g. "1796270400|5EMA|pdh+orh|down|up19-down31", so results can be read by either from
algo.position_master.
"""

import datetime

import five_ema as rules
from config import LOTS, POSITION_PLAYBOOK

_INSTRUMENT = ("security_id", "instrument_type", "exchange_segment", "trading_symbol")


def _stamp(ts):
    return datetime.datetime.fromtimestamp(int(ts) + 19800, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")


def session_start(ts):
    return ((int(ts) + 19800) // 86400) * 86400 - 19800


def entry_text(c, count=None):
    lv = ", ".join(f"{rules.NAMES[n]} {c['levels'][n]:.2f}" for n in c["near"])
    return "\n".join((
        f"5 EMA SHORT - {_stamp(rules.closed_at(c['entry_ts']))}",
        f"Near {lv}",
        f"Alert  {rules.clock(c['alert_ts'])} candle, low {c['alert_low']:.2f} above the 5 EMA {c['alert_ema']:.2f}",
        f"Entry  {c['entry']:.2f}  (the {rules.clock(c['entry_ts'])} candle closed below that low)",
        f"SL     {c['stop']:.2f}  on a 5-min close ({rules.NAMES[c['stop_level']] if c['stop_level'] else 'the alert candle high'}), "
        f"risk {c['risk']:.0f} pts",
        "No target: the SL moves down to each new swing high",
        *([f"Stocks {count['down']} down, {count['up']} up"] if count else []),
        f"Lots   {LOTS}",
        "Index points."))


def opening(c, instrument, run, read_count):
    """The candidate as an ENTRY, or as REJECTED with the reason. `read_count()` -> (the stocks' count or None, why it takes no
    short or None); it is asked only when the risk manager allows the entry."""
    max_lots = run["max_lots"]
    if run["mode"] == "entry_exit" and max_lots is not None and max_lots < LOTS:
        raise RuntimeError(f"entry_exit with max_lots {max_lots!r} - the risk manager hands out exit_only when no lot fits")
    count, why = (None, run.get("why") or run.get("force") or run["mode"]) if run["mode"] != "entry_exit" else read_count()
    key = f"{c['alert_ts']}|5EMA|{'+'.join(c['near'])}|down" + (f"|up{count['up']}-down{count['down']}" if count else "")
    sig = {"kind": "ENTRY", "playbook": POSITION_PLAYBOOK, "signal_key": key,
           "instrument": {k: str(instrument[k]) for k in _INSTRUMENT}, "session_start": session_start(c["entry_ts"]),
           "entry_ts": c["entry_ts"], "candle_ts": c["entry_ts"], "direction": "short", "price": c["entry"], "lots": LOTS,
           "stop_loss": c["stop"], "risk_pts": c["risk"], "message": entry_text(c, count)}
    if why is not None:
        sig.update(kind="REJECTED", refused_reason=why, message=f"5 EMA SHORT REJECTED - {why}\n{sig['message']}")
    conf = run.get("confidence")        # record only, as on the other playbooks: it changes nothing here
    if conf and int(conf["at"]) == c["entry_ts"]:
        sig["confidence"] = dict(conf["short"], at=int(conf["at"]))
    return sig


def _step(row, kind, candle_ts, text, **fields):
    return {"kind": kind, "playbook": row["playbook"], "signal_key": row["signal_key"],
            "instrument": {k: str(row[k]) for k in _INSTRUMENT}, "session_start": int(row["session_start"]),
            "entry_ts": int(row["entry_ts"]), "direction": "short", "candle_ts": int(candle_ts), **fields,
            "message": f"{text}\nfrom: 5 EMA playbook"}


def step_signal(row, bars, run):
    """What the open position needs on this tick, or None: a close above the SL first, then the risk manager's forced exit, then
    a lower SL."""
    entry, stop = float(row["open_avg"]), float(row["stop_loss"])
    stored = None if row.get("tsl_stop_loss") is None else float(row["tsl_stop_loss"])
    s = rules.follow(bars, int(row["entry_ts"]), stop, stored)
    late = f"\n(late: this step was on the {rules.clock(s['candle_ts'])} candle)" if s and s["candle_ts"] < int(bars[-1]["ts"]) else ""
    if s is not None and s["kind"] != "STOP MOVE":
        word = "STOPPED" if s["kind"] == "STOP" else "TRAILED OUT"
        return _step(row, s["kind"], s["candle_ts"], f"5 EMA {word} SHORT - {_stamp(rules.closed_at(s['candle_ts']))}\na 5-min close above "
                     f"the SL {s['stop']:.2f} - out at {s['price']:.2f} (entry {entry:.2f}){late}", price=s["price"])
    if run["mode"] == "force_exit":
        if run["force"] == "TIME EXIT":
            bar = next((b for b in bars if rules.ist_minute(b["ts"]) >= rules.LAST_LIVE_MINUTE), bars[-1])
            head, why = "CLOSED AT 15:15", "the closing auction freezes the index at 15:15"
        else:
            bar, head, why = bars[-1], "DAILY LOSS EXIT", f"the risk manager's daily loss limit: {run.get('why') or run['force']}"
        price = round(bar["close"], 2)
        return _step(row, run["force"], bar["ts"], f"5 EMA {head} SHORT - {_stamp(rules.closed_at(bar['ts']))}\n{why} - out at "
                     f"{price:.2f} (entry {entry:.2f})", price=price)
    if s is None or s["stop"] >= round(stop if stored is None else min(stop, stored), 2):
        return None                     # nothing new: this SL is in the table already
    return _step(row, "STOP MOVE", s["candle_ts"], f"5 EMA SL MOVED SHORT - {_stamp(rules.closed_at(s['candle_ts']))}\nthe SL is now "
                 f"{s['stop']:.2f}, the {rules.clock(s['swing_ts'])} candle's swing high (entry {entry:.2f}){late}", stop_loss=s["stop"])
