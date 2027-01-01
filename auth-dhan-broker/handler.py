"""
Dhan Broker Auth — AWS Lambda function

Mints a DhanHQ v2 access token and stores it in SSM Parameter Store, so the
session functions never have to authenticate themselves.

    weekday? ──no──▶ skip
       │yes
    holiday? ──yes──▶ DISABLE daily + intraday schedules ──▶ skip
       │no
    TOTP ──▶ POST /app/generateAccessToken ──▶ write /algo/dhan/token
                                          ├──▶ "Invalid TOTP" ──▶ wait 5 min, fresh code, retry (×2)
                                          ├──▶ any other refusal, or the last retry ──▶ raise
                                          └──▶ ENABLE daily + intraday schedules
                                                 └──▶ START an order server: 1b, else 1c (last)

Trigger: EventBridge Scheduler, one schedule per weekday, Asia/Kolkata —
Mon 07:30, Tue 07:45, Wed 08:00, Thu 08:15, Fri 08:30. A token lives exactly
24 hours from its mint, so a run at the same time every day lands on the moment
the previous token dies. Each day's slot is five minutes after the previous
day's last retry (slot, +5, +10), so it always comes after yesterday's token
has died (Amar's call, 2026-11-04 — see README "Schedule"). Every attempt ends
before the 09:00 pre-open; the last retry of the latest slot is ~08:41.

THIS FUNCTION DECIDES WHETHER THE DAY HAPPENS. It is the only thing that runs
before the session on every weekday, holiday included — a holiday IS a weekday,
so the MON-FRI cron still fires and the decision point is symmetric: disable on
a holiday, enable on a trading day. The session functions are therefore never
invoked on a holiday rather than invoked and skipping.

That concentration is deliberate and costs little, because this function is
already a hard dependency of the whole day: every consumer calls
read_token_record(), which RAISES on a missing or expired token. A morning
where auth fails is already a dead day, alarmed by error-notifier. Attaching
the schedule decision to it adds no new way to lose a session.

WHY A HOLIDAY IS AN ABSENT ROW. algo.trading_holiday stores closures only, so
"not in the table" means a normal session. A calendar nobody reseeded keeps the
system trading — a few no-op invocations — rather than making it go quiet,
which nothing here can detect: no alarm in this system can see a function that
was never invoked. See trading-calendar/README.md.

Weekends are skipped because nothing trades then; Monday simply mints a fresh
token like any other weekday. There is no renew path, and dhan.py records why.

Module layout:
    config.py     parameter names, URLs, the managed schedule names
    params.py     SSM — writes the token record, reads the Telegram config
    dhan.py       TOTP, generateAccessToken, the JWT expiry claim
    db.py         the trading-holiday reads
    notify.py     the holiday notice
    schedules.py  switching the session schedules on and off
    server.py     starting one of the two order servers, after everything else (2026-12-28, two since 2027-01-01)
    handler.py    the order those happen in, which is the load-bearing part

Packaging notes:
  - stdlib, boto3 (pre-installed in the runtime), and the neon-db-driver +
    neon-access layers. THIS FUNCTION USED TO NEED NO LAYERS AT ALL, and the
    holiday read is what changed that: it now also needs NEON_CONNECTION_STRING
    and so ssm:GetParameter + kms:Decrypt, which had been removed here on the
    grounds that this function only writes. Both layer ARNs are pinned and must
    be repointed together when either is republished.

Conventions:
  - expires_at is epoch seconds, read from the JWT's own `exp` claim — see
    dhan.py for what the API's own expiryTime string does instead.
  - Nothing here logs or returns the token. Only its prefix and expiry are
    logged; consumers read the token from the parameter.
"""

import json
import logging
import os
import time

from neon_access import connect, read_neon_connection_string, today_ist

from config import (
    HTTP_TIMEOUT_SECONDS,
    TOKEN_PARAMETER_NAME,
    TOTP_RETRIES,
    TOTP_RETRY_DELAY_SECONDS,
)
from db import holiday_for, next_trading_day
from dhan import InvalidTOTPError, generate_token, token_expiry_epoch
from notify import format_holiday_notice, send_telegram
from params import write_stored_token
from schedules import set_managed_schedules
from server import start_order_server

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# What one more attempt needs beyond its wait: the request itself, then the
# SSM write and the seven schedule calls.
_ATTEMPT_HEADROOM_SECONDS = HTTP_TIMEOUT_SECONDS + 15

# Kept free at the end of the run, so an order server that will not start is
# reported by its own error and not by a Lambda timeout.
_SERVER_HEADROOM_SECONDS = 30


def _generate_with_retry(client_id, pin, totp_secret, context):
    """generate_token, retried on "Invalid TOTP" only, TOTP_RETRY_DELAY_SECONDS apart.

    Each try computes a fresh code. A failed try is logged as a WARNING, which
    error-notifier's filter does not match, so the alarm comes once, from the
    final raise. If the invocation has too little time left for another wait
    and try (the timeout was not raised with the code), it raises now rather
    than being killed mid-sleep.
    """
    attempts = TOTP_RETRIES + 1
    for attempt in range(1, attempts + 1):
        try:
            token = generate_token(client_id, pin, totp_secret)
            if attempt > 1:
                logger.info("Invalid TOTP cleared on attempt %d of %d", attempt, attempts)
            return token
        except InvalidTOTPError as exc:
            if attempt == attempts:
                raise InvalidTOTPError(
                    "Invalid TOTP on all %d attempts, %d s apart. Last answer: %s"
                    % (attempts, TOTP_RETRY_DELAY_SECONDS, exc)
                ) from exc
            needed = TOTP_RETRY_DELAY_SECONDS + _ATTEMPT_HEADROOM_SECONDS
            left = context.get_remaining_time_in_millis() / 1000 if context else needed
            if left < needed:
                raise InvalidTOTPError(
                    "Invalid TOTP on attempt %d of %d, and only %.0f s are left in "
                    "this invocation where a retry needs %d - raise the function "
                    "timeout. Last answer: %s" % (attempt, attempts, left, needed, exc)
                ) from exc
            logger.warning(
                "attempt %d of %d: %s - retrying in %d s",
                attempt, attempts, exc, TOTP_RETRY_DELAY_SECONDS,
            )
            time.sleep(TOTP_RETRY_DELAY_SECONDS)


def _server_seconds(context):
    """What this invocation can still spend on the order servers."""
    return context.get_remaining_time_in_millis() / 1000 - _SERVER_HEADROOM_SECONDS if context else None


def lambda_handler(event, context):
    """EventBridge Scheduler entry point.

    Raises on failure so the invocation is recorded as an error and
    error-notifier reports it. The only retry is _generate_with_retry's — the
    function's async retries are 0. Returns metadata only — never the token;
    consumers read that from the parameter.
    """
    started = time.time()

    # By hand only, after a morning when no order server could be started: that
    # step alone, with today's token left as it is (2027-01-01).
    if (event or {}).get("only") == "order_server":
        return {"status": "success", "only": "order_server", "order_server": start_order_server(_server_seconds(context))}

    today = today_ist()

    # Only reachable by hand: the cron is MON-FRI. The session schedules are
    # MON-FRI too, so a weekend run has nothing to switch and mints no token.
    if today.weekday() >= 5:
        logger.info("%s is a %s - not a trading day", today, today.strftime("%A"))
        return {
            "status": "skipped_non_trading_day",
            "date": today.isoformat(),
            "reason": "weekend",
        }

    conn = connect(read_neon_connection_string())
    try:
        holiday = holiday_for(conn, today)
        # Read on the same connection rather than reopening one for the
        # notice: Neon autosuspends, and this is the cold wake-up of the day.
        next_session = next_trading_day(conn, today) if holiday else None
    finally:
        try:
            conn.close()
        except Exception:
            pass

    if holiday:
        # Schedules go off FIRST, and no token is minted: nothing will run
        # today that could use one, and it would be long expired before the
        # next session anyway. The notice comes after, because the gate is the
        # job — a Telegram outage must not leave the schedules armed.
        schedules = set_managed_schedules("DISABLED")
        logger.info("%s is a holiday (%s) - session schedules disabled", today, holiday)
        send_telegram(format_holiday_notice(today, holiday, next_session, schedules))
        return {
            "status": "skipped_non_trading_day",
            "date": today.isoformat(),
            "reason": "holiday",
            "holiday": holiday,
            "next_session": next_session.isoformat() if next_session else None,
            "schedules": schedules,
        }

    # Read here rather than at the top so a holiday still disables the
    # schedules on a day when one of these is missing.
    client_id = os.environ["DHAN_CLIENT_ID"]
    pin = os.environ["DHAN_PIN"]
    totp_secret = os.environ["DHAN_TOTP_SECRET"]

    access_token = _generate_with_retry(client_id, pin, totp_secret, context)
    expires_at = token_expiry_epoch(access_token)
    record = write_stored_token(access_token, expires_at)

    # Armed only once the token is stored. The other order would switch the
    # session schedules on against a token that was never refreshed, turning a
    # recoverable auth failure into a day of failing invocations.
    schedules = set_managed_schedules("ENABLED")

    result = {
        "status": "success",
        "source": "totp",
        "date": today.isoformat(),
        "schedules": schedules,
        "expires_at": expires_at,
        "expires_in_hours": round((expires_at - time.time()) / 3600, 2),
        "parameter": TOKEN_PARAMETER_NAME,
        "refreshed_at": record["refreshed_at"],
        "elapsed_seconds": round(time.time() - started, 2),
    }
    logger.info(
        "dhan token refreshed: %s (token %s...)", json.dumps(result), access_token[:12]
    )

    # LAST, and only on a trading day with a stored token. If it fails it raises
    # (error-notifier tells the phone) - the token and the schedules above are
    # already in place, and nothing re-runs this function: its async retries are 0.
    result["order_server"] = start_order_server(_server_seconds(context))
    return result
