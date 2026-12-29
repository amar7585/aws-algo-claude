"""
One HTTPS request to Dhan over IPv6, with ONE question answered exactly: did the request leave?

    NotSent   nothing left this function (no connection) - the order certainly does not exist
    Unknown   the request left and no usable answer came back - the order may exist; the caller must look it up
    (status, body)   Dhan answered

So connecting is retried, and a request that has left is NEVER sent again from here. IPv6 only: the one registered address
is the gateway server's, and an IPv4 fallback would leave from another.
"""

import http.client
import json
import socket
import ssl

from config import ANSWER_TIMEOUT_SECONDS, CONNECT_TIMEOUT_SECONDS, CONNECT_TRIES, DHAN_HOST

_TLS = ssl.create_default_context()


class NotSent(Exception):
    pass


class Unknown(Exception):
    pass


def connect6(host=DHAN_HOST, port=443):
    """A TLS connection over IPv6. Raises NotSent."""
    last = None
    for _ in range(CONNECT_TRIES):
        s = None
        try:
            addr = socket.getaddrinfo(host, port, socket.AF_INET6, socket.SOCK_STREAM)[0][4]
            s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            s.settimeout(CONNECT_TIMEOUT_SECONDS)
            s.connect(addr)
            return _TLS.wrap_socket(s, server_hostname=host)
        except OSError as exc:      # DNS, refused, timed out, TLS: all are OSError
            last = exc
            if s is not None:
                s.close()
    raise NotSent(f"no connection to {host} through the order server: {last!r}")


def call(method, path, token, client_id, body=None, connect=connect6):
    """(HTTP status, parsed JSON - or the raw text, cut, when it is not JSON)."""
    data = b"" if body is None else json.dumps(body).encode()
    head = [f"{method} {path} HTTP/1.1", f"Host: {DHAN_HOST}", "Accept: application/json", f"access-token: {token}",
            f"client-id: {client_id}", "Connection: close"]
    if body is not None:            # Dhan reads a JSON content type with an empty body as a bad request
        head += ["Content-Type: application/json", f"Content-Length: {len(data)}"]
    s = connect()
    try:
        s.settimeout(ANSWER_TIMEOUT_SECONDS)
        try:
            s.sendall("\r\n".join(head).encode() + b"\r\n\r\n" + data)
            r = http.client.HTTPResponse(s, method=method)
            r.begin()
            status, raw = r.status, r.read().decode(errors="replace")
        except (OSError, http.client.HTTPException) as exc:
            raise Unknown(f"{method} {path} left, but no answer came back: {exc!r}") from exc
    finally:
        s.close()
    try:
        return status, json.loads(raw) if raw.strip() else {}
    except ValueError:
        return status, raw[:300]
