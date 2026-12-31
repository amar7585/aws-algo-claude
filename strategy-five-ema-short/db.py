"""Two reads: the closed 5-min candles before today, to warm the EMA up, and the Nifty 50 roster. Project "AI Trader APP"
(nameless-mountain-15353651), database Algo, through the neon-access layer. Writes nothing."""

TABLE = "algo.candle_5min"
ROSTER_TABLE = "algo.index_constituents"


def candles_before(conn, instrument, before_ts, interval_seconds, limit):
    """The newest `limit` candles closed by `before_ts` (IST midnight of the session), oldest first."""
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT candle_ts, open, high, low, close, volume FROM {TABLE} "
        f"WHERE security_id = %s AND instrument_type = %s AND candle_ts + %s <= %s ORDER BY candle_ts DESC LIMIT %s",
        (str(instrument["security_id"]), str(instrument["instrument_type"]), int(interval_seconds), int(before_ts), int(limit)))
    rows = cursor.fetchall()
    if len(rows) < limit:
        raise RuntimeError(f"{TABLE} holds {len(rows)} candles before {before_ts}, {limit} are needed to warm the 5 EMA up")
    return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]), "low": float(r[3]), "close": float(r[4])}
            for r in reversed(rows)]


def roster(conn, index_name, size):
    """[(exchange_segment, security_id)] of the index. Fewer than `size` rows RAISES: a count over half an index is not a count."""
    cursor = conn.cursor()
    cursor.execute(f"SELECT DISTINCT exchange_segment, security_id FROM {ROSTER_TABLE} WHERE index_name = %s", (index_name,))
    rows = [(str(r[0]), str(r[1])) for r in cursor.fetchall()]
    if len(rows) < size:
        raise RuntimeError(f"{ROSTER_TABLE} holds {len(rows)} stocks of {index_name}, {size} are needed")
    return rows
