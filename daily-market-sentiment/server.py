"""
The order servers - stopped with the evening brief (Amar, 2026-12-28; both of them since 2027-01-01).

auth-dhan-broker starts one of the two servers (zone 1b, else 1c) once the day's
token is stored; the ~15:45 evening run stops BOTH - "at end of day stop both" -
whichever of them is on, and says so in the brief. The stop comes FIRST in that
run and never raises: a failed brief cannot leave a server on, and a failed stop
cannot cost the brief - it is a line in the message and an ERROR in the log. One
server that will not stop does not keep the other one on.

NEVER BEFORE 15:30. The evening brief is also run by hand to test it, once in
the middle of a session (2026-11-23, 11:00). Stopping the server then would cut
the way out for live orders, so the clock decides, not the event.

The servers are found by their tag. The role may stop only an instance with that tag.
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


def _zone(server):
    return server["Placement"]["AvailabilityZone"]


def _find(ec2):
    """{id: server} of every order server, in zone order."""
    pages = ec2.describe_instances(
        Filters=[
            {"Name": "tag:purpose", "Values": [ORDER_SERVER_TAG]},
            {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
        ]
    )
    found = sorted((i for r in pages["Reservations"] for i in r["Instances"]), key=_zone)
    if not found:
        raise RuntimeError(f"no server is tagged purpose={ORDER_SERVER_TAG}")
    return {server["InstanceId"]: server for server in found}


def stop_order_server(ec2=None, now=None, sleep=time.sleep, clock=time.monotonic):
    """
    Stop the order servers and wait until EC2 says that they are off.

    Returns (line for the message, whether it is news): ("Order server: off", True).
    The line is None before 15:30 IST, when nothing is done. Never raises.
    """
    hour = ist_datetime(now if now is not None else now_epoch()).time()
    if hour < datetime.time.fromisoformat(ORDER_SERVER_STOP_FROM):
        logger.info("order servers left alone: it is %s, before %s", hour.strftime("%H:%M"), ORDER_SERVER_STOP_FROM)
        return None, False
    began, asked, failed = clock(), [], {}
    try:
        ec2 = ec2 or _client()
        servers = _find(ec2)
        for sid, server in servers.items():
            if server["State"]["Name"] == "stopped":
                continue
            asked.append(sid)
            try:
                ec2.stop_instances(InstanceIds=[sid])
            except Exception as exc:  # noqa: BLE001 - the other server is still stopped
                failed[sid] = f"{type(exc).__name__}: {exc}"
        if not asked:
            logger.info("order servers %s were already off", ", ".join(servers))
            return "Order server: off (it was already off)", False
        while True:
            left = [s for s in asked if s not in failed and servers[s]["State"]["Name"] != "stopped"]
            if not left or clock() - began >= ORDER_SERVER_STOP_SECONDS:
                break
            sleep(_POLL_SECONDS)
            servers = {**servers, **_find(ec2)}
        failed.update({s: f"not off after {ORDER_SERVER_STOP_SECONDS} s" for s in left})
        if not failed:
            logger.info("order server %s off in %.0f s", ", ".join(asked), clock() - began)
            return "Order server: off", True
        said = []
        for sid, why in failed.items():
            zone, state = _zone(servers[sid]), servers[sid]["State"]["Name"]
            logger.error("order server %s (%s) STOP FAILED, last state '%s': %s", sid, zone, state, why)
            said.append(f"{zone} {'still running' if state == 'running' else f'state {state}'}")
        return f"Order server: STOP FAILED, {', '.join(said)}", True
    except Exception as exc:  # noqa: BLE001 - said in the brief and in the log
        logger.error("order server STOP FAILED: %s: %s", type(exc).__name__, exc)
        return "Order server: STOP FAILED, state unknown", True
