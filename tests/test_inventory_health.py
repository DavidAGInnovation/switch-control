import base64
import hashlib
import json
import unittest
from unittest.mock import patch

from switch_control.install_update import health


class InventoryHealthTests(unittest.TestCase):
    def run_health(self, bad_storage=None):
        info = {"certificate_base64": base64.b64encode(b"mock pem").decode(),
                "certificate_sha256": hashlib.sha256(b"mock DER").hexdigest(),
                "hostname": "switch-unit.local"}

        def request(method, path, body=None):
            if path == "/mcp":
                if body["method"] == "tools/list":
                    data = {"result": {"tools": [{"name": name} for name in
                                                 ("set_stick", "set_dns", "list_installed_dlcs")]}}
                else:
                    data = {"result": {}}
            elif path == "/status": data = {"version": "0.6.0"}
            elif path == "/lifecycle": data = {"power_registered": True, "power_result": 0}
            elif path == "/input/hold": data = {"active": True, "action": "a" * 32}
            elif path == "/input/cancel": data = {"active": False, "state": "cancelled"}
            elif path == "/settings/datetime": data = {"timestamp": 0, "automatic_sync": True}
            elif path.startswith("/hash?"): data = {"sha256": "a" * 64}
            elif path.startswith("/dlcs?"):
                storage = path.split("storage=", 1)[1].split("&", 1)[0]
                data = {"storage": storage, "complete": storage != bad_storage,
                        "available": storage != "gamecard", "total": 0, "dlcs": [], "enumeration_error": ""}
            else: data = {"ok": True}
            return json.dumps(data).encode()

        with patch("switch_control.install_update.command", return_value=json.dumps(info).encode()), \
                patch("ssl.PEM_cert_to_DER_cert", return_value=b"mock DER"), \
                patch("switch_control.install_update.NativeClient") as native:
            native.return_value.request.side_effect = request
            return health("192.0.2.1", b"a" * 32, b"b" * 32, "a" * 64)

    def test_inventory_endpoints_are_checked_before_a_new_build_can_be_committed(self):
        result = self.run_health()
        self.assertEqual(set(result["dlc_inventory"]), {"sd", "internal", "gamecard"})
        self.assertFalse(result["dlc_inventory"]["gamecard"]["available"])

    def test_unreadable_inventory_fails_the_upgrade_health_check(self):
        with self.assertRaisesRegex(ValueError, "DLC inventory health check failed on internal"):
            self.run_health("internal")


if __name__ == "__main__":
    unittest.main()
