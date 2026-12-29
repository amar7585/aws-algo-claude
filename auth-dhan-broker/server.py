"""
The order server - started with the token (Amar, 2026-12-28).

Dhan accepts live orders from one registered address only, and a Lambda's own
address changes. A small EC2 server holds the fixed address; order traffic will
leave through it. It runs in market hours only: THIS FUNCTION STARTS IT once
the day's token is stored, and daily-market-sentiment's evening brief stops it.
A holiday mints no token, so the server is not started either.

It comes LAST in the handler. By then the token is stored and the session
schedules are on, so nothing here can cost the day its token. A server that
does not start raises: error-notifier sends the reason to the phone, more than
an hour before the first possible trade on most days (09:36).

AWS CAN REFUSE A START. "InsufficientInstanceCapacity" means it has no free
machine of this size in the zone at that moment. Measured 2026-12-28: a start
was refused for about three minutes, then accepted. So that answer is retried;
anything else (a missing permission, no such server) raises at once.

The server is found by its tag, not its id, so a rebuilt server needs no change
here. The role may start only an instance carrying that tag.
"""

import logging
import time

from config import (
    ORDER_SERVER_RETRY_SECONDS,
    ORDER_SERVER_START_SECONDS,
    ORDER_SERVER_TAG,
)

logger = logging.getLogger()

# EC2 answers that a later try can clear.
_RETRYABLE = (
    "InsufficientInstanceCapacity",
    "IncorrectInstanceState",      # still stopping from the last session
    "InternalError",
    "RequestLimitExceeded",
    "ServiceUnavailable",
    "Unavailable",
)
_POLL_SECONDS = 3


class OrderServerError(RuntimeError):
    """The token is fine; the order server is not running."""


def _client():
    # Created here, not at import: a problem with EC2 must never stop the token.
    import boto3
    from botocore.config import Config

    return boto3.client(
        "ec2",
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
    )


def _find(ec2):
    """The one order server: its description as EC2 returns it."""
    pages = ec2.describe_instances(
        Filters=[
            {"Name": "tag:purpose", "Values": [ORDER_SERVER_TAG]},
            {"Name": "instance-state-name",
             "Values": ["pending", "running", "stopping", "stopped"]},
        ]
    )
    found = [i for r in pages["Reservations"] for i in r["Instances"]]
    if len(found) != 1:
        raise OrderServerError(
            f"expected one server tagged purpose={ORDER_SERVER_TAG}, found {len(found)}"
        )
    return found[0]


def _state(server):
    return server["State"]["Name"]


def _address(server):
    for interface in server.get("NetworkInterfaces", []):
        for entry in interface.get("Ipv6Addresses", []):
            return entry["Ipv6Address"]
    return None


def start_order_server(seconds_left=None, ec2=None, sleep=time.sleep, clock=time.monotonic):
    """Start the order server and wait until EC2 says it is running.

    `seconds_left` is what remains of this invocation; the tries stop before it
    runs out, so the reason is reported rather than lost to a timeout.
    Returns {"state", "was", "address", "tries", "seconds"}; raises
    OrderServerError when it is not running at the end.
    """
    began = clock()
    budget = ORDER_SERVER_START_SECONDS
    if seconds_left is not None:
        budget = min(budget, seconds_left)
    deadline = began + budget

    server_id, tries, was, reason = None, 0, None, "no time left in this run to try"
    dropped = None      # AWS's own words when it accepted a start and then dropped it
    try:
        ec2 = ec2 or _client()
        server = _find(ec2)
        server_id, was = server["InstanceId"], _state(server)
        while True:
            state = _state(server)
            if state == "running":
                result = {
                    "state": state,
                    "was": was,
                    "address": _address(server),
                    "tries": tries,
                    "seconds": round(clock() - began, 1),
                }
                logger.info("order server %s running: %s", server_id, result)
                return result
            if clock() >= deadline:
                break

            wait = _POLL_SECONDS
            if state == "stopped":
                # Also reached when a start was accepted and then fell back.
                why = server.get("StateReason") or {}
                if tries and why.get("Code", "").startswith("Server."):
                    dropped = "AWS accepted the start and dropped it: " + (why.get("Message") or why["Code"])
                tries += 1
                try:
                    ec2.start_instances(InstanceIds=[server_id])
                    reason = dropped or "AWS accepted the start, but the server is not running yet"
                except Exception as exc:  # noqa: BLE001 - sorted by EC2's own code
                    code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                    if code not in _RETRYABLE:
                        raise
                    reason = (
                        "AWS has no free machine of this size right now"
                        if code == "InsufficientInstanceCapacity" else code
                    ) + f" ({code})"
                    wait = ORDER_SERVER_RETRY_SECONDS
                    logger.warning("order server start try %d refused: %s", tries, code)
            else:
                reason = dropped or f"the server is still '{state}'"
            sleep(wait)
            server = _find(ec2)
    except OrderServerError as exc:
        reason = str(exc)
    except Exception as exc:  # noqa: BLE001 - reported below with what still works
        reason = f"{type(exc).__name__}: {exc}"

    by_hand = (
        f" Start it by hand: aws ec2 start-instances --region ap-south-1 --instance-ids {server_id}"
        if server_id else ""
    )
    raise OrderServerError(
        f"Token OK, order server NOT started: {reason}. "
        f"Tried {tries} time(s) in {clock() - began:.0f} s.{by_hand}"
    )
