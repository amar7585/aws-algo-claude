"""The signals handed to order-manager - PURE. The traded instrument on the record is the NIFTY index (as for every paper
position); the option to buy is NAMED, because this playbook trades the contract that expires today, at the ATM."""

import datetime

from config import INSTRUMENT, LOTS, OPTION_SEGMENT, PLAYBOOK

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CLOSING = ("STOP", "TIME EXIT", "DAILY LOSS EXIT", "KILL SWITCH EXIT")


def clock(ts):
    return datetime.datetime.fromtimestamp(int(ts), IST).strftime("%H:%M")


def symbol(expiry_ts, strike, option_type):
    """The same name order-manager gives an option: NIFTY 05JAN 25450 PE."""
    d = datetime.datetime.fromtimestamp(int(expiry_ts), IST)
    return f"{INSTRUMENT['trading_symbol']} {d.strftime('%d%b').upper()} {int(strike)} {option_type}"


def direction(option_type):
    return "long" if option_type == "CE" else "short"


def opening(j, leg_id, expiry_ts, session_start, mark, nifty, refused=None):
    """ENTRY, or REJECTED with the risk manager's reason."""
    sym = symbol(expiry_ts, j["strike"], j["option_type"])
    sig = {"kind": "ENTRY", "playbook": PLAYBOOK, "signal_key": f"jump|{j['strike']}|{j['option_type']}|{j['from']}|{j['to']}",
           "instrument": dict(INSTRUMENT), "session_start": int(session_start), "entry_ts": int(mark), "candle_ts": int(mark),
           "direction": direction(j["option_type"]), "price": round(float(nifty), 2), "lots": LOTS,
           "option": {"option_security_id": str(leg_id), "exchange_segment": OPTION_SEGMENT, "trading_symbol": sym,
                      "strike": int(j["strike"]), "option_type": j["option_type"], "expiry_ts": int(expiry_ts),
                      "stop": j["from"], "jump_from": j["from"], "jump_to": j["to"]},
           "message": f"EXPIRY - buy {sym}, jumped {j['from']} to {j['to']} at {clock(mark)}; sell below {j['from']} or at 15:15"}
    if refused is not None:
        sig.update(kind="REJECTED", refused_reason=refused, message=f"EXPIRY - {sym} jump at {clock(mark)} skipped: {refused}")
        del sig["lots"]
    return sig


def closing(row, kind, mark, nifty):
    if kind not in CLOSING:
        raise ValueError(f"unknown sale {kind!r}")
    return {"kind": kind, "playbook": PLAYBOOK, "signal_key": row["signal_key"], "instrument": dict(INSTRUMENT),
            "session_start": int(row["session_start"]), "entry_ts": int(row["entry_ts"]),
            "direction": "long" if row["position_type"] == "LONG" else "short",
            "candle_ts": max(int(mark), int(row["last_update"])), "price": round(float(nifty), 2),
            "message": f"EXPIRY - sold {row['trading_symbol']} at {clock(mark)}: {kind}"}
