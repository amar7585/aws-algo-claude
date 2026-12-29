"""
Dhan's side of a real order: the three ORDER actions go through dhan-order-sender (the only function whose traffic leaves
from the registered address); the READS - an order, the order book, the positions - go straight to Dhan, which asks for no
registered address there. So order-manager can still see what happened when the order server is down.

An order action is invoked ONCE: boto3's own retries are off, because a second invoke could be a second order. A read is
safe to repeat and is tried three times. An answer that is not the documented shape RAISES.
"""

import json
import logging
import time
import urllib.error
import urllib.request

from neon_access import SSL_CONTEXT

from config import (DHAN_ORDERS_URL, DHAN_POSITIONS_URL, OPTION_SEGMENT, ORDER_READ_TIMEOUT_SECONDS, ORDER_SENDER_FUNCTION,
                    PRODUCT_TYPE, SENDER_TIMEOUT_SECONDS)

logger = logging.getLogger()
_lambda = {}
OUTCOMES = ("accepted", "refused", "not_sent", "unknown")


def lambda_client():
    if "c" not in _lambda:
        import boto3
        from botocore.config import Config
        _lambda["c"] = boto3.client("lambda", config=Config(connect_timeout=4, read_timeout=SENDER_TIMEOUT_SECONDS,
                                                            retries={"total_max_attempts": 1}))
    return _lambda["c"]


def _int(row, key, what):
    v = row.get(key)
    if v is None or isinstance(v, bool) or int(float(v)) != float(v):
        raise RuntimeError(f"Dhan's {what} has no usable {key}: {v!r}")
    return int(float(v))


def normal(row):
    """One order of Dhan's, in our words."""
    if not isinstance(row, dict) or not row.get("orderId") or not row.get("orderStatus"):
        raise RuntimeError(f"not Dhan's order shape: {str(row)[:300]}")
    return {"order_id": str(row["orderId"]), "status": str(row["orderStatus"]).upper(), "side": row.get("transactionType"),
            "security_id": str(row.get("securityId")), "correlation_id": row.get("correlationId"),
            "filled": int(float(row.get("filledQty") or 0)), "price": float(row.get("averageTradedPrice") or 0),
            "reason": str(row.get("omsErrorDescription") or "").strip(), "time": str(row.get("updateTime") or row.get("createTime") or "")}


class Broker:
    def __init__(self, token, client_id, lam=None, opener=None, sleep=time.sleep):
        self._headers = {"Accept": "application/json", "access-token": token, "client-id": client_id}
        self._lam, self._sleep = lam, sleep
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=ORDER_READ_TIMEOUT_SECONDS, context=SSL_CONTEXT))

    # ---- through the order server --------------------------------------------------------------------------------
    def _send(self, payload):
        """{"outcome", ...} - never raises: what is not known to have failed is `unknown`."""
        from botocore.exceptions import ClientError
        try:
            resp = (self._lam or lambda_client()).invoke(FunctionName=ORDER_SENDER_FUNCTION, InvocationType="RequestResponse",
                                                        Payload=json.dumps(payload).encode())
            body = resp["Payload"].read()
        except ClientError as exc:              # Lambda itself said no (throttled, no permission, no function): it never ran
            return {"outcome": "not_sent", "reason": f"{ORDER_SENDER_FUNCTION} was not run: {exc}"[:300]}
        except Exception as exc:  # noqa: BLE001 - a timeout or a dropped connection: it may have run
            return {"outcome": "unknown", "reason": f"no answer from {ORDER_SENDER_FUNCTION}: {exc!r}"[:300]}
        if resp.get("FunctionError"):
            return {"outcome": "unknown", "reason": f"{ORDER_SENDER_FUNCTION} failed: {body[:200]!r}"}
        try:
            out = json.loads(body)
        except ValueError:
            out = None
        if not isinstance(out, dict) or out.get("outcome") not in OUTCOMES or (out["outcome"] == "accepted" and not out.get("order_id")):
            return {"outcome": "unknown", "reason": f"{ORDER_SENDER_FUNCTION} gave no usable answer: {body[:200]!r}"}
        return out

    def place(self, request):
        return self._send({"action": "place", "order": request})

    def modify(self, order_id, quantity, price):
        return self._send({"action": "modify", "order_id": str(order_id), "quantity": int(quantity), "price": float(price)})

    def cancel(self, order_id):
        return self._send({"action": "cancel", "order_id": str(order_id)})

    # ---- reads, straight to Dhan ---------------------------------------------------------------------------------
    def _get(self, url, tries=3):
        for n in range(1, tries + 1):
            try:
                with self._open(urllib.request.Request(url, headers=self._headers, method="GET")) as resp:
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                err = f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}"
            except (OSError, ValueError) as exc:        # URLError and timeouts are OSError; ValueError = not JSON
                err = repr(exc)
            if n < tries:
                self._sleep(0.5 * n)
        raise RuntimeError(f"Dhan read {url.split('/v2')[-1]} failed {tries} times: {err}")

    def order(self, order_id):
        got = self._get(f"{DHAN_ORDERS_URL}/{order_id}", tries=1)       # polled: the next look is the retry
        got = got[0] if isinstance(got, list) and len(got) == 1 else got
        o = normal(got)
        if o["order_id"] != str(order_id):
            raise RuntimeError(f"asked Dhan for order {order_id}, got {o['order_id']}")
        return o

    def book(self):
        """Today's orders, every one of them (also those placed by hand)."""
        got = self._get(DHAN_ORDERS_URL)
        if not isinstance(got, list):
            raise RuntimeError(f"Dhan's order book is not a list: {str(got)[:300]}")
        return [normal(r) for r in got]

    def find(self, correlation_id):
        hits = [o for o in self.book() if o["correlation_id"] == correlation_id]
        if len(hits) > 1:
            raise RuntimeError(f"Dhan has {len(hits)} orders with the id {correlation_id} - check the Dhan app")
        return hits[0] if hits else None

    def held_units(self, security_id):
        """Units of this contract held now (0 = flat today, None = Dhan lists no position in it)."""
        got = self._get(DHAN_POSITIONS_URL)
        if not isinstance(got, list):
            raise RuntimeError(f"Dhan's positions are not a list: {str(got)[:300]}")
        mine = [r for r in got if str(r.get("securityId")) == str(security_id) and r.get("exchangeSegment") == OPTION_SEGMENT
                and r.get("productType") == PRODUCT_TYPE]
        return sum(_int(r, "netQty", "position") for r in mine) if mine else None

    def last_sale(self, security_id, since):
        """The newest filled sale of this contract after `since` ("YYYY-MM-DD HH:MM:SS", IST, as Dhan writes it), whoever
        placed it: by hand, Dhan's own square-off, or an order of ours whose answer was lost. None when there is none."""
        got = [o for o in self.book() if o["security_id"] == str(security_id) and o["side"] == "SELL" and o["status"] == "TRADED"
               and o["price"] > 0 and o["time"] >= since]
        return max(got, key=lambda o: o["time"]) if got else None
