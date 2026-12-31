"""
Order Manager - AWS Lambda function

THE ONE COMMON ORDER MANAGER (Amar 2026-11-22: "common order manager like what we have
in algo_trading app just dont save order directly save the position in position
master"; "Its own Lambda"). The playbooks decide; every step they take - an entry, T1,
an exit, a re-entry, a stop move, a time exit - is handed here as ONE SIGNAL PER
SYNCHRONOUS CALL, and this function carries it out:

  * PAPER: no order is saved and none is placed. The step updates the one position row
    in algo.position_master, and its message goes to Telegram.
  * LIVE (one playbook, LIVE_PLAYBOOK, since 2026-12-29): the same entry point places the
    Dhan order. Only then is an order record kept - as trading-algo's OrderManager does.

It is the ONLY writer of algo.position_master and the only sender of trade messages,
so a message always equals the record.

ONE TRANSACTION PER CALL (paper): lock the row (SELECT ... FOR UPDATE) -> decide (positions.py,
pure) -> INSERT or UPDATE -> send the message (if the step was applied) -> mark it ->
COMMIT. A refused send raises and rolls back, so the caller's retry applies and sends
it again; a repeated step is a `duplicate` (nothing changes, nothing is sent). The
only duplicate message left is a send that succeeded followed by a commit that failed.

dry_run: true runs everything, statements included, then ROLLS BACK and sends nothing
- the deploy smoke.

FAIL LOUDLY. Anything inconsistent raises, so Lambda records an error, the caller's
synchronous invoke sees FunctionError and raises too, and error-notifier reports both.
Never a {"statusCode": 500} shape.

P1 (2026-11-22): built and deployed, CALLED BY NOTHING. The playbooks start calling it
in P2a (record only - their own messages unchanged), the risk manager in P2b.

PAPER TRADING ON THE OPTION (Amar 2026-11-28, build plan approved; OPTION_PAPER, off by
default). With it on, every APPLIED index step that changes quantity also buys / sells the
paper option 1 strike in the money (option.py) at Dhan's LIVE price - an option-chain read
on a buy, a quote on a sell (dhan.py, data APIs only: no order, no static IP) - and writes
algo.option_paper_position in the SAME transaction, before the message. A Dhan failure
raises and rolls the whole step back (the caller's retry runs it again). The trade message
gets one extra option line. The index record and the contract with the callers are
unchanged. A STOP MOVE changes no quantity: its one quote (2026-12-24) is only for the open
P&L in its message, and a failed read leaves that figure out.

REAL ORDERS (Amar 2026-12-29: "no shadow mode make 5 ema live"; LIVE_PLAYBOOK, empty = all paper). With the 5 EMA named
there, its new trades are real Dhan orders and have no paper trade beside them: live.py carries the step out, dhan-order-sender
sends it through the order server, and algo.position_master (trade_mode LIVE), algo.option_paper_position (Dhan's own price)
and algo.order_master hold the record. A real step is NOT one transaction: the order is stored before it is sent, and what
Dhan did is stored before the message goes out - see live.py. A dry run never sends one.

Modules:
    positions.py  the state machine (pure)
    live.py       one real step: the order, its fill, the record (2026-12-29)
    order.py      a real order as data: the id, the price, the row (pure)
    broker.py     Dhan's side of it: dhan-order-sender for the orders, direct reads for orders and positions
    option.py     the paper option: the contract, the expiry, the arithmetic, the line (pure)
    db.py         the row lock, the lot size, the insert / update (+ the option row, the real orders)
    dhan.py       Dhan data reads: expiry list, option chain, quote
    params.py     the Dhan token and client id (auth-dhan-broker's /algo/dhan/token)
    phone.py      the phone message of every step (pure, 2026-12-21)
    notify.py     Telegram
    config.py     the contract version, the table, the switches

A NAMED CONTRACT (Amar 2026-12-29, the expiry-day gamma blast; config.NAMED_CONTRACT_PLAYBOOKS): that playbook's opening
signal names the option to buy (the ATM contract expiring today), so no expiry list and no chain is read - one live quote
prices it. Its stop is an OPTION price, kept in the buy's own fill (`stop`). It is paper only (config.LIVE_ALLOWED does not
name it). Every other playbook: unchanged.
"""

import datetime
import logging
import time

from neon_access import connect, ist_datetime, read_neon_connection_string

import db
import live
import option as opt
import phone
import positions as pos
from config import (CONTRACT_VERSION, LIVE_ALLOWED, LIVE_PLAYBOOK, OPTION_DEPTH_ITM, OPTION_PAPER, OPTION_PAPER_FROM,
                    OPTION_SEGMENT, RUN_MARGIN_SECONDS, STRIKE_STEP, TELEGRAM_ENABLED)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
_EXPIRIES = {}      # (underlying security_id, session date) -> Dhan's expiry list, kept in the warm environment


def make_dhan():
    """A Dhan data client on auth-dhan-broker's token (read from SSM only when an option step needs it)."""
    from dhan import DhanClient
    from params import read_client_id, read_token_record
    record = read_token_record()
    return DhanClient(record["access_token"], read_client_id(record))


QUANTITY_KINDS = opt.OPENING + ("T1",) + opt.CLOSING


def option_plan(sig, row, opt_row, lot_size, dhan):
    """What the option does on this step, read from Dhan and written nowhere: {side, units, contract, option_type, price,
    chain} or None (nothing to do). `price` is the live one; `chain` the option chain of a buy, None on a sale."""
    act = opt.action(sig, opt_row, lot_size)
    if act is None:
        return None
    pid = row["position_id"] if row else None
    side, units = act
    inst = sig["instrument"]
    chain = None
    if side == opt.BUY:
        if opt_row is not None and int(opt_row["open_units"]) != 0:
            raise RuntimeError(f"a {sig['kind']} buys the option of position {pid} while {opt_row['open_units']} units are still open")
        typ, named = opt.option_type(sig["direction"]), sig.get("option")
        if named is not None:
            contract = {k: named[k] for k in ("option_security_id", "exchange_segment", "strike", "trading_symbol", "expiry_ts")}
            contract["option_security_id"] = str(contract["option_security_id"])
            px = dhan.last_prices(contract["exchange_segment"], [contract["option_security_id"]])[contract["option_security_id"]]
        else:
            day = datetime.datetime.fromtimestamp(int(sig["session_start"]), IST).date()
            key = (str(inst["security_id"]), day)
            if key not in _EXPIRIES:
                _EXPIRIES[key] = dhan.expiry_list(inst["security_id"], inst["exchange_segment"])
            expiry = opt.pick_expiry(_EXPIRIES[key], day)
            strike = opt.strike_for(sig["price"], sig["direction"], OPTION_DEPTH_ITM, STRIKE_STEP)
            chain = dhan.option_chain(inst["security_id"], inst["exchange_segment"], expiry.isoformat())
            sid, px = opt.find_leg(chain, strike, typ)
            contract = {"option_security_id": sid, "exchange_segment": OPTION_SEGMENT, "strike": strike,
                        "trading_symbol": opt.symbol(inst["trading_symbol"], expiry, strike, typ), "expiry_ts": opt.expiry_ts(expiry)}
    else:
        index_units = pos.balance(row)
        if sig["kind"] != "T1" and int(opt_row["open_units"]) != int(index_units):
            raise RuntimeError(f"position {pid}: the option holds {opt_row['open_units']} units, the index {index_units}")
        contract = {k: opt_row[k] for k in ("option_security_id", "exchange_segment", "strike", "trading_symbol", "expiry_ts")}
        contract["strike"] = float(contract["strike"])
        px = dhan.last_prices(contract["exchange_segment"], [contract["option_security_id"]])[str(contract["option_security_id"])]
        typ = opt_row["option_type"]
    return {"side": side, "units": units, "contract": contract, "option_type": typ, "price": px, "chain": chain}


def option_fill(sig, opt_row, p, lot_size, now, extra=None):
    """The option row after a fill of plan `p` at p["price"] (paper: the live price; real: Dhan's traded price, with the order
    number in `extra`): {"op": "insert" | "update", "fields", "line", "answer"}."""
    side, units, px, contract = p["side"], p["units"], p["price"], p["contract"]
    named = sig.get("option")
    if named is not None:       # its stop is an option price: kept with the buy
        extra = dict(extra or {}, **{k: named[k] for k in ("stop", "jump_from", "jump_to")})
    fills = list(opt_row["fills"]) if opt_row else []
    sale = opt.sale_rupees(fills, units, px) if side == opt.SELL else None
    fills.append({"kind": sig["kind"], "candle_ts": int(sig["candle_ts"]), "read_at": int(now), "side": side, "units": units,
                  "price": px, "charges": str(opt.charges(px, units, side)), **contract, **(extra or {})})
    fields = {**contract, **opt.totals(fills), "fills": fills, "updated_at": int(now)}
    if opt_row is None:
        fields.update(underlying_security_id=str(sig["instrument"]["security_id"]), option_type=p["option_type"],
                      depth_itm=OPTION_DEPTH_ITM if named is None else 0, lot_size=int(lot_size), created_at=int(now))
    answer = {"side": side, "units": units, "price": px, "symbol": contract["trading_symbol"],
              "sale_rupees": float(sale) if sale is not None else None, "open_units": fields["open_units"]}
    return {"op": "insert" if opt_row is None else "update", "fields": fields,
            "line": opt.line(side, contract["trading_symbol"], units, px, sale), "answer": answer}


def option_step(cursor, sig, row, lot_size, now, dhan):
    """
    The paper option's side of an APPLIED index step (Amar 2026-11-28): reads Dhan, writes nothing.
    Returns option_fill()'s answer or None (nothing for the option to do).
    RAISES on anything inconsistent or on any Dhan failure - the caller rolls the whole step back (O4: retry).
    """
    pid = row["position_id"] if row else None
    opt_row = db.lock_option(cursor, pid) if pid is not None else None
    if row is not None and opt_row is None:
        if int(row["entry_ts"]) < OPTION_PAPER_FROM:
            logger.info("position %s was entered before OPTION_PAPER_FROM (%s) - it has no option to follow", pid, OPTION_PAPER_FROM)
            return None
        raise RuntimeError(f"position {pid} has no option row although it was entered after the cut-over - its option entry was lost")
    p = option_plan(sig, row, opt_row, lot_size, dhan)
    return None if p is None else option_fill(sig, opt_row, p, lot_size, now)


def stop_move_money(cursor, pid, dhan_factory):
    """The rupees of a STOP MOVE's message (Amar 2026-12-24): {booked, open}, before charges. `open` needs one live quote,
    for the message only: when it cannot be read the figure is left out (WARNING, no alert) and the step goes on. One
    retry, not the usual three, so a slow Dhan cannot use up the function's time and lose the stop move itself."""
    row = db.lock_option(cursor, pid)
    if row is None or int(row["open_units"]) == 0:
        return None
    fills, sid = row["fills"], str(row["option_security_id"])
    money = {"booked": opt.booked_rupees(fills), "open": None}
    try:
        px = dhan_factory().last_prices(row["exchange_segment"], [sid], retries=1)[sid]
        money["open"] = opt.sale_rupees(fills, int(row["open_units"]), px)
    except Exception as exc:  # noqa: BLE001 - only a figure of the message
        logger.warning("SL MOVED message of position %s goes without the open P&L: %s", pid, exc)
    return money


def phone_message(cursor, sig, row, d, o, pid, option_paper, fallback, dhan_factory):
    """The step's phone message (phone.py), or None = not sent. If phone.py fails, the playbook's own text (`fallback`)
    goes instead, logged at ERROR - a format problem never stops or undoes the step."""
    try:
        after = pos.after(row, d)
        trade = day = money = None
        if option_paper and sig["kind"] == pos.STOP_MOVE:
            money = stop_move_money(cursor, pid, dhan_factory)
        if option_paper and sig["kind"] in phone.EXITS:
            now_opt = o["fields"] if o is not None else (db.lock_option(cursor, pid) if pid is not None else None)
            if now_opt is not None and int(now_opt["open_units"]) == 0 and now_opt["fills"]:
                buys = [f for f in now_opt["fills"] if f["side"] == opt.BUY]
                sells = [f for f in now_opt["fills"] if f["side"] == opt.SELL]
                trade = {"net": opt.D(now_opt["realized_rupees"]) - opt.D(now_opt["charges_est"]), "bought": buys[-1]["price"],
                         "sold": sells[-1]["price"], "symbol": now_opt["trading_symbol"], "entries": len(buys)}
            day = db.day_closed_options(cursor, sig["session_start"])
        return phone.build(sig, row, after, o["answer"] if o is not None else None, trade, day, money)
    except Exception:  # noqa: BLE001 - reported at ERROR (error-notifier), the old text still goes
        logger.error("the phone format failed for %s %s - the playbook's own text is sent instead", sig["playbook"],
                     sig["kind"], exc_info=True)
        return fallback


def is_live(cursor, sig, row, live_playbook):
    """Is this step a REAL one? A stored position says so itself (the switch does not matter any more); a new trade when
    LIVE_PLAYBOOK names its playbook, or when an earlier run already stored a real order for it - then also a REJECTED (see
    settle_the_buy)."""
    if row is not None:
        return row.get("trade_mode") == "LIVE"
    if sig["kind"] not in pos.OPENING or sig["playbook"] not in LIVE_ALLOWED:
        return False
    return (sig["kind"] == pos.ENTRY and sig["playbook"] == live_playbook) or bool(db.live_orders(cursor, sig["playbook"], sig["entry_ts"], pos.position_type(sig)))


def settle_the_buy(sig):
    """A REJECTED for a trade that already has a real buy order (2026-12-31). The 5 EMA reads the advance / decline count again when
    Lambda runs a failed tick a second time, and it may say no now, after the first run's order went out. The order decides, not
    the second look: the step is that ENTRY, and live.py finds out what became of its order. It never places a second one."""
    if sig["kind"] != pos.REJECTED:
        return sig
    pos.validate(dict(sig, kind=pos.ENTRY))         # a refusal must carry the price and the lots of the trade it refuses
    logger.warning("%s, entry %s: refused now (%s), but an earlier run already placed its buy - that order is settled instead",
                   sig["playbook"], sig["entry_ts"], sig["refused_reason"])
    return {k: v for k, v in dict(sig, kind=pos.ENTRY).items() if k != "refused_reason"}


def make_broker():
    from broker import Broker
    from params import read_client_id, read_token_record
    record = read_token_record()
    return Broker(record["access_token"], read_client_id(record))


def run_live(conn, sig, row, send, dhan_factory, broker_factory, deadline, **clocks):
    """One real step (live.py). Its phone message is phone.py's, as on paper."""
    def message(cursor, s, before, d, f, pid):
        return phone_message(cursor, s, before, d, f, pid, True, f"REAL TRADE\n{sig.get('message') or sig['kind']}", dhan_factory)

    def answer(s, before, d, pid, f, sent, lot_from):
        return dict(result_of(s, before, d, pid, sent, False, lot_from), option=f["answer"] if f else None, live=True)

    return live.Trade(conn, sig, send, dhan_factory, broker_factory, deadline, option_plan, option_fill, message, answer,
                      **clocks).run(row)


def result_of(sig, row, d, pid, sent, dry_run, lot_from):
    """The answer to the caller."""
    state = pos.after(row, d)
    bal = pos.balance(state) if state.get("position_type") else 0
    lot = int(state["lot_size"]) if state.get("lot_size") else None
    return db.plain({
        "result": d.result, "kind": sig["kind"], "why": d.why, "position_id": pid, "status": state.get("status"),
        "balance_units": bal, "lots_open": (bal / lot) if lot else None, "lot_size": lot, "lot_size_from": lot_from,
        "realized_profit": state.get("realized_profit"), "sent": sent, "dry_run": dry_run,
    })


def read_event(event):
    if not isinstance(event, dict):
        raise ValueError(f"expected the order-manager payload object, got {type(event).__name__}")
    version = event.get("contract_version")
    if version != CONTRACT_VERSION:
        raise ValueError(f"contract_version {version!r} but this function is written against v{CONTRACT_VERSION} - "
                         f"the caller's signal shape cannot be trusted. Keys present: {sorted(event)}")
    dry_run = event.get("dry_run", False)
    if not isinstance(dry_run, bool):
        raise ValueError(f"`dry_run` must be true or false, got {dry_run!r}")
    return pos.validate(event.get("signal")), dry_run


def apply(conn, sig, dry_run, now, send, telegram_enabled=TELEGRAM_ENABLED, option_paper=OPTION_PAPER,
          dhan_factory=make_dhan, live_playbook=LIVE_PLAYBOOK, broker_factory=make_broker, deadline=None):
    """One signal, one transaction. Returns the answer; raises on anything inconsistent. A step of a REAL trade goes to
    live.py instead - never in a dry run, which stays on paper and is rolled back."""
    if sig.get("option") is not None and not option_paper:
        raise RuntimeError(f"{sig['playbook']} trades an option by name, but OPTION_PAPER is off - nothing would be bought")
    dhan = None
    for attempt in (1, 2):
        cursor = conn.cursor()
        try:
            row = db.lock_position(cursor, pos.key(sig))
            if sig["kind"] == pos.SOLD_OUTSIDE and (dry_run or row is None or row.get("trade_mode") != "LIVE"):
                raise RuntimeError(f"{sig['kind']} is for a stored real trade only, and has no dry run ({pos.key(sig)})")
            if not dry_run and is_live(cursor, sig, row, live_playbook):
                conn.rollback()         # the lock is not held while Dhan answers; live.py has its own guards
                return run_live(conn, settle_the_buy(sig), row, send, dhan_factory, broker_factory,
                                time.monotonic() + 40 if deadline is None else deadline)
            lot_size, lot_from = None, None
            if row is None and sig["kind"] in pos.OPENING:
                lot_size, lot_from = db.near_month_lot_size(cursor, sig["instrument"]["trading_symbol"], sig["session_start"])
            d = pos.decide(row, sig, lot_size, now)
            pid = row["position_id"] if row else None
            # THE PAPER OPTION (2026-11-28): decided on the same row, priced from Dhan BEFORE anything is written, so a
            # Dhan failure rolls the whole step back and the caller's retry runs it again (O4).
            o = None
            if option_paper and d.result == pos.APPLIED and sig["kind"] in QUANTITY_KINDS:
                dhan = dhan or dhan_factory()
                o = option_step(cursor, sig, row, d.fields.get("lot_size") if row is None else row["lot_size"], now, dhan)
            if d.op == "insert":
                pid = db.insert_position(cursor, d.fields)
                if pid is None:
                    # A concurrent run inserted the same position between our lock and our insert. Start over on
                    # the stored row - it is now a duplicate. Twice in a row means something else is wrong.
                    conn.rollback()
                    if attempt == 2:
                        raise RuntimeError(f"the insert of {pos.key(sig)} conflicted twice")
                    logger.info("insert conflicted with a concurrent run - deciding again on the stored row")
                    continue
            elif d.op == "update":
                db.update_position(cursor, pid, d.fields)
            if o is not None:
                if o["op"] == "insert":
                    db.insert_option(cursor, dict(o["fields"], position_id=pid))
                else:
                    db.update_option(cursor, pid, {k: v for k, v in o["fields"].items() if k in db.OPTION_UPDATABLE})
            text = sig.get("message")
            conf = sig.get("confidence")
            if text is not None and conf is not None:
                # the risk manager's confidence score (2026-12-01; VWAP 2026-12-09) - one line on the opening message.
                # The trend playbook's lots follow it (its own text says how many); the sweep's do not.
                vw = f", vwap {conf['vwap']} with the side" if conf.get("vwap") is not None else ""
                text = (f"{text}\nconfidence {conf['score']:+d} (structure {conf['structure']}, "
                        f"levels {conf['levels']} broken{vw})")
            if text is not None and o is not None:
                text = f"{text}\n{o['line']}"
            sent = False
            if d.send and d.result in (pos.APPLIED, pos.REJECTED_STORED):
                # 2026-12-21: the message is phone.py's; `text` (the playbook's own words) is only its fallback
                text = phone_message(cursor, sig, row, d, o, pid, option_paper, text, dhan_factory)
                if text is None:
                    logger.info("%s %s: no phone message for this step (phone.py)", sig["playbook"], sig["kind"])
                elif dry_run:
                    logger.info("DRY RUN - would send: %s", text.replace("\n", " | "))
                elif telegram_enabled:
                    send(text)
                    db.mark_sent(cursor, pid, now)
                    sent = True
                else:
                    logger.info("WOULD SEND (telegram off): %s", text.replace("\n", " | "))
            if dry_run:
                conn.rollback()
            else:
                conn.commit()
            out = result_of(sig, row, d, pid, sent, dry_run, lot_from)
            if option_paper:            # off = the answer exactly as before
                out["option"] = o["answer"] if o else None
            return out
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
    raise RuntimeError("unreachable")


# ONE CONNECTION KEPT ACROSS WARM INVOCATIONS (P2b, Amar 2026-11-23). A fresh connection is a TLS handshake
# from Mumbai to Neon in Singapore - ~1.4 s of the ~1.5 s a warm call took at the P1 deploy - and from P2b this
# function SENDS the trade messages, so that delay reached the phone. The connection lives in the execution
# environment; each call first checks it with SELECT 1 (and ends that read) and reconnects if Neon dropped it
# (autosuspend, a network blip). A call that fails drops the connection, so the next one starts clean.
_CONN = {"conn": None}


def connection(connector=None):
    """(conn, reused). `connector` is for tests; Lambda uses neon_access.connect."""
    c = _CONN["conn"]
    if c is not None:
        try:
            cur = c.cursor()
            cur.execute("SELECT 1")
            cur.fetchall()
            c.rollback()
            return c, True
        except Exception:  # noqa: BLE001 - a dead connection is replaced, never trusted
            drop()
    c = (connector or (lambda: connect(read_neon_connection_string())))()
    _CONN["conn"] = c
    return c, False


def drop():
    c, _CONN["conn"] = _CONN["conn"], None
    if c is not None:
        try:
            c.close()
        except Exception:  # noqa: BLE001
            pass


def lambda_handler(event, context):
    started = time.monotonic()
    left = getattr(context, "get_remaining_time_in_millis", None)
    deadline = started + (left() / 1000 if left else 40) - RUN_MARGIN_SECONDS
    sig, dry_run = read_event(event)
    conn, reused = connection()
    try:
        from notify import send_telegram
        out = apply(conn, sig, dry_run, int(time.time()), send_telegram, deadline=deadline)
    except Exception:
        drop()   # the connection's state is unknown after a failure - the next call reconnects
        raise
    o = out.get("option")
    logger.info("%s %s %s %s entry %s, candle %s: %s - %s (position %s, %s, %s units open)%s%s in %.2fs (%s connection)",
                sig["playbook"], sig["kind"], sig["direction"], sig["instrument"]["trading_symbol"],
                ist_datetime(sig["entry_ts"]).strftime("%Y-%m-%d %H:%M"), ist_datetime(sig["candle_ts"]).strftime("%H:%M"),
                out["result"], out["why"], out["position_id"], out["status"], out["balance_units"],
                f"; option {o['side']} {o['symbol']} x{o['units']} @ {o['price']:.2f} ({o['open_units']} open)" if o else "",
                " DRY RUN, rolled back" if dry_run else " REAL ORDER" if out.get("live") else "", time.monotonic() - started, "reused" if reused else "new")
    return out
