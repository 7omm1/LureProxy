"""Exercise a private pilot configured with two sockets and one active request."""

from contextlib import closing
import http.client
import socket
import ssl
import sys
import time


port = int(sys.argv[1])
context = ssl.create_default_context(cafile=sys.argv[2])


def connect():
    raw = socket.create_connection(("127.0.0.1", port), timeout=5)
    return context.wrap_socket(raw, server_hostname="localhost")


def check(client, path, expected):
    client.request("GET", path)
    response = client.getresponse()
    response.read()
    assert response.status == expected, (path, response.status, expected)
    if expected == 429:
        assert response.getheader("Retry-After") == "1"
        assert response.getheader("Cache-Control") == "no-store"


with closing(http.client.HTTPSConnection("localhost", port, context=context, timeout=5)) as client:
    client.connect()
    with connect() as upload:
        # Wait for the proxy to start reading the body before sending a second request.
        upload.sendall(b"POST / HTTP/1.1\r\nHost: localhost\r\nContent-Length: 1\r\n"
                       b"Expect: 100-continue\r\nConnection: close\r\n\r\n")
        with upload.makefile("rb") as stream:
            assert stream.readline().startswith(b"HTTP/1.1 100 ")
            assert stream.readline() == b"\r\n"
            check(client, "/admin-old", 429)
            check(client, "/", 429)
            # Both sockets are occupied. A third TLS handshake must wait for a slot.
            with socket.create_connection(("127.0.0.1", port), timeout=0.4) as raw:
                try:
                    with context.wrap_socket(raw, server_hostname="localhost"):
                        raise AssertionError("A third TLS connection was accepted")
                except TimeoutError:
                    pass
            upload.sendall(b"x")
            assert stream.readline().startswith(b"HTTP/1.1 204 ")

    with connect():
        pass
    # Refill the two-token burst, then consume it across both route types.
    time.sleep(2.1)
    check(client, "/", 200)
    check(client, "/admin-old", 200)
    check(client, "/", 429)
    check(client, "/backup.zip", 429)
    time.sleep(1.1)
    check(client, "/", 200)

print("Pilot connection, concurrency, rate and recovery checks passed.")
