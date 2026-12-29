"""
The order server - stopped with the evening brief (Amar, 2026-12-28).

auth-dhan-broker starts the server once the day's token is stored; the ~15:45
evening run stops it and says so in the brief. The stop comes FIRST in that run
and never raises: a failed brief cannot leave the server on, and a failed stop
cannot cost the brief - it is a line in the message and an ERROR in the log.

NEVER BEFORE 15:30. The evening brief is also run by hand to test it, once in
the middle of a session (2026-11-23, 11:00). Stopping the server then would cut
the way out for live orders, so the clock decides, not the event.

The server is found by its tag. The role may stop only an instance with that tag.
"""

import datetime
import logging
import time

from neon_access import ist_datetime, now_epoch

from config import ORDER_SERVER_STOP_FROM, ORDER_SERVER_STOP_SECONDS, ORDER_SERVER_TAG

logger = logging.getLogger()
_POLL_SECONDS = 3


def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "ec2", config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2})
    )


def _find(ec2):
    pages = ec2.describe_instances(
        Filters=[
            {"Name": "tag:purpose", "Values": [ORDER_SERVER_TAG]},
            {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
        ]
    )
    found = [i for r in pages["Reservations"] for i in r["Instances"]]
    if len(found) != 1:
        raise RuntimeError(f"expected one server tagged purpose={ORDER_SERVER_TAG}, found {len(found)}")
    return found[0]


def stop_order_server(ec2=None, now=None, sleep=time.sleep, clock=time.monotonic):
    """
    Stop the order server and wait until EC2 says it is off.

    Returns (line for the message, whether it is news): ("Order server: off", True).
    The line is None before 15:30 IST, when nothing is done. Never raises.
    """
    hour = ist_datetime(now if now is not None else now_epoch()).time()
    if hour < datetime.time.fromisoformat(ORDER_SERVER_STOP_FROM):
        logger.info("order server left alone: it is %s, before %s", hour.strftime("%H:%M"), ORDER_SERVER_STOP_FROM)
        return None, False
    began, state = clock(), "unknown"
    try:
        ec2 = ec2 or _client()
        server = _find(ec2)
        state = server["State"]["Name"]
        if state == "stopped":
            logger.info("order server %s was already off", server["InstanceId"])
            return "Order server: off (it was already off)", False
        ec2.stop_instances(InstanceIds=[server["InstanceId"]])
        while state != "stopped" and clock() - began < ORDER_SERVER_STOP_SECONDS:
            sleep(_POLL_SECONDS)
            state = _find(ec2)["State"]["Name"]
        if state != "stopped":
            raise RuntimeError(f"not off after {ORDER_SERVER_STOP_SECONDS} s")
        logger.info("order server %s off in %.0f s", server["InstanceId"], clock() - began)
        return "Order server: off", True
    except Exception as exc:  # noqa: BLE001 - said in the brief and in the log
        logger.error("order server STOP FAILED, last state '%s': %s: %s", state, type(exc).__name__, exc)
        return f"Order server: STOP FAILED, {'still running' if state == 'running' else f'state {state}'}", True
