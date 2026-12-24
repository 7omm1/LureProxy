from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import LocalHTTPSConnection, check_http


class HttpCheckTest(unittest.TestCase):
    def test_only_http_200_succeeds_and_connection_is_closed(self):
        for status in (200, 302, 404, 500):
            with self.subTest(status=status):
                connection = MagicMock()
                connection.getresponse.return_value.status = status
                with patch("collect.LocalHTTPSConnection", return_value=connection), patch("collect.ssl.create_default_context"):
                    self.assertEqual(check_http("https://localhost:8443/health", "ca.pem"), int(status == 200))
                connection.request.assert_called_once_with("GET", "/health")
                connection.close.assert_called_once()

    def test_tls_and_connection_errors_fail(self):
        with patch("collect.ssl.create_default_context", side_effect=OSError("missing CA")):
            self.assertEqual(check_http("https://localhost/health", "missing.pem"), 0)
        with patch("collect.LocalHTTPSConnection", side_effect=OSError("unavailable")):
            self.assertEqual(check_http("https://localhost/health"), 0)

    def test_hostname_is_used_for_tls_and_host_but_socket_uses_loopback(self):
        context = MagicMock()
        tcp = MagicMock()
        tls = MagicMock()
        context.wrap_socket.return_value = tls
        connection = LocalHTTPSConnection("site.example", 8443, timeout=5, context=context)
        with patch("collect.socket.create_connection", return_value=tcp) as connect:
            connection.connect()
        connect.assert_called_once_with(("127.0.0.1", 8443), 5, None)
        context.wrap_socket.assert_called_once_with(tcp, server_hostname="site.example")
        self.assertEqual(connection.host, "site.example")
        connection.close()

    def test_tls_failure_closes_socket(self):
        context = MagicMock()
        context.wrap_socket.side_effect = OSError("TLS failure")
        tcp = MagicMock()
        connection = LocalHTTPSConnection("site.example", 8443, timeout=5, context=context)
        with patch("collect.socket.create_connection", return_value=tcp):
            with self.assertRaises(OSError):
                connection.connect()
        tcp.close.assert_called_once()

    def test_rejects_invalid_or_sensitive_urls(self):
        collector = Path(__file__).resolve().parents[1] / "events" / "collect.py"
        for url in ("http://localhost/", "https://user@localhost/", "https://-invalid.example/",
                    "https://localhost/?secret=1", "https://localhost/#fragment", "https://localhost:0/"):
            with self.subTest(url=url):
                result = subprocess.run([sys.executable, str(collector), "--database", ":memory:",
                                         "--site", "local", "--http-check-url", url], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("--http-check-url must be", result.stderr)


if __name__ == "__main__":
    unittest.main()
