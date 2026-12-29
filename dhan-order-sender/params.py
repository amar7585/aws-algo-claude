"""The Dhan token, from auth-dhan-broker's /algo/dhan/token - never minted here, never logged. A copy of
order-manager/params.py without the neon-access layer, and with SSM on its dual-stack name (no IPv4 here)."""

import base64
import json
import time

import boto3
from botocore.config import Config

from config import SSM_ENDPOINT, TOKEN_PARAMETER_NAME

_cache = {}


def _claims(token):
    parts = token.split(".")
    if len(parts) != 3:
        raise RuntimeError(f"dhan access token is not a three-part JWT ({len(parts)} segments)")
    return json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))


def read_token(client=None, now=None):
    """(token, client id). Kept in the warm environment until 10 minutes before it expires, for one hour at most (a new
    token is minted each morning). A dead token RAISES."""
    now = int(time.time() if now is None else now)
    c = _cache.get("token")
    if c and now < c["until"]:
        return c["token"], c["client_id"]
    ssm = client or boto3.client("ssm", endpoint_url=SSM_ENDPOINT,
                                 config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2}))
    record = json.loads(ssm.get_parameter(Name=TOKEN_PARAMETER_NAME, WithDecryption=True)["Parameter"]["Value"])
    token, expires_at = record.get("access_token"), record.get("expires_at")
    if not token or not expires_at:
        raise RuntimeError(f"{TOKEN_PARAMETER_NAME} must hold access_token and expires_at")
    if int(expires_at) <= now:
        raise RuntimeError(f"dhan token expired {now - int(expires_at)}s ago - auth-dhan-broker has not refreshed it")
    client_id = _claims(token).get("dhanClientId") or record.get("client_id")
    if not client_id:
        raise RuntimeError("the access token carries no dhanClientId claim")
    _cache["token"] = {"token": token, "client_id": str(client_id), "until": min(now + 3600, int(expires_at) - 600)}
    return token, str(client_id)
