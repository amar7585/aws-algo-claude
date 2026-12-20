"""
The signals for order-manager, and their messages. PURE.

ENTRY (entry_exit) or REJECTED (the risk manager allows no entry) on the newest candle; STOP / TARGET / TIME EXIT /
DAILY LOSS EXIT for the open position. `signal_key` carries the setup candle and the level(s), e.g.
"1796270400|5EMA|pdh+orh|down", so results can be read per level from algo.position_master.
"""

import datetime

import five_ema as rules
from config import LOTS, POSITION_PLAYBOOK, TARGET_R

_INSTRUMENT = ("security_id", "instrument_type", "exchange_segment", "trading_symbol")


def _stamp(ts):
    return datetime.datetime.fromtimestamp(int(ts) + 19800, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")


def session_start(ts):
    return ((int(ts) + 19800) // 86400) * 86400 - 19800


def entry_text(c):
    lv = ", ".join(f"{rules.NAMES[n]} {c['levels'][n]:.2f}" for n in c["near"])
    return "\n".join((
        f"5 EMA SHORT - {_stamp(rules.closed_at(c['entry_ts']))}",
        f"Near {lv}",
        f"Setup  {rules.clock(c['setup_ts'])} candle, low {c['setup_low']:.2f} above the 5 EMA {c['setup_ema']:.2f}",
        f"Entry  {c['entry']:.2f}  (index close of the {rules.clock(c['entry_ts'])} candle, which broke that low)",
        f"SL     {c['stop']:.2f}  (the setup candle's high), risk {c['risk']:.0f} pts",
        f"Target {c['target']:.2f}  (1:{TARGET_R:g})",
        f"Lots   {LOTS}",
        "Index points. Not an order."))


def opening(c, instrument, run):
    """The candidate as an ENTRY, or as REJECTED with the risk manager's reason."""
    max_lots = run["max_lots"]
    if run["mode"] == "entry_exit" and max_lots is not None and max_lots < LOTS:
        raise RuntimeError(f"entry_exit with max_lots {max_lots!r} - the risk manager hands out exit_only when no lot fits")
    sig = {"kind": "ENTRY", "playbook": POSITION_PLAYBOOK, "signal_key": f"{c['setup_ts']}|5EMA|{'+'.join(c['near'])}|down",
           "instrument": {k: str(instrument[k]) for k in _INSTRUMENT}, "session_start": session_start(c["entry_ts"]),
           "entry_ts": c["entry_ts"], "candle_ts": c["entry_ts"], "direction": "short", "price": c["entry"], "lots": LOTS,
           "stop_loss": c["stop"], "target": c["target"], "risk_pts": c["risk"], "message": entry_text(c)}
    if run["mode"] != "entry_exit":
        why = run.get("why") or run.get("force") or run["mode"]
        sig.update(kind="REJECTED", refused_reason=why, message=f"5 EMA SHORT REJECTED - {why}\n{sig['message']}")
    conf = run.get("confidence")        # record only, as on the other playbooks: it changes nothing here
    if conf and int(conf["at"]) == c["entry_ts"]:
        sig["confidence"] = dict(conf["short"], at=int(conf["at"]))
    return sig


def _closing(row, kind, candle_ts, price, text):
    return {"kind": kind, "playbook": row["playbook"], "signal_key": row["signal_key"],
            "instrument": {k: str(row[k]) for k in _INSTRUMENT}, "session_start": int(row["session_start"]),
            "entry_ts": int(row["entry_ts"]), "direction": "short", "candle_ts": int(candle_ts), "price": price,
            "message": f"{text}\nfrom: 5 EMA playbook"}


def exit_signal(row, bars, run):
    """The close of one open position, or None: its SL / target first, then the risk manager's forced exit."""
    entry = float(row["open_avg"])
    step = rules.exit_step(bars, int(row["entry_ts"]), float(row["stop_loss"]), float(row["target"]))
    if step is not None:
        word, what = ("STOPPED", "the SL") if step["kind"] == "STOP" else ("TARGET HIT", f"the 1:{TARGET_R:g} target")
        text = (f"5 EMA {word} SHORT - {_stamp(rules.closed_at(step['candle_ts']))}\n{what} traded - out at "
                f"{step['price']:.2f} (entry {entry:.2f})")
        if step["candle_ts"] < int(bars[-1]["ts"]):
            text += f"\n(late: this step was on the {rules.clock(step['candle_ts'])} candle)"
        return _closing(row, step["kind"], step["candle_ts"], step["price"], text)
    if run["mode"] != "force_exit":
        return None
    if run["force"] == "TIME EXIT":
        bar = next((b for b in bars if rules.ist_minute(b["ts"]) >= rules.LAST_LIVE_MINUTE), bars[-1])
        head, why = "CLOSED AT 15:15", "the closing auction freezes the index at 15:15"
    else:
        bar, head, why = bars[-1], "DAILY LOSS EXIT", f"the risk manager's daily loss limit: {run.get('why') or run['force']}"
    price = round(bar["close"], 2)
    return _closing(row, run["force"], bar["ts"], price,
                    f"5 EMA {head} SHORT - {_stamp(rules.closed_at(bar['ts']))}\n{why} - out at {price:.2f} (entry {entry:.2f})")
