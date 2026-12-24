"""Synthetic origin and client for application compatibility through Caddy."""

import base64
from email import policy
from email.parser import BytesParser
import hashlib
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import ssl
import sys


COOKIE = "session=lureproxy-test"
BOUNDARY = "lureproxy-test-boundary"
FILE_CONTENT = bytes(range(256)) * 16
WS_KEY = "dGhlIHNhbXBsZSBub25jZQ=="
WS_ACCEPT = base64.b64encode(hashlib.sha1(
    (WS_KEY + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()
).digest()).decode()


class Origin(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, status, body=b"", headers=()):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/forwarded-headers":
            self.reply(200, json.dumps({
                name: self.headers.get(name)
                for name in ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-IP")
            }).encode())
        elif self.path == "/session/start":
            self.reply(204, headers=[("Set-Cookie", COOKIE + "; Path=/; Secure; HttpOnly")])
        elif self.path == "/session/check":
            self.reply(200 if self.headers.get("Cookie") == COOKIE else 401)
        elif self.path == "/socket" and self.headers.get("Upgrade", "").lower() == "websocket":
            self.send_response(101)
            self.send_header("Connection", "Upgrade")
            self.send_header("Upgrade", "websocket")
            self.send_header("Sec-WebSocket-Accept", WS_ACCEPT)
            self.end_headers()
            self.wfile.flush()
            self.connection.settimeout(5)
            # A single masked text frame from the test client.
            if self.rfile.read(2) == b"\x81\x84":
                mask = self.rfile.read(4)
                data = self.rfile.read(4)
                if len(mask) == len(data) == 4:
                    self.wfile.write(b"\x81\x04" + bytes(a ^ b for a, b in zip(mask, data)))
            self.close_connection = True
        else:
            self.reply(200)

    def do_POST(self):
        if self.path != "/upload":
            self.reply(404)
            return
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        content_type = self.headers.get("Content-Type", "")
        message = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode() + body
        )
        files = [part for part in message.iter_parts() if part.get_filename() == "sample.bin"]
        if len(files) != 1:
            self.reply(400)
            return
        digest = hashlib.sha256(files[0].get_payload(decode=True)).hexdigest()
        self.reply(200, digest.encode())

    def log_message(self, *args):
        pass


def check(port):
    context = ssl._create_unverified_context()  # Caddy uses an isolated local CA.
    client = HTTPSConnection("localhost", port, timeout=5, context=context)

    def request(method, path, status, body=None, headers=None):
        client.request(method, path, body, headers or {})
        response = client.getresponse()
        received = response.read()
        assert response.status == status, (method, path, response.status)
        return response, received

    try:
        _, received = request("GET", "/forwarded-headers", 200, headers={
            "X-Forwarded-For": "203.0.113.123",
            "X-Forwarded-Host": "spoofed.invalid",
            "X-Forwarded-Proto": "http",
            "Forwarded": 'for=203.0.113.123;host=spoofed.invalid;proto=http',
            "X-Real-IP": "203.0.113.123",
        })
        forwarded = json.loads(received)
        assert forwarded["X-Forwarded-For"] and "203.0.113.123" not in forwarded["X-Forwarded-For"], forwarded
        assert forwarded["X-Forwarded-Host"] == f"localhost:{port}", forwarded
        assert forwarded["X-Forwarded-Proto"] == "https", forwarded
        assert forwarded["Forwarded"] is None and forwarded["X-Real-IP"] is None, forwarded

        request("GET", "/session/check", 401)
        response, _ = request("GET", "/session/start", 204)
        cookie = response.getheader("Set-Cookie")
        assert cookie == COOKIE + "; Path=/; Secure; HttpOnly", cookie
        request("GET", "/session/check", 200, headers={"Cookie": cookie.split(";", 1)[0]})

        body = (
            f"--{BOUNDARY}\r\n"
            'Content-Disposition: form-data; name="file"; filename="sample.bin"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + FILE_CONTENT + f"\r\n--{BOUNDARY}--\r\n".encode()
        _, received = request("POST", "/upload", 200, body, {
            "Content-Type": f"multipart/form-data; boundary={BOUNDARY}",
        })
        assert received.decode() == hashlib.sha256(FILE_CONTENT).hexdigest()
        request("POST", "/upload", 413, body + bytes(1024 * 1024), {
            "Content-Type": f"multipart/form-data; boundary={BOUNDARY}",
        })
    finally:
        client.close()

    with socket.create_connection(("localhost", port), timeout=5) as tcp:
        with context.wrap_socket(tcp, server_hostname="localhost") as tls:
            tls.sendall((
                "GET /socket HTTP/1.1\r\nHost: localhost\r\n"
                "Connection: Upgrade\r\nUpgrade: websocket\r\n"
                f"Sec-WebSocket-Key: {WS_KEY}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode())
            with tls.makefile("rb") as incoming:
                status = incoming.readline()
                assert status.startswith(b"HTTP/1.1 101 "), status
                lines = []
                for line in iter(incoming.readline, b""):
                    if line == b"\r\n":
                        break
                    lines.append(line)
                headers = BytesParser(policy=policy.default).parsebytes(b"".join(lines))
                assert headers["Sec-WebSocket-Accept"] == WS_ACCEPT, headers
                mask = b"1234"
                tls.sendall(b"\x81\x84" + mask + bytes(a ^ b for a, b in zip(mask, b"test")))
                assert incoming.read(6) == b"\x81\x04test"
    print("Origin compatibility tests passed.")


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        ThreadingHTTPServer(("0.0.0.0", 8000), Origin).serve_forever()
    else:
        check(int(sys.argv[1]))
