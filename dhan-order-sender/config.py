"""dhan-order-sender configuration."""

import os

DHAN_HOST = os.environ.get("DHAN_HOST", "api.dhan.co").strip()
ORDERS_PATH = "/v2/orders"
GET_IP_PATH = "/v2/ip/getIP"

TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")
# This function has no IPv4 way out: SSM is reached on its dual-stack name.
SSM_ENDPOINT = os.environ.get("SSM_ENDPOINT", "https://ssm.ap-south-1.api.aws")

CONNECT_TIMEOUT_SECONDS = 2.5   # per try. Nothing has been sent until the connection stands, so connecting is retried
CONNECT_TRIES = 2
ANSWER_TIMEOUT_SECONDS = 7      # after the request has left: NEVER retried here (a second try could be a second order)

# What this function lets through, whoever calls it. The buy cap is one NIFTY lot (65 units); a sale has no cap, so a
# trade can always be closed. A new exchange lot size needs this changed, or every buy is refused.
MAX_BUY_UNITS = int(os.environ.get("MAX_BUY_UNITS", "65"))
EXCHANGE_SEGMENT, PRODUCT_TYPE, ORDER_TYPE, VALIDITY = "NSE_FNO", "INTRADAY", "LIMIT", "DAY"
