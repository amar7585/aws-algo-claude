"""
The order servers - one of the two is started with the token (Amar, 2026-12-28; two servers since 2027-01-01).

Dhan accepts live orders from registered addresses only, and a Lambda's own
address changes. So a small EC2 server holds a fixed address, and order traffic
leaves through it. It runs in market hours only: THIS FUNCTION STARTS IT once
the day's token is stored, and daily-market-sentiment's evening brief stops it.
A holiday mints no token, so no server is started either.

TWO SERVERS IN TWO ZONES, BOTH KEPT OFF. Amar, 2027-01-01: "on both zone we will
keep server off and in morning we will start one if fail then try second that is
also failed then send message and at end of day stop both". A stopped server can
start only in its own zone, and AWS can have no free machine there: on
2027-01-01 zone 1b refused every start from 08:35 on while 1c had one. So:

    1b --started--> order traffic points at 1b
     |refused
    1c --started--> order traffic points at 1c
     |refused
    wait, go round again (ORDER_SERVER_START_SECONDS in all), then raise -> the phone

EACH SERVER HAS ITS OWN ADDRESS (an IPv6 range belongs to one zone), and both
are registered with Dhan. dhan-order-sender does not know which one is on: its
subnet has one route out, and starting a server POINTS THAT ROUTE AT IT. A
server that runs without the route carries nothing, so a failed route raises.

It comes LAST in the handler. By then the token is stored and the session
schedules are on, so nothing here can cost the day its token. Nothing started
raises: error-notifier sends the reason to the phone, more than an hour before
the first possible trade on most days.

The servers are found by their tag, not their ids, so a rebuilt server needs no
change here. The role may start only an instance carrying that tag, and may
change only that one route table.
"""

import logging
import time

from config import (
    ORDER_ROUTE_TABLE_ID,
    ORDER_SERVER_BOOT_SECONDS,
    ORDER_SERVER_RETRY_SECONDS,
    ORDER_SERVER_START_SECONDS,
    ORDER_SERVER_TAG,
    ORDER_SERVER_ZONES,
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
_BY_HAND = (
    "To try again by hand: aws lambda invoke --region ap-south-1 --function-name auth-dhan-broker "
    "--cli-binary-format raw-in-base64-out --payload '{\\\"only\\\":\\\"order_server\\\"}' out.json"
)


class OrderServerError(RuntimeError):
    """The token is fine; no order server is ready."""


def _client():
    # Created here, not at import: a problem with EC2 must never stop the token.
    import boto3
    from botocore.config import Config

    return boto3.client(
        "ec2",
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
    )


def _zone(server):
    return server["Placement"]["AvailabilityZone"]


def _state(server):
    return server["State"]["Name"]


def _describe(ec2):
    """Every order server, by zone, in the order they are tried."""
    pages = ec2.describe_instances(
        Filters=[
            {"Name": "tag:purpose", "Values": [ORDER_SERVER_TAG]},
            {"Name": "instance-state-name",
             "Values": ["pending", "running", "stopping", "stopped"]},
        ]
    )
    found = {}
    for server in (i for r in pages["Reservations"] for i in r["Instances"]):
        zone = _zone(server)
        if zone not in ORDER_SERVER_ZONES or zone in found:
            raise OrderServerError(
                f"server {server['InstanceId']} tagged purpose={ORDER_SERVER_TAG} is in {zone}: "
                f"one server is expected in each of {', '.join(ORDER_SERVER_ZONES)}"
            )
        found[zone] = server
    return {zone: found[zone] for zone in ORDER_SERVER_ZONES if zone in found}


def _start(ec2, zone, deadline, sleep, clock):
    """Start one server: (the running server, None, None) or (None, why not, can a later try help)."""
    give_up = min(deadline, clock() + ORDER_SERVER_BOOT_SECONDS)
    asked = False
    while True:
        server = _describe(ec2).get(zone)
        if server is None:
            return None, "the server is gone", False
        state = _state(server)
        if state == "running":
            return server, None, None
        if state == "stopped":
            why = server.get("StateReason") or {}
            if asked and why.get("Code", "").startswith("Server."):
                return None, "AWS accepted the start and dropped it: " + (why.get("Message") or why["Code"]), True
            if not asked:
                try:
                    ec2.start_instances(InstanceIds=[server["InstanceId"]])
                except Exception as exc:  # noqa: BLE001 - sorted by EC2's own code
                    code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                    logger.warning("order server %s: start refused: %s", zone, code or exc)
                    if code == "InsufficientInstanceCapacity":
                        return None, f"AWS has no free machine of this size ({code})", True
                    return None, code or f"{type(exc).__name__}: {exc}", code in _RETRYABLE
                asked = True
        if clock() >= give_up:
            return None, f"not running after the start, state '{state}'", True
        sleep(_POLL_SECONDS)


def _point_orders_at(ec2, zone, server):
    """Send the order traffic through this server. Returns its fixed address."""
    interface = server["NetworkInterfaces"][0]
    try:
        ec2.replace_route(
            RouteTableId=ORDER_ROUTE_TABLE_ID,
            DestinationIpv6CidrBlock="::/0",
            NetworkInterfaceId=interface["NetworkInterfaceId"],
        )
    except Exception as exc:  # noqa: BLE001 - said with what still works
        raise OrderServerError(
            f"Token OK, order server {zone} is running, but order traffic could NOT be pointed "
            f"at it: {type(exc).__name__}: {exc}"
        ) from exc
    return next((a["Ipv6Address"] for a in interface.get("Ipv6Addresses", [])), None)


def start_order_server(seconds_left=None, ec2=None, sleep=time.sleep, clock=time.monotonic):
    """Start the first order server that AWS lets start, and send the order traffic through it.

    `seconds_left` is what remains of this invocation; the tries stop before it
    runs out, so the reason is reported rather than lost to a timeout. A server
    that is already on is used as it is.
    Returns {"zone", "state", "was", "address", "tries", "seconds"}; raises
    OrderServerError when none is ready at the end.
    """
    began = clock()
    budget = ORDER_SERVER_START_SECONDS
    if seconds_left is not None:
        budget = min(budget, seconds_left)
    deadline = began + budget

    tries, reasons = 0, {}
    try:
        ec2 = ec2 or _client()
        servers = _describe(ec2)
        if not servers:
            raise OrderServerError(f"no server is tagged purpose={ORDER_SERVER_TAG}")
        for zone in ORDER_SERVER_ZONES:
            if zone not in servers:
                # The other one still starts. ERROR, so the phone says that there is no second server.
                logger.error("no order server found in %s - only %s can be started", zone, ", ".join(servers))

        ready = next(((z, s) for z, s in servers.items() if _state(s) == "running"), None)
        was = "running" if ready else "stopped"
        while ready is None and clock() < deadline:
            again = False
            for zone in servers:
                if clock() >= deadline:
                    break
                tries += 1
                server, reason, retry = _start(ec2, zone, deadline, sleep, clock)
                if server:
                    ready = (zone, server)
                    break
                reasons[zone] = reason
                again = again or retry
            if ready or not again:
                break
            sleep(ORDER_SERVER_RETRY_SECONDS)
        if ready:
            zone, server = ready
            address = _point_orders_at(ec2, zone, server)
            result = {
                "zone": zone, "state": "running", "was": was, "address": address,
                "tries": tries, "seconds": round(clock() - began, 1),
            }
            logger.info("order server %s ready: %s%s", server["InstanceId"], result,
                        f" - refused before it: {reasons}" if reasons else "")
            return result
        why = "; ".join(f"{z}: {r}" for z, r in reasons.items()) or "no time left in this run to try"
    except OrderServerError as exc:
        if str(exc).startswith("Token OK"):
            raise
        why = str(exc)
    except Exception as exc:  # noqa: BLE001 - reported below with what still works
        why = f"{type(exc).__name__}: {exc}"

    raise OrderServerError(
        f"Token OK, NO order server started: {why}. "
        f"{tries} start(s) tried in {clock() - began:.0f} s. {_BY_HAND}"
    )
