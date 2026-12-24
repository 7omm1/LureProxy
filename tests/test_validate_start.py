from pathlib import Path
import os
import subprocess
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "proxy" / "validate-start.sh"


class ValidateStartTest(unittest.TestCase):
    def run_validator(self, upstream, domain=None):
        env = os.environ.copy()
        env["LUREPROXY_UPSTREAM"] = upstream
        env.pop("LUREPROXY_DOMAIN", None)
        if domain is not None:
            env["LUREPROXY_DOMAIN"] = domain
        return subprocess.run(["/bin/sh", str(SCRIPT), "/bin/echo", "started"],
                              env=env, text=True, capture_output=True)

    def test_valid_values_start_command(self):
        for upstream, domain in (("app:8000", None), ("app.private:443", "site.example.com"),
                                 ("APP:00080", "xn--caf-dma.example")):
            with self.subTest(upstream=upstream, domain=domain):
                result = self.run_validator(upstream, domain)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "started\n")

    def test_invalid_upstreams_do_not_start_command(self):
        for value in ("", "app", "app:0", "app:65536", "app:999999", "app:-1", "app:80\nrespond 200",
                      "http://app:80", "127.0.0.1:80", "-app:80", "app..net:80", "app:80 extra"):
            with self.subTest(value=value):
                result = self.run_validator(value)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("started", result.stdout)
                self.assertIn("Invalid LUREPROXY_UPSTREAM", result.stderr)

    def test_invalid_domains_do_not_start_command(self):
        for domain in ("", "localhost", "site.example.com:443", "https://example.com", "*.example.com",
                       "site.example.com\nrespond 200", "-site.example.com", "site..example.com", "127.0.0.1"):
            with self.subTest(domain=domain):
                result = self.run_validator("app:8000", domain)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("started", result.stdout)
                self.assertIn("Invalid LUREPROXY_DOMAIN", result.stderr)


if __name__ == "__main__":
    unittest.main()
