"""
Telegram delivery for order-manager - the trade messages, sent only when a step is applied.

A copy of strategy-range-liquidity-sweep/notify.py (itself trimmed from
daily-market-sentiment's) rather than a shared module: a pure urllib call with no
extra dependency.

THE TEXT IS phone.py's (2026-12-21; until then the playbook's, word for word). The
handler sends it once, when the step is applied, inside the same transaction as the
position update, so the message and the record always agree. A refused send raises,
the update rolls back, and the caller's retry sends it again.

FORMATTING: a phone.Message carries `.html` (bold, Telegram's HTML mode) and `.silent`
(no sound: SL moved, a skipped trade). When Telegram refuses the HTML (HTTP 400) the
same words go once more as plain text, logged at ERROR - a formatting problem never
costs the message or undoes the step. A plain str is sent as plain text, with sound.

Reads /algo/telegram/brief (bot_token + chat_id), the same parameter the daily brief
uses - its own grant (iam/order-manager-role.algo-ssm-read.json), never borrowed.
"""

import json
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request

import boto3

from config import HTTP_TIMEOUT_SECONDS, TELEGRAM_PARAMETER_NAME

logger = logging.getLogger()

SSL_CONTEXT = ssl.create_default_context()

_ssm = boto3.client("ssm")
_config = {}


def read_telegram_config():
    if not _config:
        raw = _ssm.get_parameter(Name=TELEGRAM_PARAMETER_NAME, WithDecryption=True)["Parameter"]["Value"]
        parsed = json.loads(raw)
        token, chat_id = parsed.get("bot_token"), parsed.get("chat_id")
        if not token or not chat_id:
            raise RuntimeError(f"{TELEGRAM_PARAMETER_NAME} must hold bot_token and chat_id")
        _config.update(token=token, chat_id=chat_id)
    return _config["token"], _config["chat_id"]


def _post(token, chat_id, text, silent, parse_mode=None):
    fields = {"chat_id": str(chat_id), "text": text, "disable_web_page_preview": "true"}
    if parse_mode:
        fields["parse_mode"] = parse_mode
    if silent:
        fields["disable_notification"] = "true"
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                     data=urllib.parse.urlencode(fields).encode(), method="POST")
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS, context=SSL_CONTEXT) as response:
        body = json.loads(response.read().decode())
    if not body.get("ok"):
        raise RuntimeError(f"telegram refused the message: {body}")


def send_telegram(text):
    token, chat_id = read_telegram_config()
    formatted, silent = getattr(text, "html", ""), bool(getattr(text, "silent", False))
    if formatted:
        try:
            _post(token, chat_id, formatted, silent, "HTML")
            logger.info("message delivered to chat %s%s", chat_id, " (silent)" if silent else "")
            return
        except urllib.error.HTTPError as exc:
            if exc.code != 400:
                raise
            logger.error("telegram refused the formatted message (HTTP 400: %s) - sending it as plain text",
                         exc.read().decode(errors="replace")[:300])
    _post(token, chat_id, str(text), silent)
    logger.info("message delivered to chat %s%s", chat_id, " (silent)" if silent else "")
