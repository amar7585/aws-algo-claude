"""
One REAL trade step at Dhan, from the signal to the record (Amar 2026-12-29: "no shadow mode make 5 ema live" -> "Build, test
and deploy both functions with live"). handler.py sends a step here when its trade is real: a 5 EMA ENTRY while LIVE_PLAYBOOK
names it, and every later step of a position stored as LIVE - also after the switch is turned off, so a real position is always
sold for real. There is no paper fill beside it: the record holds Dhan's own price.

    BUY    contract and ask from the option chain -> the order row is COMMITTED -> sent at the ask -> polled. Not filled in
           BUY_WAIT_SECONDS: cancelled, and nothing is bought (a REFUSED position, one message). ONE TRY ONLY (Amar 2026-12-30):
           a buy that cannot be sent - no answer from Dhan, no seller - is given up the same way. No retry buys it later
    SALE   Dhan's own position is read first (never sell more than is held; sold by hand already = recorded, nothing sent) ->
           the order row is COMMITTED -> sent at the bid -> polled, following the bid down every SALE_WAIT_SECONDS. Out of
           time: cancelled (so a sale by hand cannot sell it twice), a "NOT SOLD" alert, and the run FAILS - the caller's
           retry a minute later, and every 5-min tick after that, tries again
    SOLD OUTSIDE   the risk manager saw at Dhan that the trade is already sold (Amar 2026-12-30: "it should recociliate open
           position with table"). Checked here once more and stored at that sale's own price. IT NEVER SENDS AN ORDER

    STOP MOVE      the trade's SL moves (Amar 2026-12-31: his 5 EMA rule trails it to each new swing high). Only the record and the
           message: NO ORDER. The playbook watches the SL on 5-min closes; nothing waits at Dhan

NEVER TWO ORDERS FOR ONE STEP:
  * the row is stored before anything is sent, and the table itself takes one BUY per trade, ever, and one unfinished SALE
  * an answer that got lost is looked up in Dhan's order book by the correlation id. It is never sent again blindly: a buy that
    cannot be found is given up; a sale is tried again only after its order is known to be finished and Dhan still shows the units
  * a row is worked by one run at a time (`lease_until`); a run that died is taken over after its lease

THE RECORD COMES FIRST. After a fill the position is stored and committed, then the message is sent. A message that fails is an
ERROR in the log; it never undoes a real trade. If storing fails, the run fails and the retry stores the fill it finds on the
order row, without sending anything.
"""

import datetime
import logging
import time

import db
import option as opt
import order
import phone
import positions as pos
from config import (BUY_MAX_AGE_FIRST_RUNS_SECONDS, BUY_MAX_AGE_QUARTER_HOUR_SECONDS, BUY_MAX_AGE_SECONDS, BUY_WAIT_SECONDS,
                    CANCEL_WAIT_SECONDS, FIRST_RUNS_LAST_CLOSE, LEASE_SECONDS, LIVE_MAX_LOTS, POLL_SECONDS, SALE_RESERVE_SECONDS, SALE_WAIT_SECONDS)

logger = logging.getLogger()
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
STEPS = (pos.ENTRY, pos.STOP_MOVE, pos.STOP, pos.TARGET, pos.TRAIL, pos.TIME_EXIT, pos.DAILY_LOSS_EXIT, pos.KILL_SWITCH_EXIT,
         pos.SOLD_OUTSIDE)
BUY_FROM, BUY_UNTIL = datetime.time(9, 15), datetime.time(15, 15)
CANDLE_SECONDS = 300


class Busy(RuntimeError):
    """Another run is working this order right now - nothing is wrong at Dhan, so no phone alert."""


class Trade:
    """One step of one real trade. The collaborators come in, so the whole thing runs offline in the tests."""

    def __init__(self, conn, sig, send, dhan, broker, deadline, plan, fill, message, answer,
                 clock=time.monotonic, sleep=time.sleep, wall=time.time):
        self.conn, self.sig, self.send, self.deadline = conn, dict(sig, real=True), send, deadline
        self._dhan_factory, self._dhan, self._broker_factory, self._broker, self._odd = dhan, None, broker, None, set()
        self.plan, self.fill, self.message, self.answer = plan, fill, message, answer
        self.clock, self.sleep, self.wall = clock, sleep, wall

    # ---- small things ----------------------------------------------------------------------------------------------
    def now(self):
        return int(self.wall())

    def prices(self):
        """The price client - one for the whole step, so its pacing holds."""
        self._dhan = self._dhan or self._dhan_factory()
        return self._dhan

    @property
    def broker(self):
        """The order client - made on first use, so that a buy without a token is given up like any other."""
        self._broker = self._broker or self._broker_factory()
        return self._broker

    def left(self):
        return self.deadline - self.clock()

    def read(self, fn, *args):
        """A database read in its own short transaction: none stays open while Dhan answers."""
        out = fn(self.conn.cursor(), *args)
        self.conn.rollback()
        return out

    def save(self, o, **fields):
        """Change an order row and commit at once."""
        fields["updated_at"] = self.now()
        db.update_order(self.conn.cursor(), o["order_id"], fields)
        self.conn.commit()
        o.update(fields)

    def finish(self, o, status, error=None, **fields):
        self.save(o, status=status, error=error, done_at=self.now(), **fields)
        logger.info("real order %s: %s%s", o["correlation_id"], status, f" - {error}" if error else "")

    def alert(self, title, *lines):
        """A loud phone message of its own. Never raises: the failure it reports is raised right after."""
        try:
            self.send(phone.alert(title, *lines))
        except Exception:  # noqa: BLE001
            logger.error("the alert %r could not be sent", title, exc_info=True)

    # ---- one order at Dhan ----------------------------------------------------------------------------------------
    def new_order(self, row):
        cursor = self.conn.cursor()
        try:
            row["order_id"] = db.insert_order(cursor, row)
        except Exception:
            self.conn.rollback()
            raise
        self.conn.commit()                  # stored BEFORE it is sent
        return row

    def place(self, o):
        """Send it once. Afterwards the row has Dhan's order number, or is finished. RAISES when Dhan cannot say."""
        logger.info("real order %s: %s %s x%s LIMIT %s (bid %s, ask %s, last %s) - sending", o["correlation_id"], o["side"], o["trading_symbol"],
                    o["quantity"], o["limit_price"], o["bid"], o["ask"], o["last_price"])
        self.save(o, sent_at=self.now())
        a = self.broker.place(o["request"])
        if a["outcome"] == "accepted":
            self.save(o, broker_order_id=a["order_id"], status=(a.get("order_status") or "TRANSIT").upper())
        elif a["outcome"] == "refused":
            self.finish(o, order.REFUSED, a["reason"])
        elif a["outcome"] == "not_sent":
            self.finish(o, order.NOT_SENT, a["reason"])
        else:
            self.save(o, status=order.UNKNOWN, error=a["reason"])
            logger.warning("real order %s: no clear answer (%s) - looking in Dhan's order book", o["correlation_id"], a["reason"])
            for _ in range(4):
                self.sleep(1)
                if self.look_up(o):
                    return
            raise RuntimeError(f"order {o['correlation_id']}: it is not known whether Dhan has it ({a['reason']})")

    def look_up(self, o):
        """Find the order by its correlation id. True when Dhan has it."""
        try:
            got = self.broker.find(o["correlation_id"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("Dhan's order book could not be read: %s", exc)
            return False
        if got is None:
            return False
        self.save(o, broker_order_id=got["order_id"], status=got["status"])
        return True

    def watch(self, o, seconds):
        """Poll until the order is finished or the time is up. Returns the final state, or None while it still works."""
        until = self.clock() + min(seconds, max(self.left(), 0))
        while True:
            try:
                got = self.broker.order(o["broker_order_id"])
            except Exception as exc:  # noqa: BLE001 - one missed look; the next one follows
                logger.warning("real order %s could not be read: %s", o["correlation_id"], exc)
                got = None
            if got is not None:
                st = got["status"]
                if st == order.TRADED:
                    self.traded(o, got)
                    return st
                if st in order.DEAD:
                    if got["filled"]:
                        self.finish(o, st, f"{got['filled']} of {o['quantity']} units traded", filled_qty=got["filled"],
                                    avg_price=got["price"] or None)
                        raise RuntimeError(f"order {o['correlation_id']} ended {st} with {got['filled']} of {o['quantity']} units "
                                           f"traded - one lot cannot be split, check the Dhan app")
                    self.finish(o, st, got["reason"] or None)
                    return st
                if st not in order.WORKING and st not in self._odd:
                    self._odd.add(st)
                    logger.error("real order %s: Dhan says %r, a state this code does not know", o["correlation_id"], st)
            if self.clock() >= until:
                return None
            self.sleep(POLL_SECONDS)

    def traded(self, o, got):
        """Dhan says TRADED. Its average price can come a moment later; without one the limit price is stored, loudly."""
        for _ in range(4):
            if got["price"] > 0:
                break
            self.sleep(POLL_SECONDS)
            try:
                got = self.broker.order(o["broker_order_id"])
            except Exception as exc:  # noqa: BLE001
                logger.warning("real order %s: no price yet: %s", o["correlation_id"], exc)
        if got["filled"] and got["filled"] != o["quantity"]:
            logger.error("real order %s: TRADED, but Dhan says %s units, not %s", o["correlation_id"], got["filled"], o["quantity"])
        price, note = got["price"], None
        if price <= 0:
            price, note = float(o["limit_price"]), "Dhan gave no traded price - the limit price is stored"
            logger.error("real order %s: %s", o["correlation_id"], note)
        self.finish(o, order.TRADED, note, filled_qty=o["quantity"], avg_price=order.D(price), filled_at=self.now())

    def cancel(self, o):
        """Cancel, and believe only the order's own state: it may have traded in between. None = still not finished."""
        for _ in range(2):
            a = self.broker.cancel(o["broker_order_id"])
            if a["outcome"] != "accepted":
                logger.warning("cancel of real order %s: %s (%s)", o["correlation_id"], a["outcome"], a.get("reason"))
            st = self.watch(o, CANCEL_WAIT_SECONDS)
            if st is not None:
                return st
        return None

    def take_over(self, o):
        """An unfinished order left by an earlier run: find out what became of it."""
        mine = db.take_order(self.conn.cursor(), o["order_id"], self.now(), self.now() + LEASE_SECONDS)
        self.conn.commit()
        if not mine:
            raise Busy(f"order {o['correlation_id']} is being worked by another run - this one stops")
        logger.warning("real order %s was left %s by an earlier run - checking it at Dhan", o["correlation_id"], o["status"])
        if not o["broker_order_id"]:
            got = self.broker.find(o["correlation_id"])         # a failed read RAISES: no guess here
            if got is None:
                self.finish(o, order.NOT_SENT, "Dhan's order book does not have it")
                return
            self.save(o, broker_order_id=got["order_id"], status=got["status"])
        self.watch(o, 0)

    # ---- the buy ----------------------------------------------------------------------------------------------------
    def buy(self):
        sig = self.sig
        orders = self.read(db.live_orders, sig["playbook"], sig["entry_ts"], pos.position_type(sig))
        o = next((x for x in orders if x["side"] == order.BUY), None)
        new = o is None
        if new:
            lot_size, lot_from = self.may_buy()
            try:
                o = self.new_buy(lot_size, lot_from)
            except Busy:
                raise
            except Exception as exc:  # noqa: BLE001 - nothing was sent, and nothing will be: one try only
                logger.error("real buy of %s, entry %s: not sent, and not tried again", sig["playbook"], sig["entry_ts"], exc_info=True)
                self.conn.rollback()
                return self.give_up(f"no order was sent: {exc}", lot_size)
        try:
            if new:
                self.place(o)
            elif o["done_at"] is None:
                self.take_over(o)
            if o["done_at"] is None and self.watch(o, BUY_WAIT_SECONDS if new else 0) is None:
                if self.cancel(o) is None:
                    raise RuntimeError(f"buy order {o['correlation_id']} was not filled and its cancel is not confirmed")
        except Busy:
            raise
        except Exception as exc:
            self.alert("REAL BUY ORDER: CHECK THE DHAN APP", f"{phone.contract(o['trading_symbol'])}, {o['quantity']} units",
                       str(exc)[:200], "The system looks again up to 2 more times in the next 3 minutes.")
            raise
        if o["status"] == order.TRADED:
            return self.record(o)
        return self.record_no_buy(o)

    def may_buy(self):
        """What no buy may break; it RAISES. Returns the lot size and where it comes from."""
        sig, now = self.sig, self.now()
        t = datetime.datetime.fromtimestamp(now, IST).time()
        if pos.session_of(now) != int(sig["session_start"]) or not BUY_FROM <= t < BUY_UNTIL:
            raise RuntimeError(f"no real buy outside the signal's own session (now {t:%H:%M}, entry candle {sig['entry_ts']})")
        if int(sig["lots"]) > LIVE_MAX_LOTS:
            raise RuntimeError(f"a real buy of {sig['lots']} lots - the most is {LIVE_MAX_LOTS}")
        return self.read(db.near_month_lot_size, sig["instrument"]["trading_symbol"], sig["session_start"])

    def new_buy(self, lot_size, lot_from):
        """The stored order row, ready to be sent. Any failure in here = nothing was sent."""
        sig = self.sig
        close = int(sig["candle_ts"]) + CANDLE_SECONDS
        age = self.now() - close
        first_runs = datetime.datetime.fromtimestamp(close, IST).time() <= FIRST_RUNS_LAST_CLOSE
        limit = (BUY_MAX_AGE_FIRST_RUNS_SECONDS if first_runs
                 else BUY_MAX_AGE_QUARTER_HOUR_SECONDS if close % 900 == 0 else BUY_MAX_AGE_SECONDS)
        if age > limit:
            raise RuntimeError(f"the first try did not get through, and {age // 60} min {age % 60} s after the close is too late to buy")
        self.broker                         # its token, before the price is read
        p = self.plan(sig, None, None, lot_size, self.prices())
        bid, ask = order.best_prices(p["chain"], p["contract"]["strike"], p["option_type"])
        detail = {"contract": p["contract"], "option_type": p["option_type"], "lot_size": int(lot_size), "lot_size_from": lot_from}
        now = self.now()
        row = order.build(sig, order.BUY, p["units"], p["contract"], p["price"], detail, now, now + LEASE_SECONDS, bid=bid, ask=ask)
        self.lock_trade()
        if db.lock_position(self.conn.cursor(), pos.key(sig)) is not None:
            self.conn.rollback()
            raise Busy(f"another run already settled {pos.key(sig)} - this one buys nothing")
        return self.new_order(row)          # its commit ends the lock

    def lock_trade(self):
        db.lock_trade(self.conn.cursor(), self.sig["playbook"], self.sig["entry_ts"], pos.position_type(self.sig))

    # ---- the sale ---------------------------------------------------------------------------------------------------
    def sell(self, row):
        try:
            return self._sell(row)
        except Busy:
            raise
        except Exception as exc:
            sym = self.symbol(row["position_id"])
            self.alert("REAL POSITION NOT SOLD", sym, str(exc)[:200],
                       "The system tries again within 2 minutes, then every 5 minutes.",
                       "To sell by hand: look in the Dhan app first that no sell order is waiting.")
            raise

    def symbol(self, pid):
        try:
            r = self.read(db.lock_option, pid)
            return f"{phone.contract(r['trading_symbol'])}, {r['open_units']} units"
        except Exception:  # noqa: BLE001 - only the alert's wording
            return f"position {pid}"

    def open_trade(self, row):
        """(option row, open units, the filled buy, every order) of a stored open trade. RAISES when its records disagree."""
        sig, pid = self.sig, row["position_id"]
        opt_row = self.read(db.lock_option, pid)
        orders = self.read(db.live_orders, sig["playbook"], sig["entry_ts"], pos.position_type(sig))
        bought = next((x for x in orders if x["side"] == order.BUY and x["status"] == order.TRADED), None)
        units = int(opt_row["open_units"]) if opt_row else 0
        if units <= 0 or bought is None or units != int(pos.balance(row)):
            raise RuntimeError(f"real position {pid} is open, but its records disagree (option {units} units, index "
                               f"{pos.balance(row)}, buy order {'found' if bought else 'missing'})")
        return opt_row, units, bought, orders

    def _sell(self, row):
        sig, pid = self.sig, row["position_id"]
        opt_row, units, bought, orders = self.open_trade(row)
        sales = [x for x in orders if x["side"] == order.SELL]
        sid, segment = str(opt_row["option_security_id"]), opt_row["exchange_segment"]
        o = next((x for x in sales if x["status"] == order.TRADED), None)
        if o is not None:                   # sold by an earlier run that could not store it
            return self.record(o)
        o = next((x for x in sales if x["done_at"] is None), None)
        if o is not None:
            self.take_over(o)
        refusals, mine = 0, None            # mine = the order this run placed itself
        while o is None or o["status"] != order.TRADED:
            if o is None or o["done_at"] is not None:           # no order is working: a new one, if Dhan still shows the units
                if o is not None and o is mine:
                    refusals += 1
                    if refusals == 2 or self.left() < SALE_RESERVE_SECONDS:
                        raise RuntimeError(f"Dhan did not take the sale: {o['status']} {o['error'] or ''}".strip())
                held = self.broker.held_units(sid)
                if held is None or held <= 0:
                    return self.record_outside(sid, segment, held, bought, orders)
                if held < units:
                    raise RuntimeError(f"Dhan shows {held} units of this contract, the trade has {units}")
                q, now = self.quote(segment, sid), self.now()
                contract = {k: opt_row[k] for k in ("option_security_id", "exchange_segment", "strike", "trading_symbol", "expiry_ts")}
                contract["strike"] = float(contract["strike"])
                detail = {"contract": contract, "option_type": opt_row["option_type"], "lot_size": int(row["lot_size"])}
                o = self.new_order(order.build(sig, order.SELL, units, contract, q["last"], detail, now, now + LEASE_SECONDS, pid,
                                               bid=q["bid"], ask=q["ask"], attempt=len(sales) + 1))
                mine = o
                sales.append(o)
                self.place(o)
                if o["done_at"] is not None:
                    continue
            if self.watch(o, SALE_WAIT_SECONDS) is not None:
                continue
            if self.left() < SALE_RESERVE_SECONDS:
                st = self.cancel(o)
                if st is None:
                    raise RuntimeError(f"sell order {o['broker_order_id']} is still waiting at Dhan and its cancel is not confirmed")
                if st != order.TRADED:
                    raise RuntimeError(f"not sold in time down to ₹{o['limit_price']} - the order is cancelled")
                continue
            self.follow(o, segment, sid)
        return self.record(o)

    def quote(self, segment, sid, **kw):
        """{"last", "bid", "ask"} of the contract now."""
        return self.prices().best_prices(segment, sid, **kw)

    def follow(self, o, segment, sid):
        """The sale is still waiting, so the buyers have moved down: its price becomes the bid of now. Never a higher price: a
        bid at or above the order's price fills it as it stands."""
        try:
            q = self.quote(segment, sid, retries=1)
        except Exception as exc:  # noqa: BLE001 - the order stays where it is; the next look follows
            logger.warning("no fresh bid for %s: %s", o["correlation_id"], exc)
            return
        price = order.limit_price(order.SELL, q["last"], q["bid"], q["ask"])
        if price >= order.D(o["limit_price"]):
            return
        a = self.broker.modify(o["broker_order_id"], o["quantity"], price)
        logger.info("real order %s: price %s -> %s: %s", o["correlation_id"], o["limit_price"], price, a["outcome"])
        if a["outcome"] == "accepted":
            self.save(o, limit_price=price)

    # ---- already sold, not by this system ------------------------------------------------------------------------------
    def sold_outside(self, row):
        """The risk manager's step (2026-12-30): Dhan shows nothing left of this trade. It is looked at here once more - no unit
        held AND a filled sale of all of them after the buy - and stored at that sale's price. Anything else is `ignored`: nothing
        changes, and the trade's own SL, target or 15:15 exit goes on. NO ORDER CAN LEAVE FROM HERE: nothing below places one,
        and this kind has no order id (order.STEP_CODES)."""
        opt_row, units, bought, orders = self.open_trade(row)
        mine = {x["correlation_id"]: x for x in orders if x["side"] == order.SELL}
        if any(x["done_at"] is None for x in mine.values()):
            return self.leave(row, "our own sale of it is not finished")
        sid = str(opt_row["option_security_id"])
        held = self.broker.held_units(sid)
        if held:
            return self.leave(row, f"Dhan shows {held} units")
        sale = self.last_sale(sid, bought)
        if sale is None or sale["filled"] < units:
            return self.leave(row, "Dhan's order book has no sale of all its units after the buy")
        if sale["correlation_id"] in mine:          # our own sale that could not be stored: it keeps its own reason
            self.sig["kind"] = mine[sale["correlation_id"]]["kind"]
        return self.record_sale(sale, sale["price"], bought, orders)

    def leave(self, row, why):
        logger.warning("real position %s stays as it is: %s", row["position_id"], why)
        return self.answer(self.sig, row, pos.Decision(pos.IGNORED, why=why), row["position_id"], None, False, None)

    # ---- the SL moves ------------------------------------------------------------------------------------------------
    def move_stop(self, row):
        """Store the new SL of an open trade, then its message. Nothing is sent to Dhan and no quantity changes."""
        sig = self.sig
        stored = db.lock_position(self.conn.cursor(), pos.key(sig))
        d = pos.decide(stored, sig, row["lot_size"], self.now())
        if d.result != pos.APPLIED:
            self.conn.rollback()
            return self.answer(sig, stored, d, row["position_id"], None, False, None)
        pid = self.store(sig, stored, d)
        return self.tell(sig, stored, d, None, pid, None)

    # ---- the record --------------------------------------------------------------------------------------------------
    def store(self, sig, d_row, d, fields=None, order_row=None):
        """Position, option row and the order's position id in ONE transaction. Returns the position id."""
        cursor = self.conn.cursor()
        pid = d_row["position_id"] if d_row else None
        if d.op == "insert":
            pid = db.insert_position(cursor, dict(d.fields, trade_mode="LIVE", broker_id="dhan"))
            if pid is None:
                raise RuntimeError(f"another run stored {pos.key(sig)} at the same moment")
        else:
            db.update_position(cursor, pid, d.fields)
        if fields is not None:
            if d.op == "insert":
                db.insert_option(cursor, dict(fields, position_id=pid))
            else:
                db.update_option(cursor, pid, {k: v for k, v in fields.items() if k in db.OPTION_UPDATABLE})
        if order_row is not None and order_row.get("position_id") is None:
            db.update_order(cursor, order_row["order_id"], {"position_id": pid, "updated_at": self.now()})
        self.conn.commit()
        return pid

    def record(self, o):
        """Store a filled order as this step."""
        return self._record(o["side"], float(o["avg_price"]), int(o["quantity"]), o["detail"], o,
                            {"order_id": o["broker_order_id"], "correlation_id": o["correlation_id"], "real": True})

    def record_outside(self, sid, segment, held, bought, orders):
        """Dhan shows nothing left to sell: sold by hand, squared off by Dhan, or by an order of ours that Dhan did not show
        when it was looked up. Stored as the close; nothing is sent."""
        sale = self.last_sale(sid, bought)
        if sale is None and held is None:
            raise RuntimeError("Dhan lists no position in this contract and no sale of it")
        return self.record_sale(sale, sale["price"] if sale else self.quote(segment, sid)["last"], bought, orders)

    def last_sale(self, sid, bought):
        since = datetime.datetime.fromtimestamp(int(bought["filled_at"]) - 60, IST).strftime("%Y-%m-%d %H:%M:%S")
        return self.broker.last_sale(sid, since)

    def record_sale(self, sale, price, bought, orders):
        """Store a sale this run did not make. `sale` None = Dhan has none, and `price` is an estimate."""
        ours = bool(sale) and sale["correlation_id"] in {x["correlation_id"] for x in orders}
        logger.warning("real position of %s was already sold %s%s", bought["trading_symbol"], "by our own order" if ours else "outside this system",
                       f" at {price} (order {sale['order_id']})" if sale else f"; no sale found, the last price {price} is stored")
        if not ours:
            self.sig["sale_note"] = (f"Sold in the Dhan app or by Dhan{phone.at(sale['time']) if sale else ''}, not by this system"
                                     + ("" if sale else " (price is an estimate)"))
        return self._record(order.SELL, price, int(bought["quantity"]), bought["detail"], None,
                            {"order_id": sale["order_id"] if sale else None, "outside": not ours, "real": True})

    def _record(self, side, price, units, detail, o, extra):
        sig = self.sig
        try:
            cursor = self.conn.cursor()
            row = db.lock_position(cursor, pos.key(sig))
            d = pos.decide(row, sig, detail["lot_size"], self.now())
            if d.result != pos.APPLIED:
                self.conn.rollback()
                return self.answer(sig, row, d, row["position_id"] if row else None, None, False, detail.get("lot_size_from"))
            opt_row = db.lock_option(cursor, row["position_id"]) if row else None
            p = {"side": side, "units": units, "contract": detail["contract"], "option_type": detail["option_type"], "price": price,
                 "chain": None}
            f = self.fill(sig, opt_row, p, detail["lot_size"], self.now(), extra)
            pid = self.store(sig, row, d, f["fields"], o)
        except Exception:
            logger.error("a REAL %s of %s x%s at %s is done at Dhan but could NOT be stored - the retry stores it; check the Dhan "
                         "app", side, detail["contract"]["trading_symbol"], units, price)
            raise
        return self.tell(sig, row, d, f, pid, detail.get("lot_size_from"))

    def record_no_buy(self, o):
        """The buy did not happen: a REFUSED position with the reason, so no retry and no later tick buys it."""
        price = f"₹{float(o['limit_price']):.2f}"
        why = {order.REFUSED: f"Dhan refused the order: {o['error']}", "REJECTED": f"Dhan rejected the order: {o['error']}",
               order.NOT_SENT: f"the order did not reach Dhan: {o['error']}"}.get(
                   o["status"], f"not filled at {price} or less, so the order was cancelled ({o['status'].lower()})")
        return self.refuse(why, o["detail"]["lot_size"], o)

    def give_up(self, why, lot_size):
        """No order was ever stored: the trade is settled as not bought - unless another run is buying it right now."""
        self.lock_trade()
        if any(x["side"] == order.BUY for x in db.live_orders(self.conn.cursor(), self.sig["playbook"], self.sig["entry_ts"], pos.position_type(self.sig))):
            self.conn.rollback()
            raise Busy(f"another run is buying {pos.key(self.sig)} - this one stops")
        return self.refuse(why, lot_size)

    def refuse(self, why, lot_size, o=None):
        sig = {k: v for k, v in self.sig.items() if k not in ("price", "lots")}
        sig.update(kind=pos.REJECTED, refused_reason=why[:400])
        cursor = self.conn.cursor()
        row = db.lock_position(cursor, pos.key(sig))
        d = pos.decide(row, sig, lot_size, self.now())
        if d.result != pos.REJECTED_STORED:
            self.conn.rollback()
            return self.answer(sig, row, d, row["position_id"], None, False, None)
        pid = self.store(sig, row, d, None, o)
        return self.tell(sig, row, d, None, pid, None)

    def tell(self, sig, row, d, f, pid, lot_from):
        """The message, after the commit: a failure here is loud in the log and changes nothing."""
        sent = False
        try:
            text = self.message(self.conn.cursor(), sig, row, d, f, pid)
            self.conn.rollback()
            if text is not None:
                self.send(text)
                sent = True
                db.mark_sent(self.conn.cursor(), pid, self.now())
                self.conn.commit()
        except Exception:  # noqa: BLE001
            logger.error("the message of real position %s (%s) %s", pid, sig["kind"],
                         "was sent but not marked" if sent else "could NOT be sent - the trade itself is done and stored", exc_info=True)
            try:
                self.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        return self.answer(sig, row, d, pid, f, sent, lot_from)

    def run(self, row):
        """`row` = the stored position (None before the buy). A step already done is answered, never repeated."""
        sig = self.sig
        if row is not None:
            d = pos.decide(row, sig, row["lot_size"], self.now())
            if d.result != pos.APPLIED:
                return self.answer(sig, row, d, row["position_id"], None, False, None)
        if sig["kind"] not in STEPS or (row is None) != (sig["kind"] == pos.ENTRY):
            raise RuntimeError(f"{sig['kind']} is not a step a real trade can take here - only {', '.join(STEPS)}")
        if sig["kind"] == pos.SOLD_OUTSIDE:
            return self.sold_outside(row)
        if sig["kind"] == pos.STOP_MOVE:
            return self.move_stop(row)
        return self.buy() if row is None else self.sell(row)
