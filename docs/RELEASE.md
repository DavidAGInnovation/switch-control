# Switch Control 0.6.0 — installation and API

[Install](../README.md#install) · [Update or uninstall](#update-or-uninstall) · [Python client](#python-client) · [API](#endpoints) · [Build and test](#build-and-test)

The service runs on the Switch under ID `430000000000000D`. HTTPS listens on port 7443.
DNS-SD advertises `_switch-control._tcp.local` and the `/mcp` endpoint.
The TLS-PSK compatibility interface listens on port 6012.

## Credentials and pairing

The optional setup helper provisions independent random 32-byte binary keys at
`/config/za-usb-control/wifi.key` and `tls.key`. These historical names are retained
for compatibility. The bearer token is the lowercase hexadecimal encoding of
`wifi.key`; it grants access to all authenticated operations. The device creates
its certificate, private key and random discovery identity locally.

To provision manually, securely generate two independent 32-byte binary files at
those paths before booting. Do not use text passwords or reuse the same key.
The helper's A button restarts the service after provisioning; X shows/hides the
bearer token. Do not share screenshots while the token is visible.

Verify the device certificate's SHA-256 fingerprint against the physical setup
screen before trusting it. For example, save the public PEM from `/certificate`
and inspect its DER fingerprint with `openssl x509 -in switch-cert.pem -noout
-fingerprint -sha256`. Fingerprint-checked TLS remains required for subsequent
requests. The Python client's configure command bootstraps trust over the
already authenticated PSK channel instead.

MCP clients use Streamable HTTP with the URL ending `/mcp`, the trusted device
certificate and an `Authorization: Bearer <token>` header. Local certificate and
LAN support depend on the client. Tools list schemas are available via `/tools`.
No OAuth server, browser page or internet relay is provided.

## Update or uninstall

**To update and keep your pairing**, download and extract the [release ZIP](https://github.com/DavidAGInnovation/switch-control/releases/download/v0.6.0/switch-control-0.6.0.zip).

1. Close any running game and power the Switch off fully.
2. Back up the current `/atmosphere/contents/430000000000000D/exefs.nsp` on your computer.
3. Copy the contents of `sd/` to the SD card root. Replace the service’s `exefs.nsp` and `flags/boot2.flag`. Preserve `/config/za-usb-control/` and the rest of the SD card.
4. Boot Atmosphère and check the connection with your existing client. Run only one version of the service at a time.

**To uninstall**, power off and remove `/atmosphere/contents/430000000000000D/`.
The setup NRO, credentials and client profiles are separate. Remove them if
you no longer need them.

## Python client

[Pair the client](../README.md#optional-python-client) once. Run these examples
from the ZIP’s `client/` folder or the repository root. Adjust the profile
path if you chose a different directory. The examples read the console status,
save a screenshot to a new file and press **A**. Check what’s on screen before
running the last command.

```sh
profile="$HOME/.config/switch-control/identity-free"
python3 -m switch_control --config "$profile/config.json" status
python3 -m switch_control --config "$profile/config.json" screenshot screen.jpg
python3 -m switch_control --config "$profile/config.json" call tap_buttons '{"buttons":["A"]}'
```

- **Existing profile** — `configure` creates a new directory and refuses to overwrite an existing one. Keep the profile private. It contains a token, a trusted certificate and a configuration file that references both by absolute path.
- **Discovery** — If multicast discovery is unavailable, replace `--host auto` with `--host` followed by the console’s IPv4 address during setup. Once paired, `auto` tries the stable hostname through the system mDNS resolver before falling back to DNS-SD.
- **Connection errors** — Keep the console awake. Check that the client has local network access and that only one matching console is reachable. On macOS, check the process named in the error message.
- **Available tools** — `GET /tools` and MCP `tools/list` describe all 34 tools. Run `python3 -m switch_control --help` for CLI commands.

## Endpoints

- `GET /status`, `GET /screenshot`, `GET /tools`.
- `GET /titles?cursor=0`, `GET /dlcs?storage=sd&cursor=0`.
- `POST /input/tap`, `/input/sequence`, `/input/stick`, `/input/clear`.
- `GET /settings`; `POST /settings` with `name` and `value`: brightness, volume,
  automatic brightness, theme or nickname. Theme visibility may wait for HOME
  to reload. Individual status failures are reported as null plus native codes.
- `GET /directory?path=/switch&cursor=0`, `POST /directory?path=...`.
- `GET /stat?path=...`, `GET /hash?path=...`.
- `GET /files?path=...&offset=0&size=65536`, `PUT /files?path=...` (one chunk),
  `DELETE /files?path=...&expected_sha256=...`.
- For larger uploads: `POST /uploads` with path, size, sha256 and optional
  expected_sha256; `PUT /uploads/<id>?offset=...` for binary chunks; then
  `POST /uploads/<id>/commit`, or `DELETE /uploads/<id>` to abort.
- `POST /tools/<tool-name>` exposes the same typed operations as MCP.
- `POST /mcp` supports initialize, ping, tools/list and tools/call. Notifications
  receive 202; optional SSE and session DELETE are declined with 405.

HTTP bodies and transfer chunks are bounded to 64 KiB; verified files are
limited to 8 GiB. MCP write_file accepts base64 up to 48 KiB of decoded bytes.
Uploads default to creating a new file; replacements and deletions check the
expected old SHA-256. System and input parameters are validated. Timed analog
input recenters and detaches afterward, with positive Y pointing up.

Credentials and the running service are protected from SD mutations. Changes
under `/atmosphere/` require the game closed. No NAND/save partitions are mounted.
File publication is not power-loss atomic; retain and inspect recovery files
if power is lost between renames. Directory pages can change while listed.

## Background jobs

- `tap_sequence` and `run_input` accept up to 32 steps and 120 seconds total.
  Each step combines a button chord and both analog sticks, with 1..10000 ms
  duration and 0..10000 ms wait. `run_input` is also `POST /input/run`.
- Jobs return a random `action` ownership token immediately. Poll with
  `input_status` (`POST /input/status`), cancel with `cancel_input`
  (`POST /input/cancel`), and renew with `renew_input` (`POST /input/renew`).
  Renew within ten seconds for longer sequences. Stale tokens cannot restart
  completed or expired input. The optional client's `wait_input` renews while
  waiting, reports progress and cancels on interruption.
- `hold_input` (`POST /input/hold`) requires `lease_ms` between 100 and 10000.
  Renewal requires that action's token. A lost client expires automatically;
  completed, cancelled, expired, sleep and network transitions release HID.
  `clear_input` is an authenticated emergency stop shared by clients.
- Timed `tap_buttons` and `set_stick` keep their previous synchronous behavior
  up to one second. Longer inputs return an asynchronous action token.
- Files are transferred in 64 KiB chunks with an 8 GiB verified-file ceiling,
  subject to the SD filesystem's limits. Hashes and commit verification above
  1 MiB run cooperatively: responses include a random `job` token. Poll
  `GET /file-jobs/<job>` or cancel with DELETE. MCP equivalents are
  `file_job_status`, `cancel_file_job`, and `start_hash`. Inspect upload bytes
  and verification state with `GET /uploads/<upload>`; DELETE aborts uploads.
- Staged replacement, expected-hash checks, publication verification and prior
  file restoration remain in place. Job cancellation during verification can
  restore the prior file. A completed publication cannot be undone by cancelling
  its old job token. Power loss is still not atomic.
- `GET /files?path=...&tail=4096` and MCP `tail_file` read the end of a log.
  NativeClient upload/download helpers stream with verification, progress
  callbacks and cancellation callbacks; keyboard interruption aborts work.

## Installed games and DLC

The v0.6.0 ZIP includes both inventory endpoints. Two later source changes add
the `excluded` list for application records and the optional DLC fields
`cnmt_content_id` and `payload_content_ids`. Clients using the ZIP should
allow for these fields to be absent.

- `GET /titles?cursor=0` / `list_installed_titles` page through installed
  applications (16 records per page), with title ID, name, storage,
  `base_version`, `patch_version` and `has_patch`. The reported `version` is the
  larger installed version. `complete` reports application inventory coverage;
  `dlc_inventory: true` advertises the separate DLC endpoint.
  In builds with the inventory fix, `excluded` lists each application record
  without a resolved base game by `title_id` and `reason`. Confirmed
  `dlc_only`, `patch_only` and `patch_and_dlc_only` records do not make the
  game list incomplete. Uncertain records are `unresolved` and set
  `complete` to false. Follow `next` until -1, even on a short or empty
  page. The cursor counts all scanned records, including exclusions.
  Pages can change while installation records change.
- `GET /dlcs?storage=sd&cursor=0` / `list_installed_dlcs` enumerate installed DLC
  title IDs, numeric versions, storage and per-record `complete` flags. Select
  `sd`, `internal` or `gamecard`; cursors are multiples of 16 and each page holds
  at most 16 records. `available: false` identifies absent removable media;
  `complete: false` with `enumeration_error` identifies an unreadable inventory.
  Keep the same metadata `snapshot` digest across pages or discard the scan.
  A record is complete only when all referenced registered content files exist
  with their recorded sizes. This reports installation independently of tickets,
  account ownership or public version coverage. Enumeration is bounded to 8,192
  metadata keys per storage; exceeding the bound reports an incomplete scan.
  Repeated DLC IDs select the latest registered version per storage; clients can
  combine copies and use the highest complete installed copy.
  Current builds also return `cnmt_content_id` and `payload_content_ids`
  together for complete records with one metadata archive and at most
  16 other archives. Each ID is a 32-digit hexadecimal string. The array
  excludes the metadata ID and has no ordering guarantee. Older builds
  omit these fields. Missing fields mean the content identity is unknown.
  Match a local package only when the metadata ID maps to one title,
  version and full payload set across the selected storage locations.
  These IDs come from the content database. The service checks installed
  sizes and presence without hashing or exporting the installed files.

## Network and power

- `GET /network`, `/network/dns` / `network_status` report effective IP, mask,
  gateway, DNS and connection status; saved Wi-Fi credentials are never returned.
- `GET /lifecycle` / `lifecycle_status` report PSC registration, sleep/wake
  counters and cleanup state. Leased input is unavailable if power registration
  fails. Sleep cancels input and unfinished transfers before filesystem sleep;
  wake/network changes rebuild both listeners without replaying commands.

## File transfers and connections

The optional Python client's `put` and `get` commands use the native API; add
`--progress` for byte counts on stderr, and press Ctrl-C to cancel.

HTTPS connections can carry consecutive requests, avoiding a TLS handshake for
every chunk. Authentication is checked on every request. The server bounds
native connections to four and idle/request time to five seconds; the optional
client starts a fresh connection after three seconds of local inactivity.
Failures propagate without replaying writes. Call `NativeClient.close()` when
finished. The title inventory marks malformed/unavailable names with
`name_available: false` while preserving the title ID and storage metadata.

## DNS and clock controls

- `POST /network/dns` / MCP `set_dns` accepts `{"automatic":true}` to restore
  automatic DNS, or `{"automatic":false,"primary":"1.1.1.1","secondary":"9.9.9.9"}`
  for manual IPv4 DNS. Secondary defaults to `0.0.0.0` (unused). Only the DNS
  fields of the currently selected saved profile are changed; Wi-Fi passwords,
  IP settings and proxy settings are preserved and never returned.
- DNS writes are delayed 250 ms to acknowledge the request first. They return
  an operation ID and `scheduled` state. Read `GET /network/dns/update` or MCP
  `dns_update_status` after reconnecting to inspect `pending`, `state` and the
  native `result`. Profile/DNS changes during scheduling cancel a stale write.
  Sleep cancels pending writes. A successful profile rewrite triggers one
  listener/discovery rebuild; requests are never replayed automatically.
- `GET /network/dns` / `network_status` includes effective DNS plus the saved
  `configured_primary_dns` and `configured_secondary_dns` values.
- `GET /settings/datetime` / `get_datetime` reports local calendar fields,
  UTC `timestamp`, timezone name, UTC offset, effective `automatic_sync` and
  `saved_automatic_sync`. The timezone is read-only.
- `POST /settings/auto-time` / `set_auto_time` with `{"enabled":true|false}`
  updates both the runtime clock-correction setting and its saved preference.
  `GET /settings/auto-time` / `get_auto_time` reports their current values.
- `POST /settings/datetime` / `set_datetime` accepts either a UTC `timestamp`
  (Unix seconds, 2000..2099) or all six local fields: year, month, day, hour,
  minute and second. Local fields use the console's current timezone. Invalid
  dates and DST gaps are rejected; ambiguous DST times require a UTC timestamp.
  Manual time setting disables automatic synchronization so the value can
  persist. If a clock write fails, the prior time and sync settings are restored
  where the native services permit, and rollback results are reported.

## Memory diagnostics

These commands use the PSK interface and the debugger already owned by
Atmosphère's cheat manager. Generic operations report title/process/build IDs,
main and heap extents, memory mappings and bounded reads. They do not write game
memory, choose arbitrary processes or implicitly attach on a read.

`openForeground` explicitly asks Atmosphère to attach to the foreground game
when no process is selected. This can load that game's configured cheats and
activate them according to Atmosphère settings, so it is not a passive query.

Commands: `openForeground`, `getProcessID`, `getTitleID`, `getBuildID` (eight
bytes), `getFullBuildID`, `getMainNsoBase`, `getMainNsoSize`, `getHeapBase`,
`getHeapSize`, `queryMemory ADDRESS`, `peekMain OFFSET SIZE`, and
`peekAbsolute ADDRESS SIZE`. Addresses/offsets are hexadecimal and byte counts
are decimal, limited to 65536. The reader does not scan game-specific objects or
interpret game data structures. Its commands use the selected process's reported
metadata and mappings, without title or build restrictions. See
`firmware/reader/source/main.c` for the command dispatcher.

## Tested scope and limits

| Build | Checks performed |
| --- | --- |
| v0.6.0 release | The full host suite and Switch build passed. There was no separate hardware run of the release binary. |
| Development build on HOS 23.6.0 | Installed game and DLC inventory. |
| v0.5.0 on one Switch running HOS 23.0.1 | HTTPS and MCP, discovery, controller cleanup and leases, transfers above 64 MiB, cancellation, sleep and wake, system settings, automatic DNS profile writes and clock changes with synchronization restored. |

Host tests cover manual DNS address changes. Hardware checks have yet to cover
startup after reboot, other console and firmware combinations, a second physical
client or the full 8 GiB transfer limit.

**File size limits** depend on the SD filesystem. Switch Control verifies files
up to 8 GiB. FAT32 requires each file to be smaller than 4 GiB.

**Power loss can interrupt a replacement.** Keep hidden transfer and recovery
files for inspection. The API protects its own credentials and service files
and blocks changes to the Nintendo directory. Close games before writing under
`/atmosphere/`. The service never mounts NAND or save partitions.

## Maintainer updater source

The public ZIP deliberately contains no prebuilt updater or legacy recovery app.
The source-only `firmware/file-update/prepare.py` takes a new executable, a separately
reviewed recovery NRO, an output directory, `--version` and `--old-sha256`.
Its old-service fingerprint, backup directory and recovery program must match
the intended installation. `switch_control/install_update.py` accepts only bundles containing
an explicit updater path. The updater health-check/commit channel is temporary;
ordinary installation needs only the SD instructions above.

## Build and test

The service and setup helper build with Docker using the pinned
`devkitpro/devkita64:20260219` toolchain and Mbed TLS 3.6.7 commit
`068ff080b369adfac81509f9b57b2afabaf82dc5`.
Start Docker and run these commands from a fresh checkout or the ZIP’s
`source/` directory. Choose new absolute paths outside the source tree.

```sh
sh firmware/usb-resident/prepare_mbedtls.sh /absolute/new/mbedtls-switch
python3 scripts/assemble_release.py /absolute/new/release --mbedtls-root /absolute/new/mbedtls-switch
```

The ZIP contains SD files, the optional helper, project source, client scripts,
license notices, build metadata and a SHA-256 manifest. No provisioned keys or certificates are bundled. The matching Mbed TLS
source is also published as a separate release asset. See [third-party notices](THIRD_PARTY.md).

### Host tests

Install a C compiler, OpenSSL development headers, pkg-config, Git, Make
and Python 3.13+ with OpenSSL PSK support. Use a separate, new directory
for the host build of Mbed TLS.

```sh
sh scripts/prepare_host_mbedtls.sh /absolute/new/mbedtls-host
ZA_MBEDTLS_HOST_ROOT=/absolute/new/mbedtls-host python3 scripts/check.py
```

CI runs the host tests with no skipped tests and builds the Switch package.
The generated C tool schemas are checked against `switch_control/control.py`.
