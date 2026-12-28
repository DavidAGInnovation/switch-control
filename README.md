# Switch Control

Control your Nintendo Switch over your local network. Take screenshots, send controller input, transfer SD card files and check installed games, updates and DLC. The service runs on the Switch and accepts HTTPS REST and MCP requests directly.

**[Download Switch Control v0.6.0 (.zip)](https://github.com/DavidAGInnovation/switch-control/releases/download/v0.6.0/switch-control-0.6.0.zip)** · [Release notes](https://github.com/DavidAGInnovation/switch-control/releases/tag/v0.6.0) · [SHA-256 checksums](https://github.com/DavidAGInnovation/switch-control/releases/download/v0.6.0/SHA256SUMS)

You’ll need a Switch running **Atmosphère**, an SD card and a client on the same trusted IPv4 network. The ZIP includes the service, setup helper and optional Python client.

## Install

For an existing installation, [update without losing your pairing](docs/RELEASE.md#update-or-uninstall).

1. Power off the Switch fully and extract the ZIP on your computer.
2. Copy the **contents of `sd/`** to the root of the SD card. Merge the `atmosphere/` folders to keep your existing files.
3. Copy `optional/switch-control-setup.nro` to `/switch/` on the SD card.
4. Boot Atmosphère, open **Switch Control Setup** in the Homebrew Menu and press **A**. The helper creates the pairing keys and starts the service. It preserves existing valid keys.
5. Wait for the **API** and **MCP** addresses and the certificate fingerprint to appear. Leave this screen open for the next step.

## Connect a client

Using Python or [SwitchDrop](https://github.com/DavidAGInnovation/SwitchDrop)? Follow the [Python client setup](#optional-python-client). You can leave the token hidden.

For a **REST or MCP client**, [verify the certificate fingerprint](docs/RELEASE.md#credentials-and-pairing) against the setup screen. Press **X** to show the token, set the client’s `Authorization: Bearer <token>` header, then press **X** again to hide it.

| Client | First check |
| --- | --- |
| HTTPS REST | Send `GET /status` to the API address shown on the Switch. |
| Streamable HTTP MCP | Use the displayed URL ending in `/mcp` and request `tools/list`. |

**The token grants full control.** Keep it private, leave certificate verification enabled and never forward the service ports to the internet. [Security guide](SECURITY.md)

Press **+** to close the helper. The service runs in the background while the console is awake. You can remove the setup NRO. There’s no browser dashboard.

## Optional Python client

Pairing requires **Python 3.13+ with OpenSSL PSK support**. No third-party Python packages are needed.

1. Exit the helper with **+** and power off before removing the SD card. Copy `wifi.key` and `tls.key` from `/config/za-usb-control/` to a private folder on your computer.
2. Reinsert the card and boot Atmosphère. On your computer, open a terminal in **`client/`** inside the extracted ZIP.
3. Replace `/private/path` with your folder. This creates a profile at SwitchDrop’s expected location. Skip `configure` if that profile already exists.

```sh
profile="$HOME/.config/switch-control/identity-free"
python3 -m switch_control configure --host auto \
  --key-file "/private/path/wifi.key" --tls-key-file "/private/path/tls.key" "$profile"
python3 -m switch_control --config "$profile/config.json" status
```

A successful `status` request returns JSON. [More commands and connection help](docs/RELEASE.md#python-client)

## Documentation

The v0.6.0 ZIP reports installed game, update and DLC versions. The [additional DLC content IDs](docs/RELEASE.md#installed-games-and-dlc) are available in newer source builds only.

[API reference](docs/RELEASE.md#endpoints) · [Tested configurations and limits](docs/RELEASE.md#tested-scope-and-limits) · [Developer guide](docs/RELEASE.md#build-and-test)

## License

[GPL-3.0-only](LICENSE) with the [libnx linking permission](LICENSE-EXCEPTION). See [third-party notices](docs/THIRD_PARTY.md). Switch Control is independent of Nintendo and Atmosphère.

This product includes software developed by Jonathan Stone and Jason R. Thorpe for the NetBSD Project.
