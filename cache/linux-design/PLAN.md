LINUX PORT, ROUTER DEPLOYMENT AND EARLY PORTAL: IMPLEMENTATION PLAN (planner; read-only; no file edited, no git write, nothing downloaded)

I checked these myself on 2026-10-15:
- Image 0.1.2 has landed in deploy/router. The sh entrypoint is now PID 1 with real traps (Dockerfile:74-77, entrypoint.sh:1-9 and :81-84).
- Because of that, the 0.1.1 line numbers in the reports have moved: /data is set to trader 750 at entrypoint.sh:235, AUTHORIZED_KEY is unset at :377, sshd starts at :429 and the uid-map check is at :146.
- The router's uid map is 0 -> 32768 with count 1878523903 (_wf/p3vps2.js:17-23). It covers uids 1001-1003.
- The SCOPE-EMPTY rule (tests/architecture/rules/scope.py:63-64, package tables :399-407 and :443) makes every package whose owner phase is not 1-3 hold only its docstring. trader_dash says "Phase 17" and trader.sys says "Phase 2 and 19". A service package and the portal therefore each need a documented package table.
- NETWORK_MODULES and NETWORK_CALL_NAMES (scope.py:90-117) include socket, ssl, fastapi, starlette, uvicorn, start_unix_server and open_unix_connection, so they need exact SCOPE-NET grants.
- RESTRICTED_GRANT_RULES is at scope.py:460-462. The guard is test_tripwires.py:162 `new_restricted_grants(PHASE_2_GRANTS, PHASE_3_GRANTS) == []`, and ALL_GRANTS is at :49.
- IMP-3 (tests/architecture/rules/imports.py:160-175) checks third-party imports against the closure of deps/locks/<group>.lock. Once pywin32 leaves the locks, windows.py is an IMP-3 finding on every platform, so the re-lock and the removal of windows.py are coupled. The transition ledger below handles this.
- pyproject.toml:
  - addopts `-m "not probes and not soak"` is at :235-236;
  - the windows_only and windows_credman markers are at :254-255;
  - [tool.mypy] has python_version "3.13" and no platform (:201-207);
  - AR-B-01-VAULT source_modules include trader.sys (:375-380).

0. HOW THE REPORTS WERE MERGED (conflicts resolved by the planner)

- **Accounts (fixed uids, so the disk keeps its owners across images).**
  - trader 1000: SSH, AI CLIs, later the harness.
  - core 1001: the trading process and the only process that holds the vault key.
  - portal 1002: keyless web.
  - deploy 1003: the release channel, sshd ForceCommand.
  - The vault report's "traderd" becomes "core".
- **PID 1.** Keep 0.1.2's sh PID 1, which already satisfies the SigCgt check and reaps orphans.
  - It starts ONE child, a stdlib Python supervisor from the image, which runs sshd, core and portal.
  - On TERM/INT/QUIT the sh trap sends SIGTERM to the supervisor first and waits up to 35 s; the 0.1.2 signal-all, then SIGKILL, stays as the fallback.
  - RouterOS stop-time is 45s.
- **Key path.** RouterOS env TRADER_VAULT_KEY (and _NEXT during rotation).
  - FIRST lines of entrypoint.sh, before step 0: copy into unexported shell variables, then unset both. This way the as_trader commands never inherit them.
  - The supervisor receives the payload `current=..\nnext=..\n` on fd 3, through a dash here-doc, which is a pipe.
  - Every core start gets a fresh os.pipe() as fd 3 (pass_fds).
  - Core accepts the fd only if it is a FIFO, reads at most 1 KiB, closes it, and keeps only HKDF-derived AEAD objects.
  - The root-only wrappers trader-vault and trader-ctl read the same value from /proc/1/environ (the original env block of PID 1, root-only) and pass it on fd 3 the same way.
  - No module under src reads the environment: tests/unit/vault/test_static_rules.py:161 stays true and no env-read grant is needed.
- **Key text.** The tvk1 checksummed form (tvk1.<43 base64url>.<6 check>) instead of bare base64, so a typing error is KEY_MALFORMED, not KEY_WRONG. It is made only by `trader-vault vault new-key` at RouterOS /container/shell, so the AI never sees it.
- **Locks.**
  - One multi-architecture file per group: a binary pin has its x86_64 and aarch64 manylinux hashes, a pure wheel has one.
  - Same file names, so ARCHITECTURE §6 and test_layout keep their names.
  - Resolved natively on Linux per architecture and merged; fail closed if the (name, version) sets differ.
  - Resolving from Windows is impossible, because the win32 markers would be evaluated there.
- **ui-shell (PySide6).** Dropped in L1. This needs no new user decision: the existing amendment of M§61 in RULES-PRECEDENCE.md says "the GUI toolkit follows the dashboard decision", and the dashboard is now the web portal.
- **Delivery: HYBRID.**
  - The image is a rarely changed OS layer, imported as a tar.
  - The program arrives as hash-verified release bundles over SSH to the deploy account.
  - Each release gets a venv under /data/releases/<v>, built offline from an aarch64 wheelhouse, owned by deploy and read-only to everyone else.
  - current/previous are symlinks.
  - Code is NEVER put in /home/trader, where the AI CLIs run.
- **Volume.** Classified by /proc/self/mountinfo.
  - ext4, xfs and btrfs pass; a USB-backed disk gives a WARN (decision D4).
  - tmpfs, overlay, nfs, cifs, smb, fuse.*, 9p and ramfs are refused.
  - Tests use the real path on an ext4 docker volume used as pytest basetemp, plus a mount-table seam.
- **Gate legs.** On Linux "PYTHONUTF8 unset" equals "=1" (measured), so:
  - leg A = PYTHONUTF8=0 LC_ALL=C (strict ASCII, the successor of the cp1256 leg);
  - leg B = PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC (exactly the router's environment).
- **Vault interim admin path.** Root-only wrappers reached through RouterOS /container/shell. The trader SSH session never drives vault writes, because the AI tools share that uid. Later the same handlers sit behind the portal.

1. THE LINUX GATE AND THE TRANSITION LEDGER (applies to every task)

The problem:
- The Linux gate cannot be green before the port: 8 collection errors, about 6 run-time failures, mypy import errors, and about 100 silent windows_only skips.
- No task may weaken a test.

The solution, a transition ledger:
- L1 adds scripts/linux_ledger.json: the EXACT Linux failures measured on the tree L1 starts from.
  - Entries: pytest node id, kind (collect/error/failed) and leg; mypy (file, code, message prefix); skip ceiling per skip reason.
  - Each entry has an owner task (L2-L7) and a reason.
- linux_gate.py compares by SET EQUALITY:
  - a new failure is RED;
  - an entry that now passes is RED ("delete this entry");
  - a skip count above its ceiling is RED;
  - an entry owned by an earlier task is RED.
- The ledger only shrinks. L7 deletes it and the ledger feature, and from L7 on the gate is strict: 0 failed, 0 errors, and no skip with a Windows reason.
- The Windows gate is not run again after L1. Windows .venv stays only for the user's pending market checks, which move to the router in L11.

GATE(Ln):
- (a) `python -I scripts/linux_gate.py gate --label Ln`, launched from C:/Users/NSDAA/CRYPTO with C:/Python314 (stdlib only). It prints one GREEN/RED line and exits 0/1/2/3. Inside the container (x86_64, --network none) it runs:
  1. snapshot;
  2. offline editable install;
  3. ruff check .;
  4. ruff format --check .;
  5. mypy --strict on the configured files;
  6. lint-imports --cache-dir .cache/import-linter-linux;
  7. python scripts/lock.py verify;
  8. the FULL pytest suite in leg A and in leg B.
- (b) `python -I scripts/linux_gate.py arm64 --label Ln`, for every task that touches locks, store, vault, crypto, transport, the service or deploy.
- (c) From L9 on, `python -I scripts/linux_gate.py container --label Ln`: the image under arm64 emulation.
- The handoff gives honest counts, one line per mutation (the edit and the failing test id), and complete=false with not_done when anything is left.

STANDING LAWS (every engineer):
- No git writes; the lead commits only when the user asks. Never revert, stash, reset or clean.
- Scratch only under .cache/.
- Docker only through linux_gate.py.
- Downloads only as approved:
  - PyPI wheels of the pinned versions;
  - the python:3.14-slim-trixie amd64 image, digest sha256:cfe2e24a75302a15934d37c2d86412893c0aa934dc3a97cbb439d04c01890ca9;
  - Debian packages for the router image build (readme-answers.md:115);
  - git in the runner and the PyPI JSON index read only if D1/D2 are approved.
- No version bump. No new dependency.
- READ-ONLY:
  - no order, cancel, leverage, margin-type, position-mode, transfer or withdraw code;
  - no listenKey, user-data stream or private path;
  - no signed request beyond the existing Phase 2 signed GETs;
  - SCOPE-STREAM keeps zero grants.
- Never run vault or exchange commands against real keys, the real router or real Binance with a key.
- Public market data only, within the Phase 3 limits.
- Fix at the root; never widen a tripwire table except by the exact rows this plan names.
- The time.sleep ban (TID251), explicit utf-8, Decimal for money, fail closed, UNKNOWN is never PASS.

Start condition:
- No task starts until the Phase 3 hardening run (wf_68c751ed-90b) has finished and been accepted. It edits ws_transport, the marketdata files and their tests.
- L1's lock and runner work may begin earlier, but its ledger capture and acceptance run on the post-hardening tree.
- L9 builds on the finished 0.1.2 image work (wf_7c77ff5f-34b).

WHAT MUST NOT CHANGE (every task):
- **Phase 1-3 behaviour.** Every Phase 1-3 test stays. A Windows-only test is deleted only together with its Windows code, and only when a Linux test of the same property exists; the handoff names the mapping.
- **Tripwire teeth.** No rule is weakened. Tables only shrink, or grow by the exact rows named here:
  - LINUX_PORT_GRANTS: 1 SCOPE-CRED row;
  - LINUX_RUNTIME_PACKAGES and RUNTIME_GRANTS: SCOPE-NET rows only;
  - EARLY_PORTAL_PACKAGES and EARLY_PORTAL_GRANTS: SCOPE-NET rows only.
- **The read-only rule.**
- **M§56 conditions.** The AI never receives secrets; withdrawals stay disabled.
- **No secret in application/build outputs:** none in tree, logs, argv, Python child environments, image layers or immutable image.Config.Env. The exact user-approved root/admin bootstrap exception is specified in the C3 reconciliation below; it is not an exception for exchange/provider secrets.

2. TASKS (sequential; each leaves GATE green before the next)

L1 - Linux runner, Linux locks, transition ledger (size L)

Goal: every later task can be gated on Linux x86_64 and spot-checked on aarch64.

Files:
- New: scripts/linux_gate.py (stdlib, ruff and mypy strict), scripts/linux-runner.Dockerfile, scripts/linux_ledger.json, tests/unit/scaffold/test_linux_gate.py.
- Changed:
  - scripts/lock.py; scripts/vp08_import_check.py (drop the pywin32 targets L51-53 and PySide6 L69-73);
  - pyproject.toml: pywin32 out of core and harness; the ui-shell group out; `platform = "linux"` in [tool.mypy]; description and classifier "POSIX :: Linux"; the lint-imports and cp1256 comments;
  - requirements.lock, requirements-dev.lock, deps/locks/*.lock (ui-shell.lock deleted);
  - deps/lock-manifest.json, deps/release-ages.json, deps/release-policy.json (accepted_on 2026-10-09 and the ADOPTED prefix kept; a Linux re-lock note appended);
  - deps/README.md, tests/unit/scaffold/test_lock.py (DOCUMENTED_PINS L38-60, L337-340, L393-400, L454, L495-559);
  - docs/DEPLOYMENT_DESKTOP.md §2 pin rows L62-64;
  - docs/ARCHITECTURE.md: §6 lock list (ui-shell.lock out), plus one-line amendments to AR-T-08 and AR-T-11 citing the 2026-10-15 decisions.

Behaviour, locks:
- lock.py gets subcommands `resolve --arch {x86_64,aarch64}`, `merge`, `verify` and `--root`.
- resolve refuses unless sys.platform=="linux", machine==arch and libc_ver()==("glibc","2.41").
- --hold-from requirements-dev.lock turns today's versions into constraints for EVERY resolution, so no version moves.
- The Windows-only names {pywin32, pywin32-ctypes, pypiwin32} are refused.
- render_lock gives one comment and one --hash line per wheel.
- Manifest rows become {name, version, wheels:[{wheel, sha256, arch}]}, plus a "targets" table (image digest, python 3.14.8, pip 26.2.1, glibc 2.41).
- _manifest_problems_of_lock (L440) compares hash SETS.
- New check_linux_wheels() in verify:
  - allowed: cp314/cp314, cp3N-abi3 with N<=14, py3-none;
  - platform any, or manylinux_2_M with M<=41 for exactly one of x86_64/aarch64;
  - refused: win_*, macosx_*, musllinux_*, bare linux_*, armv7l, cp314t;
  - per package either one "any" wheel or exactly one x86_64 and one aarch64 wheel.
- Cooldown Option B (D2): reference date = the index read date, cutoff = reference minus 3 days at 00:00Z, versions held. release-ages.json gets one record per wheel file.
- resolve runs in the amd64 base image, and in the local arm64 base image (sha256:7f47c8ff...) under emulation, with network to PyPI only.
- Expected (name, version) sets are today's minus {pywin32, colorama, PySide6 family}.
- ANY other difference, or a pinned compiled package without a cp314 manylinux wheel for an arch, means STOP and report:
  - a runtime package gap blocks the router and needs a human;
  - a dev-only gap is reported and the arm64 spot check is reduced accordingly.

Behaviour, runner:
- Image trader-linux-test:<sha12 of Dockerfile + requirements-dev.lock + base digest>: FROM the amd64 digest; git (D1); useradd uid 1000; python -m venv /opt/venv; `pip install --isolated --no-cache-dir --no-deps -r requirements-dev.lock` (hashes inside); pip check. Build context is a temp folder holding only the Dockerfile and the lock.
- docker run flags: --rm --init --pull=never --platform linux/amd64 --network none --user 1000:1000 --memory 4g.
- The tree is mounted read-only at /src and snapshotted into /work:
  - prune .git .venv .cache _wf .pytest_cache .mypy_cache .ruff_cache .hypothesis .import_linter_cache __pycache__, at directory level; this equals test_layout GENERATED_DIRECTORIES plus the tool caches, and a test checks the equality;
  - files 0644, directories 0755, mtimes kept, owner 1000.
- Offline `pip install --no-index --no-deps --no-build-isolation -e /work`.
- Volumes:
  - named trader-linux-cache at /work/.cache for ruff, mypy and import-linter, serialised by flock;
  - per pytest leg, an anonymous volume at /work/.tmp passed as --basetemp (ext4, so the Store's volume check sees a real disk);
  - trader-linux-hyp-<leg> at /work/.cache/hypothesis.
- Legs A and B as in section 0. Legs and the tools step run in parallel under a host semaphore of 3.
- Logs and summary.json (image id, lock sha256, HEAD, durations, counts, max RSS) go under .cache/linux-gate/<label>/<stamp>/.
- docker is called through subprocess argument lists, so there is no MSYS path mangling.
- Subcommands: image [--rebuild], gate, pytest [--leg] -- args, tool <name>, arm64, lock, run -- cmd (network on, no secrets; for public market checks).

arm64 spot check (under emulation):
- venv plus `pip install --require-hashes --no-compile` of requirements.lock and requirements-dev.lock;
- pip check;
- vp08_import_check (runtime and --dev);
- ruff check src;
- the fixed list ARM64_SPOT_TESTS (lock tests now; later store, vault, signing, one websockets contract file, the supervisor and the release tool).

Ledger:
- The first Linux run fills it. The engineer classifies EVERY entry with an owner:
  - L2 store paths and volume; L3 writer lock;
  - L4 transport and TLS; L5 config, bootstrap, texts and locale leg A;
  - L6 the ctl collection errors through entry.py:28; L7 vault removal, IMP-3, mypy pywin32, windows_only skips.
- An unowned entry is not allowed.

Tests:
- test_lock: new parametrised accepted and refused tags; arch coverage; the Windows-only refusal; resolve refused off Linux (monkeypatched).
- test_linux_gate: argument lists, the prune set, the step list, the ledger comparison (new failure, stale entry, skip ceiling, owner order), exit codes.

Acceptance:
- `linux_gate.py image` builds; pip check is clean.
- `gate --label L1` is GREEN, ledger-exact, with both legs run and counts recorded.
- `arm64 --label L1` is GREEN.
- `lock.py verify` is green on Linux.
- summary.json holds the first Linux numbers.

Must not change: zero edits under src/; no test edits outside tests/unit/scaffold; no pinned version.

L2 - Store: file identity, names and volume on Linux (size M)

Files: src/trader/store/database_file.py, volume.py, constants.py (WINDOWS_MAX_PATH, the DRIVE_*/EXTENDED_*/UNC constants), settings.py:46-58, store.py:9-10 and :275 (_precheck); tests/unit/store/test_database_names.py, test_database_aliases.py, test_settings.py:52-55, test_ar_vp01.py:177, a new test_volume.py, and store/support.py (the mount-table seam fixture).

Behaviour:
- Remove database_name_problem's Windows rules, strip_extended_prefix, volume_root_of, _get_drive_type, O_BINARY (:137) and _is_reparse_point (st_file_attributes, :89-91).
- New checks:
  - lstat S_ISLNK refusal;
  - realpath equality;
  - (st_dev, st_ino) identity;
  - st_nlink == 1;
  - st_dev of the file equals st_dev of its directory (refuses a file bind mount);
  - no NUL or control characters, no '..';
  - NAME_MAX 255 including ".writer-lock";
  - PATH_MAX 4096.
- require_local_disk (it replaces require_local_fixed_volume; keep the StoreRefusal name if the meaning is the same, otherwise rename it with all uses):
  - parse /proc/self/mountinfo, choosing the longest mount-point prefix and decoding the \040 escapes;
  - allow ext4, xfs and btrfs;
  - refuse network, fuse.*, 9p, tmpfs, overlay, ramfs and squashfs;
  - a USB-backed block device (the /sys/dev/block/MAJ:MIN realpath contains /usb) gives the WARN grade VOLUME_REMOVABLE (D4) instead of a refusal.
- The reader is injected (seam).

Tests:
- mountinfo fixtures: ext4 root, overlay root, a bind mount, nesting, escaped spaces, fuse, 9p, tmpfs, USB;
- symlink file and directory, hard link, '..', a /proc/self/fd alias, a file bind mount (seam), too-long names;
- the end-to-end path on the ext4 basetemp.
- The Windows cases (junction, 8.3, device names, streams, case aliases) are deleted together with their code.

Acceptance: GATE (a) and (b); the L2 ledger entries removed; test_ar_vp01 passes.

Must not change: WAL and pragma behaviour, migrations, the writer lock (L3), the public StoreError categories other than those renamed with every use.

L3 - Store: the single-writer lock and process fixtures on Linux (size M)

Files: src/trader/store/writer_lock.py, constants.py:99-109, errors.py (PLATFORM_UNSUPPORTED removed); tests/unit/store/test_writer_lock.py, test_faults_inprocess.py (:125-136, :146, :189, :194), test_fail_closed_paths.py:50; store/support.py (ProcessHandle: os.kill SIGKILL plus waitpid or pidfd instead of WinDLL); and the windows_only markers removed from every store module (test_opener, test_reader, test_single_writer, test_writer_guard, test_child_watchdog, test_fault_kill, test_pragma_guards, test_support_bounded_waits, test_store_properties, test_error_translation, test_vp07:77).

Behaviour:
- fcntl.flock(LOCK_EX|LOCK_NB) on the SIBLING sidecar (same directory, so a directory bind mount reaches the same file), with the fd opened O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC. CLOEXEC is required: a child that inherits the fd would keep the lock after the parent dies.
- verify_still_held and _probe_is_refused open the SIDECAR only, never the database file. Opening and closing the DB file outside SQLite drops SQLite's own POSIX locks.
- wait_for_dead_holder becomes an explicit bounded loop on the injected waiter (10 tries; no time.sleep).
- NEVER fcntl.lockf or F_SETLK: verified, a probe close silently drops the lock.

Tests:
- a second open in the same process is refused;
- another process is refused;
- the lock survives closing a probe fd;
- it is released after SIGKILL of the holder;
- a forked child holds nothing (CLOEXEC);
- bounded waits.
- Mutations: lockf instead of flock must turn the probe-close test red; dropping O_CLOEXEC must turn the fork test red.

Acceptance: GATE (a) and (b); the store skip ceiling reaches 0; the L3 ledger entries removed.

Must not change: the AR-D-07 single-writer semantics, StoreError categories (except PLATFORM_UNSUPPORTED), the CHILD_TIMEOUT bounds.

L4 - Transport on Linux: TLS trust and selector-loop evidence (size S)

Files: src/trader/adapters/base/transport/tls.py (:27, :45-71), ws_transport.py (evidence comments :11-31, :507-508); tests/unit/transport/test_wire_and_tls.py:391-470; tests/contract/transport/test_contract.py:531 (un-skip); contract/transport/conftest.py:28; scripted_server.py:10-11; test_ws_transport.py:11/466/474; test_ws_transport_cancel.py:3.

Behaviour:
- ssl.SSLContext(PROTOCOL_TLS_CLIENT), check_hostname, CERT_REQUIRED, minimum TLS 1.2, load_verify_locations(cafile=/etc/ssl/certs/ca-certificates.crt) only.
- Fail closed when the file is missing or cert_store_stats()["x509_ca"] == 0.
- Never load_default_certs, never create_default_context.
- Remove _windows_store_context and _WINDOWS_STORES.
- Re-measure on the selector loop the refused-connect timing, FIN versus RST on abort, and the loop turns of the cancel suite. Update the comments with the Linux numbers.
- A timing assumption that fails is fixed from the measurement, never loosened blindly.

Tests:
- missing bundle, empty bundle, valid bundle;
- SSL_CERT_FILE and SSL_CERT_DIR pointed at a bogus CA add no trust (the un-skipped contract test).

Acceptance: GATE (a) and (b); the L4 ledger entries removed.

Must not change: faults.py classification, the transport seam, the scope grants for tls.py.

L5 - Configuration, bootstrap, preflight and command texts (size M)

Files:
- config: src/trader/config/bootstrap.py (:34, :62-68, :132-191, :263-265, :288-336), vocab.py (IpcKind: UNIX_SOCKET replaces NAMED_PIPE; HoldAwake removed together with the power keys), keys.py (runtime.power.* removed; runtime.harness.identity and runtime.harness.root redefined as the Linux account and directory, defaults "trader" and "/home/trader"; runtime.harness.wsl_memory_gib removed; the Credential Manager wording at :346-352), registry.py:115, consistency.py:71-96, export.py:35 together with config/settings/defaults.export.toml:12, config/bootstrap.example.toml, config/README.md:8;
- preflight: src/trader/sys/preflight/checks.py:330-331 and :406, facts.py:46-47 (fix text "RouterOS /system/ntp/client" instead of "Windows Time");
- command texts: admin/ctl/exchange.py:10-90, market.py:11-48, ctl/__init__.py:4 and :20, tests/architecture/__init__.py:10-11;
- tests: test_bootstrap.py, tests/unit/config/support.py:14-17, test_defaults.py, test_export_and_scan.py:27, test_preflight_checks.py (:115, :140, :177, :246);
- docs: one-line GLOSSARY entries for the removed keys.

Behaviour:
- Bootstrap paths are PurePosixPath and absolute: no '.' or '..', no NUL or control characters, PATH_MAX and NAME_MAX, exact (case-sensitive) comparison.
- data_dir, backups_dir and the vault directory may not lie under /home/trader (AI-writable). This replaces the OneDrive check.
- Port checks read /proc/sys/net/ipv4/ip_local_port_range and ip_local_reserved_ports through an injected reader.
- [ipc] kind unix_socket takes a path under run_dir.
- Locale-leg-A ledger entries, if any, are fixed at the output edge (explicit encoding or errors="backslashreplace").

Tests: the POSIX path matrix (valid /data/state; refused relative, '..', NUL, too long, under /home/trader); /proc parser fixtures; the defaults and export drift; the preflight texts.

Acceptance: GATE (a); the L5 ledger entries removed.

Must not change: every other key name and default, export determinism, the Phase 3 keys and their consistency rules.

L6 - Encrypted file vault beside the old one (size L; may be split after the format layer)

Files:
- New under src/trader/admin/vault: vaultkey.py (stdlib only), fileformat.py (the ONLY importer of cryptography AEAD and HKDF), filevault.py (the ONLY writer of files), vault_commands.py, process_guard.py (prctl PR_SET_DUMPABLE 0 through ctypes, RLIMIT_CORE 0, umask 077).
- Changed:
  - errors.py: VaultFileAbsentError, KeyMissing, KeyMalformed(reason), KeyWrong, FileCorrupt, Format, Permission, Exists, Busy, Storage; the Windows wording removed from :31-32 and :43-47;
  - vault.py:35 DEFAULT_NAMESPACE "trader";
  - commands.py: register the vault group; a Linux text for CLIPBOARD_NOTE :82-89;
  - console.py: os.isatty only; drop the imports at :30-41 and the code at :68-80; the message "run it in a terminal: RouterOS /container/shell or ssh -t";
  - __main__.py: composition root `python -I -m trader.admin.vault --vault-key-fd N ...`, vault built lazily;
  - admin/ctl/entry.py:28,61: a lazy factory in place of the module-level WindowsVault import; the market group never imports a vault module;
  - docstrings in keypairs.py and secret.py.
- Tests:
  - test_vault_contract.py: a "file" parameter;
  - test_file_format.py: a golden known-answer file, bit flips, truncation, extra bytes, FORMAT_UNSUPPORTED, AAD binding of name and namespace, 10,000 writes with no nonce reuse, limits;
  - test_vault_key.py: parse, malformed forms, no input fragment in errors or captured locals, the FIFO-only intake, the fd closed afterwards, the 1 KiB cap;
  - test_file_vault_io.py: modes under umask 0 and 077; owner, symlink and parent refusals; crash injection at every step; a kill -9 loop (50 in the gate, 200 in H1); flock busy; two forked writers lose no update; create never implicit; rotate; backup and restore;
  - test_vault_states.py: assess() never raises;
  - test_no_secret_leak.py extended with a canary master key;
  - test_static_rules.py: the new rules added beside the windows.py rules, which go in L7;
  - the seam rename in test_entry.py, test_market_entry.py, test_key_model_wiring.py and test_commands.py:878 and :891;
  - tests/unit/ctl/test_real_wiring.py: every locked state refuses, with zero signed requests on a recording loopback.
- Scope and contracts:
  - tests/architecture/rules/scope.py: a new table LINUX_PORT_GRANTS with EXACTLY one row, Grant("src/trader/admin/vault/fileformat.py", "SCOPE-CRED", "imports cryptography", document "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; RULES-PRECEDENCE M§56 amendment; ARCHITECTURE AR-P-02", reason "AES-256-GCM sealing of the encrypted local vault");
  - test_tripwires.py: ALL_GRANTS += LINUX_PORT_GRANTS; :162 becomes new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, PHASE_3_GRANTS) == []; a pin test of the one row;
  - test_scope_rule.py:882-889: the fileformat row added;
  - pyproject AR-B-01-VAULT: forbidden_modules += "cryptography.hazmat.primitives.ciphers" and "cryptography.hazmat.primitives.kdf" (win32* stay until L7); guidance "only trader.admin.vault seals the vault".

Behaviour: the vault report's design.
- File: /data/vault/vault.tv1, a 64-byte header used as AAD, AES-256-GCM.
- HKDF subkeys for index, entry and key-id, with no salt.
- Per-entry AAD: key_id + namespace + name.
- Limits: 1 MiB file, 512 entries, 64 KiB per value.
- Write procedure:
  1. flock on vault.lock;
  2. re-read under the lock and apply the mutation;
  3. write a temp file with O_EXCL|O_NOFOLLOW, fchmod 0600, fsync;
  4. link the current file to .prev;
  5. os.replace, then fsync the directory;
  6. 10 hard-linked generation backups.
- Readers take no lock.
- Every open checks owner, mode, symlinks and the parent directory.
- States: ABSENT, KEY_MISSING, KEY_MALFORMED, KEY_WRONG, FILE_CORRUPT, FORMAT_UNSUPPORTED, PERMISSIONS, STORAGE_UNAVAILABLE, OPEN, OPEN_UNDER_NEXT_KEY. Only the two OPEN states allow a signer.
- Commands: `vault new-key` (prints once, writes nothing), init (with the DELIVERED key; refuses an existing file), status, check, rotate, backup [--export], restore.
- Both composition roots call process_guard first.

Acceptance:
- GATE (a) and (b).
- The three ctl collection errors and the vault __main__ run failures are out of the ledger.
- `python -I -m trader.admin.ctl market --help` runs on Linux, and a subprocess test proves that no trader.admin.vault module is in sys.modules on the market path.

Must not change:
- the Vault Protocol, Secret, KeyManager behaviour and Masker;
- key generate prints the public key only; key set-id uses a hidden prompt;
- no env read in the vault package; no grant other than the one row.

L7 - Switch-over and removal of every Windows-only part; the ledger closes (size M)

Files:
- Delete: src/trader/admin/vault/windows.py; tests/unit/vault/test_windows_vault.py, test_windows_real.py, test_credman_requirement.py, recording_backend.py; the conftest.py real_vault fixture (:43-70); support.py :33-79 (RUN_REQUIRE_CREDMAN) and FakeCredentialBackend :118-152.
- Rewrite:
  - test_private_half.py: a spy on fileformat.open_entry proves that exists, names, key list, public, set-id and delete decrypt no _private entry, and that verify and signer decrypt exactly one;
  - test_keypairs_rsa.py:415-450: an RSA key is always stored;
  - test_no_secret_leak.py:458;
  - test_static_rules.py: the windows.py rules replaced by file-vault rules (only filevault writes files; only fileformat imports AEAD/KDF; render_text called only by new-key; no print);
  - test_vault_contract.py: the windows_* parameters dropped.
- Scope and contracts:
  - scope.py: delete the two windows.py rows of PHASE_2_GRANTS (:361-368); win32cred and win32crypt stay in CREDENTIAL_MODULES as permanent bans; fix the comment at :118-121;
  - test_scope_rule.py:882-889;
  - tests/architecture/rules/contracts.py fixtures :124-137, :161-172, :223-230 re-pointed;
  - test_process_boundaries.py FORBIDDEN_AT_RUNTIME: keep the win32* names and add "cryptography.hazmat.primitives.ciphers" for satellites.
- pyproject: remove the windows_only and windows_credman markers (every use gone, because of --strict-markers); reword the guidance of AR-B-01-NOCRED, AR-B-01-VAULT (win32* removed from forbidden_modules) and AR-T-NOKEYRING.
- Docs (one line each): SECURITY.md section 4 / SC-D03 / SC-T16; GLOSSARY Vault entry; ARCHITECTURE :22-25; a "superseded for the runtime by deploy/router (2026-10-15)" line at the top of DEPLOYMENT_DESKTOP.md.
- Gate: delete scripts/linux_ledger.json and the ledger code in linux_gate.py.
- New tests/unit/scaffold/test_no_windows.py: zero hits for sys.platform, win32, msvcrt, _winapi, windll, wintypes, O_BINARY, st_file_attributes, PowerShell, .venv/Scripts and Credential Manager in src, tests, scripts, tools and config. The allow-list covers only the ban names in the scope and contract tables.

Acceptance:
- GATE STRICT: 0 failed, 0 errors, every skip enumerated with a non-Windows reason.
- mypy has 0 errors.
- arm64 is green.
- Mutations: re-adding `import win32cred` anywhere in src is red; a second LINUX_PORT_GRANTS row is red.

Before this task the user should revoke the old laptop Binance key; that is a user action and does not block the code.

Must not change: Phase 1-3 behaviour; the scope tables except the two deleted rows.

L8 - Core service entry, 24/7 (size L)

Files:
- New: src/trader/sys/service/__init__.py (docstring naming the Linux port decision) with __main__.py, app.py, server.py (Unix socket) and selfcheck.py; src/trader_domain/health_wire.py (frozen pydantic: health and market-update wire schemas, because trader_dash cannot import trader under AR-R-01).
- config: bootstrap [ipc]/[service] (socket path, allowed peer uids 0/1002/1003); heartbeat and watchdog intervals as registry keys.
- Scope:
  - scope.py: LINUX_RUNTIME_PACKAGES = {"trader.sys.service"};
  - RUNTIME_GRANTS: exact SCOPE-NET rows only (socket import for SO_PEERCRED, start_unix_server), in named files;
  - test_tripwires.py: package-docstring check, ALL_GRANTS, a restricted guard extended (no restricted row), a pin of the rows.
- Tests: tests/unit/service/, tests/integration/service/.

Behaviour: `python -I -B -m trader.sys.service --bootstrap PATH [--vault-key-fd N]`.
- process_guard first.
- Bootstrap, then preflight (graded SQLite and clock, recorded).
- Open the Store as the single writer and hold the lock for the process's life. If Phase 1-3 defines no core schema to open, open and grade only: UNVERIFIED, the engineer checks.
- vault.assess() for STATE ONLY. No signer is built in this phase.
- MarketHub through BinanceMarketWiring.production(), public data only, default watched set from the registry.
- An asyncio Unix socket server at run_dir/core.sock (0660, group coresock). Peers by SO_PEERCRED allow-list.
- READ-ONLY verbs only: health, market.snapshot, market.subscribe (a stream for the portal SSE). The verb list is pinned by a static test; no write verb, no GO LIVE.
- Heartbeat run_dir/core.alive, written atomically every 5 s.
- loop.add_signal_handler(SIGTERM and SIGINT): graceful stop within 20 s (hub stop, store close, socket close).
- Exit codes: 0 asked to stop; 75 temporary; 78 configuration (bad bootstrap). A missing or wrong vault key does NOT exit: the state is reported, market data continues.
- JSON-lines logs to stdout through the existing scrubbers.
- selfcheck: imports, registry, bootstrap, read-only schema compatibility, vault file presence and modes (no key); exit 0 or 1.

Tests:
- peer allow and refuse (seam, plus a real SO_PEERCRED on a socketpair);
- the wire schema round trip;
- SIGTERM stop timing in a subprocess; heartbeat freshness; the 78 path;
- a locked vault keeps the hub running (fake hub);
- the verb list is pinned;
- integration: the Phase 3 recorded streams over loopback reach a socket client.

Acceptance: GATE (a) and (b).

Must not change: MarketHub behaviour and the hub defaults; SCOPE-STREAM keeps zero grants; no signer.

L9 - Image 0.2.0: accounts, supervisor, key flow, wrappers, logs, health (size L)

Files:
- deploy/router/: Dockerfile, entrypoint.sh, sshd_config (AllowUsers trader deploy; Match User deploy with ForceCommand /usr/local/sbin/trader-release, PermitTTY no, DisableForwarding), profile.sh, README.md.
- New in deploy/router/: supervisor.py (stdlib, /usr/local/lib/trader-vps/), wrappers.sh (trader-vault and trader-ctl, root:root 0700), health.sh (/usr/local/bin/trader-vps-health), bootstrap.toml (/etc/trader/bootstrap.toml, no secret; [dashboard] host 172.31.0.2, port 8443).
- pyproject: "deploy" added to mypy files (:207) and to ruff src.
- New scripts/container_checks.py (stdlib; run by `linux_gate.py container`).
- Tests: tests/unit/deploy/test_supervisor.py, test_entrypoint_static.py, test_wrappers_static.py.

Behaviour:
- **Users:** useradd core 1001, portal 1002 (both nologin, password '*') and deploy 1003 (/bin/sh, ForceCommand). Groups coresock (portal, deploy) and supctl (deploy).
- **/data:** root:root 0755, with:
  - state, vault and backups: core 0700;
  - logs: root:deploy 0750;
  - portal: portal 0700;
  - releases: deploy 0755;
  - inbox: deploy 0700.
  This changes :235. The uid-map check at :146 covers 1001-1003.
- **Keys:** TRADER_VAULT_KEY and _NEXT are copied and unset at the TOP of the script. DEPLOY_KEY is validated like AUTHORIZED_KEY, written to /etc/ssh/authorized_keys/deploy, then unset.
- **Supervisor start:** PID 1 sh starts the supervisor with the payload on fd 3 (dash here-doc). The stop trap sends TERM to the supervisor first and waits up to 35 s, then the 0.1.2 fallback.
- **Services:**
  - sshd: always, clean explicit environment, restarted in place;
  - core and portal: when /data/releases/current declares them; started under `setpriv --reuid --regid --clear-groups (or init-groups for the coresock group) --no-new-privs --bounding-set=-all --inh-caps=-all` with env {PATH, LANG=C.UTF-8, TZ=UTC, PYTHONUTF8=1, HOME}, cwd, RLIMIT_NPROC and RLIMIT_CORE 0;
  - core gets a fresh os.pipe() as fd 3 for the key.
- **Restart policy:**
  - backoff 1 s up to 300 s with jitter, reset after 10 min up; more than 10 crashes in 1 h is CRASH_LOOP, retried every 15 min;
  - exit 78 is retried every 5 min.
- **Watchdog:** core.alive older than 60 s means TERM, then KILL, then restart.
- **Clock gate:** wait until wall time >= max(release build time, a mark persisted every minute under /data/state) and realtime minus monotonic has been stable for 30 s. After 10 min start anyway, flagged.
- **Stop order:** portal and core first (25 s), then sshd and sessions (3 s), then KILL.
- **Logs:** /data/logs/<service>.log at 16 MiB x 8, CR and control characters stripped. Only WARNING and above plus state transitions go to stdout, at most 20 lines per minute per service.
- **Control and status:** control.sock (root or deploy peers) and status.json every 5 s.
- **Portal TLS:** an ECDSA P-256 certificate (SAN IP:172.31.0.2) made once with the openssl CLI into /data/portal, its fingerprint logged.
- **Wrappers:** uid 0 only; read /proc/1/environ; setpriv to core with env -i; key on fd 3; run /data/releases/current/venv/bin/python -I -m trader.admin.vault or -m trader.admin.ctl.
- **Health script:** liveness only (supervisor alive, status.json younger than 30 s, sshd alive); never internet or Binance.
- **Image:** buildx linux/arm64 from the pinned digest; Debian packages as in 0.1.x plus openssl if it is missing.

Container checks:
- C1: key not visible to trader (env; /proc/1/environ denied; scan of every trader-readable /proc/*/environ and cmdline).
- C2: core runs as uid 1001 with NoNewPrivs 1, CapBnd 0 and CapEff 0, and has no key in its environ or cmdline.
- C3 (current scoped criterion, reconciliation 2026-10-26): C3-IMMUTABLE/C3-DATA prohibit the key on application/container disk, immutable image.Config.Env, build inputs/logs/layers/history and release artifacts (text, base64, base64url and hex). C3-RUNTIME-SCOPED permits only the already approved root/admin-owned bootstrap current/NEXT fields in runtime container configuration and original root PID1 metadata; C1/C2 independently prove lower-trust access denial. Original global Config.Env absence was not met and remains historical, never relabelled PASS.
- C4: trader is denied /data/vault, /data/state, /data/logs, core.sock, control.sock, trader-vault, ptrace and signals; there are no setuid binaries or file capabilities; /usr/local/lib/trader-vps and /data/releases are not trader-writable.
- C5: no key, a malformed key and a wrong key keep the container and sshd up, give the right state and log line, and the restart loop is calm.
- C6: kill -9 during vault writes, 50 times.
- C7: rotation with _NEXT.
- Also: SigCgt of PID 1 shows TERM/INT/QUIT; the stop fits the budget; sshd death restarts sshd only; orphans are reaped; the log filter works.

How the checks run:
- the image under arm64 emulation, --pull=never;
- a client container from the same image on an --internal docker network;
- a per-run test SSH key;
- a stub core (reads fd 3, writes a heartbeat) placed as /data/releases/current. The real core arrives with L10.

Acceptance: GATE (a), (b) and (c).

Must not change: the 0.1.2 PID 1 and StrictModes fixes, the mount paths, AUTHORIZED_KEY handling, the sshd hardening, no setuid binaries, the image's Node.js and AI CLI readiness.

L10 - Release channel: bundles, trader-release, deploy client (size M)

Files: deploy/router/trader_release.py (stdlib, ForceCommand, reads SSH_ORIGINAL_COMMAND); scripts/deploy/build_bundle.py (stdlib; run in the Linux build container); a `bundle` and `deploy` subcommand of linux_gate.py; tests/unit/deploy/test_release_tool.py and test_bundle.py; container checks for install, activate and rollback.

Behaviour:
- **Bundle:** an uncompressed tar of manifest.json + the project wheel + the lock + the missing wheels.
  - Manifest: format, version, commit (or dirty: true plus the tree digest when the user has not committed), built_utc, cp314, manylinux aarch64, lock sha256, every wheel's sha256, image_min, supported schema ranges.
  - Built from `git archive` (or the working-tree snapshot) inside the amd64 build container, with SOURCE_DATE_EPOCH, sorted entries, fixed mtime and uid. Two builds must give the same sha256.
- **Verbs:**
  - status, list, have <sha...>;
  - install from stdin: size cap, flat names, every hash, lock-to-wheel match, image_min, ABI; venv offline `--no-index --only-binary=:all: --require-hashes --no-deps`, bytecode compiled; then selfcheck; then an atomic rename;
  - activate <v>: refused while live_authorized (always false in this phase) or when health fails; atomic symlink flip; restart through control.sock; health awaited for up to 120 s; automatic rollback after a failure or 3 crashes in 10 min;
  - rollback: refused when the schema is newer than the previous release supports;
  - prune --keep 3, logs, backup, pair (the pair verb is wired in L12).
- **Client:** the bundle is pushed over `ssh deploy@172.31.0.2` with an argument list and the deploy private key mounted read-only.

Tests: two builds identical; install refuses a bad hash, traversal, wrong ABI and a too-high image_min; activation is atomic; auto rollback; prune; all in the container checks under emulation with the REAL core from L8.

Acceptance: GATE (a), (b) and (c).

Must not change: L9's key flow; trader can never write releases; no network on install.

H1 - Hardening: vault and key flow security (size M)

Adversarial review of L6-L10:
- canaries (tvk1 text, raw bytes, base64, base64url, hex) through every command and failure path: stdout, stderr, caplog DEBUG on the root logger, exception text with captured locals;
- the C1-C7 reruns, with the kill -9 loop at 200;
- the root-wrapper env -i paths.

Mutation table (at least 25, every one killed):
- removing the top-of-script unset;
- the `env -i` missing in a wrapper;
- O_NOFOLLOW dropped; fchmod skipped; the directory fsync skipped;
- the AAD name binding dropped;
- a regular file accepted on fd 3;
- key_id taken from the raw key;
- lockf instead of flock; CLOEXEC dropped;
- PR_SET_DUMPABLE removed;
- the core.sock peer check removed;
- vault init with an argv key;
- new-key printing to stderr;
- the supervisor passing the key in env;
- a core write verb added.

Fix defects at the owning file with a regression test.

H2 - Hardening: scope tripwires and contracts keep their teeth (size S)

Each of these mutations must turn the gate red:
- an order-shaped name in src (SCOPE-TRADE);
- `import win32cred` (SCOPE-CRED);
- a listenKey string (SCOPE-STREAM);
- a second LINUX_PORT_GRANTS row (pin);
- cryptography imported in trader_dash (AR-B-01-NOCRED);
- subprocess in trader.sys.service (SCOPE-PROC);
- fastapi outside trader_dash (SCOPE-NET);
- a stale grant;
- a code file in a package of a later phase (SCOPE-EMPTY);
- an env read in the vault package;
- a verb added to core.sock;
- an external URL in the portal assets (from L12; re-run in V).

tests/architecture must run on Linux with zero skips. Only test gaps may be fixed; never widen a table.

H3 - Hardening: Linux gate on x86_64 and arm64 (size M)

- The full gate on x86_64, twice: a failure that does not reproduce is root-caused and fixed, never retried away.
- The ARM64_SPOT_TESTS list extended: store writer lock, file vault, signing, one websockets contract file, supervisor, release tool.
- A fresh aarch64 install from the locks.
- Timings recorded.
- scripts/router_selftest.sh, a user-run pre-GO-LIVE kit (later): a throwaway dev venv under /data/selftest, the full suite natively on the CCR2116, removed afterwards. Run time UNVERIFIED, about 40-60 min.

L11 - Deployment into the router container (size M; last-but-one)

Engineers:
- Final image 0.2.0: OCI tar, its sha256, and the to_docker_archive.py fallback.
- Release bundle 0.1.0: the core service; a portal is not yet included.
- A short runbook section in deploy/router/README.md.
- A DRESS REHEARSAL under arm64 emulation with the RouterOS layout:
  - volumes for /home/trader, /data and /etc/ssh/keys;
  - env AUTHORIZED_KEY and DEPLOY_KEY;
  - start without TRADER_VAULT_KEY: core runs with market data and state KEY_MISSING;
  - `docker exec` as root stands in for /container/shell: vault new-key;
  - restart with the key env, then vault init, which gives OPEN;
  - push the bundle over ssh deploy@, activate, health OK;
  - stop within budget, no SIGKILL; start again; rollback.
  Public network is allowed here for market data only, within the Phase 3 limits.

The lead:
- asks the user to commit before the bundle is built (he commits only on request);
- gives him the router commands of section 5.

The user:
- imports the image, starts it, pushes the bundle (one command, or an agent with his chat approval each time);
- runs the vault setup at /container/shell;
- then runs the Phase 3 market checks inside the container: `trader-ctl market universe`, `market check --seconds 90 --symbols BTCUSDT,XAUUSDT,BTCUSD_PERP`, `market watch --seconds 900 --interval-s 10`, `market book BTCUSDT --seconds 30 --levels 5`.

Acceptance (on the router):
- RouterOS stop and start shows no "not caught, kill immediately";
- `ssh deploy@172.31.0.2 status` shows sshd and core RUNNING, the release, the vault state and the hub readiness;
- the RouterOS log shows only transitions;
- the market checks exit 0 (or 3 with explained closed-session UNKNOWNs).
These results close Phase 3 with the user's approval.

L12 - Early portal page skeleton: health plus live market data from the Phase 3 hub (size L; last)

Files:
- src/trader_dash/: app.py, __main__.py, pairing.py, static/ (one HTML, CSS and JS, all local, Arabic first, dir=rtl, modern design; no CDN, no fonts or requests to third parties);
- src/trader/config/posture.py:35: the bind host comes from bootstrap [dashboard] host, validated loopback or RFC1918 only (0.0.0.0, :: and public addresses refused), default 127.0.0.1;
- the Host allow-list = the bind address; a SECURITY.md:330 one-line amendment;
- trader_release.py `pair` and `unpair` verbs;
- scope: EARLY_PORTAL_PACKAGES = {"trader_dash"} and EARLY_PORTAL_GRANTS (exact SCOPE-NET rows for fastapi, starlette, uvicorn and open_unix_connection in named files), citing readme-answers "Early portal page (2026-10-15)" and the RULES-PRECEDENCE M§62 amendment, plus the pin tests;
- tests: tests/unit/dash/ and the container checks.

Behaviour:
- `python -I -B -m trader_dash` as portal on 172.31.0.2:8443 with HTTPS (the certificate from L9).
- Routes:
  - GET /healthz: no login; 200 or 503; no details;
  - GET /api/v1/health: paired devices only; core health plus supervisor status.json, disk free and memory;
  - GET /api/v1/market/stream: SSE relayed from core market.subscribe;
  - the health page: core live/ready, hub readiness per family and link, vault state, clock, store grade, release, uptime;
  - the live market page: BTCUSDT, ETHUSDT, a TradFi perpetual and BTCUSD_PERP, with last, bid/ask, spread, 1m candle, data age and quality state.
- Pairing:
  - `ssh deploy@172.31.0.2 pair` makes a one-time code (10-minute TTL, rate limited) through a portal-only socket;
  - the browser exchanges it for an HttpOnly Secure SameSite=Strict device cookie, stored hashed in /data/portal (0600), revocable.
- Headers: CSP default-src 'self', HSTS, strict Origin and CSRF checks.
- The GO LIVE and STOP LIVE buttons are visible but DISABLED: "available after Phases 4-5". Nothing is wired to core, and there is no write verb.
- The page is delivered as release 0.2.0 through L10; no image change.

Tests:
- every route; auth required; Host and Origin refusals; CSP;
- the SSE relay on a fake core;
- Arabic text and dir=rtl present;
- a static test that no asset holds an external URL;
- pairing and revocation; refusal of the 0.0.0.0 bind;
- container: the portal answers on 8443 over TLS from another netns; trader cannot connect to core.sock and portal can.

Acceptance:
- GATE (a), (b) and (c).
- After R4 the user opens https://172.31.0.2:8443 from the laptop, the certificate fingerprint matches the start log, he pairs, and he sees live prices and health.

Must not change: AR-R-01 (trader_dash imports trader_domain and third-party packages only); AR-B-01-NOCRED (no cryptography in dash); the read-only rule.

V - Final verifier (read-only, size S)

- The strict gate on x86_64, twice; arm64; the container checks.
- H2's mutation list re-run including the portal rows.
- git status and diff scanned for scope: no order code, secrets, stray files or caches that git does not ignore.
- A short report for the user.

3. USER DECISIONS STILL NEEDED (recommended default in brackets)

- D1. Approve the Debian package `git` from deb.debian.org in the x86_64 test runner image (about 10 MB). tests/unit/scaffold/test_layout.py:197-256 needs it. [Yes. Fallback: run those 4 tests in the trader-vps arm64 image under emulation.]
- D2. Approve reading PyPI's JSON index pages (about 15 projects) for the upload times of the about 30 new Linux wheel files, and moving the lock's cooldown reference date to that read date with every version held, so no version changes. [Yes, Option B, the documented re-lock procedure.]
- D3. Delivery model: hybrid, with a separate laptop key for the `deploy` account. Each program update is started by him or approved by him in chat; the image changes rarely. [Yes.]
- D4. Storage: accept the WD USB HDD with a WARN grade for now. An NVMe 2280 M-key in the CCR2116 M.2 slot plus a UPS are strongly advised (four power cuts are logged). [Accept WARN.]
- D5. Portal reach: the laptop 192.168.0.100 only, with device pairing by a one-time code; WireGuard for the phone later (10.77.0.0/24, udp/51820, split tunnel to 172.31.0.2 only). [Yes.]
- Deferred to Phase 4-5, not needed now: after any automatic restart LIVE stays paused until he presses GO LIVE again (D-15). [Keep D-15.]
- Decided by the planner, no question needed: the multi-arch lock layout; dropping ui-shell (M§61 amendment); the vault format and uids; the gate legs; the namespace "trader"; an explicit `vault rotate`; stop-on-unhealthy=no; activation refused while LIVE.

4. USER ACTIONS (not decisions)

- At Binance, revoke the old laptop API key. It also carries Vanilla Options and FIX API. Later remove the laptop Credential Manager entries with `cmdkey /delete:trader-desktop/key_<label>_private` and `.._meta`.
- After deployment, make the new key inside the container with `trader-vault key generate binance`. Paste the PUBLIC key at Binance with Reading + Futures only and withdrawals OFF. Then run `trader-vault key set-id binance` and `trader-ctl exchange status`.
- Keep a copy of the tvk1 vault key in his phone's password manager. Losing the router configuration without it means a new vault and a new Binance key pair.
- Never save a RouterOS backup or /export onto usb1, never use `/export show-sensitive` in front of others, and never paste the key into chat. Router backups must be password-encrypted.
- After the router checks pass, he may delete C:\Users\NSDAA\CRYPTO\.venv (277 MB).

5. ROUTER COMMANDS AT THE END

Before each block, check the syntax with `/console/inspect request=syntax path=<path>`. Every block is labelled. The parameter names come from his own 7.24.5 /console/inspect output; value formats marked UNVERIFIED must be checked first.

Laptop (PowerShell, run):

    ssh-keygen -t ed25519 -f C:\Users\NSDAA\.ssh\trader_deploy_ed25519 -C naji-laptop-deploy

Copy trader-vps-0.2.0-arm64.tar to usb1 with WinBox Files (drag and drop). The scp path form for RouterOS is UNVERIFIED.

R0 (run, read-only):

    /container/print detail
    /container/mounts/print
    /container/envs/print proplist=list,key
    /ip/firewall/filter/print where chain=forward
    /ip/firewall/nat/print
    /console/inspect request=child path=container,set

R1 (run): stop and remove the 0.1.x container. The mounts and their folders on usb1 stay.

    /container/stop [find where name="<old name>"]
    /container/remove [find where name="<old name>"]

R2 (run):

    /container/envs/add list=vps key=DEPLOY_KEY value="<contents of trader_deploy_ed25519.pub>"

R3 (run). The value formats of the times and memory sizes are UNVERIFIED.

    /container/add file=usb1/trader-vps-0.2.0-arm64.tar interface=veth-vps root-dir=usb1/vps/root-0.2.0 mountlists=vps envlists=vps name=trader-vps hostname=trader-vps logging=yes start-on-boot=yes restart-policy=on-failure restart-interval=30s stop-signal=15 stop-time=45s
    /container/set [find where name="trader-vps"] memory-high=6442450944 memory-max=8589934592 healthcheck-cmd="/usr/local/bin/trader-vps-health" healthcheck-interval=30s healthcheck-timeout=5s healthcheck-retries=3 healthcheck-start-period=300s stop-on-unhealthy=no
    /container/start [find where name="trader-vps"]
    /log/print where topics~"container"

Then, on the laptop (run):

    ssh -i C:\Users\NSDAA\.ssh\trader_deploy_ed25519 deploy@172.31.0.2 status

Push the release bundle with the one deploy command from L11.

R4 (run, vault setup). The /container/shell argument form is UNVERIFIED.
- Open `/container/shell [find where name="trader-vps"]`.
- Inside, run `trader-vault vault new-key`, save the printed key to the phone, then `exit`.
- Then:

      /container/envs/add list=vps key=TRADER_VAULT_KEY value="<the tvk1 key, typed by him only>"
      /container/stop [find where name="trader-vps"]
      /container/start [find where name="trader-vps"]

- Open /container/shell again and run `trader-vault vault init` and `trader-vault vault status`.
- Then run the Phase 3 checks with `trader-ctl market ...`.

R5 (run when the portal release is installed). N is the number of the existing "drop new -> 172.31.0.0/24" rule from R0.

    /ip/firewall/filter/add chain=forward action=accept protocol=tcp src-address=192.168.0.100 dst-address=172.31.0.2 dst-port=8443 comment="trader: laptop to portal" place-before=N

R6 (run ONLY if `getent hosts fapi.binance.com` or the ping URL fails inside the container). The semantics of dns= are UNVERIFIED.

    /ip/firewall/nat/add chain=srcnat src-address=172.31.0.0/24 out-interface=pppoe-out1 action=masquerade comment="trader: container internet"
    /container/set [find where name="trader-vps"] dns=1.1.1.1,8.8.8.8

R7 (do not run now; later, WireGuard for the phone):
- `/interface/wireguard/add name=wg-trader listen-port=51820`.
- Address 10.77.0.1/24.
- A peer with the phone's public key and allowed-address=10.77.0.2/32.
- Input accept udp/51820.
- Forward accept wg-trader 10.77.0.0/24 -> 172.31.0.2 tcp 22,8443, then drop the rest of new traffic from wg-trader.
- `/ip/cloud/set ddns-enabled=yes`.
- The phone's AllowedIPs is 172.31.0.2/32.

Manual router checks before GO LIVE:
- V1: RouterOS writes no container env value onto usb1. Grep the whole disk for a canary from a throwaway container that mounts it read-only.
- V2: whether /export and .backup show env values.
- V3: /container/shell gives a root TTY (getpass).
- V5: no swap. Also note core_pattern and Yama ptrace_scope.

6. UNVERIFIED, TO CHECK DURING THE TASKS
- Every pinned compiled package has a cp314 manylinux aarch64 wheel: librt, ast-serialize, grimp, hypothesis, rpds-py, websockets and numpy are the doubtful ones.
- The dash here-doc is a pipe: checked by container check C3.
- /proc/1/environ keeps the original block after sh unsets the variables.
- Docker Desktop volume fstype shows as ext4 in mountinfo.
- Linux selector-loop transport timings.
- RouterOS semantics: stop-time with a caught SIGTERM; healthcheck-cmd user and namespace; whether env changes need a restart; dns= and tmpfs=; whether /container/remove deletes root-dir only.
- fsync and barrier behaviour of the USB bridge on power cuts.
- Whether Phase 1-3 defines a core schema for the service to open.
- Whether the openssl CLI is in the slim base.
========================================================================
AMENDMENT 2026-10-15 (the user): PORTAL STYLE for L12 and the later Phase 17 portal
========================================================================
The user showed the dashboard look he wants (a reference picture of a dark crypto-bot dashboard; the picture itself is third-party and is NOT copied into the repository; only its style is described here):
- Dark theme: near-black charcoal background, slightly lighter charcoal cards with large rounded corners and soft deep shadows; generous spacing; modern sans-serif type.
- A slim icon-only navigation rail on one side (in Arabic right-to-left it sits on the RIGHT), a thin top bar with the language switch (Arabic first, English second), the exchange or account selector, and one bright gradient call-to-action button (coral/red to orange).
- A row of summary cards at the top with very large numbers: the balance or the pair price with a small 24 h change in green or red, a PROFIT card with a green arrow and percentage, a LOSS card with a red arrow and percentage.
- A control card with two wide outlined buttons: green outline for the start action and red outline for the stop action (in our product these are GO LIVE and STOP LIVE, plus the Emergency Stop; GO LIVE stays disabled until Phase 17 and the M§77 confirmation).
- A large price chart card: smooth area chart with a vertical gradient fill (crimson/red fading to transparent), a crosshair tooltip with price and time, small round markers for trades, a timeframe selector, and small icon buttons in the card header.
- Accent colours: green for up/profit, red/coral for down/loss, white and grey text; everything readable in Arabic right-to-left.
For L12 the early page uses this style for what exists now: system health, live market data (prices, 24 h change, data-quality state per symbol), and the read-only cards; nothing that trades.
========================================================================
AMENDMENT 2 2026-10-15 (the user, later the same day): PORTAL STYLE REPLACED. This section SUPERSEDES the dark style above; the dark palette survives only as the optional dark mode.
========================================================================
The user showed a screenshot of a developer-console dashboard and said this is exactly the look he wants. Only the STYLE is taken: no logo, product name, illustration, icon set or text of that console is copied, and nothing in the portal may look like another company's product or carry its branding.
- Light theme by default: warm off-white (ivory/cream) page background, white cards with a thin light-grey border, large rounded corners (about 12-16 px), almost no shadow, generous whitespace. A dark mode toggle keeps the same layout (charcoal background, slightly lighter cards).
- Typography: an elegant serif for the page greeting and section titles, a clean sans-serif for body text, labels and numbers (tabular figures). Arabic first: a naskh-style display face for Arabic titles and IBM Plex Sans Arabic (or another OFL face) for body text; every font is bundled locally with its licence (the router portal loads nothing from a CDN).
- Layout (right-to-left in Arabic, so mirrored): a fixed side navigation on the RIGHT with, from top to bottom: the product name, a workspace selector (the exchange account, for example the Binance account in use), a search box with a Ctrl+K hint, navigation items with thin line icons where the active item sits on a soft grey pill, collapsible groups; at the bottom: Notifications, Help, a balance line (equity in USDT) and the user block. A collapse button shrinks it to icons.
- Header row: a large serif greeting by time of day ("صباح الخير يا ناجي" / "مساء الخير يا ناجي") on the start side; on the end side small outlined icon buttons and ONE solid near-black primary button for the main neutral action (for example "Add a brain"). Trading controls keep their safety colours: GO LIVE green, STOP LIVE and Emergency Stop red, never the black style; GO LIVE stays disabled until Phase 17 and the M§77 confirmation.
- Top row of three stat cards: a small label with an info icon, one very large number, an outlined secondary button, an optional coloured underlined text action, a status chip in the corner (for example "Not enabled", "PAPER", "LIVE paused"), and a thin circular progress ring for "used of limit" figures (for example the daily loss used of the hard limit, resetting at 00:00 UTC). Examples: account equity, today's PnL, risk budget used.
- A full-width activity card (trades, predictions and AI calls over the last 7 days) with a clear empty state line and one outlined action button.
- A "Brains" section styled as a row of tiles: each AI provider has a tile with a soft pastel top band in its own colour (blue, coral, warm grey, sage and so on) holding a simple original line icon, then the provider name and small grey tag chips (role, sign-in state OK / QUOTA / SIGN-IN NEEDED / DISABLED, terms status, weight), with a "Compare" text link above the row. This is where switching the account per provider will live later.
- A lower "Resources" or "Markets" row of smaller cards.
For L12 the early page applies this style to what exists now (AMENDMENT 3 below also applies): the greeting, stat cards for system health and data quality, live market data cards (price, 24 h change, data-quality state per symbol), the activity card in its empty state, and the Brains tiles showing "not connected yet"; nothing that trades.
========================================================================
AMENDMENT 3 2026-10-15 (the user): THE USB HDD IS GONE; THE NVMe IS THE ONLY DISK
========================================================================
The user unplugged the WD USB HDD for good and asked to remove it from the system. The router now has one container disk: nvme1 (the internal M.2 NVMe, SanDisk SSD Plus 1 TB, ext4). The running 0.1.2 container already uses it: /container/config tmpdir=nvme1/containers/tmp layer-dir=nvme1/containers/layers; mounts list vps: nvme1/vps/home -> /home/trader, nvme1/vps/data -> /data, nvme1/vps/sshkeys -> /etc/ssh/keys; root-dir=nvme1/vps/root.
- D4 is WITHDRAWN. A database on a USB-attached block device is REFUSED again (DB-10), not graded WARN. The orchestrator applies this small change to src/trader/store (volume.py, constants.py, store.py docstrings) and tests/unit/store/test_volume.py between port chunk A and Phase 4; later tasks must keep it and must not reintroduce a WARN path for removable media.
- In every router command and note of this plan read nvme1 for usb1: the image tar is uploaded into nvme1 (WinBox Files, drag into the nvme1 folder), R3 uses file=nvme1/trader-vps-0.2.0-arm64.tar and root-dir=nvme1/vps/root-0.2.0, the mounts stay on nvme1/vps/..., V1 greps nvme1, and the rule "never save a RouterOS backup or /export onto usb1" becomes "never onto nvme1 or any folder the container mounts".
- No archive, backup or model-storage role is planned for any USB disk. Local AI models, if approved later, live under /data on the NVMe.
- The image README and Dockerfile comment already say nvme1 (edited 2026-10-15).
========================================================================
AMENDMENT 4 2026-10-15 (the user): REAL ACCOUNT ONLY, LIVE; A BINANCE-STYLE TRADE PAGE; EVERY PAIR
========================================================================
Recorded in docs/spec/readme-answers.md rows "Live account like Binance, no simulated balance shown" and "Manual trading page and every Binance pair".
- The portal never shows a simulated or paper balance as his account. The home page shows his REAL Binance futures account (USDⓈ-M and COIN-M) read-only as soon as the key exists in the container: available balance, wallet balance, margin balance, unrealized PnL at the mark price, today's realized PnL, positions and open orders, refreshed live (mark-price-driven values every second from the public mark-price stream; balances and positions from the Phase 2 signed reads within their request weights until the Phase 5 user-data stream exists). Before the key exists those cards say so plainly and show no number.
- [SIMPLIFIED by RULES-REVIEW-20261120 #44: the order form's first version offers Limit, Market, Stop, TP/SL and Close; the other options listed here (the other conditional types, Trailing, BBO, the separate Reduce-Only choice, the other time-in-force values) come in a later version; the manual symbol lock stays.] A TRADE page follows the Binance futures layout with all its options (symbol bar with mark, index, funding and countdown, 24 h stats and open interest; chart; order book; recent trades; order form with margin mode, leverage, position mode, Limit, Market and the conditional types, BBO, size with a percentage slider, TP/SL, Reduce-Only, time in force, liquidation price, cost and max; bottom tabs). It uses the portal's own look (dark mode by default on this page, light available), never Binance's logo or brand colours.
- A searchable list of EVERY tradable futures pair of the four families comes from exchangeInfo (USDⓈ-M perpetual, TradFi perpetual, quarterly delivery, COIN-M) with the all-market ticker stream for price and 24 h change; depth and trades stream only for the open symbol.
- For L12 (early page): the Trade page ships READ-ONLY (pair list, chart, order book, trades, symbol bar); its order form is shown disabled with the reason "orders come with Phase 5 and GO LIVE". Order placement, for the user and for the AI alike, goes only through the Phase 5 order manager after the Risk Engine of Phase 4.


========================================================================
LX AMENDMENT 5 2026-10-16 (multi-venue: Binance + Bybit + OKX; source .cache/mv-design/PLAN.md section 4.11)
========================================================================
**LX AMENDMENT 5.**
- L6 exposes an atomic multi-entry mutation under the flock.
- L9 adds the wrappers `trader-vault venue connect <venue>` and `trader-vault key generate bybit` (RSA-2048), and the core egress allow-list for:
  - api.bybit.com, api.bytick.com, stream.bybit.com;
  - openapi.okx.com, www.okx.com, ws.okx.com, on port 443 only (8443 ends on 2026-10-31, DOC changelog).
- L12: the early portal shows the three venue cards read-only.

- **LX AMENDMENT 6 (2026-10-16, SAFE BOX).**
  - L6 builds the vault as trader_safebox/vault (SI3) with the temporary grant TMP-SB-L6.
  - L8: core gets no fd 3 after SI9.
  - L9:
    - ROLE=sbox and ROLE=workshop;
    - uids 1007 sictl, 1010 sbox, 1011 sbgk, 1012 sbweb, 1013 sbtest, 1201-1206 coders, 1210 bench, 1211 mirror, 1212-1213 shadow, 1214 signin, 1221-1226 testrun; in trader-brain 1120 attestd and 1131-1139 runners;
    - the vault key moves to the trader-sbox env;
    - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
    - the wrappers run in trader-sbox.
  - L10: trader-release gains si-install, activate --canary, promote, rollback, staged activation, repo-receive and repo-export; services start from the resolved release path (H-SI-02); /data/releases/current uses the pending/tries rule of the safe-box slot protocol, so an activation interrupted by a power cut boots back to the parent; prune keeps 10 plus LKG.
  - C1-C2 are re-pointed to C-SB1..C-SB3.
  - Kit: the sbox and workshop blocks, each with its private data mounts and a root-dir per image version (si-design 4.1 SF-P), and the numbered visit-1 order V0-V8 of SI9 with sbox-rollback.rsc; the static-ip R4 local rule widened from 172.31.0.0/24 to 172.31.0.0/16 by set, then the relay rule for 172.31.2.2, and the REMOVAL of the 172.31.0.2 relay rule (static-ip RECOMMENDATION.md:244; do-not-run-before-SI9); the phone peer's client-allowed-address=172.31.0.2/32,172.31.2.2/32 (D5 and R7 :719 amended: the phone's AllowedIPs are 172.31.0.2/32 and 172.31.2.2/32, his edit in the WireGuard app); the WireGuard forward line to 172.31.2.2 tcp/844 placed before the WG: drop rule.


========================================================================
P17 / LX AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)". The same text is appended to .cache/p17-design/PLAN.md (P17).
**P17 / LX AMENDMENT FV.** FN4 GO LIVE package shows the switch matrix read-only; LX egress rows per FV task (NEEDS_ROUTER_ACT);
P17 C14 "unsupported Binance options" reads "supported, OFF by default".


========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Scope: every UNVERIFIED line of this plan (including section 6 and the amendments), checked against official sources on 2026-10-23 (no login, no account, router or exchange action). The original lines are NOT rewritten; this section settles or re-labels them.
Evidence: one file per fact plus INDEX.md in C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/p17-linux/ (question, answer, URL, quote, date, verdict).
Counts: NOT WEB-VERIFIABLE 9, VERIFIED 9 (total 18).

**VERIFIED:**
- LX-03 Value formats of times and memory sizes in /container/add and /container/set (settles :652, :678). Verdict: VERIFIED. Memory limits are byte numbers and times are RouterOS time values; R3 fits. URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/. Plan: R3 stands. R0 adds /container/config print: a global memory-high or memory-max below 6442450944 / 8589934592 would cap trader-vps (7.26 manual text; confirm on 7.24.5).
- LX-04 The scp path form for RouterOS (settles :658). Verdict: VERIFIED (path form; the upload direction is the mirror form). Slot-first path without a leading slash (usb1/supout.rif). URL: https://manual.mikrotik.com/docs/getting-started/supout-rif/. Plan: None required; :658 may give scp trader-vps-<ver>-arm64.tar <admin>@<router>:nvme1/ as the alternative to WinBox (nvme1 per AMENDMENT 3).
- LX-05 The /container/shell argument form (settles :691). Verdict: VERIFIED. /container/shell <number|name> [timeout= user= cmd= no-sh]. URL: https://manual.mikrotik.com/docs/7.24/containers/. Plan: R4 may use the documented form /container/shell trader-vps (the [find ...] form is not shown in the manual). V3 (root TTY) stays a router check.
- LX-06 The semantics of the container dns= property (settles :707, :733). Verdict: VERIFIED. dns is a list of server addresses replacing the /ip/dns default; with neither, the container will not start. URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/. Plan: None: R6's dns=1.1.1.1,8.8.8.8 fits. R0 also prints /ip/dns, since an empty /ip/dns with no dns= stops the container from starting.
- LX-07 cp314 manylinux aarch64 wheels for every pinned compiled package (settles :728). Verdict: VERIFIED. Every pinned compiled package has an aarch64 wheel; the sha256 values match the locks. URL: https://pypi.org/pypi/librt/0.16.0/json. Plan: None; the line is closed for the current pins (a new pin needs the same check, which scripts/lock.py's native aarch64 resolve already does).
- LX-08 The dash here-doc is a pipe (settles :729). Verdict: VERIFIED. dash 0.5.12-12 openhere() uses pipe(). URL: https://sources.debian.org/data/main/d/dash/0.5.12-12/src/redir.c. Plan: None; C3 keeps checking it in the built image (the base could change dash).
- LX-09 /proc/1/environ keeps the original block after sh unsets the variables (settles :730). Verdict: VERIFIED. proc_pid_environ(5): changes after execve are not reflected. URL: https://man7.org/linux/man-pages/man5/proc_pid_environ.5.html. Plan: An entrypoint that only unsets a secret leaves it readable in its own /proc/<pid>/environ. The entrypoint must exec the long-running program with a clean environment (exec replaces the block), and a container check asserts that no TRADER_VAULT_KEY* name appears in /proc/1/environ (under LX AMENDMENT 6 this applies to the trader-sbox entrypoint).
- LX-15 The tmpfs= property (settles :733). Verdict: VERIFIED. size@dir, for example 64M@/tmp. URL: https://manual.mikrotik.com/docs/7.24/containers/. Plan: None; where the image needs a tmpfs, write tmpfs=64M@/tmp style values.
- LX-16 Whether the openssl CLI is in the slim base (settles :736). Verdict: VERIFIED. ca-certificates depends on openssl, and the slim image installs ca-certificates. URL: https://sources.debian.org/data/main/c/ca-certificates/20250419/debian/control. Plan: None; a step that needs openssl may use it (removing it would also remove ca-certificates' dependency).

**NOT WEB-VERIFIABLE (left for the step named):**
- P17-23 Whether /container/remove deletes the root-dir (:733 ("whether /container/remove deletes root-dir only")). Verdict: NOT WEB-VERIFIABLE (needs a dry run with a throwaway container on 7.24.5). URL: https://manual.mikrotik.com/docs/containers/. Plan: None. Keep a new root-dir per image version and delete old folders explicitly; never rely on remove for either outcome.
- P17-28 Flush honesty of the SanDisk SSD Plus (and of the old USB bridge) (:734 (USB bridge; superseded by LX AMENDMENT 3)). Verdict: NOT WEB-VERIFIABLE (needs DR-2, 12 cuts). URL: no public source. Plan: None.
- LX-01 Whether Phase 1-3 defines a core schema for the service to open (:402, :735). Verdict: NOT WEB-VERIFIABLE (repository fact; the REPO read says no schema exists today). URL: no public source. Plan: None; L8's fallback "open and grade only" applies until a phase adds the schema.
- LX-02 Run time of scripts/router_selftest.sh on the CCR2116 (:552). Verdict: NOT WEB-VERIFIABLE (needs the user-run kit on the router). URL: no public source. Plan: None.
- LX-10 Docker Desktop volume fstype shows as ext4 in mountinfo (:731). Verdict: NOT WEB-VERIFIABLE (needs a local Docker Desktop run on the laptop). URL: no public source. Plan: None.
- LX-11 Linux selector-loop transport timings (:732). Verdict: NOT WEB-VERIFIABLE (needs the H3 Linux gate runs). URL: no public source. Plan: None.
- LX-12 RouterOS stop-time with a caught SIGTERM (:733 (stop-time), R3 :680). Verdict: NOT WEB-VERIFIABLE (needs a signal-logging canary container on 7.24.5). URL: https://manual.mikrotik.com/docs/7.24/containers/. Plan: R3's stop-signal=15 stop-time=45s rests on a reading the manual does not support word for word: before relying on a 45 s graceful window, the canary logs which signals arrive and when; stop-signal is chosen from that result.
- LX-13 healthcheck-cmd user and namespace (:733). Verdict: NOT WEB-VERIFIABLE (needs a canary healthcheck that prints id and its namespaces). URL: https://manual.mikrotik.com/docs/7.24/containers/. Plan: None.
- LX-14 Whether env changes need a restart (:733). Verdict: NOT WEB-VERIFIABLE (needs a router test). URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/. Plan: None; R4 already stops and starts after adding the key.

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Scope: the reviewer findings for group p17-linux (C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/review-findings.json) that touch this plan, each re-checked on official sources on 2026-10-23 (no login, no account, router or exchange action). Earlier lines, including the lane D section above, are NOT rewritten; where they differ, this subsection wins.
Evidence (corrected in place): C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/p17-linux/ (INDEX.md and the per-fact files; their bytes before this review are in its pre-review/ folder). The worktree copy named in the Evidence line of the lane D section keeps the pre-review bytes.
Counts: unchanged (NOT WEB-VERIFIABLE 9, VERIFIED 9; total 18).

**REAL (corrected):**
- LX-16 Whether the openssl CLI is in the slim base (:736; lane D entry :827). Corrected verdict: VERIFIED (unchanged; only the evidence quote was wrong in form). The evidence quote joined lines 12 and 16 of the official Dockerfile with an ellipsis; it is replaced by the contiguous line 16, "ca-certificates \", in the apt-get install list of the RUN block under the runtime-dependencies comment (list: ca-certificates, netbase, tzdata). The 3.14.8 revision (commit 7cc547b3ff) has the same list, and Debian trixie's ca-certificates 20250419 depends on openssl (>= 1.1.1). URL: https://raw.githubusercontent.com/docker-library/python/master/3.14/slim-trixie/Dockerfile and https://sources.debian.org/data/main/c/ca-certificates/20250419/debian/control.
  - Plan text it changes: none; the lane D entry :827 carries no quote and its plan impact stands. Only the evidence file LX-16-openssl-cli-in-slim-base.md changed.

**REJECTED:** none for this plan (the rejected P17-08 finding concerns the P17 plan).


========================================================================
2026-10-26 C3 RECONCILIATION OF EXISTING USER BOOTSTRAP DECISION
========================================================================
Source: readme-answers Linux port approvals2026-10-15 (automatic unlock via RouterOS container environment), RULES-PRECEDENCE, independently audited498dbeba andproposalb6422cd1. This records existing authorization; no new user security decision is claimed. Original contradictory plan bytes are preserved in image-integration-v1/c3-authorized-reconciliation/linux-plan-before.md. No old C3 result becomes PASS.

- Automatic unlock follows readme-answers Linux port approvals2026-10-15: the master tvk1/current and optionalNEXT live only in trusted RouterOS-owned bootstrap configuration and runtime container bootstrap metadata, not in the program vault plaintext/configuration, application childenvironment, build inputs or artifacts. This narrowly scoped bootstrap source remains root/RouterOS/runtime-administrator readable and is not protected against that administrator.

- C3 image/build/data condition: no masterkey or its text/base64/base64url/hex forms in immutable image Config.Env/layers/history/build arguments/logs/context, exported release artifacts, container writablefilesystem or mounted application/home/data/backups/logs. RouterOS own persistent configuration is the explicit user-approved trust anchor, outside the claimed encrypted-disk-only theft boundary; exports/backups/supout/read-policy exposure can reveal it and require redaction/access controls/rotation, never an assertion it is nonexistent.

- C3 runtime condition: the exact2bootstrapvariable names may be present only in trusted runtime container configuration and original rootPID1 environment as required by adopted automatic bootstrap/rootwrapper design. No allowance for plaintext exchange API/privatekeys, providercredentials, arbitrary secretvariables, logs, childargv, Python childenvironment or AI-readable/proc/filesystem paths. Presence is reported without values; contents are never copied into evidence.

- C1/C2 and nativeUID/proc/ptrace/capability denials remain independently required; topunset/env-i/FIFO do not establish those controls by themselves. C3 original global Config.Env absence was not met and its prior bytes/results remain preserved; new source-labelled acceptance is measured only after this precise amendment.

- Q-SI3-1/A3 interim LinuxFileVault/KeyManager remains unchanged untilSI9. Do not use safe-box import/LOCKED peerexception to fix bootstrap. SI9 must migrate this threat-scope statement to the secret-owningrole and reconcile its own cleanexec/process checks; migration is not completed here.

Current acceptance rows: C3-IMMUTABLE, C3-RUNTIME-SCOPED, C3-DATA, C1-C2-ACTUAL, FD-NATIVE, RESTART-ROTATION and ADMIN-RISK. Report synthetic-fixture booleans/digests only. The user approved the bootstrap location, not a claim that administrator exposure is absent. An administrator can access that trusted configuration; document this as an architectural consequence, not a fabricated extra user acknowledgment. Actual UID/proc/capability and image evidence are still required. Frozen SafeBox boundary/LOCKED assertions and vault environment tripwires stay unchanged.


L10 ENGINEERING CONTRACT V1 ACCEPTED BY ROOT 2026-10-26
The following are implementation choices within existing L10, not new user policy, activation or test acceptance. Archive/source/build identity, target ABI, image minimum and schema ranges stay explicit; no installed inventory or database version is invented. Native44, actual offline double-build/pack, independent review, installer/activation and authoritative gates remain open.
{
  "normative": "canonical .cache/linux-design/PLAN.md:482-502",
  "scope": "Only manifest/archive validation + deterministic prebuilt packer + nonexecuted offlinebuild CLI/function; no installer/activation/COPY/service producer/attestation",
  "format": 1,
  "manifest_fields": [
    "format",
    "project_name",
    "version",
    "source{commit,dirty,tree_sha256}",
    "source_date_epoch",
    "built_utc",
    "target{python,platform}",
    "lock{name,sha256,size}",
    "project{name,sha256,size}",
    "wheels[{name,sha256,size}]",
    "image_min",
    "schemas{core.db:{min,max},market.db:{min,max}}"
  ],
  "no_defaults": "Targetglibcbaseline, sourceidentity/epoch, image_min andschema ranges requiredexplicitinputs. No current DBversion fabricated. Current actualpyproject trader-desktop0.0.0.dev0 andno project.scripts are statically authoritative for wheelqualification.",
  "bounds": {
    "bundle_bytes": 536870912,
    "member_bytes": 134217728,
    "archive_members": 256,
    "manifest_bytes": 65536,
    "lock_bytes": 1048576,
    "flat_name_ASCII_bytes": 100,
    "wheel_members": 20000,
    "wheel_unpacked_bytes": 268435456,
    "source_files": 10000,
    "source_bytes": 268435456,
    "epoch_range_UTC": [
      "1980-01-01",
      "2100-01-01"
    ]
  },
  "tar": "Strict uncompressed USTAR flatregularfiles only; no prefix/link/PAX/GNU/sparse/duplicates/traversal;512byte blocks, zero padding/trailer. Producer sortedentries, uid/gid0, emptyowner names,0644, explicitfixedepoch.",
  "target": "cp314 plus explicitmanylinux_2_<baseline>_aarch64. Actual locktargetglibc2.41 and36runtimeaarch64/anywheel filenames max100bytes observed. Purepy3-none-anyproject allowed. WheelABI cp314/cp314 orcp3N<=14/abi3 orpy3/none; onlyany orcompatibleaarch64manylinux tags, no host-derived target.",
  "lock_to_wheels": "Exact hashpinnedgeneratedlock subset; target-only wheelhouse exactoneperlockedname/version, no extras. Allrequiredwheels included for freshvenv; no invented installedinventory/omission.",
  "source_wheel_boundary": "Prebuiltprojectwheel requires actualpyprojectmetadata and exactsourcepackagebytes. Completeofflinebuild usesprovidedverifiedsnapshot, callerLinuxsys.executable -I -m pip wheel --no-index --no-deps --no-build-isolation, cleanenv/SOURCE_DATE_EPOCH/fixedsnapshotmtime; author neverexecutes. ROOTownsGit/archive/Linuxcontainer/networknone/doublebuild/native. No build claim from packaging prebuiltbytes.",
  "auth_limits": "Manifest hashes/content identity do not authenticate producer, establish releaseauthority/READY or activate services. Compatibility needs explicitcallerimage/schema facts."
}


### L9/L10 release-root group binding clarification (2026-10-27)

The existing L10 native receiver requires /data/releases to be owned by deploy
UID1003 with RELEASE_GROUP1004 (coresock). L9 must create or reconcile that root
with GID1004, while preserving deploy ownership and mode0755. This corrects an
actual native DIRECTORY_REFUSED caused by GID1003; it adds no account, write
permission, schema fact, signing authority, or LIVE permission. The fresh stage
may retain primary GID1003 before chown; only empty-stage metadata recovery may
recognize that state, never accepted or nonempty release records. Actual SSH,
verified release producer, schema compatibility and activation remain separate
acceptance requirements. Evidence: release-root-group-repair-v1 and
receiver-empty-stage-recovery-v1/native-release-root-metadata.

## AMENDMENT PORTAL-REACT-TS-20261108 - official full portal framework

L12 existing HTTPS/authenticated portal serves qualified static React bundles in the same router web service at P17 cutover. No extra Node/Electron container and no Windows product runtime. Build dependencies exist only on development/build hosts or the approved build pipeline. All deployed asset/server files and manifests travel through scripts/sync_state.py deploy with applicable checks/self-check/rollback; no direct edits or test workloads in trader-vps. P20 proves full frontend/API release consistency and native resource budgets; RouterOS/user-only actions unchanged.

Official user decision: full Phase17 portal uses React + TypeScript. Build it as versioned static HTML/CSS/JavaScript assets on the development/build host, serve the pinned assets through the existing router portal service, and execute React in the user's browser. Backend, Core, RiskEngine, Store, SafeBox and provider coordination remain in the router containers. No Electron, Node production server, SSR/Next server, external hosting/CDN or laptop runtime dependency is introduced. Build-time Node tooling is separate from product runtime and must be pinned/qualified with its dependency graph/licenses/hash locks.

Retain the currently working early portal/B11 and its authoritative APIs until the P17 migration is accepted. No Phase5/6/7/8 source rewrite or repeated passed tests is required just by the technology decision. P17 owns typed API/SSE adapters, shared components, browser state/reconnect, Arabic/RTL/accessibility, Lightweight Charts integration and migration/parity. TypeScript types do not replace server authority or runtime payload validation. Existing HUMAN actions, Host/Origin/CSRF/pairing, no state-changing GET, Decimal-string/time/UNKNOWN/stale semantics and least privilege remain.

React escaped text nodes replace literal textContent-only implementation rules for the full portal; do not use raw HTML/unsafe injection, inline executable content or unsafe-eval. Use a CSP-compatible production bundle with external stylesheet assets; inline-style/CSS-in-JS libraries require an explicit demonstrated safe CSP-compatible design, not relaxed CSP. No auth material, provider/exchange secrets or build-time secret injection in bundles/source maps/logs/browser persistence. Keep same-origin local assets, allowlisted endpoints and bounded/redacted telemetry. No new provider/tool/trading authority from the UI.

P18 qualifies the changed frontend dependency/input surface, XSS/CSP/CSRF/access control, supply-chain/provenance, secret isolation and exact API enforcement. P19 qualifies refresh/disconnect/reconnect/backoff, stale state/stream ordering, server/client epoch mismatch and retry/idempotency of accepted user actions with no duplicate effects. Disable persistent service-worker/offline mutation behavior unless separately qualified. P20 owns reproducible immutable build/asset hashes, version manifest, correct cache policy, compatible frontend/API rollout, cleanup-free rollback to a complete release and router deployment via the existing governed deploy path; no arbitrary production npm install. Native router CPU/memory/network plus browser bundle/render/large-table/chart tests remain real measured acceptance, not assumed from framework choice.

Affected acceptance phases:17 directly,18 security,19 recovery,20 packaging/deployment. Earlier B11/L12 and LE14b are interface/migration consumers only; do not move P17 implementation into5/6 or reopen completed1-4. Existing Kimi/portal/FN source ownership remains. Full phase-exit checks and the17-project usefulness checklist still apply; no actual implementation/install/gate/merge/release acceptance is claimed by this planning amendment.

## AMENDMENT PORTAL-DESIGN-CONTINUITY-20261108 - retain selected portal design

Authority: matching readme-answers decision and RULES-PRECEDENCE.

The user reaffirmed using the SAME previously selected design. React+TypeScript adoption changes implementation technology, not the visual identity or layout. Binding reference is readme-answers "Portal look, replaced (2026-10-15)" and Linux PORTAL STYLE AMENDMENT2; it superseded the earlier dark Pinterest style. Existing design-canvas reference: https://claude.ai/artifact/A6w635s3JJ1HGJRQvGDuKK (reference only; not newly fetched/recreated here). Reuse existing Main.dc.html/Trade.dc.html mockups where consistent with that decision; do not invent missing visual details or replace the approved design with a library template.

Retain warm off-white background, white cards with thin borders and large rounded corners, greeting/section typography and bundled local Arabic fonts, Arabic-first right navigation/account selector/search/balance, three large-number summary cards with limit rings,7-day activity and pastel provider tiles. Preserve green/red trading safety controls, approved content and functional requirements; original dark style remains optional dark mode, not the default. No third-party logo/name/illustration/copy is imported. Reuse our original design assets/tokens; OpenMausBot/Jesse/HKUDS/React components must be restyled to match our chosen design rather than importing their product identity.

P17 migration acceptance includes visual parity of representative existing/new pages across Arabic RTL, English LTR, mobile and keyboard/accessibility, preserving semantic stale/UNKNOWN/error/risk-control states. Any accessibility/responsive refinement stays consistent with the chosen style; a new visual direction needs a later explicit decision. React/framework/Lightweight Charts, static router serving, P18-20 qualification and original CSP/local assets/financial authority remain as approved. No change to phases5/6, no product code/install/gate replay or new source lease in this reaffirmation.

## AMENDMENT RULES-REVIEW-20261120 - the user's seven chosen rule-review items

Authority: docs/spec/readme-answers.md decision RULES-REVIEW-20261120 (user 2026-11-20). #44 (SIMPLIFIED): AMENDMENT 4's Trade page order form starts with Limit, Market, Stop, TP/SL and Close; every other order option comes in a later version; the manual symbol lock stays. Marked in place in AMENDMENT 4. The L12 read-only Trade page is unchanged.

### ADDENDUM P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127 (user 2026-11-27)

After the actual lost-PRIMARY test (DIAG-P5-LOST-PRIMARY-3328115-XB) held new entries but left the filled/no-stop exposure unprotected when every original row was lost, the user explicitly moved that LIVE case from P5S-06 to Phase 6 SI9. GO LIVE must remain disabled in both the start control and its backend until the automatic recovery is implemented and this regression passes. The user specifies a bot-dedicated exchange account: the runtime immediately places exchange-side protection, treats that account's position as its own and rebuilds its durable record from actual exchange data, then protects, reduces or closes it through the ordinary risk limits. It requires no assistant or human recovery step. New entries remain blocked until reconciliation and records are coherent. Preserve the measured RED and regression; this is deferred LIVE acceptance, never a P5 GREEN for that case or permission for LIVE now. The remaining P5 lost-commit cases keep their own actual assertions. This later dedicated-account decision amends the earlier N11 unknown/foreign-position disposition only for this transferred SI9 case; it does not relax current P5 guards.

Deferred witness and exact former P5 fixture context: .cache/integration/p5-to-p6-lost-primary-20261127/MANIFEST.json. Original RED is retained, not acceptance.
