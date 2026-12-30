"""
The table against Dhan's own position (Amar 2026-12-30: "if there is position in loss but not closed in table it will be gap so it
should recociliate open position with table", then "Build the plan as written").

On every 5-minute tick of a day with a REAL order - before the daily loss is judged, before any playbook runs - the units our table
has open are compared with the units Dhan holds, in the contracts this system bought today. Amar's own trades in any other contract
are not looked at.

    our table   Dhan                       what happens
    open        the same units             nothing
    open        none, and its order book   order-manager closes the record at that sale's own price (SOLD OUTSIDE), so the daily loss
                has the sale               counts it in this run; the playbook is left out of this run and can trade from the next one
    open        none, and no such sale     alert. Dhan's answer may be wrong, so the SL and the target go on
    closed      units still held           alert: a real position with no SL. It may be his own trade, so it is NOT sold
    any         short (minus units)        alert
    any         another number, or it      alert. The SL and the target go on
                cannot be read

While the two do not agree, that playbook opens no new trade (exit_only). An alert is one ERROR line: error-notifier sends it to the
phone, the same one again after 30 minutes.

IT SENDS NO ORDER: it reads, it logs, and SOLD OUTSIDE is a step of order-manager that has no way to an order. IT NEVER STOPS THE
RUN: whatever goes wrong at Dhan or in order-manager here becomes an alert, because the SL of an open trade needs this run.
An order that is being worked right now is left alone until the next tick.
"""

import datetime
import logging
import time

import rules
from config import CHECK_BUDGET_SECONDS, ORDER_SETTLE_SECONDS

logger = logging.getLogger()
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
SOLD_OUTSIDE = "SOLD OUTSIDE"
BUY, SELL, TRADED = "BUY", "SELL", "TRADED"
SAME, WORKING, SOLD, HELD, SHORT, DIFFERS, UNSETTLED = "same", "working", "sold", "held", "short", "differs", "unsettled"
WAITING = "a real order is still being worked"
DISAGREE = "our table and Dhan do not agree on a real trade"
UNREAD = "Dhan's own position could not be read"


class Found:
    """`blocked` {playbook: why} opens nothing in this run; `left_out` = just closed here, not run at all; `reread` = order-manager
    was asked to change the record, so the positions must be read again."""

    def __init__(self):
        self.blocked, self.left_out, self.reread = {}, set(), False


def trade_key(r):
    return r["playbook"], int(r["entry_ts"]), r["position_type"]


def contracts(orders):
    """{(security_id, segment, product): its buys} - filled, or with no known end. A buy that Dhan refused or that was cancelled
    bought nothing: a trade of his own in that contract is his own."""
    out = {}
    for o in orders:
        if o["side"] == BUY and (o["status"] == TRADED or o["done_at"] is None):
            out.setdefault((str(o["option_security_id"]), o["exchange_segment"], o["product_type"]), []).append(o)
    return out


def compare(orders, positions, options, held, now):
    """PURE: one finding per contract {state, contract, symbol, playbooks, table, dhan, open: [(buy, position, units)]}."""
    rows = {trade_key(p): p for p in positions}
    units_of = {int(o["position_id"]): int(o["open_units"]) for o in options}
    out = []
    for contract, buys in contracts(orders).items():
        open_ = []
        for b in buys:
            p = rows.get(trade_key(b))
            if p is not None and p["status"] == rules.OPEN:
                open_.append((b, p, units_of[int(p["position_id"])]))
        table, dhan = sum(u for _, _, u in open_), held[contract] or 0
        keys = {trade_key(b) for b in buys}
        mine = [o for o in orders if trade_key(o) in keys]
        working = any((o["done_at"] is None and (o["side"] == SELL or int(o["lease_until"]) > now))
                      or (o["done_at"] is not None and now - int(o["done_at"]) < ORDER_SETTLE_SECONDS) for o in mine)
        if dhan < 0:
            state = SHORT
        elif working:                   # a sale without a known end is settled by the trade's own exit, on every tick
            state = WORKING
        elif table == dhan:
            state = UNSETTLED if any(b["done_at"] is None for b in buys) else SAME
        elif table == 0:
            state = HELD
        else:
            state = SOLD if dhan == 0 else DIFFERS
        out.append({"state": state, "contract": contract, "symbol": buys[-1]["trading_symbol"], "table": table, "dhan": dhan,
                    "playbooks": sorted({b["playbook"] for b in buys}), "open": open_})
    return out


def words(f):
    """The alert of a finding that needs him. Its first words differ by kind: error-notifier tells repeats apart by them."""
    c, t, d = f["symbol"], f["table"], f["dhan"]
    return {
        SHORT: f"YOU ARE SHORT AT DHAN: {c}, {d} units; our table has {t} open. Look in the Dhan app now. The system sends no order for it.",
        HELD: f"REAL POSITION WITHOUT AN SL: Dhan holds {d} units of {c}, our table has no open trade in it. The system does not sell "
              f"it, it may be your own trade.",
        DIFFERS: f"REAL TRADE DOES NOT MATCH: {c}, our table has {t} units open, Dhan shows {d}. The SL and target go on.",
        UNSETTLED: f"REAL BUY ORDER WITHOUT A KNOWN END: {c}. Look in the Dhan app whether it is waiting or filled.",
    }[f["state"]]


def _text(f, p, sale):
    return (f"SOLD OUTSIDE THE SYSTEM - {p['playbook']}, {f['symbol']} x{sale['filled']} at {sale['price']}\nDhan holds nothing of this trade "
            f"any more; the record is closed at the price of that sale\nfrom: risk manager")


def check(orders, positions, options, bars, now, dhan_factory, send, clock=time.monotonic):
    """Compare, close what was sold outside, alert on the rest. Never raises."""
    found, bought = Found(), contracts(orders)
    if not bought:
        return found
    started = clock()

    def alert(playbooks, text, why=DISAGREE):
        logger.error("%s No new real trade until this is clear.", text)
        found.blocked.update(dict.fromkeys(playbooks, why))

    everyone = sorted({b["playbook"] for buys in bought.values() for b in buys})
    try:
        dhan = dhan_factory()
        findings = compare(orders, positions, options, dhan.net_units(list(bought)), now)
    except Exception as exc:  # noqa: BLE001 - the SL of an open trade needs this run
        alert(everyone, f"REAL TRADE NOT CHECKED: Dhan's position could not be compared with our table ({exc!r:.200}). An open "
                        f"trade's SL and target go on.", UNREAD)
        return found
    for f in findings:
        logger.info("DHAN CHECK %s: our table %d units, Dhan %d - %s", f["symbol"], f["table"], f["dhan"], f["state"])
        if f["state"] == SAME:
            continue
        if f["state"] == WORKING:
            found.blocked.update(dict.fromkeys(f["playbooks"], WAITING))
            continue
        if f["state"] != SOLD:
            alert(f["playbooks"], words(f))
            continue
        for buy, p, units in f["open"]:
            try:
                since = datetime.datetime.fromtimestamp(int(buy["filled_at"]) - 60, IST).strftime("%Y-%m-%d %H:%M:%S")
                sale = dhan.last_sale(f["contract"][0], since)
                if sale is None or sale["filled"] < units:
                    alert([p["playbook"]], f"REAL TRADE GONE AT DHAN, BUT NO SALE FOUND: {f['symbol']}, our table has {units} units open, "
                                           f"Dhan shows none. The SL and target go on. Look in the Dhan app.")
                    continue
                if clock() - started > CHECK_BUDGET_SECONDS:
                    raise RuntimeError("Dhan answered too slowly, the next run closes it")
                found.reread = True
                answer = send(rules.close_signal(SOLD_OUTSIDE, p, bars, _text(f, p, sale)))
                if answer["result"] not in ("applied", "duplicate"):
                    raise RuntimeError(answer.get("why") or answer["result"])
                found.left_out.add(p["playbook"])
                logger.info("%s of %s was sold outside the system at %s: the record is closed (%s)", f["symbol"], p["playbook"],
                            sale["price"], answer["result"])
            except Exception as exc:  # noqa: BLE001
                alert([p["playbook"]], f"SOLD AT DHAN, NOT YET CLOSED IN OUR TABLE: {f['symbol']}, {units} units ({exc!r:.200}). The next run "
                                       f"tries again.")
    return found
