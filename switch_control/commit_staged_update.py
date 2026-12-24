#!/usr/bin/env python3
"""Wait for a staged Switch Control updater, verify its new service, and commit."""

import argparse
import hashlib
import json
from pathlib import Path
import time
import zipfile

from .discovery import discover
from .install_update import confirmation, health
from .native_client import NativeClient
from .wifi_tls_controller import command


def commit_staged(bundle: Path, profile: Path, timeout: float = 1800) -> dict:
    if not 0 < timeout <= 86400:
        raise ValueError("Wait timeout must be within one day.")
    config = json.loads((profile / "config.json").read_text())
    key = (profile / "wifi.key").read_bytes()
    tls = (profile / "tls.key").read_bytes()
    if len(key) != 32 or len(tls) != 32 or key == tls:
        raise ValueError("Invalid local Switch Control pairing keys.")
    certificate = Path(config["certificate"]).read_bytes()
    import ssl
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(certificate.decode())).hexdigest()
    if fingerprint != config["certificate_sha256"]:
        raise ValueError("Paired certificate fingerprint changed.")
    with zipfile.ZipFile(bundle) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        name = manifest["updater_path"]
        if hashlib.sha256(archive.read(name)).hexdigest() != manifest["files"][name]:
            raise ValueError("Staged updater hash differs from the release manifest.")
        expected = manifest["service_sha256"]
        version = manifest["version"]
    deadline = time.monotonic() + timeout
    print("Waiting for the paired Switch to start the staged update...", flush=True)
    while time.monotonic() < deadline:
        peers = [peer for peer in discover(timeout=2)
                 if peer["hostname"].lower() == config["hostname"].lower()]
        if len(peers) > 1:
            raise ValueError("Paired Switch is not uniquely discoverable.")
        if peers and peers[0]["properties"].get("version") == version:
            peer = peers[0]
            host = peer["host"]
            try:
                reply = command(host, key, tls, "getVersion", peer["port"])
            except OSError:
                reply = b""
            if reply == f"switch-control-{version}\n".encode():
                # Inventory fixes can share the installed version label. Wait
                # for the actual new executable before running the commit check.
                client = NativeClient({**config, "host": host})
                try:
                    actual = client.hash("/atmosphere/contents/430000000000000D/exefs.nsp")
                except OSError:
                    # The updater may stop the old listener during this read.
                    actual = None
                finally:
                    client.close()
                if actual != expected:
                    time.sleep(1)
                    continue
                print("New service detected; checking its identity and content...", flush=True)
                try:
                    result = health(host, key, tls, expected, version)
                    if confirmation(host, key, "commit") != "COMMIT":
                        raise RuntimeError("The updater did not confirm the new service.")
                except BaseException:
                    try:
                        confirmation(host, key, "rollback")
                    except OSError:
                        pass
                    raise
                return {"committed": True, "service_sha256": expected,
                        "host": host, "health": result}
        time.sleep(1)
    raise TimeoutError("The staged updater was not detected before the wait ended.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=1800)
    args = parser.parse_args()
    try:
        print(json.dumps(commit_staged(args.bundle, args.profile, args.timeout), indent=2))
    except KeyboardInterrupt:
        parser.exit(130, "Wait stopped; no update was committed.\n")
