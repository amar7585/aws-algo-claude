"""
Dhan Order Sender - AWS Lambda function

THE ONLY FUNCTION THAT CAN PLACE, CHANGE OR CANCEL A DHAN ORDER (Amar 2026-12-29: "no shadow mode make 5 ema live",
"Build, test and deploy both functions with live"). Dhan takes those three only from one registered address, so this
function sits in the order server's Lambda subnet and everything it sends leaves through that server:

    order-manager --(synchronous)--> THIS --> the server (fixed IPv6) --> Dhan

It decides nothing: order-manager builds the order, records it BEFORE calling, polls it and reads positions (Dhan asks for
no registered address there, so those reads do not need the server). One action per call:

    {"action": "check"}                                        may orders leave from here? Sends no order
    {"action": "place", "order": {...}}                        one LIMIT / INTRADAY / DAY order on NSE_FNO
    {"action": "modify", "order_id", "quantity", "price"}      a new price for a waiting order
    {"action": "cancel", "order_id"}

The answer always says what is KNOWN, never a guess:

    accepted   Dhan took it: {"order_id", "order_status"}. NOT a trade - order-manager polls until it is filled
    refused    Dhan (or a rule here) said no: the order does not exist
    not_sent   no connection: nothing left this function
    unknown    it left and no usable answer came back (a timeout, an HTTP 5xx): the order MAY exist

A place is never sent twice from here. Before a BUY, getIP must not say that orders from this address are not allowed.
A bad request RAISES (a bug in the caller, loud). The token, the client id and the address are never logged.
"""

import logging
import time

import dhan
from config import (EXCHANGE_SEGMENT, GET_IP_PATH, MAX_BUY_UNITS, ORDER_TYPE, ORDERS_PATH, PRODUCT_TYPE, VALIDITY)
from params import read_token

logger = logging.getLogger()
logger.setLevel(logging.INFO)

ACCEPTED, REFUSED, NOT_SENT, UNKNOWN = "accepted", "refused", "not_sent", "unknown"
ORDER_KEYS = {"correlationId", "transactionType", "exchangeSegment", "productType", "orderType", "validity", "securityId",
              "quantity", "disclosedQuantity", "price", "triggerPrice", "afterMarketOrder"}


def _units(q):
    if not isinstance(q, int) or isinstance(q, bool) or q <= 0:
        raise ValueError(f"quantity must be a positive int, got {q!r}")
    return q


def _price(p):
    if not isinstance(p, (int, float)) or isinstance(p, bool) or p <= 0:
        raise ValueError(f"price must be positive, got {p!r}")
    return p


def check_order(order):
    if not isinstance(order, dict) or set(order) != ORDER_KEYS:
        raise ValueError(f"an order needs exactly {sorted(ORDER_KEYS)}")
    want = {"exchangeSegment": EXCHANGE_SEGMENT, "productType": PRODUCT_TYPE, "orderType": ORDER_TYPE, "validity": VALIDITY,
            "disclosedQuantity": 0, "triggerPrice": 0, "afterMarketOrder": False}
    wrong = {k: order[k] for k, v in want.items() if order[k] != v}
    if wrong:
        raise ValueError(f"not an order this function sends: {wrong}")
    if order["transactionType"] not in ("BUY", "SELL"):
        raise ValueError(f"transactionType {order['transactionType']!r}")
    if not order["correlationId"] or not str(order["securityId"]).isdigit():
        raise ValueError("an order needs a correlationId and a numeric securityId")
    _price(order["price"])
    if _units(order["quantity"]) > MAX_BUY_UNITS and order["transactionType"] == "BUY":
        raise ValueError(f"a buy of {order['quantity']} units is over the cap of {MAX_BUY_UNITS}")
    return order


def _reason(body):
    if isinstance(body, dict):
        parts = [str(body[k]) for k in ("errorCode", "errorMessage", "omsErrorDescription", "message") if body.get(k)]
        return ": ".join(parts) or str({k: body[k] for k in list(body)[:6]})
    return str(body)


def _outcome(status, body, order_id=None):
    """Dhan's answer to a place / modify / cancel. Only a 4xx is a certain no: a 5xx may hide an order that went through."""
    if 200 <= status < 300 and isinstance(body, dict):
        oid = body.get("orderId") or order_id
        if oid:
            return {"outcome": ACCEPTED, "order_id": str(oid), "order_status": str(body.get("orderStatus") or "")}
        return {"outcome": UNKNOWN, "http": status, "reason": f"no orderId in Dhan's answer: {_reason(body)}"[:300]}
    if 400 <= status < 500 and status not in (408, 429):
        return {"outcome": REFUSED, "http": status, "reason": _reason(body)[:300]}
    if status == 429:
        return {"outcome": REFUSED, "http": status, "reason": f"Dhan's request limit: {_reason(body)}"[:300]}
    return {"outcome": UNKNOWN, "http": status, "reason": _reason(body)[:300]}


def read_ip(token, client_id, call):
    status, body = call("GET", GET_IP_PATH, token, client_id)
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(f"getIP answered HTTP {status}: {_reason(body)[:200]}")
    # `ordersAllowed` / `ipMatchStatus` are in the answer but not in Dhan's documentation (seen 2026-12-29).
    return {"orders_allowed": body.get("ordersAllowed"), "ip_match": body.get("ipMatchStatus")}


def run(event, call=dhan.call, token_reader=read_token):
    action = event.get("action") if isinstance(event, dict) else None
    if action == "place":
        order = check_order(event.get("order"))
    elif action == "modify":
        order_id, quantity, price = str(event["order_id"]), _units(event["quantity"]), _price(event["price"])
    elif action == "cancel":
        order_id = str(event["order_id"])
    elif action != "check":
        raise ValueError(f"unknown action {action!r}")
    if action in ("modify", "cancel") and not order_id.isdigit():
        raise ValueError(f"order_id {order_id!r} is not a Dhan order number")
    if action == "check":
        token, client_id = token_reader()
        return {"outcome": "checked", **read_ip(token, client_id, call)}
    try:
        token, client_id = token_reader()
    except Exception as exc:  # noqa: BLE001 - said to the caller and logged: without a token nothing can leave
        return {"outcome": NOT_SENT, "reason": f"the Dhan token could not be read: {exc}"[:300]}
    try:
        if action == "place":
            if order["transactionType"] == "BUY":
                try:
                    ip = read_ip(token, client_id, call)
                except (dhan.Unknown, RuntimeError) as exc:     # only a read failed: nothing has been ordered
                    return {"outcome": NOT_SENT, "reason": f"the address check failed: {exc}"[:300]}
                if ip["orders_allowed"] is False:
                    return {"outcome": REFUSED, "reason": f"Dhan does not allow orders from this address ({ip['ip_match']})"}
                if ip["orders_allowed"] is None:
                    logger.warning("getIP no longer says ordersAllowed - the order goes on, Dhan decides")
            return _outcome(*call("POST", ORDERS_PATH, token, client_id, dict(order, dhanClientId=client_id)))
        if action == "modify":
            body = {"dhanClientId": client_id, "orderId": order_id, "orderType": ORDER_TYPE, "quantity": quantity,
                    "price": price, "disclosedQuantity": 0, "triggerPrice": 0, "validity": VALIDITY}
            return _outcome(*call("PUT", f"{ORDERS_PATH}/{order_id}", token, client_id, body), order_id)
        return _outcome(*call("DELETE", f"{ORDERS_PATH}/{order_id}", token, client_id), order_id)
    except dhan.NotSent as exc:
        return {"outcome": NOT_SENT, "reason": str(exc)[:300]}
    except dhan.Unknown as exc:
        return {"outcome": UNKNOWN, "reason": str(exc)[:300]}


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    started = time.monotonic()
    out = run(event)
    what = event.get("order", {}).get("correlationId") or event.get("order_id") or ""
    logger.info("%s %s -> %s in %.2fs", event["action"], what, out, time.monotonic() - started)
    return out
