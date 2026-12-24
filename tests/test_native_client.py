"""Paired-console discovery diagnostics, without network or pairing credentials."""

import errno
import socket
import unittest
from unittest.mock import patch

from switch_control.native_client import NativeClient


class NativeClientDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.client = NativeClient({"host": "auto", "hostname": "switch-paired.local",
                                    "certificate": "unused.pem", "token_file": "unused.token"})
        self.addCleanup(self.client.close)
        self.resolver = patch("switch_control.native_client.socket.getaddrinfo", side_effect=socket.gaierror("not found"))
        self.lookup = self.resolver.start()
        self.addCleanup(self.resolver.stop)

    def test_paired_hostname_works_without_a_service_browse_response(self):
        self.lookup.side_effect = None
        self.lookup.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 7443))]
        with patch("switch_control.native_client.discover", side_effect=AssertionError("raw discovery used")):
            self.assertEqual(self.client.resolve(), "192.0.2.1")
            self.assertEqual(self.client.resolve(), "192.0.2.1")
        self.lookup.assert_called_once_with("switch-paired.local", 7443, socket.AF_INET, socket.SOCK_STREAM)

    def test_explicit_host_does_not_require_discovery_or_hostname_resolution(self):
        self.client.config["host"] = "192.0.2.10"
        with patch("switch_control.native_client.discover", side_effect=AssertionError("raw discovery used")):
            self.assertEqual(self.client.resolve(), "192.0.2.10")
        self.lookup.assert_not_called()

    def test_missing_console_explains_how_to_restore_connectivity(self):
        with patch("switch_control.native_client.discover", return_value=[]), \
                patch("switch_control.native_client.ssl.create_default_context") as tls:
            with self.assertRaisesRegex(ValueError, r"switch-paired\.local.*not found.*Wake the Switch.*same Wi-Fi/LAN"):
                self.client.request("GET", "/titles?cursor=0")
        tls.assert_not_called()
        self.assertIsNone(self.client._address)

    def test_other_console_is_not_used_as_the_paired_console(self):
        peer = {"host": "192.0.2.1", "hostname": "switch-other.local"}
        with patch("switch_control.native_client.discover", return_value=[peer]):
            with self.assertRaisesRegex(ValueError, "was not found"):
                self.client.request("GET", "/titles?cursor=0")
        self.assertIsNone(self.client._address)

    def test_distinct_matching_addresses_remain_ambiguous(self):
        peers = [{"host": address, "hostname": "switch-paired.local"}
                 for address in ("192.0.2.2", "192.0.2.1")]
        with patch("switch_control.native_client.discover", return_value=peers):
            with self.assertRaisesRegex(ValueError, "Multiple addresses.*192.0.2.1, 192.0.2.2"):
                self.client.request("GET", "/titles?cursor=0")
        self.assertIsNone(self.client._address)

    def test_duplicate_records_and_equivalent_dns_names_select_one_address(self):
        peers = [{"host": "192.0.2.1", "hostname": name}
                 for name in ("switch-paired.local", "SWITCH-PAIRED.LOCAL.")]
        with patch("switch_control.native_client.discover", return_value=peers):
            self.assertEqual(self.client.resolve(), "192.0.2.1")

    def test_blocked_connection_reports_destination_and_process_without_replaying(self):
        self.client.config["host"] = "192.0.2.10"
        with patch("switch_control.native_client.socket.create_connection",
                   side_effect=OSError(errno.EHOSTUNREACH, "No route to host")) as connect, \
                patch("switch_control.native_client.ssl.create_default_context"), \
                patch("switch_control.native_client.Path.read_text", return_value="private-test-token"), \
                patch("switch_control.native_client.sys.platform", "darwin"), \
                patch("switch_control.native_client.sys.executable", "/test/python3.13"):
            with self.assertRaises(OSError) as caught:
                self.client.request("POST", "/input/tap", {"buttons": ["A"]})
        self.assertEqual(caught.exception.errno, errno.EHOSTUNREACH)
        message = str(caught.exception)
        self.assertIn("switch-paired.local (192.0.2.10:7443)", message)
        self.assertIn("Little Snitch", message)
        self.assertIn("/test/python3.13", message)
        self.assertNotIn("private-test-token", message)
        connect.assert_called_once_with(("192.0.2.10", 7443), 15)
        self.assertIsNone(self.client._connection)


if __name__ == "__main__":
    unittest.main()
