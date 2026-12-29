"""
Strategy: expiry-day gamma blast - AWS Lambda function (Amar 2026-12-29; paper)

On the day an option contract expires, between 14:00 and 15:15, buy the ATM call or put of THAT contract when its price
jumps 20% in one minute (rules.py). Option prices only.

TRIGGER. Its own EventBridge schedules, once a minute, 13:59 to 15:19 IST, Monday to Friday - not the 5-minute chain. Each
run waits for the next full minute, reads the prices once, acts and ends:

    this --(may I buy? / must I get out?)--> risk-manager      every limit is there, for every playbook together
    this --(buy / sell)--------------------> order-manager     the one writer of the trades and sender of the messages

A run that fails is followed by the next minute's run; nothing is kept in memory that the next run needs (the prices are in
algo.option_1m, the trade is order-manager's record). The runs after 15:15 only repeat a sale that failed.

IF SOMETHING FAILS
  * no answer from the risk manager: no buy; an open trade still follows its own stop and is sold at 15:15
  * a minute's prices missing or read late: no buy on that check
  * a sale already made by someone else (the kill switch of the 5-minute run): nothing is sold twice
Every failure still RAISES at the end of the run, after what could be done was done, so error-notifier reports it.
"""

import logging
import time

from neon_access import connect, ist_datetime, ist_midnight_epoch, read_neon_connection_string

import calls
import db
import record
import rules
from config import MAX_BUY_DELAY_SECONDS, MODE, TIME_EXIT

logger = logging.getLogger()
logger.setLevel(logging.INFO)
_WARM = {"normal_day": None, "contracts": None}      # only saves repeated reads: {session} / {expiry: (legs, nifty)}


def make_dhan():
    from dhan import DhanClient
    from params import read_client_id, read_token_record
    r = read_token_record()
    return DhanClient(r["access_token"], read_client_id(r))


class Tools:
    """What a run uses of the outside world (the tests replace it)."""
    connect = staticmethod(lambda: connect(read_neon_connection_string()))
    dhan = staticmethod(make_dhan)
    ask = staticmethod(calls.ask)
    send = staticmethod(calls.send)
    now = staticmethod(time.time)
    sleep = staticmethod(time.sleep)


def contracts(client, expiry_ts):
    """The expiry's contract ids, read from the option chain once per warm environment."""
    if (_WARM["contracts"] or {}).get("expiry") != expiry_ts:
        legs, nifty = client.contracts(ist_datetime(expiry_ts).date().isoformat())
        _WARM["contracts"] = {"expiry": expiry_ts, "legs": legs, "nifty": nifty}
    return _WARM["contracts"]["legs"], _WARM["contracts"]["nifty"]


def sell(t, conn, row, kind, mark, nifty):
    try:
        a = t.send(record.closing(row, kind, mark, nifty))
    except Exception:
        again = next(r for r in db.trades(conn, row["session_start"]) if r["position_id"] == row["position_id"])
        if again["status"] == "OPEN":
            raise
        logger.info("%s was already sold (%s) - nothing to do", row["trading_symbol"], again["exit_reason"])
        return "already sold"
    logger.info("%s: %s sold, order-manager says %s", kind, row["trading_symbol"], a["result"])
    return a["result"]


def follow(t, conn, row, now, mark, session, nifty, problems):
    """One open trade: its stop, 15:15, then the risk manager. Its own exits never wait for anyone's answer."""
    try:
        price = now["by_id"].get(str(row["option_security_id"])) if now else None
        buy = next((f for f in row["fills"] if f.get("side") == "BUY"), {})
        stop = buy.get("stop")
        if price is None or stop is None:
            problems.append(f"the stop of {row['trading_symbol']} could not be checked at {record.clock(mark)} (price {price}, stop {stop})")
        kind = rules.own_exit(mark, price, stop)
        if kind is None:
            a = t.ask("holding", session, mark, nifty)
            kind = a["force"]
            if kind is None:
                return f"holding {row['trading_symbol']}, price {price}, stop {stop}"
        return f"{kind}: {sell(t, conn, row, kind, mark, nifty)}"
    except Exception as exc:  # noqa: BLE001 - raised at the end of the run; the next minute tries again
        problems.append(f"{row['trading_symbol']}: {exc}")
        return "failed"


def look(t, conn, rows, now, mark, session, expiry_ts, legs, mode):
    """No open trade: is there a jump to buy?"""
    exits = [int(r["closed_ts"]) for r in rows if r["closed_ts"] is not None]
    ok, why = rules.may_enter(mark, max(exits) if exits else None)
    if not ok:
        return why
    j, seen = rules.jump(db.reading(conn, mark - 60), now)
    if j is None:
        return f"no jump: {seen}"
    leg = legs[(j["strike"], j["option_type"])]
    if mode == "rehearse":
        return f"REHEARSAL - would buy: {seen}"
    a = t.ask("entry", session, mark, now["nifty"])
    late = t.now() - mark
    if a["allow"] and late > MAX_BUY_DELAY_SECONDS:
        raise RuntimeError(f"the jump ({seen}) was not bought: {late:.0f} s had passed when the risk manager answered")
    if not a["allow"] and a["force"] == "KILL SWITCH EXIT":
        return f"jump not bought, the kill switch is on: {seen}"
    sig = record.opening(j, leg, expiry_ts, session, mark, now["nifty"], None if a["allow"] else a["why"])
    return f"{sig['kind']} {sig['option']['trading_symbol']}: {t.send(sig)['result']} | {seen}" + ("" if a["allow"] else f" | {a['why']}")


def run(mark, t=Tools, mode=MODE):
    session = ist_midnight_epoch(ist_datetime(mark).date())
    if mode == "off" or _WARM["normal_day"] == session:
        return {"status": "off" if mode == "off" else "not an expiry day"}
    conn = t.connect()
    try:
        expiry_ts = db.near_expiry(conn, session)
        if expiry_ts != session and mode != "rehearse":
            _WARM["normal_day"] = session
            return {"status": "not an expiry day"}
        return minute(t, conn, mark, session, expiry_ts, mode)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


def minute(t, conn, mark, session, expiry_ts, mode):
    problems, legs, now = [], {}, None
    held = [r for r in db.trades(conn, session) if r["status"] == "OPEN"]
    if rules.at(mark) > TIME_EXIT and not held:
        return {"status": "day over"}
    # BEFORE the minute: which contracts to read.
    client = t.dhan()
    last = db.last_nifty(conn, session, mark)
    try:
        legs, chain_nifty = contracts(client, expiry_ts)
        want = {(k, s): legs[(k, s)] for k in rules.band(last or chain_nifty) for s in (rules.CALL, rules.PUT) if (k, s) in legs}
    except Exception as exc:  # noqa: BLE001
        if not held:
            raise
        problems.append(f"the contracts could not be read: {exc}")      # an open trade is still followed by its own id
        want = {}
    conn.rollback()                                                     # no transaction stays open while waiting
    while t.now() < mark:
        t.sleep(max(0.01, mark - t.now()))
    # AT the minute: one request for all prices.
    try:
        ids = set(want.values()) | {str(r["option_security_id"]) for r in held}
        nifty, by_id = client.prices(ids)
        now = {"ts": mark, "read_at": int(t.now()), "nifty": nifty, "by_id": by_id,
               "prices": {k: by_id[i] for k, i in want.items() if i in by_id}}
    except Exception as exc:  # noqa: BLE001
        problems.append(f"no prices at {record.clock(mark)}: {exc}")
        nifty = last
    written = None
    if now is not None and want:
        try:
            written = db.save(conn, now, expiry_ts, want, int(t.now()))
        except Exception as exc:  # noqa: BLE001 - a trade must still be followed
            problems.append(f"the prices of {record.clock(mark)} were not stored: {exc}")
            conn.rollback()
    # The trades as they are NOW: the run of the minute before may have bought or sold while this one waited.
    rows = db.trades(conn, session)
    held = [r for r in rows if r["status"] == "OPEN"]
    if held:
        missing = {str(r["option_security_id"]) for r in held} - set((now or {}).get("by_id", {}))
        if now is not None and missing:                                 # bought by the run before, outside what was read
            try:
                now["by_id"].update(client.prices(missing)[1])
            except Exception as exc:  # noqa: BLE001
                problems.append(f"no price of the open trade: {exc}")
        did = [follow(t, conn, r, now, mark, session, nifty or r["open_avg"], problems) for r in held]
    elif now is None:
        did = ["no prices"]
    else:
        try:
            did = [look(t, conn, rows, now, mark, session, expiry_ts, legs, mode)]
        except Exception as exc:  # noqa: BLE001
            problems.append(str(exc))
            did = ["not bought"]
    out = {"status": "ran", "mode": mode, "minute": record.clock(mark), "nifty": nifty, "read_late": now["read_at"] - mark if now else None,
           "stored": written, "did": did}
    if problems:
        raise RuntimeError(f"{record.clock(mark)}: " + "; ".join(problems) + f" | {out}")
    return out


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    started = time.monotonic()
    out = run(rules.next_mark(time.time()))
    logger.info("%s in %.1fs", out, time.monotonic() - started)
    return out
