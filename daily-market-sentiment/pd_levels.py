"""
The previous day's high and low WITHOUT the closing auction (Amar, 2026-12-20).

    pre_auction_levels(bars) -> (high, low, problem)

WHY. Since 2026-08-03 NSE ends the cash session with a closing auction: the index
is frozen from 15:15 and its 15:25 candle jumps to the official close. Dhan's daily
candle includes that price, so on 23 of the 94 sessions to 2026-12-16 the printed
high or low was set in the auction (by up to 165 points). The futures, which trade
on through it, mostly never got there: on the 12 days with a gap above 25 points
they came within 10 points of the printed level once. A PDH nobody traded at is not
a level to trade against, so the levels are the extremes of the candles that START
BEFORE 15:15.

ONE DEFINITION, TWO FUNCTIONS. pattern-recorder/structure.py day_levels() applies
the same cut to the same candles. Change one and the other must change with it, or
the recorder's holds and the playbooks' levels disagree.

WHAT IT COVERS. Only PDH / PDL: algo.daily_market_sentiment.pd_high / pd_low and the
levels both briefs print. pd_close stays the official close, and candle_daily stays
as Dhan printed it.

Pure: no database, no clock, no I/O.
"""

BAR_SECONDS = 300
IST_OFFSET_SECONDS = 19800
DAY_SECONDS = 86400
SESSION_OPEN_MINUTE = 9 * 60 + 15
AUCTION_START_MINUTE = 15 * 60 + 15  # the index is frozen from here (2026-08-03)
FULL_SESSION_BARS = (AUCTION_START_MINUTE - SESSION_OPEN_MINUTE) * 60 // BAR_SECONDS  # 72


def ist_minute(ts):
    """Minutes since IST midnight."""
    return ((int(ts) + IST_OFFSET_SECONDS) % DAY_SECONDS) // 60


def is_weekend(ts):
    """1970-01-01 was a Thursday, so day 0 is weekday 3 (Monday = 0)."""
    return ((int(ts) + IST_OFFSET_SECONDS) // DAY_SECONDS + 3) % 7 >= 5


def pre_auction_levels(bars):
    """
    (high, low, None) from one session's stored 5-min index candles, oldest first -
    or (None, None, why) when they cannot be trusted, so the caller can fall back
    to the printed level and SAY so. A missing candle would otherwise give a high
    that is too low with nothing to show for it.

    A weekday must have all 72 candles from 09:15 to 15:10. A weekend session is a
    special one (Muhurat) with its own hours: its candles must only be unbroken,
    and when none of them starts before 15:15 there was no day session to separate
    from an auction, so all of them count.
    """
    if not bars:
        return None, None, "no 5-min candle is stored for that session"
    live = [b for b in bars if ist_minute(b["ts"]) < AUCTION_START_MINUTE]
    if is_weekend(bars[0]["ts"]):
        live = live or list(bars)
        broken = [b for a, b in zip(live, live[1:]) if b["ts"] - a["ts"] != BAR_SECONDS]
        if broken:
            return None, None, f"{len(broken)} gap(s) in the special session's 5-min candles"
    else:
        expected = {SESSION_OPEN_MINUTE + 5 * k for k in range(FULL_SESSION_BARS)}
        have = {ist_minute(b["ts"]) for b in live}
        if have != expected:
            return None, None, (f"{len(have & expected)} of the {FULL_SESSION_BARS} 5-min candles before "
                                f"15:15 are stored")
    return max(b["high"] for b in live), min(b["low"] for b in live), None
