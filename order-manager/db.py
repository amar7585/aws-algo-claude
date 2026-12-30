"""
Neon access for order-manager - the reads and the writes of algo.position_master, algo.option_paper_position and
algo.order_master (the real Dhan orders, 2026-12-29).

Target: project "AI Trader APP" (nameless-mountain-15353651), database Algo, schema
algo. That is the only database this function touches - a second Neon project carries
an `algo` schema with the same table names and incompatible column types, so the
connection string comes only from /algo/neon/connection.

pg8000's DB-API layer uses `format` paramstyle (%s placeholders), autocommit off: the
handler owns the transaction (lock -> decide -> write -> send -> commit; a real trade: live.py).
Nothing here commits.
"""

import datetime
import decimal
import json

from config import (INSTRUMENT_TABLE, LOT_SIZE_EXCHANGE_SEGMENT, LOT_SIZE_INSTRUMENT_TYPE, OPTION_TABLE, ORDER_TABLE,
                    POSITION_TABLE, UNIQUE_CONSTRAINT)

KEY_COLUMNS = ("security_id", "instrument_type", "playbook", "entry_ts", "position_type")
INSERT_COLUMNS = (
    "broker_id", "trade_mode", "playbook", "signal_key", "session_start", "security_id", "instrument_type",
    "exchange_segment", "trading_symbol", "underlying_security_id", "underlying_instrument_type",
    "underlying_exchange_segment", "position_type", "product_type", "entry_ts", "lot_size", "buy_qty", "buy_avg",
    "sell_qty", "sell_avg", "open_avg", "stop_loss", "tsl_stop_loss", "t1_target", "target", "risk_pts", "status",
    "refused_reason", "realized_profit", "last_update", "confidence", "created_at", "updated_at",
)
JSONB_COLUMNS = frozenset(("confidence",))   # the risk manager's confidence score (2026-12-01, record only)
UPDATABLE = frozenset((
    "buy_qty", "buy_avg", "sell_qty", "sell_avg", "open_avg", "tsl_stop_loss", "status", "realized_profit",
    "t1_booked_ts", "reentry_ts", "closed_ts", "exit_reason", "last_update", "updated_at",
))
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _rows(cursor):
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, r)) for r in cursor.fetchall()]


def lock_position(cursor, key, table=POSITION_TABLE):
    """The position on the unique key, row-locked for this transaction (None if there is none)."""
    cursor.execute(
        f"SELECT * FROM {table} WHERE " + " AND ".join(f"{c} = %s" for c in KEY_COLUMNS) + " FOR UPDATE",
        list(key))
    rows = _rows(cursor)
    if len(rows) > 1:
        raise RuntimeError(f"{len(rows)} positions on one unique key {key} - the constraint is missing")
    return rows[0] if rows else None


def lot_size_symbols(underlying_symbol, session_start):
    """The near-month future's symbol, then the next month's: <underlying>-<MON><YEAR>-FUT."""
    d = datetime.datetime.fromtimestamp(int(session_start), IST).date()
    nxt = (d.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    return [f"{underlying_symbol}-{MONTHS[m.month - 1]}{m.year}-FUT" for m in (d, nxt)]


def near_month_lot_size(cursor, underlying_symbol, session_start, table=INSTRUMENT_TABLE):
    """The near-month future's lot_units - the session month's contract, else the next month's. Raises if neither."""
    names = lot_size_symbols(underlying_symbol, session_start)
    cursor.execute(
        f"SELECT trading_symbol, lot_units FROM {table} WHERE instrument_type = %s AND exchange_segment = %s "
        f"AND trading_symbol IN (%s, %s)",
        [LOT_SIZE_INSTRUMENT_TYPE, LOT_SIZE_EXCHANGE_SEGMENT] + names)
    found = {r["trading_symbol"]: r["lot_units"] for r in _rows(cursor)}
    for n in names:
        if n in found:
            if not found[n] or int(found[n]) <= 0:
                raise RuntimeError(f"{n} has lot_units {found[n]!r} in {table}")
            return int(found[n]), n
    raise RuntimeError(f"no {names} in {table} - the instrument master is stale; cannot size the position")


def insert_position(cursor, fields, table=POSITION_TABLE, constraint=UNIQUE_CONSTRAINT):
    """INSERT ... ON CONFLICT DO NOTHING -> the new position_id, or None if a concurrent run got there first."""
    row = {"broker_id": "paper", "trade_mode": "PAPER", "product_type": "INTRADAY", **fields}
    missing = [c for c in INSERT_COLUMNS if c not in row]
    if missing:
        raise RuntimeError(f"insert is missing {missing}")
    cursor.execute(
        f"INSERT INTO {table} ({', '.join(INSERT_COLUMNS)}) VALUES "
        f"({', '.join('%s::jsonb' if c in JSONB_COLUMNS else '%s' for c in INSERT_COLUMNS)}) "
        f"ON CONFLICT ON CONSTRAINT {constraint} DO NOTHING RETURNING position_id",
        [json.dumps(row[c]) if c in JSONB_COLUMNS and row[c] is not None else row[c] for c in INSERT_COLUMNS])
    rows = cursor.fetchall()
    return int(rows[0][0]) if rows else None


def update_position(cursor, position_id, fields, table=POSITION_TABLE):
    bad = sorted(set(fields) - UPDATABLE)
    if bad:
        raise RuntimeError(f"update tries to set {bad} - not updatable")
    cols = sorted(fields)
    cursor.execute(
        f"UPDATE {table} SET {', '.join(f'{c} = %s' for c in cols)} WHERE position_id = %s",
        [fields[c] for c in cols] + [int(position_id)])
    if cursor.rowcount != 1:
        raise RuntimeError(f"update of position {position_id} affected {cursor.rowcount} rows, expected 1")


def mark_sent(cursor, position_id, now, table=POSITION_TABLE):
    cursor.execute(f"UPDATE {table} SET message_sent_at = %s WHERE position_id = %s", [int(now), int(position_id)])
    if cursor.rowcount != 1:
        raise RuntimeError(f"marking position {position_id} sent affected {cursor.rowcount} rows, expected 1")


def plain(row):
    """Decimals to floats, for the JSON answer."""
    return {k: float(v) if isinstance(v, decimal.Decimal) else v for k, v in (row or {}).items()}


# ---- the paper option (2026-11-28): algo.option_paper_position, one row per index position ----------------------
OPTION_COLUMNS = (
    "position_id", "underlying_security_id", "option_type", "depth_itm", "option_security_id", "exchange_segment",
    "trading_symbol", "strike", "expiry_ts", "lot_size", "buy_qty", "buy_value", "sell_qty", "sell_value",
    "open_units", "charges_est", "realized_rupees", "fills", "created_at", "updated_at",
)
OPTION_UPDATABLE = frozenset(OPTION_COLUMNS) - {"position_id", "underlying_security_id", "option_type", "depth_itm",
                                                "lot_size", "created_at"}


def _json_list(v):
    if isinstance(v, (bytes, str)):
        return json.loads(v)
    return list(v or [])


def lock_option(cursor, position_id, table=OPTION_TABLE):
    """The option row of one index position, row-locked (None if there is none)."""
    cursor.execute(f"SELECT {', '.join(OPTION_COLUMNS)} FROM {table} WHERE position_id = %s FOR UPDATE",
                   [int(position_id)])
    rows = _rows(cursor)
    if not rows:
        return None
    row = rows[0]
    row["fills"] = _json_list(row["fills"])
    return row


def day_closed_options(cursor, session_start, table=OPTION_TABLE, positions=POSITION_TABLE):
    """{net, closed}: the session's paper options with nothing open - realised rupees minus estimated charges - read inside
    the step's own transaction, so the step just written is counted (2026-12-21: the phone message's "Day so far")."""
    cursor.execute(f"SELECT o.realized_rupees, o.charges_est FROM {table} o JOIN {positions} p ON p.position_id = o.position_id "
                   f"WHERE p.session_start = %s AND o.open_units = 0", [int(session_start)])
    rows = _rows(cursor)
    return {"net": sum(decimal.Decimal(str(r["realized_rupees"])) - decimal.Decimal(str(r["charges_est"])) for r in rows),
            "closed": len(rows)}


def _values(fields):
    return [json.dumps(fields[c], default=str) if c == "fills" else fields[c] for c in fields]


def insert_option(cursor, fields, table=OPTION_TABLE):
    missing = [c for c in OPTION_COLUMNS if c not in fields]
    if missing:
        raise RuntimeError(f"option insert is missing {missing}")
    ordered = {c: fields[c] for c in OPTION_COLUMNS}
    cursor.execute(
        f"INSERT INTO {table} ({', '.join(OPTION_COLUMNS)}) VALUES "
        f"({', '.join('%s::jsonb' if c == 'fills' else '%s' for c in OPTION_COLUMNS)})", _values(ordered))
    if cursor.rowcount != 1:
        raise RuntimeError(f"option insert for position {fields['position_id']} affected {cursor.rowcount} rows")


def update_option(cursor, position_id, fields, table=OPTION_TABLE):
    bad = sorted(set(fields) - OPTION_UPDATABLE)
    if bad:
        raise RuntimeError(f"option update tries to set {bad} - not updatable")
    cols = sorted(fields)
    ordered = {c: fields[c] for c in cols}
    cursor.execute(
        f"UPDATE {table} SET {', '.join(f'{c} = %s::jsonb' if c == 'fills' else f'{c} = %s' for c in cols)} "
        f"WHERE position_id = %s", _values(ordered) + [int(position_id)])
    if cursor.rowcount != 1:
        raise RuntimeError(f"option update of position {position_id} affected {cursor.rowcount} rows, expected 1")


# ---- the real orders (2026-12-29): algo.order_master, one row per Dhan order, stored BEFORE it is sent --------------
ORDER_COLUMNS = (
    "mode", "correlation_id", "position_id", "playbook", "kind", "session_start", "entry_ts", "position_type", "candle_ts",
    "attempt", "side", "option_security_id", "exchange_segment", "trading_symbol", "product_type", "order_type", "validity",
    "quantity", "limit_price", "last_price", "bid", "ask", "request", "detail", "status", "lease_until", "created_at",
    "updated_at",
)
ORDER_JSON = ("request", "detail")
ORDER_RESULTS = ("broker_order_id", "filled_qty", "avg_price", "error", "sent_at", "filled_at", "done_at")
ORDER_UPDATABLE = frozenset(ORDER_RESULTS + ("position_id", "status", "limit_price", "lease_until", "updated_at"))


def insert_order(cursor, fields, table=ORDER_TABLE):
    """One order row -> its order_id. A second BUY of the trade, or a second unfinished SALE, breaks a unique index and
    RAISES: that is what makes a double order impossible, whatever the code above does."""
    if sorted(fields) != sorted(ORDER_COLUMNS):
        raise RuntimeError(f"order insert has the wrong columns: {sorted(set(fields) ^ set(ORDER_COLUMNS))}")
    cursor.execute(
        f"INSERT INTO {table} ({', '.join(ORDER_COLUMNS)}) VALUES "
        f"({', '.join('%s::jsonb' if c in ORDER_JSON else '%s' for c in ORDER_COLUMNS)}) RETURNING order_id",
        [json.dumps(fields[c]) if c in ORDER_JSON else fields[c] for c in ORDER_COLUMNS])
    fields.update(dict.fromkeys(ORDER_RESULTS))
    return int(cursor.fetchall()[0][0])


def lock_trade(cursor, playbook, entry_ts, position_type):
    """One run at a time decides whether a trade is bought or given up: held until this transaction ends."""
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 0))", [f"{playbook}|{int(entry_ts)}|{position_type}"])


def update_order(cursor, order_id, fields, table=ORDER_TABLE):
    bad = sorted(set(fields) - ORDER_UPDATABLE)
    if bad:
        raise RuntimeError(f"order update tries to set {bad} - not updatable")
    cols = sorted(fields)
    cursor.execute(f"UPDATE {table} SET {', '.join(f'{c} = %s' for c in cols)} WHERE order_id = %s",
                   [fields[c] for c in cols] + [int(order_id)])
    if cursor.rowcount != 1:
        raise RuntimeError(f"update of order {order_id} affected {cursor.rowcount} rows, expected 1")


def take_order(cursor, order_id, now, lease_until, table=ORDER_TABLE):
    """Take over an unfinished order whose last run is over. False when another run still works it."""
    cursor.execute(f"UPDATE {table} SET lease_until = %s, updated_at = %s WHERE order_id = %s AND done_at IS NULL "
                   f"AND lease_until <= %s", [int(lease_until), int(now), int(order_id), int(now)])
    return cursor.rowcount == 1


def live_orders(cursor, playbook, entry_ts, position_type, table=ORDER_TABLE):
    """Every real order of one trade, oldest first."""
    cursor.execute(f"SELECT order_id, {', '.join(ORDER_COLUMNS + ORDER_RESULTS)} FROM {table} WHERE playbook = %s "
                   f"AND entry_ts = %s AND position_type = %s ORDER BY order_id", [playbook, int(entry_ts), position_type])
    rows = _rows(cursor)
    for r in rows:
        for c in ORDER_JSON:
            r[c] = json.loads(r[c]) if isinstance(r[c], (bytes, str)) else r[c]
    return rows
