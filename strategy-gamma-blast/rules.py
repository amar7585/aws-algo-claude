"""
The expiry-day gamma blast rule - PURE (Amar 2026-12-29). Option prices only: Nifty is read for one thing, which strike is
the ATM. No chart, candle, level or VWAP is used.

    buy     the ATM call or put whose price is 20% or more above its price one minute earlier. ATM = the 50-point strike
            nearest to Nifty ONE MINUTE EARLIER, so the strike is fixed before the jump. Both sides are watched; if both
            jumped, the bigger jump. First check that can buy 14:01, last 14:59
    stop    sell when a check finds the price below the price the jump began from
    time    sell at 15:15
    again   one trade at a time; after a sale the next jump counts from the 2nd check on (config.CHECKS_AFTER_EXIT)
"""

import datetime
import decimal

from config import (BAND, CHECKS_AFTER_EXIT, JUMP_PCT, MAX_LATE_SECONDS, NO_ENTRY_FROM, STRIKE_STEP, TIME_EXIT, WINDOW_START)

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
STOP, TIME = "STOP", "TIME EXIT"
CALL, PUT = "CE", "PE"


def D(x):
    return decimal.Decimal(str(x))


def at(ts):
    """The IST time of day of a check."""
    return datetime.datetime.fromtimestamp(int(ts), IST).time()


def next_mark(now):
    """The next full minute: a run started at any second of 14:09 reads at 14:10:00."""
    return (int(now) // 60 + 1) * 60


def atm(nifty):
    return int(round(float(nifty) / STRIKE_STEP) * STRIKE_STEP)


def band(nifty):
    """The strikes to read around the ATM."""
    k = atm(nifty)
    return [k + STRIKE_STEP * j for j in range(-BAND, BAND + 1)]


def may_enter(mark, last_exit):
    """(True, "") when this check may look for a jump, else (False, why). `last_exit` = the check of the last sale."""
    t = at(mark)
    if t >= NO_ENTRY_FROM:
        return False, "no buy after 15:00"
    if at(mark - 60) < WINDOW_START:
        return False, "the first jump is measured from 14:00"
    if last_exit is not None and mark < int(last_exit) + 60 * CHECKS_AFTER_EXIT:
        return False, "just sold - the next jump counts from the 2nd check"
    return True, ""


def jump(before, now):
    """
    The jump to buy, or (None, why). `before` / `now` = {"ts", "read_at", "nifty", "prices": {(strike, "CE" | "PE"): price}},
    one minute apart. A missing, late or non-consecutive reading gives no jump: a missed trade is fine, a wrong one is not.
    """
    if before is None:
        return None, "no prices stored for the minute before"
    if now["ts"] - before["ts"] != 60:
        return None, "the two readings are not one minute apart"
    for r in (before, now):
        if r["read_at"] - r["ts"] > MAX_LATE_SECONDS:
            return None, f"the {at(r['ts']):%H:%M} prices were read {r['read_at'] - r['ts']} s late"
    k = atm(before["nifty"])
    found, seen = [], []
    for side in (CALL, PUT):
        a, b = before["prices"].get((k, side)), now["prices"].get((k, side))
        if not a or not b:
            seen.append(f"{k} {side} has no price")
            continue
        move = (D(b) / D(a) - 1) * 100
        seen.append(f"{k} {side} {a} -> {b} ({move:+.0f}%)")
        if D(b) * 100 >= D(a) * (100 + JUMP_PCT):       # exact: 5.00 -> 6.00 is 20%
            found.append((move, {"strike": k, "option_type": side, "from": a, "to": b}))
    if not found:
        return None, ", ".join(seen)
    return max(found, key=lambda f: f[0])[1], ", ".join(seen)


def own_exit(mark, price, stop):
    """This playbook's own sale: the stop, then 15:15. None = keep holding."""
    if price is not None and stop is not None and at(mark) <= TIME_EXIT and D(price) < D(stop):
        return STOP
    return TIME if at(mark) >= TIME_EXIT else None
