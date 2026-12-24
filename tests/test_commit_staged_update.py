import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from switch_control import commit_staged_update as staged


class StagedUpdateTests(unittest.TestCase):
    def test_waits_for_exact_paired_version_then_health_checks_and_commits(self):
        self.check_staged_update("0.4.0")

    def test_same_version_rebuild_waits_for_the_new_executable(self):
        self.check_staged_update("0.5.0")

    def test_listener_restart_during_preflight_does_not_abort_the_watcher(self):
        self.check_staged_update("0.5.0", read_error=True)

    def check_staged_update(self, old_version, read_error=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            profile = root / "profile"
            profile.mkdir()
            (profile / "wifi.key").write_bytes(b"a" * 32)
            (profile / "tls.key").write_bytes(b"b" * 32)
            (profile / "cert.pem").write_text("mock certificate")
            (profile / "config.json").write_text(json.dumps({
                "certificate": str(profile / "cert.pem"),
                "certificate_sha256": hashlib.sha256(b"certificate DER").hexdigest(),
                "hostname": "paired-switch.local"}))
            bundle = root / "release.zip"
            updater = b"reviewed updater"
            manifest = {"version": "0.5.0", "service_sha256": "a" * 64,
                        "updater_path": "upgrade/update.nro",
                        "files": {"upgrade/update.nro": hashlib.sha256(updater).hexdigest()}}
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("manifest.json", json.dumps(manifest))
                archive.writestr("upgrade/update.nro", updater)
            old = {"host": "192.0.2.10", "hostname": "paired-switch.local", "port": 6012,
                   "properties": {"version": old_version}}
            new = {**old, "properties": {"version": "0.5.0"}}
            with patch("ssl.PEM_cert_to_DER_cert", return_value=b"certificate DER"), \
                 patch.object(staged, "discover", side_effect=[[old], [new]]), \
                 patch.object(staged.time, "sleep"), \
                 patch.object(staged, "NativeClient") as native, \
                 patch.object(staged, "command", return_value=b"switch-control-0.5.0\n") as command, \
                 patch.object(staged, "health", return_value={"passed": True}) as health, \
                 patch.object(staged, "confirmation", return_value="COMMIT") as confirm:
                native.return_value.hash.side_effect = (["b" * 64, "a" * 64]
                                                         if old_version == "0.5.0" else ["a" * 64])
                if read_error:
                    native.return_value.hash.side_effect = [ConnectionResetError("service stopped"), "a" * 64]
                result = staged.commit_staged(bundle, profile, timeout=10)
            self.assertTrue(result["committed"])
            self.assertEqual(command.call_count, 2 if old_version == "0.5.0" else 1)
            command.assert_called_with("192.0.2.10", b"a" * 32, b"b" * 32,
                                       "getVersion", 6012)
            self.assertEqual(native.return_value.close.call_count,
                             2 if old_version == "0.5.0" else 1)
            health.assert_called_once_with("192.0.2.10", b"a" * 32, b"b" * 32,
                                           "a" * 64, "0.5.0")
            confirm.assert_called_once_with("192.0.2.10", b"a" * 32, "commit")


if __name__ == "__main__":
    unittest.main()
