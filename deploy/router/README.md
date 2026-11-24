# L9/B10 image source0.2.1 (not built or accepted)

This local source integrates the frozen stdlib supervisor while retaining the0.1.2
PID1 shell, strict SSH validation, base digest, packages and Node/npm environment.
Build context is the new directory produced by `scripts/deploy/build_image_context.py`
from a frozen tracked snapshot and the four existing hash-locked ARM SafeBox wheels.
It admits only the reviewed router files and those wheel bytes. No project cache,
home, secret or credentials enters the context. This source and context DATA do
not establish a built image, router transfer or C1-C7 acceptance.

Without an activated release the image runs supervised SSH with state
HELD_RELEASE_DECLARATION_UNAVAILABLE. Activation is L10's /data/releases/current
symlink flip and stays HELD (it needs the PR20 store schema ranges); nothing here
creates or repairs current. Core and portal are not auto-discovered from a made-up
manifest. When current exists, Core is declared from that release only if the
receiver's own records are consistent: receipt INSTALLED/VERIFIED, manifest digest,
format and version, deploy:coresock 0640 records, a deploy-owned venv interpreter.
A refused release keeps SSH up with state HELD_RELEASE_DECLARATION_REFUSED. Portal
is never declared: no portal listener exists. The watchdog polls at the selected
release's registry heartbeat interval (runtime.heartbeat.interval_s), read under
the Core identity exactly as Core reads it; the stale age stays the plan's 60 s and
an interval above 30 s is refused. The root-only wrappers execute only that selected
release through the stdlib FD3/setpriv API and stay held without it. These selectors
check consistency of deploy-written records; they do not authenticate the producer.

UIDs: trader1000, core1001, portal1002, deploy1003; groups coresock1004 and
supctl1005. Core belongs to coresock because its actual native server must chgrp
core.sock; portal/deploy consume that socket. Deploy has ForceCommand only,
without PTY/forwarding; its L10 command currently returns a fixed refusal.

The entrypoint copies/unsets TRADER_VAULT_KEY and TRADER_VAULT_KEY_NEXT before
external commands, sends the bounded two-line L6 payload only on a small dash
here-document fd3, then unsets the private shell copies. Missing/wrong/malformed
keys must not stop SSH. Malformed oversized/newline transport is represented by
a fixed malformed envelope, never logged or put on disk/argv/environment.

C3 remains OPEN: configuring a master key as a Docker/RouterOS environment input
can retain it in runtime metadata/Config.Env, and shell unset cannot erase the
initial /proc/1/environ block. This source does not waive that contradiction.
Root-only wrapper reads of PID1's original block must remain inaccessible to the
trader identity. The later Q-SI3-1/A3 decision keeps the program vault until SI9;
this does not open safe-box locks or import safe-box code.

The root run directory is root:supctl0750; core.run is core:coresock0750.
Data/state, vault and backups are core0700; central logs root:deploy0750,
portal portal0700, releases deploy0755 and inbox deploy0700. Existing data is
never recursively re-owned or migrated here. A real migration/release is separate.
Bootstrap uses disjoint native core data/log paths under state, not overlapping
paths. The0.0.0.dev0 release text is an explicit uninstalled schema sentinel.

TLS is generated once as portal via local openssl P-256 with IP SAN172.31.0.2,
under /data/portal/tls. Only its SHA256 fingerprint may be logged. Its private
TLS key is separate from the master vault key. Liveness checks only the actual
supervisor identity, fresh private status and its live SSH child; it says nothing
about exchange connectivity, credentials, providers or trading readiness.

PID1 first TERM-signals the supervisor and allows35s for its ordered shutdown,
then retains the old8s all-process fallback and reaping. Router stop budget and
actual SIGCgt, UID/caps/proc denials, FD secrecy, rotation, crash and orphan checks
need ROOT's new image/native gates. They are not established by static/unit data.

## Brain role (B10, AMENDMENT6)

The same image accepts only ROLE=vps (default) or ROLE=brain. Brain rejects
forbidden environment names before copying the PID1 bootstrap values or starting
an external command, including an empty exported value. DEPLOY_KEY is a public
SSH key; AUTHORIZED_KEY and all vault/API/token/loader/proxy inputs are refused.
Each child receives a new constant environment. The brain role removes the vault
and Core-control wrappers and creates no vault, Core or portal data directories.
Constrained SSH accepts deploy only. The retained PID1 shell and ordered shutdown
remain the same in both roles.

The immutable uid map is ai1101-1107/1109, attestd1120 and brn1131-1137/1139.
Uid1108/1138 remain unused after the human removed that provider; no identity is
renumbered. CLI homes /home/ai/<provider> and runner homes /home/brn/<provider>
are0700, owned by their respective uid. /data/bin is root0755. The root-owned
/run/brain0711 permits traversal into per-call private directories without giving
an AI write access to the socket parent; slots remain root:brainrun1110 0770.
Attestd and runners drop capabilities, set no-new-privs and take only brainrun as
a supplementary group. The root IMAGE helper alone launches official CLI bytes
under ai identities; bot-written runner code never runs as an ai uid.

The pure service table binds the program release's runner interpreter separately
from the SAFE_BOX release's attestd interpreter. A normal L10 receipt is not a
signed SAFE_BOX release. Before service admission the actual IMAGE installer must
verify SF1, every MANIFEST row, the Ed25519 approval statement, the first-use
/data/brain/trust/approval.pin and the monotonic sequence from the read-only
/run/trader-sbrel export. /run/trader-attest must also be an actual read-only
mount. Missing producers or unqualified CLI pins keep brain services in
HELD_SIGNED_SAFEBOX_RELEASE_UNAVAILABLE; supervised deploy SSH stays available.
An IMAGE-internal root.trust.json is only an installed-byte receipt after that
verification. It can never supply authentication by itself. Trust-repin and
CLI activation must remain refused until their real custody/probe producers are
bound; no command, environment value or fabricated schema range substitutes.

The B10 witness catalogue names C8-C14 and C-AT1..C-AT3 separately. Missing native
peer, network, actual helper/CLI, signed export or parent-death observations stay
UNQUALIFIED. Historical C1/C3/C4 do not alias those checks. The local ARM control
runner now refuses a mismatched Docker daemon architecture before creating a
container; target arm64 tests run natively in trader-test through linux_gate.
No image build, router deployment, official CLI download, provider call or sign-in
is authorized or claimed by these source changes.

## Retained0.1.2 historical source and measured evidence

Everything below is the unchanged historical0.1.2 README. Its build hashes,
owners, single-user and8s stop description apply to that old image only; use the
new source above for current behavior. Do not repeat its completed build tests.

# trader-vps (deploy/router)

A small private "VPS" in ONE container for the user's MikroTik router (CCR2116, RouterOS 7
container package, linux/arm64): Debian 13 (trixie), Python 3.14, Node.js and npm, an SSH
server (public key only, one user `trader`). The entrypoint script itself is PID 1 (since
0.1.2, see "PID 1"). The trading program and the AI command-line tools are not in the image:
the user installs and logs in to the official Claude and ChatGPT CLIs later, as `trader`, into
the persistent home. RouterOS commands are not part of this folder.

Files: `Dockerfile` (base `python:3.14-slim-trixie` pinned by its linux/arm64 digest),
`entrypoint.sh` (PID 1: start checks, owners and modes, host key, key check, then sshd and the
stop), `sshd_config`, `profile.sh` (login shell environment), `.dockerignore`, and
`to_docker_archive.py` (the fallback archive below; it is not part of the image).

## Prepare the current offline image context

Use an already frozen, verified tracked source directory and its JSON inventory
(`head` and `files`, optionally `archive_sha256`, as in the L10 bundle snapshot).
The wheelhouse must contain exactly the four approved `deps/locks/safebox.lock`
ARM wheels. Context preparation executes no wheel or ARM binary and installs
nothing. It rechecks every frozen file and wheel before and after copying;
an existing output directory, a link, a changed input or an extra wheel refuses.

    C:/Python314/python.exe -I scripts/deploy/build_image_context.py --source <frozen-source> --inventory <frozen-inventory.json> --wheelhouse <locked-arm-wheelhouse> --output <new-image-context> --platform manylinux_2_41_aarch64

`context-manifest.json` records the source identity and exact output hashes.
The Dockerfile copies only the four `.whl` files into root-owned
`/opt/wheels/safebox` as 0444. It keeps the audit lock outside that runtime
directory: the SafeBox loader installs offline from the signed release's own
verified lock, and refuses any non-wheel entry in its wheel directory.

After the required image and phase checks qualify the exact source, build with
that generated directory as the context. Product ARM tests run on `trader-test`;
this preparation step supplies no emulated test or deployment acceptance.

## Historical 0.1.2 build and export (2026-10-15)

The following commands and hashes document the old image. The current 0.2.1
source requires the generated offline context described above.

    docker buildx build --platform linux/arm64 --provenance=false --sbom=false --load -t trader-vps:0.1.2 deploy/router
    docker save trader-vps:0.1.2 -o .cache/router/trader-vps-0.1.2-arm64.tar
    certutil -hashfile .cache\router\trader-vps-0.1.2-arm64.tar SHA256

Downloads: the base image (once) and Debian packages from deb.debian.org only. Package
versions are not pinned (only the base image is): a rebuild without the build cache takes the
current trixie packages and security updates. 0.1.1 and 0.1.2 changed only the files copied
after the package layer, so that layer (and every package in it) is the one of 0.1.0
(diff id `sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63`); tini is
still installed there but no longer used. The tar is an OCI layout with a Docker
`manifest.json` and gzip layers (Docker 29, containerd image store).
Build of 2026-10-15 (0.1.2): image id `sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643`
(config `sha256:ed963b60a03428f505f679c885af12f9ab959d15ba482d6f8e3849fa07ecbcd6`), tar 152993280 bytes,
sha256 `6af7da058a810ab9855b40f57be4ac23deecf35d394bd76defe5628b874cebe9`.

Fallback, if RouterOS refuses that tar: for such archives RouterOS 7.16-7.20 users reported
"error getting layer file", "failed to load next entry" or "import finished but no image
found", and an archive rewritten by skopeo worked (7.24.5 imported the 0.1.1 tar, the main
one, without trouble). This writes the SAME image in skopeo's docker-archive layout
(uncompressed layers, so the file is about 3.4 times larger), offline, with the Python
standard library; it checks every blob and layer digest, and the same input always gives the
same file:

    .venv\Scripts\python.exe -I deploy/router/to_docker_archive.py .cache/router/trader-vps-0.1.2-arm64.tar .cache/router/trader-vps-0.1.2-arm64-docker-archive.tar trader-vps:0.1.2

Build of 2026-10-15 (0.1.2): 526233600 bytes, sha256
`d9b6b9f02951fd404594cf27d804462001140f12043ebdf34e179873f9914551`. `docker load` accepts it and gives
the same config and layers.

## On RouterOS (what the router log showed on 2026-10-15, with 0.1.1)

- First line: `root powers: CapEff 0000003fffffffff; uid map (inside outside count) 0 32768
  1878523903; unprivileged ports start at 1024`. RouterOS gives every capability its kernel
  knows (bits 0-37) inside a user namespace (root inside is uid 32768 outside); devpts was
  there (no warning).
- The host key was made, the key accepted, sshd listened. The first login failed:
  `Authentication refused: bad ownership or modes for directory /etc/ssh`, then `Failed
  publickey for trader`. sshd (`StrictModes`) reads the key file only when the file and every
  directory above it belong to root (or trader) and are not writable by group or others.
  RouterOS builds the root file system itself (and puts the `/etc/ssh/keys` mount inside
  `/etc/ssh`), and `/etc/ssh` came out wrong; the exact owner and mode are not known yet.
  0.1.2 repairs that path on every start and logs each change with the old owner and mode
  (see "Owners and modes"): the next start log on the router shows exactly what was wrong.
- `srclimit_penalise: ... deferred penalty of 5 seconds for penalty: failed authentication`:
  OpenSSH 10 penalises a source address after failed logins (`PerSourcePenalties`, defaults);
  after enough failures the laptop is refused for a while, then it clears by itself.
- On a stop: `*** signal 15 (Terminated) not caught, kill immediately`, then `exited with
  signal 9 (Killed)`. RouterOS sends SIGKILL at once when PID 1 does not CATCH the stop signal.
  tini (PID 1 of 0.1.1) blocks signals and waits for them, so it has no handler and the
  graceful stop below never ran. 0.1.2 has a PID 1 with real handlers ("PID 1").
- sshd lines ended with a stray `r`: `sshd -e` ends each line with a carriage return and a line
  feed. 0.1.2 passes sshd's log through a filter that drops the carriage return.
- About 50 s passed between `*** started` and the first entrypoint line on the first start (USB
  disk); RouterOS probably prepares the mounts then. Nothing in the image waits that long.

## PID 1

The entrypoint (`/bin/sh`, Debian's dash) is PID 1. Its traps for TERM, INT, QUIT and HUP are
real signal handlers, so the kernel reports them in `SigCgt` of `/proc/1/status`, which RouterOS
evidently reads. It collects every orphan that ends: dash's `wait` (where PID 1 spends its
time) and every foreground command wait for ANY child. A signal it has no trap for never
reaches PID 1 (the kernel drops it), so it cannot end the box by accident.

Measured on 2026-10-15 with Debian trixie's own builds (tini 0.19.0, dumb-init 1.2.5, dash
0.5.12), natively (linux/amd64, no emulation, as a native kernel like the router's reports it):

| PID 1 | SigCgt | TERM, INT, QUIT caught | RouterOS would |
|---|---|---|---|
| `tini --`, also `tini -g`, `tini -s -g -p SIGTERM`, `tini-static` | `0000000000000000` (SigIgn `0000000000300000`: TTIN, TTOU) | no | SIGKILL at once (as seen) |
| `dumb-init`, also `dumb-init --single-child` | `000000007ffbfeff` (every signal but KILL and STOP) | yes | send SIGTERM and wait |
| dash with the entrypoint's traps (a stand-in script; the image is arm64 only) | `0000000000014007` (HUP, INT, QUIT, TERM, CHLD) | yes | send SIGTERM and wait |

Under arm64 emulation (qemu) the values carry qemu's own bits (`0000000c000004dc` for tini; the
entrypoint shows `0000000c000144df`). Every candidate reaped an orphan. dumb-init was not chosen:
it forwards every signal to the entrypoint, where one without a trap (USR1, PIPE, ALRM, ...)
ends the entrypoint at once, without the graceful stop; it is also one more package and layer.

## Owners and modes (repaired on every start, before sshd runs)

Each change is logged as `<path>: owner and mode set to <uid:gid> <mode> (were <uid:gid>
<mode>)`; a start where everything is right changes nothing and needs neither CAP_CHOWN nor
CAP_FOWNER. Never recursive.

| Path | Owner and mode |
|---|---|
| `/`, `/etc`, `/etc/ssh`, `/etc/ssh/authorized_keys` (the key path), `/home`, `/run/sshd` | root:root 755 |
| `/etc/ssh/authorized_keys/trader` (written on every start) | root:root 644 |
| `/etc/ssh/keys` and the host key in it (its `.pub`: 644) | root 700, key root 600 |
| `/home/trader` (the AI tools' logins live there) | trader 700 |
| `/data` | trader 750 |

Then the line `key path checked for sshd (StrictModes)` confirms the path. If root cannot repair
an element (possible on RouterOS: an owner outside the uid map, which the kernel shows as uid
65534 and which even root in the container cannot change), a WARNING names it with its owner and
mode, and:
when trader cannot write the key file or any directory above it (checked as trader), that start
runs sshd with `StrictModes=no` (logged; the check exists so that nobody but root and the user
can change the key file, and trader is the only user); otherwise StrictModes stays on and
NOBODY CAN LOG IN (logged). A failed repair of the persistent paths stops the container (exit 1).

## Runtime requirements (read the first lines of the start log on the router)

The first log line names what the container runtime gave the entrypoint:
`root powers: CapEff ...; uid map (inside outside count) ...; unprivileged ports start at ...`.
A `WARNING:` line follows for each item below that is missing. RouterOS does not document
which capabilities or uid map it gives a container; the values below were measured under
arm64 emulation with Docker (RouterOS 7.24.5 gave all of them, see "On RouterOS").

| Requirement | Without it |
|---|---|
| Start as root: leave the RouterOS `user` property empty | nothing can be prepared, sshd cannot run |
| CAP_CHOWN, CAP_FOWNER (first start on an empty volume; later starts change nothing) | the container exits at start |
| CAP_SETUID, CAP_SETGID, CAP_SYS_CHROOT (sshd privilege separation) | every login fails |
| CAP_AUDIT_WRITE | every SSH session with a terminal (the interactive AI CLIs) is closed at once |
| CAP_NET_BIND_SERVICE, only if unprivileged ports start above 22 | sshd cannot listen; the container exits |
| CAP_KILL (optional) | none: the stop then signals trader's programs as trader |
| a devpts mount on /dev/pts | SSH sessions get no terminal |
| the three paths below on the ext4 nvme1 disk, the router's internal NVMe (exFAT, FAT, NTFS cannot keep owners) | warning, wrong owners |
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

On SIGTERM, SIGINT or SIGQUIT (RouterOS `stop-signal`, default 15) PID 1 sends SIGTERM to EVERY
process of the container (sshd, the SSH sessions, programs in tmux or under nohup), waits up to
8 s (`STOP_GRACE`) for them to end, sends SIGKILL to what is left (the log names it) and exits
0; when everything obeys, the stop takes about 1 s. Keep RouterOS `stop-time` above 8 s (10 s
or more). SIGHUP makes sshd re-read its configuration and reaches nothing else. If sshd ends on
its own, the other programs are stopped the same way and the container exits 1, so
`restart-policy` on-failure or always starts it again. sshd's log filter ignores the stop
signals, so sshd's last lines still reach the log.

## Run-time environment

| Variable | Meaning |
|---|---|
| `AUTHORIZED_KEY` | The ONE public key that may log in as `trader`: `ssh-ed25519 <base64> [comment]` or `ecdsa-sha2-nistp256/384/521 ...`. No options, no second key, no line break, at most 1024 characters; the comment may hold letters, digits and `@ . _ : + / = -`. Checked on every start, then written by root to `/etc/ssh/authorized_keys/trader` (outside the home, so `trader` cannot add keys). Unset or refused: the container still runs, the log says why and that NOBODY CAN LOG IN; a key from an earlier start never survives. |
| `TZ`, `LANG`, `PYTHONUTF8` | Preset to `UTC`, `C.UTF-8`, `1` (image and every SSH session). Nothing to set. |

## Persistent paths (mount them from the nvme1 disk)

| Path | Holds | Owner |
|---|---|---|
| `/home/trader` | the user's home: AI CLI logins, npm tools (`~/.local`, `NPM_CONFIG_PREFIX`), shell files | trader 700 |
| `/data` | the program's data (empty until the program is deployed) | trader 750 |
| `/etc/ssh/keys` | the SSH host key, made on first start, so the fingerprint never changes | root 700 |

An empty mount is fine: the entrypoint sets the owner and mode of the top level (see "Owners and
modes"), copies the shell skeleton into an empty home as `trader`, and creates the host key once.

## Logging in

The log of every start prints the host key fingerprint: compare it on the first connection.

    ssh -o IdentitiesOnly=yes -i <private key> trader@<container address>

`MaxAuthTries` is 3, so `IdentitiesOnly=yes` stops an agent from offering too many keys.
No root login, no password, no sudo, no forwarding (see `sshd_config`); the protocol banner
names the OpenSSH version only (`DebianBanner no`). `python3` is 3.14 (`/usr/local/bin`);
Debian's own `python3.13` in `/usr/bin` is only there because npm needs it.

## IMAGE transport policy (implementation waits)

The root IMAGE publishes `brain.runtime-policy.v1` at the fixed
`/run/brain/runtime-policy.json` before the attestd listener or children start.
It is root:root 0444, single-link, under root:root 0711. SSH-only HELD startup
does not publish it. Existing different or unsafe DATA is refused and preserved.
The runner receives its five required flags from the same immutable policy;
the VERSION wrapper forwards its three explicit budgets. SafeBox reads only the
fixed protected file and projects its two attestd budgets, without importing
IMAGE code or accepting a path, environment value or RPC policy.

These are ROOT engineering implementation choices, not new user decisions:
core frame 5000ms (existing source value), whole attest exchange 300000ms,
cancel wait 30000ms, control queue 32, startup observation age 300000ms,
attestd frame 5000ms, helper cleanup wait 120000ms, VERSION result 10000ms,
VERSION handoff frame 5000ms and VERSION cleanup wait 120000ms. Wait expiry
does not certify completed cleanup; missing real evidence stays HELD.

HUMAN call counts, model selection, cadence, C9 role limits, UID/sandbox policy
and sign-in TTL are unchanged. The local 600s plan versus current CALL path
ceiling of 300s remains explicit unqualified scope debt. Policy DATA alone
supplies no charter, account binding, attestation ACK or READY. Actual model
selection/helper readiness and RuntimeInputs composition remain required.

## Installed provider projection

IMAGE `brain_startup_coordinator.coordinate(release, selections)` requires explicit trusted model selections, actual VERSION/tree observations, the current verified release and the fixed writable shared mount `/run/trader-brain-installed`. It atomically publishes canonical `providers.json` as root:root 0444. Core `brain_installation.installed_specs(clock, max_age_ms=...)` requires the exact read-only mount, root file custody, freshness, actual matching kernel boot and time namespace. It changes only observed tree pins of supported specifications. The socket-only `/run/trader-brain` stays separate.

The RouterOS mount, P0 mapping/time namespace, actual model-selection producer and startup ordering/callers remain unqualified integration requirements. Packaged modules alone do not activate providers. The current closed build context has 17 router files plus four pinned ARM wheels, the SafeBox lock and inventory (23 files total).

# B12 dress rehearsal and rollout runbook (Phase 7, not executable)

Preparation only. Added 2026-11-12 under Root's ANSWER 2026-11-12 18:51 UTC TO CLAUDE
(docs/HANDOFF.md), which released this file for additive B12 runbook sections; every section
above stays byte-identical. This runbook authorizes no run, no native job, no deploy, no
download, no sign-in, no RouterOS change and no LIVE act, and it claims no gate, rehearsal or
acceptance. It is authoritative; docs/evidence/phase-7/b12-runbook-draft.md only points here.
Plan: `.cache/brain-design/PLAN.md`, section "B12: Dress rehearsal and router rollout" (shared
cache, mirrored through sync-state). Decisions are named by their id or title in
docs/spec/readme-answers.md.

## Binding rules that replace plan text

- Native only, never emulated (readme-answers "Tests on the router itself, never emulated";
  ROUTER-ONLY-IMAGE-QUALIFICATION-20261112). The plan's "dress rehearsal under arm64
  emulation" is replaced: no part of B12 runs under QEMU or any other arm64 emulation.
- NO-WINDOWS-TESTS-20261112: no test, probe or check of product code runs on the Windows
  laptop, and no Windows run is evidence. Development checks run in the laptop's Linux Docker
  legs, target acceptance in the router's test containers; Windows only orchestrates.
- PARALLEL-PHASES-7-20-20261112: Phase 7 is developed on its own claude/p07-* lane, but the
  acceptance order is unchanged. No B12 piece is accepted, closed, merged as complete or
  deployed before Phases 5 and 6 and B12's own dependencies are accepted. The router's test
  capacity stays with Root's 5/6 closure: the lane runs no native job until Root releases
  capacity, and uses at most Claude's 2 laptop Docker slots, none while a full gate runs.
- Root's hunk route (same 18:51 answer): Root HOLDS deploy/router/trader_release.py,
  release_manifest.py, brain_root_policy.py, Dockerfile, entrypoint.sh, supervisor.py,
  scripts/container_checks.py, scripts/deploy/build_image_context.py,
  src/trader_safebox/attestd/data/deciders.toml and src/trader/config/keys.py. The lane never
  edits them. Its B10/B12 work on them (cli-install, cli-activate, cli-list, release manifest
  rows, the brain role in the image, the supervisor brain table, checks C8-C14 and their
  mutations, bundle intake, the brain.cli.tree.v1 tree pin, keys rows) is delivered as exact
  additive hunks under docs/evidence/phase-7/hunks/ (index: its README.md). Root integrates them
  after the current 5/6 input and role qualification. That answer releases no auto-merge,
  native window, provider execution or phase acceptance.

## Native route, current approved continuation (2026-11-24)

The closed `scripts/linux_gate.py` target selector is now available:
`router-pytest --target test|test2|test3 --leg B --label <label> -- <tests>`.
The shared `qualify.py` freezes exact source, runs the full pre-gate, chooses every
required affected importer, records the receipt, byte-verifies its archive and
cleans its owned frozen tree. Use full B plus the tool-selected file-I/O A subset.
Native jobs run only in their dedicated phase targets, up to three concurrently after the measured 288-pass probe; measure
the router load with timing. Never use trader-vps or ARM emulation. The current
user assignment releases Phase7 test capacity subject to those shared limits and
P5's first ready real-path priority. Current ownership is in HANDOFF.

The existing native Root-control choices remain `si9-fd3`, `sbox-installed-role`
and `sbox-installed-metadata`; they do not supply the still-unintegrated P7
native55 installer route. Normal affected-scope native pytest proves only its
actual controls, not Root installation, role deployment or B12 acceptance.
The shared P6 owner retains that runner/transport/image integration and has
acknowledged the current P7 request. The former no-target-selector/one-native-job
paragraph described the 2026-11-17 source and is superseded by this observation.

| Plan rehearsal item | Native route today | State |
|---|---|---|
| brain-role pytest and container-check tests | official closed test/test2/test3 runner; shared qualify.py | Phase7 capacity released; source-specific qualification in progress, actual role/container acceptance remains OPEN |
| two-container layout: shared link folder, vps without then with the vault key, brain from a fake CLI bundle, stop/start within budget, rollback of the brain only | none: a container from the B10 image is the user's RouterOS act | OPEN, no route; needs a user-created throwaway pair or a later recorded decision |
| VmHWM of both containers; BR5 numbers (plan: memory-high=3221225472, memory-max=4294967296) | needs that running pair | OPEN |
| portal sign-in with the fake login; one cycle with fake runners | native tests once the B6-B11 producers are on main | blocked by the producers below |

## Ordered user acts (his own; assistants prepare and check, never perform them)

0. P0 probe result known (BR-O1, before B10/B12) and sign-out of the trial CLIs in trader-vps
   (Q12, before the vault key exists). Whether the sign-out happened is not recorded: check it.
1. BR0, the read-only inventory.
2. BR1 network, BR2 filters (N from BR0), BR3 mounts, BR4 envs (no vault key, no
   AUTHORIZED_KEY), BR5 the container from the B10 tar. Names and value formats are checked with
   /console/inspect first. BR7 is the rollback; BR6 only after the local model is approved and
   measured.
3. Per-download approval of each CLI bundle (Q6). Claude's approved vendor manifest and pinned
   binary (2.1.292, 250,798,072 B) are already data in the shared cache, never executed; agy
   (59,259,554 B) and the other CLIs still need their own approval.
4. Commit when the lead asks, before the B12 bundles are built.
5. Push the release and CLI bundles. Under "Router deployment and phase-closure approval
   delegated to the assistants" (2026-11-05) an assistant may deploy only source whose gates are
   GREEN on that exact source, through the official tools; creating or starting the brain
   container stays his RouterOS act.
6. At the acceptance step only, sign in once through the portal
   (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113), then run the prepared account check and canary.
7. Enable Claude: the chip shows its plan's status; he confirms.
8. Set the models.
9. Enable the early brain at the ramp (C33).
10. Gemini the same way (Phase 8 work).

GO LIVE and any LIVE money stay his own act; B12 is read-only and does not include them.

## Acceptance on the router (every item OPEN)

| Acceptance item | Exact blockers |
|---|---|
| both containers RUNNING | B10 image build and its gates; the user's BR1-BR5; no brain container exists |
| the C8-C14 read-only subset runs on the router | a native route for a brain-role container; the catalogue in scripts/container_checks.py has no native observations, so they stay UNQUALIFIED; Phase 6 runner/attestd chain |
| one cycle gives PREDICTION records from Claude, then Gemini | Phase 6 runner/attestd/helper/sign-in/image chain with real UID controls; PR31 B7/B8/B9 core-cycle integration; cli-install; the tree pin; the Gemini producer (Phase 8) |
| portal shows tiles, the pool and the discussion room on the first candidate | B11 portal: provider status, enable and sign-in views and their audited human actions |
| the RouterOS log shows transitions only | the running pair |
| market data is unaffected | the running pair; trader-vps holds the production archive and tape and is never a test target |

Exact blockers, rechecked at origin/main `273df2b858` (2026-11-17):

- `trader_release.py` `command()` accepts status, list, install, rollback, logs, backup, pair,
  have <digests>, activate <version> and prune --keep N: there is no cli-install, cli-activate
  or cli-list (HELD file; hunk route).
- Every profile in deciders.toml has `tree_sha256 = ""`; the Claude profile is 2.1.292 at
  /data/bin/claude_cli/2.1.292/bin/claude. A host candidate digest is not a published pin; a
  measured installed tree and its Root-accepted publication are OPEN (HELD file; hunk route).
- Brain services stay HELD_SIGNED_SAFEBOX_RELEASE_UNAVAILABLE until the signed SAFE_BOX release
  producers and qualified CLI pins exist (section "Brain role (B10, AMENDMENT6)").
- The Linux two-build item is qualified on unchanged builder/verifier source0eb40fd6b:
  two builds and offline verifications agreed (2026-11-17). Preserve its exact artifact,
  tar/gzip and source receipts in the Phase7 report; installed-tree measurement remains OPEN.
  Earlier Windows two-build runs remain historical, not evidence.
- HB1-HB5 hardening (B12 depends on HB5); account custody, official sign-in and canary through
  the actual call path; authoritative phase gates, integrated review, verified merges and a
  qualified release and deploy.

## Dependency order

1. Phases 5 and 6 accepted first; a phase is complete only with its full gates, review, merges
   and release (PARALLEL-PHASES-7-20-20261112 keeps this acceptance order).
2. Root integrates the Phase 7 hunks after the 5/6 input and role qualification.
3. B6-B11 and HB1-HB5; B10 with its bundle, tree pin and cli-install; then B12.
4. Then the user acts above, in their order, and the acceptance items on the router.

## Current bounded check evidence (2026-11-17)

On lane source `0eb40fd6b`, the two existing Linux affected-scope legs each passed 1,521
cases. The existing router B run also passed 1,521 with its run directory removed, but
its receipt is explicitly `DIAGNOSTIC_NOT_QUALIFYING`. It is retained target-hardware
measurement, not phase or root-installer acceptance. The three paths are architecture,
the bundle builder tests and the offline verifier tests. They do not include the unapplied
installer/census hunks. No passed scope is replayed solely to refresh this document.

The underlying build-context source still counts 21 router files, 30 total inputs; the
proposed census adds the installer. The earlier count sentence above is retained under
its original owner's lease; it is not used as current acceptance evidence. Current hunk
hashes and applied-source identities are the two RECORD files in the hunk index.
