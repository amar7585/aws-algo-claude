"""
Neon access for the expiry playbook. READS the stored expiry date, its own trades and its own prices; WRITES algo.option_1m
only (order-manager is the one writer of the trades).

Target: project "AI Trader APP" (nameless-mountain-15353651), database Algo, schema algo - the connection string comes only
from /algo/neon/connection. pg8000 `format` paramstyle (%s). Isolation is READ COMMITTED, so a read after the minute mark
sees what an earlier run has committed.
"""

import decimal
import json

from config import FNO_TABLE, INSTRUMENT, OPTION_SEGMENT, OPTION_TABLE, PLAYBOOK, POSITION_TABLE, PRICE_TABLE

ID, KIND = INSTRUMENT["security_id"], INSTRUMENT["instrument_type"]


def _plain(v):
    return float(v) if isinstance(v, decimal.Decimal) else v


def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [{c: _plain(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def near_expiry(conn, session_start):
    """The nearest option expiry (00:00 IST) as today's newest 15-min row holds it, from Dhan's own list. None today RAISES:
    whether this is an expiry day must never be a guess."""
    cur = conn.cursor()
    cur.execute(f"SELECT near_expiry_ts FROM {FNO_TABLE} WHERE security_id = %s AND instrument_type = %s AND snapshot_ts >= %s "
                f"ORDER BY snapshot_ts DESC LIMIT 1", [ID, KIND, int(session_start)])
    rows = cur.fetchall()
    if not rows or rows[0][0] is None:
        raise RuntimeError(f"no near_expiry_ts stored today in {FNO_TABLE} - cannot tell whether today is an expiry day")
    return int(rows[0][0])


def trades(conn, session_start):
    """This playbook's trades of the session with their option, refused ones left out, oldest first."""
    cur = conn.cursor()
    cur.execute(
        "SELECT p.position_id, p.signal_key, p.session_start, p.position_type, p.entry_ts, p.status, p.exit_reason, p.closed_ts, "
        "p.last_update, p.open_avg, o.option_security_id, o.trading_symbol, o.open_units, o.fills "
        f"FROM {POSITION_TABLE} p LEFT JOIN {OPTION_TABLE} o ON o.position_id = p.position_id "
        "WHERE p.security_id = %s AND p.instrument_type = %s AND p.playbook = %s AND p.session_start = %s "
        "AND p.status <> 'REFUSED' ORDER BY p.position_id", [ID, KIND, PLAYBOOK, int(session_start)])
    rows = _rows(cur)
    for r in rows:
        r["fills"] = json.loads(r["fills"]) if isinstance(r["fills"], (str, bytes)) else (r["fills"] or [])
    return rows


def reading(conn, ts):
    """The prices stored for one minute, or None."""
    cur = conn.cursor()
    cur.execute(f"SELECT strike, option_type, price, nifty, read_at FROM {PRICE_TABLE} WHERE underlying_security_id = %s "
                f"AND underlying_instrument_type = %s AND ts = %s", [ID, KIND, int(ts)])
    rows = _rows(cur)
    if not rows:
        return None
    return {"ts": int(ts), "read_at": max(int(r["read_at"]) for r in rows), "nifty": rows[0]["nifty"],
            "prices": {(int(r["strike"]), r["option_type"]): r["price"] for r in rows}}


def last_nifty(conn, session_start, before):
    """Nifty as this playbook last stored it today, or None."""
    cur = conn.cursor()
    cur.execute(f"SELECT nifty FROM {PRICE_TABLE} WHERE underlying_security_id = %s AND underlying_instrument_type = %s "
                f"AND ts >= %s AND ts < %s ORDER BY ts DESC LIMIT 1", [ID, KIND, int(session_start), int(before)])
    rows = cur.fetchall()
    return float(rows[0][0]) if rows else None


COLUMNS = ("ts", "read_at", "underlying_security_id", "underlying_instrument_type", "nifty", "option_security_id",
           "exchange_segment", "expiry_ts", "strike", "option_type", "price", "created_at")


def save(conn, now, expiry_ts, legs, created_at):
    """One row per option read this minute. A second run of the same minute changes nothing. Returns the rows written."""
    rows = [(now["ts"], now["read_at"], ID, KIND, now["nifty"], legs[k], OPTION_SEGMENT, int(expiry_ts), k[0], k[1], px, int(created_at))
            for k, px in sorted(now["prices"].items()) if k in legs]
    if not rows:
        raise RuntimeError("no option price to store for this minute")
    cur = conn.cursor()
    cur.execute(f"INSERT INTO {PRICE_TABLE} ({', '.join(COLUMNS)}) VALUES "
                + ", ".join(["(" + ", ".join(["%s"] * len(COLUMNS)) + ")"] * len(rows))
                + " ON CONFLICT (option_security_id, ts) DO NOTHING", [v for r in rows for v in r])
    written = cur.rowcount
    conn.commit()
    return written
