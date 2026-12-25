from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proxy"))
from check_private_origin import check, check_resolution, upstream_host


class PrivateOriginCheckTest(unittest.TestCase):
    def setUp(self):
        self.network = {"Name": "private", "Internal": True}
        self.origin = {
            "Id": "origin-id", "State": {"Running": True}, "HostConfig": {"PortBindings": {}},
            "NetworkSettings": {"Networks": {"private": {"Aliases": ["app"]}}, "Ports": {"8000/tcp": None}},
        }
        self.proxy = {
            "Id": "proxy-id", "State": {"Running": True}, "Config": {"Env": ["LUREPROXY_UPSTREAM=app:8000"]},
            "NetworkSettings": {"Networks": {"private": {"Aliases": ["proxy"]}, "edge": {}}},
        }

    def verify(self, members=None):
        return check(self.network, self.proxy, self.origin, members or [self.proxy, self.origin])

    def test_accepts_private_unambiguous_topology(self):
        self.assertEqual(self.verify(), [])

    def test_requires_exclusive_origin_network_and_separate_edge(self):
        del self.proxy["NetworkSettings"]["Networks"]["edge"]
        errors = self.verify([self.proxy, self.origin, {"Id": "extra"}])
        self.assertIn("Proxy must have a separate edge network", errors)
        self.assertIn("Origin network must contain only the proxy and the selected origin", errors)

    @patch("check_private_origin.subprocess.run")
    def test_resolution_must_return_only_origin_addresses(self, run):
        self.origin["NetworkSettings"]["Networks"]["private"].update(
            IPAddress="192.0.2.1", GlobalIPv6Address="2001:db8::1",
        )
        run.return_value.stdout = "192.0.2.1 STREAM app\n2001:db8::1 STREAM app\n"
        check_resolution(self.network, self.proxy, self.origin)
        self.assertEqual(run.call_args.args[0], ["docker", "exec", "--", "proxy-id", "getent", "ahosts", "app"])
        for output in ("", "192.0.2.1 STREAM app\n2001:db8::2 STREAM app\n"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                run.return_value.stdout = output
                check_resolution(self.network, self.proxy, self.origin)

    def test_rejects_exposure_and_extra_networks(self):
        self.network["Internal"] = False
        self.origin["HostConfig"]["PortBindings"] = {"8000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8000"}]}
        self.origin["NetworkSettings"]["Networks"]["other"] = {}
        errors = self.verify()
        self.assertIn("Origin network is not marked internal", errors)
        self.assertIn("Origin must be connected only to the specified network", errors)
        self.assertIn("Origin has published host ports", errors)

    def test_rejects_duplicate_or_wrong_origin_alias(self):
        other = deepcopy(self.origin)
        other["Id"] = "other-id"
        self.assertIn("Upstream hostname must identify only the selected origin on this network",
                      self.verify([self.proxy, self.origin, other]))
        self.proxy["Config"]["Env"] = ["LUREPROXY_UPSTREAM=wrong:8000"]
        self.assertIn("Upstream hostname must identify only the selected origin on this network", self.verify())

    def test_rejects_stopped_or_disconnected_containers(self):
        self.origin["State"]["Running"] = False
        self.proxy["State"]["Running"] = False
        self.proxy["NetworkSettings"]["Networks"] = {}
        errors = self.verify()
        self.assertIn("Origin container is not running", errors)
        self.assertIn("Proxy container is not running", errors)
        self.assertIn("Proxy is not connected to the origin network", errors)

    def test_rejects_unsafe_upstream_values(self):
        for value in ("127.0.0.1:80", "127.1:80", "123:80", "app:000080", "app:0", "app:65536",
                      "app:80\nrespond 200", "http://app:80", ":80"):
            with self.subTest(value=value):
                self.proxy["Config"]["Env"] = [f"LUREPROXY_UPSTREAM={value}"]
                with self.assertRaises(ValueError):
                    upstream_host(self.proxy)


if __name__ == "__main__":
    unittest.main()
