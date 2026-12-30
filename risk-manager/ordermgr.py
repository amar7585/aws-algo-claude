"""
The call to order-manager from risk-manager (P2b): one signal per SYNCHRONOUS invoke - the kill-switch closes, and since 2026-12-30
SOLD OUTSIDE (reconcile.py: a real trade that Dhan shows as already sold; it sends no order).

order-manager is the one common order manager and the only writer of algo.position_master.
risk-manager hands it each kill-switch close and waits for the answer: applied, duplicate,
rejected_stored or ignored. Anything else - a refused invoke, a FunctionError (order-manager
raised), a missing answer - RAISES here, so this run fails loudly and Lambda's retry runs the
tick again; order-manager answers `duplicate` for whatever it already applied.

Its role needs lambda:InvokeFunction on order-manager's ARN only
(iam/risk-manager-role.invoke.json).
"""

import json
import logging

import boto3

from config import ORDER_MANAGER_CONTRACT_VERSION, ORDER_MANAGER_FUNCTION, SOLD_OUTSIDE_TIMEOUT_SECONDS

logger = logging.getLogger()
_client = {}
OK = ("applied", "duplicate", "rejected_stored", "ignored")


def send(signal, client=None):
    lam = client or _client.setdefault("lambda", boto3.client("lambda"))
    payload = json.dumps({"contract_version": ORDER_MANAGER_CONTRACT_VERSION, "signal": signal}).encode()
    resp = lam.invoke(FunctionName=ORDER_MANAGER_FUNCTION, InvocationType="RequestResponse", Payload=payload)
    body = resp["Payload"].read()
    if resp.get("StatusCode") != 200 or resp.get("FunctionError"):
        raise RuntimeError(f"order-manager refused {signal['kind']} (entry {signal['entry_ts']}, candle "
                           f"{signal['candle_ts']}): StatusCode {resp.get('StatusCode')}, {resp.get('FunctionError')}: "
                           f"{body[:500]!r}")
    answer = json.loads(body)
    if not isinstance(answer, dict) or answer.get("result") not in OK:
        raise RuntimeError(f"order-manager gave no usable answer for {signal['kind']}: {body[:500]!r}")
    return answer


def send_soon(signal):
    """The same call, given up after SOLD_OUTSIDE_TIMEOUT_SECONDS and never repeated by boto3: this run still has an SL to pass on.
    order-manager may finish it all the same - the caller reads the positions again."""
    if "soon" not in _client:
        from botocore.config import Config
        _client["soon"] = boto3.client("lambda", config=Config(connect_timeout=3, read_timeout=SOLD_OUTSIDE_TIMEOUT_SECONDS,
                                                               retries={"total_max_attempts": 1}))
    return send(signal, _client["soon"])
