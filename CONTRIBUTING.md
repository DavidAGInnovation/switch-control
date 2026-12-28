# Contributing

Open an issue describing the behavior before proposing a large change. Include
the tool version, firmware/Atmosphère versions and a minimal reproduction, with
private information removed.

Follow the [build and test instructions](docs/RELEASE.md#build-and-test) to run
the full host suite and build the Switch package before submitting changes.
Cover expected behavior and failure paths in tests. Keep the native MCP schema synchronized
with `switch_control/control.py` using `scripts/generate_schemas.py`.

Contributions use GPL-3.0-only with the libnx linking permission in
`LICENSE-EXCEPTION`, with third-party notices preserved. Do not add
Nintendo SDK material, keys, game data, console backups or incompatible copied
code. Keep generated build products and device-specific evidence out of Git.

## Project layout

| Directory | Contents |
| --- | --- |
| `firmware/` | Resident service, read-only reader, setup helper and maintainer updater. |
| `switch_control/` | Python client package. Run the HTTPS CLI with `python3 -m switch_control`. |
| `tests/` | Host unit and integration tests. |
| `scripts/` | Build, packaging, schema generation and verification tools. |
| `docs/` | Detailed installation/API documentation and dependency license review. |
| `licenses/` | Third-party license texts and attribution notices. |

The read-only reader provides process metadata, memory mappings and bounded
byte reads through Atmosphère's selected process. It uses no game-specific
layouts, addresses or version checks. See the
[reader details](docs/RELEASE.md#memory-diagnostics) before using foreground
attachment. Credential paths and the PSK identity retain their historical names
for compatibility with paired consoles.

`firmware/file-update/` and `switch_control/install_update.py` retain the guarded
updater's source for maintainers. They require an explicitly reviewed prior
executable fingerprint and matching recovery app. The public package uses SD
installation.
