"""
Dhan DATA reads of the expiry playbook: the option chain (once, for the contracts' ids) and one quote a minute. No order API.

  * optionchain POST /v2/optionchain {UnderlyingScrip, UnderlyingSeg, Expiry} -> {"data": {"last_price", "oc":
                {"25750.000000": {"ce": {"security_id", ...}, "pe": {...}}}}}
  * quote       POST /v2/marketfeed/ohlc {"IDX_I": [13], "NSE_FNO": [ids]} -> {"data": {"IDX_I": {"13": {"last_price"}},
                "NSE_FNO": {"<id>": {"last_price"}}}} - keyed by the id AS A STRING, up to 1000 instruments a request
Paced and retried on a rate limit, as in order-manager/dhan.py. Any other failure or shape RAISES.
"""

import json
import logging
import time
import urllib.error
import urllib.request

from neon_access import SSL_CONTEXT

from config import (CHAIN_PACING_SECONDS, DHAN_RETRIES, DHAN_TIMEOUT_SECONDS, INSTRUMENT, MARKETFEED_OHLC_URL, OPTIONCHAIN_URL,
                    OPTION_SEGMENT, QUOTE_PACING_SECONDS)

logger = logging.getLogger()


class DhanClient:
    def __init__(self, token, client_id, sleep=time.sleep, clock=time.monotonic, opener=None):
        self._token, self._client_id = token, client_id
        self._sleep, self._clock = sleep, clock
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=DHAN_TIMEOUT_SECONDS, context=SSL_CONTEXT))
        self._last = {"chain": -1e9, "quote": -1e9}

    def _post(self, family, url, payload):
        pacing = CHAIN_PACING_SECONDS if family == "chain" else QUOTE_PACING_SECONDS
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "access-token": self._token, "client-id": self._client_id}
        for attempt in range(DHAN_RETRIES + 1):
            wait = pacing - (self._clock() - self._last[family])
            if wait > 0:
                self._sleep(wait)
            self._last[family] = self._clock()
            req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
            try:
                with self._open(req) as resp:
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                body = exc.read().decode()[:400]
                if (exc.code == 429 or "DH-904" in body) and attempt < DHAN_RETRIES:
                    logger.warning("dhan %s rate limited, retry %d", family, attempt + 1)
                    self._sleep(pacing * (2 ** attempt))
                    continue
                raise RuntimeError(f"dhan {url} -> HTTP {exc.code}: {body}") from exc
        raise RuntimeError(f"dhan {url} exhausted {DHAN_RETRIES} retries")

    def contracts(self, expiry):
        """({(strike, "CE" | "PE"): security_id}, Nifty) of one expiry (an ISO date)."""
        payload = self._post("chain", OPTIONCHAIN_URL, {"UnderlyingScrip": int(INSTRUMENT["security_id"]),
                                                         "UnderlyingSeg": INSTRUMENT["exchange_segment"], "Expiry": str(expiry)[:10]})
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get("oc"), dict) or not data["oc"] or not data.get("last_price"):
            raise RuntimeError(f"option chain for {expiry} is not the measured shape: {json.dumps(payload)[:300]}")
        legs = {}
        for key, pair in data["oc"].items():
            for side in ("ce", "pe"):
                leg = (pair or {}).get(side) or {}
                if leg.get("security_id"):
                    legs[(int(round(float(key))), side.upper())] = str(leg["security_id"])
        if not legs:
            raise RuntimeError(f"option chain for {expiry} names no contract")
        return legs, float(data["last_price"])

    def prices(self, option_ids):
        """(Nifty, {option id: last price}) in ONE request. No Nifty price RAISES; an option without one is left out."""
        nid, nseg = INSTRUMENT["security_id"], INSTRUMENT["exchange_segment"]
        payload = self._post("quote", MARKETFEED_OHLC_URL, {nseg: [int(nid)], OPTION_SEGMENT: sorted(int(i) for i in set(option_ids))})
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get(nseg), dict) or not isinstance(data.get(OPTION_SEGMENT), dict):
            raise RuntimeError(f"marketfeed/ohlc is not the measured shape: {json.dumps(payload)[:300]}")
        px = lambda seg, i: float((data[seg].get(str(i)) or {}).get("last_price") or 0)  # noqa: E731
        if px(nseg, nid) <= 0:
            raise RuntimeError(f"no live Nifty price in marketfeed/ohlc: {json.dumps(data[nseg])[:200]}")
        return px(nseg, nid), {str(i): px(OPTION_SEGMENT, i) for i in option_ids if px(OPTION_SEGMENT, i) > 0}
