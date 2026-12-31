"""
A real Dhan order, as data - PURE (Amar 2026-12-29: "no shadow mode make 5 ema live"). live.py sends it.

    side, units       1 lot in, everything open out - the same step, units and contract as the paper trade had
    type              LIMIT, INTRADAY, valid for the DAY. Dhan turns a MARKET order into a limit order with its own
                      protection price, which can stay pending too; with our own limit the worst price is known
    price             the best seller's price (ask) on a buy, the best buyer's price (bid) on a sale, nothing added (Amar
                      2026-12-29: "i dont want +2 ...", "Use ask and bid"). No seller: no buy. No buyer: a sale waits at the
                      last price. Measured that day on 5,536 stored 1 ITM quotes since 11-01: bid/ask gap median 0.35, max 0.80
    correlation id    5ES-<entry candle>-<step code>-<attempt>: how a lost answer is found again in Dhan's order book.
                      Dhan's rule: at most 30 of a-z A-Z 0-9 - _
"""

import decimal
import re

from config import ORDER_TICK, ORDER_TYPE, ORDER_VALIDITY, PRODUCT_TYPE

LIVE = "LIVE"
BUY, SELL = "BUY", "SELL"
PREFIX = {"strategy-five-ema-short": "5ES"}
# A STOP MOVE has no code: it changes the record only and never sends an order.
STEP_CODES = {"ENTRY": "EN", "STOP": "SL", "TARGET": "TG", "TRAIL": "TR", "TIME EXIT": "TX", "DAILY LOSS EXIT": "DL",
              "KILL SWITCH EXIT": "KS"}

# Our own states of an order row, before Dhan has a state for it (or when it never will).
SENDING, UNKNOWN, REFUSED, NOT_SENT = "SENDING", "UNKNOWN", "REFUSED", "NOT_SENT"
# Dhan's states (its documentation, 2026-12-29). Any other word counts as still working - it is never a fill.
TRADED = "TRADED"
DEAD = ("REJECTED", "CANCELLED", "EXPIRED")
WORKING = ("TRANSIT", "PENDING", "PART_TRADED", "MODIFIED", "TRIGGERED")

_CORRELATION = re.compile(r"^[A-Za-z0-9_-]{1,30}$")


def D(x):
    return decimal.Decimal(str(x))


def correlation_id(playbook, entry_ts, kind, attempt=1):
    if kind not in STEP_CODES or playbook not in PREFIX:
        raise ValueError(f"no real order for a {kind!r} step of {playbook!r}")
    cid = f"{PREFIX[playbook]}-{int(entry_ts)}-{STEP_CODES[kind]}-{int(attempt)}"
    if not _CORRELATION.match(cid):
        raise ValueError(f"correlation id {cid!r} breaks Dhan's rule (30 characters, a-z A-Z 0-9 - _)")
    return cid


def limit_price(side, last, bid, ask, tick=ORDER_TICK):
    """A buy's price is the ask, a sale's the bid (without a buyer: the last price, and the sale waits), on the exchange's step,
    rounded towards a fill. A buy without a seller RAISES: there is nothing to buy."""
    if side not in (BUY, SELL):
        raise ValueError(f"side must be BUY or SELL, got {side!r}")
    price = ask if side == BUY else (bid or last)
    if not price or D(price) <= 0:
        raise ValueError("no seller of this contract right now - no ask price" if side == BUY else f"no price to sell at ({price})")
    tick = D(tick)
    return max((D(price) / tick).to_integral_value(decimal.ROUND_CEILING if side == BUY else decimal.ROUND_FLOOR) * tick, tick)


def best_prices(chain, strike, typ):
    """(bid, ask) of the leg in the option chain already read for a buy; None where Dhan gives none."""
    for key, legs in ((chain or {}).get("oc") or {}).items():
        if abs(float(key) - float(strike)) < 1e-6:
            leg = (legs or {}).get(typ.lower()) or {}
            return tuple(D(leg[k]) if leg.get(k) else None for k in ("top_bid_price", "top_ask_price"))
    return None, None


def build(sig, side, units, contract, last, detail, now, lease_until, position_id=None, bid=None, ask=None, attempt=1):
    """The algo.order_master row of one order, before it is sent. `request` is the body of Dhan's POST /v2/orders without
    the client id (dhan-order-sender adds it). `detail` = what the trade record needs if this run dies after the fill."""
    units, last = int(units), D(last)
    if units <= 0:
        raise ValueError(f"an order needs units, got {units}")
    cid = correlation_id(sig["playbook"], sig["entry_ts"], sig["kind"], attempt)
    price = limit_price(side, last, bid, ask)
    request = {"correlationId": cid, "transactionType": side, "exchangeSegment": contract["exchange_segment"],
               "productType": PRODUCT_TYPE, "orderType": ORDER_TYPE, "validity": ORDER_VALIDITY,
               "securityId": str(contract["option_security_id"]), "quantity": units, "disclosedQuantity": 0,
               "price": float(price), "triggerPrice": 0, "afterMarketOrder": False}
    return {"mode": LIVE, "correlation_id": cid, "position_id": position_id, "playbook": sig["playbook"], "kind": sig["kind"],
            "session_start": int(sig["session_start"]), "entry_ts": int(sig["entry_ts"]),
            "position_type": "LONG" if sig["direction"] == "long" else "SHORT", "candle_ts": int(sig["candle_ts"]),
            "attempt": int(attempt), "side": side, "option_security_id": str(contract["option_security_id"]),
            "exchange_segment": contract["exchange_segment"], "trading_symbol": contract["trading_symbol"],
            "product_type": PRODUCT_TYPE, "order_type": ORDER_TYPE, "validity": ORDER_VALIDITY, "quantity": units,
            "limit_price": price, "last_price": last, "bid": None if bid is None else D(bid),
            "ask": None if ask is None else D(ask), "request": request, "detail": detail,
            "status": SENDING, "lease_until": int(lease_until), "created_at": int(now), "updated_at": int(now)}
