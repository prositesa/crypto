# Recorder and history autostart for production image 0.1.2

User decisions: `AUTOSTART-SERVICES-20261123` and `AUTOSTART-TO-CODEX-20261123`.

The running 0.1.2 entrypoint starts SSH but has no recorder/history startup hook.
Its pinned OCI manifest is
`sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643`;
the existing entrypoint has 463 lines and SHA256
`c1815f73b675632776d717acc49def1beb8b5741077ed2ad005189a3d52d8df9`.
The repository's newer `entrypoint.sh` also contains later supervisor behavior;
copying that whole file into the deployed 0.1.2 would introduce unrelated changes.

`scripts/router_autostart_image.py` reuses the existing verified OCI reader and
writer from `scripts/router_test_image.py`. It adds exactly one layer containing
only `/usr/local/sbin/trader-vps-entrypoint`, preserving its root ownership and
0755 mode. The eight original layers stay byte-identical. Runtime configuration,
accounts, SSH configuration, environment, mounts and packages stay unchanged;
only image version/history metadata and the new layer are added. Building the
archive executes no ARM code.

Each build writes through its own exclusively created temporary file and keeps
that file open through serialization and fsync. Publication uses an atomic
same-filesystem link that refuses any existing final path; a concurrent build or
dangling symlink cannot cause an earlier artifact to be replaced. Cleanup removes
only the temporary file owned by that build, after its handle closes.

The inserted `autostart-services.sh` block starts after SSH's child is created.
The original `as_trader` function drops UID/GID to 1000 and clears supplementary
groups **before** opening `/data/boot.log` or inspecting/executing trader-owned
paths. This prevents a root-side log redirection or writable script from
acquiring root privileges. Both existing startup scripts run independently:

- `/data/recorder/start-recorder.sh`
- `/data/archive/start-venues.sh`

Their existing flock locks provide idempotence. One missing, failing or blocked
script does not delay the other or block SSH's wait/stop path. The original
entrypoint's signal handling and shutdown code are unchanged.

From an isolated worktree, pass the canonical archive paths explicitly:

```powershell
C:/Python314/python.exe -I scripts/router_autostart_image.py `
  --base C:/Users/NSDAA/CRYPTO/.cache/router/trader-vps-0.1.2-arm64.tar `
  --out C:/Users/NSDAA/CRYPTO/.cache/router/trader-vps-0.1.2-autostart.1-arm64.tar
```

This is preparation until Linux checks, independent source review and the
native test3 trial have succeeded on the exact source/artifact. Codex prepares
the resulting image digest and concrete replacement instructions. The user
performs the production container swap in RouterOS with the same mounts and
settings. No production container or data is changed by the builder or tests.

## P6 image (P6R-08)

The P6 product image carries the same reviewed hook in its own entrypoint, so a
recreated trader-vps keeps the recorder, public-market, history, venues,
liquidations, Deribit and mirror services without a derivative image.
`router_autostart_image.py` stays the tool for the pinned 0.1.2 base only: it
patches a fixed 0.1.2 entrypoint at its `SSHD_PID=$!` anchor, which the P6
supervisor-owned SSH start does not have.

- `autostart_services()` holds `autostart-services.sh` byte for byte and runs for
  ROLE=vps right after the supervisor (which owns sshd) is started.
- /data is root:root 0755 in the P6 image (L9), so Root creates only an absent
  regular `/data/boot.log` as trader 0600. A link is never followed.
- On a stop signal the trader-uid services get SIGTERM at once, as under
  0.1.2-autostart.1. The supervisor's ordered Core stop no longer delays them.
- After V6 the services must be seen in `/data/boot.log` (visit A).
