"""Telegram delivery."""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from neon_access import SSL_CONTEXT, ist_datetime

from config import HTTP_TIMEOUT_SECONDS
from params import read_telegram_config

logger = logging.getLogger()


def format_brief(instrument, sentiment):
    described = ist_datetime(sentiment["trade_date"])
    lines = [
        f"{instrument['trading_symbol']} daily read - {described:%a %d %b %Y}",
        "",
        sentiment["regime"].upper(),
        f"structure {sentiment['structure']}  volatility {sentiment['volatility']}",
        "",
        f"prev day   H {sentiment['pd_high']:.2f}  L {sentiment['pd_low']:.2f}  "
        f"C {sentiment['pd_close']:.2f}",
        f"rsi {sentiment['rsi']:.2f}",
        f"sma 9/50/100/200  {sentiment['sma9']:.0f} / {sentiment['sma50']:.0f} / "
        f"{sentiment['sma100']:.0f} / {sentiment['sma200']:.0f}",
    ]
    if sentiment.get("vix") is not None:
        lines.append(f"india vix  {sentiment['vix']:.2f}")
    if sentiment.get("price") is not None:
        lines += [
            "",
            f"today open {sentiment['price']:.2f}",
            f"expected move +/- {sentiment['expected_move']:.2f}  "
            f"-> {sentiment['lower_volatility']:.2f} .. "
            f"{sentiment['upper_volatility']:.2f}",
        ]
    if sentiment.get("min15_high") is not None:
        lines.append(
            f"15-min range {sentiment['min15_low']:.2f} .. "
            f"{sentiment['min15_high']:.2f}"
        )
    lines += ["", "Not a trade recommendation."]
    return "\n".join(lines)


def _post(token, chat_id, text, parse_mode=None):
    fields = {"chat_id": str(chat_id), "text": text, "disable_web_page_preview": "true"}
    if parse_mode:
        fields["parse_mode"] = parse_mode
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=urllib.parse.urlencode(fields).encode(), method="POST"
    )
    with urllib.request.urlopen(
        request, timeout=HTTP_TIMEOUT_SECONDS, context=SSL_CONTEXT
    ) as response:
        body = json.loads(response.read().decode())
    if not body.get("ok"):
        raise RuntimeError(f"telegram refused the message: {body}")


def send_telegram(text):
    """A phone.Message goes in Telegram's HTML mode (bold, the ladder, the tap-to-open block); if Telegram refuses the
    HTML (HTTP 400) the same words go once more as plain text, logged at ERROR. A plain str goes as plain text."""
    token, chat_id = read_telegram_config()
    formatted = getattr(text, "html", "")
    if formatted:
        try:
            _post(token, chat_id, formatted, "HTML")
            logger.info("telegram brief delivered to chat %s", chat_id)
            return
        except urllib.error.HTTPError as exc:
            if exc.code != 400:
                raise
            logger.error("telegram refused the formatted brief (HTTP 400: %s) - sending it as plain text",
                         exc.read().decode(errors="replace")[:300])
    _post(token, chat_id, str(text))
    logger.info("telegram brief delivered to chat %s", chat_id)
