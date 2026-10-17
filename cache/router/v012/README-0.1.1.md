# trader-vps (deploy/router)

A small private "VPS" in ONE container for the user's MikroTik router (CCR2116, RouterOS 7
container package, linux/arm64): Debian 13 (trixie), Python 3.14, Node.js and npm, an SSH
server (public key only, one user `trader`), tini as PID 1. The trading program and the AI
command-line tools are not in the image: the user installs and logs in to the official Claude
and ChatGPT CLIs later, as `trader`, into the persistent home. RouterOS commands are not part
of this folder.

Files: `Dockerfile` (base `python:3.14-slim-trixie` pinned by its linux/arm64 digest),
`entrypoint.sh` (start checks, paths, host key, key check, then sshd and the stop),
`sshd_config`, `profile.sh` (login shell environment), `.dockerignore`, and
`to_docker_archive.py` (the fallback archive below; it is not part of the image).

## Build and export (from the project root, Docker Desktop with buildx)

    docker buildx build --platform linux/arm64 --provenance=false --sbom=false --load -t trader-vps:0.1.1 deploy/router
    docker save trader-vps:0.1.1 -o .cache/router/trader-vps-0.1.1-arm64.tar
    certutil -hashfile .cache\router\trader-vps-0.1.1-arm64.tar SHA256

Downloads: the base image (once) and Debian packages from deb.debian.org only. Package
versions are not pinned (only the base image is): a rebuild without the build cache takes the
current trixie packages and security updates. 0.1.1 changed only the files copied after the
package layer, so that layer (and every package in it) is the one of 0.1.0. The tar is an OCI
layout with a Docker `manifest.json` and gzip layers (Docker 29, containerd image store).
Build of 2026-10-15 (0.1.1): image id `sha256:3c56e937ae5b5adf3339378780794aea574a8679c249100fa347e45139c406fe`
(config `sha256:b87bf7528ec3a22f4398799e61bae7fc791bb89fa5a550dd3d705ec50ef8b61c`), tar 152990208 bytes,
sha256 `e7a4892a2c1cc68f4d3b677089f11b1a0535fc8187807a2cf6a790d61cd3c333`.

Fallback, if RouterOS refuses that tar: for such archives RouterOS 7.16-7.20 users reported
"error getting layer file", "failed to load next entry" or "import finished but no image
found", and an archive rewritten by skopeo worked (7.24.5 is not verified either way). This
writes the SAME image in skopeo's docker-archive layout (uncompressed layers, so the file is
about 3.4 times larger), offline, with the Python standard library; it checks every blob and
layer digest, and the same input always gives the same file:

    .venv\Scripts\python.exe -I deploy/router/to_docker_archive.py .cache/router/trader-vps-0.1.1-arm64.tar .cache/router/trader-vps-0.1.1-arm64-docker-archive.tar trader-vps:0.1.1

Build of 2026-10-15 (0.1.1): 526223360 bytes, sha256
`a509915186eed71689ee7597495e6221a4086bc7161bcc59141e403d0d547350`. `docker load` accepts it and gives
the same config and layers; RouterOS has not been tried with either archive.

## Runtime requirements (read the first lines of the start log on the router)

The first log line names what the container runtime gave the entrypoint:
`root powers: CapEff ...; uid map (inside outside count) ...; unprivileged ports start at ...`.
A `WARNING:` line follows for each item below that is missing. RouterOS does not document
which capabilities or uid map it gives a container; the values below were measured under
arm64 emulation with Docker, NOT on the router.

| Requirement | Without it |
|---|---|
| Start as root: leave the RouterOS `user` property empty | nothing can be prepared, sshd cannot run |
| CAP_CHOWN, CAP_FOWNER (first start on an empty volume; later starts change nothing) | the container exits at start |
| CAP_SETUID, CAP_SETGID, CAP_SYS_CHROOT (sshd privilege separation) | every login fails |
| CAP_AUDIT_WRITE | every SSH session with a terminal (the interactive AI CLIs) is closed at once |
| CAP_NET_BIND_SERVICE, only if unprivileged ports start above 22 | sshd cannot listen; the container exits |
| CAP_KILL (optional) | none: the stop then signals trader's programs as trader |
| a devpts mount on /dev/pts | SSH sessions get no terminal |
| the three paths below on the ext4 usb1 disk (exFAT, FAT, NTFS cannot keep owners) | warning, wrong owners |
| a uid map that covers 0 (root), 999 (sshd) and 1000 (trader) | logins or volume owners fail |

The smallest working set is the seven capabilities above: CapEff `00000000200404c9`.

Limits. `trader` may run at most 4096 processes and threads (RLIMIT_NPROC, `MAX_PROCESSES` in
`entrypoint.sh`, counted per uid in the whole kernel; root and sshd are exempt, and `trader`
cannot raise it), so a runaway program
or npm script cannot fork until the router runs out of memory. Memory cannot be capped from
inside without breaking Node.js: give the container `memory-max` (hard cap) and `memory-high`
(throttling) on the router, in bytes, for example 8589934592 and 6442450944 (8 and 6 GiB of the
16 GiB). Both are listed by `/container/add` in 7.24.5; their effect there is not verified.

## Stopping

On SIGTERM, SIGINT or SIGQUIT (RouterOS `stop-signal`, default 15) the entrypoint sends SIGTERM
to EVERY process of the container (sshd, the SSH sessions, programs in tmux or under nohup),
waits up to 8 s (`STOP_GRACE`) for them to end, sends SIGKILL to what is left (the log names
it) and exits 0. Keep RouterOS `stop-time` above 8 s (10 s or more); how 7.24.5 combines
`stop-time` and `stop-signal` is not verified. SIGHUP makes sshd re-read its configuration and
reaches nothing else. If sshd ends on its own, the other programs are stopped the same way and
the container exits 1, so `restart-policy` on-failure or always starts it again.

## Run-time environment

| Variable | Meaning |
|---|---|
| `AUTHORIZED_KEY` | The ONE public key that may log in as `trader`: `ssh-ed25519 <base64> [comment]` or `ecdsa-sha2-nistp256/384/521 ...`. No options, no second key, no line break, at most 1024 characters; the comment may hold letters, digits and `@ . _ : + / = -`. Checked on every start, then written by root to `/etc/ssh/authorized_keys/trader` (outside the home, so `trader` cannot add keys). Unset or refused: the container still runs, the log says why and that NOBODY CAN LOG IN; a key from an earlier start never survives. |
| `TZ`, `LANG`, `PYTHONUTF8` | Preset to `UTC`, `C.UTF-8`, `1` (image and every SSH session). Nothing to set. |

## Persistent paths (mount them from the usb1 disk)

| Path | Holds | Owner |
|---|---|---|
| `/home/trader` | the user's home: AI CLI logins, npm tools (`~/.local`, `NPM_CONFIG_PREFIX`), shell files | trader 750 |
| `/data` | the program's data (empty until the program is deployed) | trader 750 |
| `/etc/ssh/keys` | the SSH host key, made on first start, so the fingerprint never changes | root 700 |

An empty mount is fine: the entrypoint sets the owner and mode of the top level only where they
differ (never recursively), copies the shell skeleton into an empty home as `trader`, and
creates the host key once.

## Logging in

The log of every start prints the host key fingerprint: compare it on the first connection.

    ssh -o IdentitiesOnly=yes -i <private key> trader@<container address>

`MaxAuthTries` is 3, so `IdentitiesOnly=yes` stops an agent from offering too many keys.
No root login, no password, no sudo, no forwarding (see `sshd_config`). `python3` is 3.14
(`/usr/local/bin`); Debian's own `python3.13` in `/usr/bin` is only there because npm needs it.
