# dhan-order-sender

← [Back to root README](../README.md) · [order-manager](../order-manager/README.md)

**The only function that can place, change or cancel a Dhan order.** It holds no trading logic and no database access: it sends
what [order-manager](../order-manager/README.md) hands it, and says what Dhan answered.

Dhan takes orders only from a registered fixed address (since 2027-01-01 one of two: the order server in zone 1b or 1c). This function sits in the order server's private Lambda subnet and has
no other way out, so its traffic leaves from the server's address (`2406:da1a:180f:6102::d4a1`, registered at Dhan by Amar).
order-manager stays outside, so paper trades, records and alerts go on when the server is down.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip, 4 modules (`handler`, `dhan`, `params`, `config`), 256 MB, timeout 30 s, no layer |
| Trigger | synchronous invoke by `order-manager` only (its role is the only one with the right) |
| Network | subnet `subnet-009b4dcc0c9cb86ea`, security group `sg-0a215f65fd51fe841`: out on 443 over IPv6, nothing in |
| Reads | `/algo/dhan/token` (SSM, dual-stack endpoint) |
| Role | `dhan-order-sender-role` ([policy](iam/dhan-order-sender-role.dhan-order-sender.json)): own logs, that one parameter, its network interface |
| Async retries | 0 |
| Alerts | error-notifier subscription on its log group |
| Status | deployed Tue 2026-12-29 21:20 IST, CodeSha256 `riVRpL40…` |

## Actions

| Event | Does | Answers |
|---|---|---|
| `{"action": "check"}` | reads Dhan's getIP; orders nothing | `{"outcome": "checked", "orders_allowed": true, "ip_match": "SECONDARY_MATCH"}` |
| `{"action": "place", "order": {…}}` | one new order; before a BUY the address check must not say no | `accepted` + `order_id` / `refused` / `not_sent` / `unknown` |
| `{"action": "modify", "order_id", "quantity", "price"}` | a waiting order's price | the same |
| `{"action": "cancel", "order_id"}` | cancels a waiting order | the same |

- **`refused`** = Dhan said no (4xx). **`not_sent`** = nothing left this function (no token, no connection).
- **`unknown`** = it left and no usable answer came (timeout, 5xx, 408). It may be an order: the caller asks Dhan's order book.
- **An order is never sent twice from here.** Only connecting is tried twice, before anything has left.
- **What it lets through:** NSE_FNO, INTRADAY, LIMIT, DAY, a price above 0, and a BUY of at most `MAX_BUY_UNITS` (65 = one lot). A sale
  has no cap, so a trade can always be closed. Anything else raises. **A new NIFTY lot size needs `MAX_BUY_UNITS` changed.**

## Checked 2026-12-29

- Offline with order-manager (`test_live.py`, see its README), and the wire format on a pretend socket.
- Server off: `not_sent` after 16 s (order-manager waits 24 s). Server on: Dhan answers `orders_allowed: true`; 0.23 s warm.
- **Not proven yet:** that Dhan takes a real order from here with the automatically made token.

The server starts with the morning token (07:45) and stops with the evening brief, so a check outside those hours raises
(and alerts) unless the server is started first.
