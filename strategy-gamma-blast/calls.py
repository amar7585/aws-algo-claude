"""
The two functions this playbook calls, one SYNCHRONOUS invoke each:

    ask()   risk-manager: may I buy? / must I get out?   It owns every limit. No usable answer RAISES = no buy
    send()  order-manager: the one writer of the trades. No usable answer RAISES; a repeated step is a `duplicate`

The role needs lambda:InvokeFunction on these two functions only.
"""

import json

import boto3

from config import (ASK_VERSION, INSTRUMENT, MINUTE_SOURCE, ORDER_MANAGER_CONTRACT_VERSION, ORDER_MANAGER_FUNCTION, PLAYBOOK,
                    RISK_MANAGER_FUNCTION)

_client = {}
OK = ("applied", "duplicate", "rejected_stored", "ignored")
FORCES = (None, "TIME EXIT", "DAILY LOSS EXIT", "KILL SWITCH EXIT")


def _invoke(function, payload, what, client=None):
    lam = client or _client.setdefault("lambda", boto3.client("lambda"))
    resp = lam.invoke(FunctionName=function, InvocationType="RequestResponse", Payload=json.dumps(payload).encode())
    body = resp["Payload"].read()
    if resp.get("StatusCode") != 200 or resp.get("FunctionError"):
        raise RuntimeError(f"{function} failed on {what}: StatusCode {resp.get('StatusCode')}, {resp.get('FunctionError')}: {body[:500]!r}")
    return json.loads(body), body


def ask(question, session_start, mark, nifty, client=None):
    """`question` = "entry" (may I buy?) or "holding" (must I get out?). -> {"allow", "force", "why", ...}"""
    a, body = _invoke(RISK_MANAGER_FUNCTION, {"source": MINUTE_SOURCE, "ask_version": ASK_VERSION, "ask": question, "playbook": PLAYBOOK,
                      "instrument": dict(INSTRUMENT), "session_start": int(session_start), "minute_ts": int(mark),
                      "index_price": float(nifty)}, f"the question {question!r}", client)
    if not isinstance(a, dict) or a.get("ask_version") != ASK_VERSION or a.get("ask") != question or not isinstance(a.get("allow"), bool) \
            or a.get("force", "missing") not in FORCES:
        raise RuntimeError(f"risk-manager gave no usable answer to {question!r}: {body[:500]!r}")
    return a


def send(signal, client=None):
    a, body = _invoke(ORDER_MANAGER_FUNCTION, {"contract_version": ORDER_MANAGER_CONTRACT_VERSION, "signal": signal},
                      f"{signal['kind']} (entry {signal['entry_ts']}, minute {signal['candle_ts']})", client)
    if not isinstance(a, dict) or a.get("result") not in OK:
        raise RuntimeError(f"order-manager gave no usable answer for {signal['kind']}: {body[:500]!r}")
    return a
