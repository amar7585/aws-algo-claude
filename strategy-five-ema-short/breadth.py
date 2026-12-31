"""
How many of the Nifty 50 stocks are up and how many are down on the day, at this moment (Amar 2026-12-31).

    POST /v2/marketfeed/ohlc {"NSE_EQ": [ids]} -> {"data": {"NSE_EQ": {"<id>": {"last_price", "ohlc": {"close"}}}}}
    up = last_price above ohlc.close (the previous day's close), down = below it; counted as intraday-market-sentiment does.

The short needs MORE STOCKS DOWN THAN UP. A stock without a usable quote is counted against the short: it is taken only when
the unread stocks could not have changed the answer. (On 1,631 live readings none was ever missing.)
Any failure RAISES: the handler then takes no trade.
"""

import json
import logging
import time
import urllib.error
import urllib.request

from neon_access import SSL_CONTEXT

from config import MARKETFEED_OHLC_URL, QUOTE_TIMEOUT_SECONDS, QUOTE_TRIES, QUOTE_WAIT_SECONDS

logger = logging.getLogger()


def quotes(roster, token, client_id, opener=None, sleep=time.sleep):
    """Dhan's `data` block for every stock of the roster. A rate limit, a timeout or a server error is tried again."""
    ids = {}
    for segment, sid in roster:
        ids.setdefault(segment, []).append(int(sid))
    body = json.dumps({k: sorted(v) for k, v in ids.items()}).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "access-token": token, "client-id": client_id}
    opener = opener or (lambda req: urllib.request.urlopen(req, timeout=QUOTE_TIMEOUT_SECONDS, context=SSL_CONTEXT))
    err = None
    for n in range(QUOTE_TRIES):
        if n:
            sleep(QUOTE_WAIT_SECONDS)
        try:
            with opener(urllib.request.Request(MARKETFEED_OHLC_URL, data=body, headers=headers, method="POST")) as resp:
                payload = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            text = exc.read().decode(errors="replace")[:200]
            err = f"HTTP {exc.code}: {text}"
            if exc.code != 429 and exc.code < 500 and "DH-904" not in text:
                break                       # a refusal: asking again gives the same answer
        except (OSError, ValueError) as exc:        # timeouts and URLError are OSError; ValueError = not JSON
            err = repr(exc)
        else:
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, dict) and all(isinstance(data.get(k), dict) for k in ids):
                return data
            err = f"not the measured shape: {json.dumps(payload)[:200]}"
        logger.warning("quote of the %d stocks, try %d: %s", len(roster), n + 1, err)
    raise RuntimeError(f"no quote of the {len(roster)} stocks: {err}")


def count(roster, data):
    """{"up", "down", "flat", "unread"} of the roster."""
    out = {"up": 0, "down": 0, "flat": 0, "unread": 0}
    for segment, sid in roster:
        q = data[segment].get(sid) or {}
        try:
            last, prev = float(q.get("last_price") or 0), float((q.get("ohlc") or {}).get("close") or 0)
        except (AttributeError, TypeError, ValueError):
            last = prev = 0
        out["unread" if last <= 0 or prev <= 0 else "up" if last > prev else "down" if last < prev else "flat"] += 1
    if out["unread"] == len(roster):
        raise RuntimeError(f"not one of the {len(roster)} stocks has a usable quote")
    return out


def refusal(n):
    """Why this count takes no short, or None when it allows it."""
    if n["down"] > n["up"] + n["unread"]:
        return None
    return f"{n['up']} stocks up, {n['down']} down" + (f", {n['unread']} could not be read" if n["unread"] else "") + \
        ": a short needs more down than up"
