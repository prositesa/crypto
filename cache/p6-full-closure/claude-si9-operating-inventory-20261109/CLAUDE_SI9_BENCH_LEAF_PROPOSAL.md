# SI9 ADV-12 bench first-start leaf: exact IMAGE source proposal (S2-S5)

Changelog rev 2 (2026-11-09, review SI9_FD7_LEAF_IMPL_AND_REVIEW B1-B2): S2.1 refuses /data/si and /data/si-out on one device with one root equal to or containing the other (three tests); Q-B1 default is now HOLD and report, no image chmod of mount roots (ACK Q2/Q4), option (a) only as an explicit question. Rev 1 sha256 1b996ca9a5743968b3b3965018db323a040e65c0f76ebc8b75eeb9e26b17599b.

Grade: BOUNDED SOURCE PROPOSAL ONLY. No source in this proposal was edited, committed, built,
deployed or run. It is not production init, a key move, a RouterOS/container/mount change,
READY or LIVE. Full SI14 (job runtime, coders, mirror, si.sock, sb-active installer, repin
wrapper) is NOT part of it and is not relabelled complete.

Asked by ROOT_SI9_KEY_OWNER_ABI_ACK Q6: "PREPARE the smallest exact IMAGE-only first-start
dispatch proposal for a real workshop namespace/1210 key owner and Root export before jobs".

## 0. Inputs (read in full) and the source it builds on

| Input | sha256 |
|---|---|
| ROOT_SI9_KEY_OWNER_ABI_ACK.json | a17c8d430a8d97c7fb1ca1ef8f498ccd4d860536c90f98fd7f551c97d0edf566 |
| CLAUDE_SI9_KEY_OWNER_ABI_PROPOSAL.md | 25e1cd32e46ede05fa15b6306bf337d168aafe83422cfa3b58bfa7fb85bc0490 |
| ROOT_SI9_ENGINEERING_ACK.json | c49baf5537a39f270475f9dc2daab470e07aa8d9bc1a8003cfa6f14935c604aa |
| ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json | 1c5aa56b2e4234788650c644d44fc2ad58590c9443baab58b153dbd6fadbae00 |
| SI9_FIXES_KEYOWNERS_IMPL_AND_REVIEW.json (impl, "Proposal (not implemented)") | 0ae016f000d3e554c57091b68cd94757e4a3c1eff090a37730081209ff225ce0 |
| SI9_ROUND4_IMPL_AND_REVIEW.json | 37bf241f40cdf84791b419bca4deb390c712958b090e91f7f2de05f5c39b2f01 |
| .cache/si-design/PLAN.md | 7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d |

Source base: branch claude/p6-si9-init at 34fce7c8d, which already contains S1 (implemented in
this same round): supervisor.py `PRIVATE_READ_FD = 7` and `_fork_exec(private_read=)`; the
bench DERIVE runs through it; KERNEL_SHA 11a85a7893b46d5044de73cc159c256ecbfbfaa730c8aa624fdb2048eb22b0fd.
Review finding A1 is fixed on the same branch in c483559d9 (supervisor.py untouched, KERNEL_SHA
unchanged): the owner builds its probes' kernel declarations before its first filesystem
effect, so a bench start before S2's `_UIDS` row HOLDs with nothing created.

Facts this proposal depends on (path:line at 34fce7c8d unless noted):

| # | Fact | Where |
|---|---|---|
| F1 | bench owner row: base /data/si root 0755 (BASE_MODE), keys root 0700, bench root 0700, bench.key root 0400 raw32, identity /data/si/keys/bench.identity root 0400, staging `.bench.new` (1210:0 0710 while the owner writes) | deploy/router/adv12_keyowner.py:142-183, :74-77 |
| F2 | `ensure_identity(k, state, "bench", generate=)` already derives bench through FD7 with the real kernel; `generate=False` with no key answers MISSING_IDENTITY and creates nothing | adv12_keyowner.py:682-711; tests test_bench_with_the_real_seam_holds_only_on_a_missing_key_never_on_the_seam |
| F3 | The real kernel still has NO bench uid row: `ServiceSpec("bench", ...)` raises "service declaration refused" | supervisor.py:129-138 `_UIDS`; test_the_kernel_declares_the_literal_sbgk_service_row |
| F4 | Step 0 reads only /data/si-out/bench.identity: /data and /data/si-out root-owned without group/other write, read-only mount, record root:root 0444 nlink 1 <= 1024 B, exact closed canonical record; PA-2 65534 HOLDs | deploy/router/adv12_pins.py:131-210 |
| F5 | Roles are closed to {vps, brain, sbox} in three places | supervisor_image.py:3445 `_role_record`, :3539 `_prepare_role`, :3786-3797 `main`; entrypoint.sh:7 |
| F6 | The sbox start shape: role LIVE, mount observation, `_sbox_program()` census, owner identity, exit 78 on a HOLD word | supervisor_image.py:3733-3770, :3229-3245 |
| F7 | `--prepare-role` records the entrypoint shell as parent; `_role_live` requires the serve process to be a child of that same shell (so the serve process must be backgrounded, never exec'd) | supervisor_image.py:3537-3604; entrypoint.sh:19-49 (sbox), :711-717 (brain) |
| F8 | RouterOS `/file/add type=directory` creates a mount source root-owned (0:0 inside, PA-1 identical maps) with mode 0777; the P0 server tightens ONLY an existing real root-owned directory to 0755 with fchmod (never creates, never chowns, never follows) | commit a7382e4fe; deploy/router/p0_probe.py:540-566; HANDOFF P0 run 1093ee8b GREEN |
| F9 | PLAN: trader-workshop ROLE=workshop, 172.31.3.2/24 on br-workshop, bench 1210; /data/si private (SF-P) holding "the bench key under /data/si/keys at root 0400"; si-out rw workshop / ro sbox (sbgk) and vps; routeros/workshop.rsc has NO healthcheck-cmd, cpu-list 10-13, memory-high/max 1.875/2.25 GiB | PLAN.md:238-239, :297, :357, :367, :369, :2273-2274 |
| F10 | PLAN :369 "an empty /data/si while sbox holds a bench-key pin gives SI FROZEN, never a new key"; the workshop cannot see sbox's pins.json, so its only own trace of a published bench identity is the export it wrote | PLAN.md:369; adv12_keyowner.py:668 `_pinned` returns None for bench |
| F11 | PLAN :357/:1060 bench later WRITES bundles/verdicts into si-out (`/data/si-out/<sib>/`), which conflicts with a root-only 0755 si-out top level (ACK Q4) | PLAN.md:357, :1060 |

---------------------------------------------------------------------------------------------------

## S2. Kernel bench row and image user (supervisor.py, Dockerfile)

### S2.1 deploy/router/supervisor.py (single SI9 writer; KERNEL_SHA refresh)

Exact edits:

1. `_UIDS` (supervisor.py:129): insert `"bench": 1210,` after `"sbgk": 1011,`.
2. `ServiceSpec.__post_init__` (after supervisor.py:275-276), new refusal:

       if self.name == "bench" and self.supplementary_groups:
           raise SupervisorError("bench groups refused")

3. `ServiceSpec.environment` (supervisor.py:293): the HOME "/" set becomes
   `{"sshd", "brain-helper", "sbox", "sbgk", "bench"}`.
4. New kernel observation beside `sbox_mount_observation` (supervisor.py:4158), same guarded
   procfs census, literal paths only:

       _WORKSHOP_MOUNTS: Final = ("/data/si", "/data/si-out")


       def _mount_root_within(outer: bytes, inner: bytes) -> bool:
           """mountinfo root ``inner`` is ``outer`` itself or lies below it (unescaped roots)."""
           return inner == outer or inner.startswith(outer.rstrip(b"/") + b"/")


       def workshop_mount_observation() -> bool:
           """ROLE=workshop: one rw /data/si and one rw /data/si-out, SEPARATE, and no /data/sb.

           Separate: two mounts of one filesystem (mountinfo field 2, major:minor) whose roots
           (field 3) are equal or nested would show /data/si (bench.key, root 0400) through the
           si-out transport that trader-sbox and later trader-vps mount (their PA-1 uid 0 could
           read it), or put si-out inside the private mount. Refused, never repaired.
           """
           if os.geteuid() != 0:
               raise SupervisorError("workshop mount observer root required")
           view = _ProcCensus()
           try:
               found: dict[bytes, list[list[bytes]]] = {
                   b"/data/si": [], b"/data/si-out": [], b"/data/sb": []
               }
               for line in view.mounts.splitlines():
                   fields = line.split()
                   if len(fields) >= _PROC_MOUNT_FIELDS:
                       path = _proc_mount_path(fields[4])
                       if path in found:
                           found[path].append(fields)
               view.check()
               if found[b"/data/sb"] or any(
                   len(found[name.encode()]) != 1 for name in _WORKSHOP_MOUNTS
               ):
                   return False
               si, si_out = (found[name.encode()][0] for name in _WORKSHOP_MOUNTS)
               if si[2] == si_out[2]:  # one device: the two roots must be disjoint
                   si_root, out_root = _proc_mount_path(si[3]), _proc_mount_path(si_out[3])
                   if _mount_root_within(si_root, out_root) or _mount_root_within(out_root, si_root):
                       return False
               return all(
                   b"rw" in found[name.encode()][0][5].split(b",")
                   and not os.statvfs(name).f_flag & os.ST_RDONLY
                   for name in _WORKSHOP_MOUNTS
               )
           finally:
               view.close()

   The S5 sources (`nvme1/workshop/data` for /data/si, `nvme1/si-out` for /data/si-out) share
   the NVMe device but have disjoint roots, so they pass. A mistyped `src=` fails: the same
   source for both, si-out from `nvme1/workshop` (which contains the si root and the
   workshop rootfs), or si-out below the si source.

5. KERNEL_SHA in supervisor_image.py:47 and `_KERNEL_SHA` in
   tests/unit/deploy/test_brain_clock_daemon_relay.py:58 = sha256 of the new supervisor.py bytes.

### S2.2 deploy/router/Dockerfile

In the same RUN that creates 1010/1011 (after Dockerfile:116 `usermod --password '*' sbgk; \`):

    groupadd --gid 1210 bench; \
    useradd --uid 1210 --gid 1210 --home-dir / --no-create-home --shell /usr/sbin/nologin bench; \
    usermod --password '*' bench; \

No other workshop uid (1201-1206, 1211-1214, 1221-1226) is added: they belong to SI14.

### S2 tests (unit, Linux)

- tests/unit/deploy/test_adv12_keyowner.py
  - `test_the_kernel_declares_the_literal_bench_service_row`: command starts
    `("/usr/bin/setpriv", "--reuid=1210", "--regid=1210")`, has `--clear-groups`, HOME "/",
    `ServiceSpec("bench", ..., supplementary_groups=(1210,))` raises `^bench groups refused$`,
    and an unknown name (`"bench2"`, `"workshop"`) still raises `^service declaration refused$`.
    Mutants killed: no row; a groups list allowed; HOME `/home/bench`.
  - LITERAL COFACTOR (Q11 kind): the last assertion of
    `test_the_kernel_declares_the_literal_sbgk_service_row` ("bench" refused: no uid row until S2)
    is moved into the new test as the positive row; the refusal is kept for `"bench2"`.
- tests/unit/deploy/test_supervisor.py (or the same N3 file, Root's choice; Q-B13):
  `test_workshop_mount_observation_requires_one_rw_si_one_rw_si_out_and_no_sb`, parametrized
  over DATA mountinfo texts fed through a `_ProcCensus` stand-in (missing si, two si, si ro,
  si-out missing, si-out ro option, an extra /data/sb, an octal-escaped `/data/si\040x` that
  must NOT count as /data/si) plus a non-root refusal. Mutants killed: `>= 1` instead of
  `== 1`; dropping the /data/sb clause; dropping the rw option or the statvfs check.
- Same file: `test_workshop_mount_observation_refuses_si_and_si_out_from_one_or_nested_sources`.
  It is parametrized over DATA mountinfo texts where both mounts are rw and on one device
  `259:3`, each case refused (False):
  - same source: both roots `/workshop/data`;
  - si-out containing si: si-out root `/workshop`, si root `/workshop/data`;
  - si containing si-out: si root `/workshop`, si-out root `/workshop/si-out`.

  Controls (True):
  - one device, disjoint roots: si `/workshop/data`, si-out `/si-out` (the S5 layout);
  - one device, sibling roots that share a prefix: si `/si`, si-out `/si-out`;
  - two devices with equal roots: `259:3 /x` and `259:4 /x`.

  Extra refusal: si-out root `/` (the whole device) on si's device.

  Mutants killed:
  - the separation check removed (all three refusals pass);
  - only one containment direction checked (one of the nested cases passes);
  - roots compared with a bare `startswith` (the `/si` and `/si-out` control fails);
  - the device ignored (the two-device control fails);
  - an un-stripped `/` prefix (the root `/` refusal passes).
- tests/unit/deploy/test_entrypoint_static.py or test_safebox_role.py:
  `test_image_declares_the_bench_1210_user_without_home_or_password`: the three Dockerfile lines
  above are present exactly once, `--create-home` is absent for 1210.
- Pin: tests/unit/deploy/test_brain_image.py::test_kernel_source_identity_pin_tracks_final_image_bytes.

---------------------------------------------------------------------------------------------------

## S3. ROLE=workshop leaf (closed role set, entrypoint, --serve-workshop)

### S3.1 deploy/router/entrypoint.sh

1. Line 7: `case $ROLE in vps | brain | sbox | workshop) ;; *) exit 78 ;; esac`
2. A new branch inserted directly after line 7 (BEFORE `if [ "$ROLE" = sbox ]; then`, so the
   existing sbox-branch text split in test_safebox_role.py stays unchanged):

       if [ "$ROLE" = workshop ]; then
           # SI9 ADV-12 bench first start only (IMAGE leaf; SI14 owns every job): no vault key,
           # no FD3, no sshd, no job. The Root supervisor observes, derives and exports.
           if [ -n "${TRADER_VAULT_KEY+x}${TRADER_VAULT_KEY_NEXT+x}" ]; then
               unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT
               echo WORKSHOP_VAULT_KEY_REFUSED >&2
               exit 78
           fi
           env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/ \
               /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py \
               --prepare-role workshop 3<&- || exit 78
           _workshop_pid=
           _workshop_stop() { [ -z "$_workshop_pid" ] || kill -TERM "$_workshop_pid" 2>/dev/null || :; }
           trap _workshop_stop HUP INT TERM QUIT
           env --default-signal=INT,QUIT -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
               LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
               /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py \
               --serve-workshop 3<&- &
           _workshop_pid=$!
           while :; do
               if wait "$_workshop_pid"; then _workshop_rc=0; else _workshop_rc=$?; fi
               kill -0 "$_workshop_pid" 2>/dev/null || break
           done
           trap - HUP INT TERM QUIT
           exit "$_workshop_rc"
       fi

   Backgrounded and waited (F7), exactly the sbox shape without the key heredoc. `echo` is a
   dash builtin; nothing external runs before the refusal.

### S3.2 deploy/router/supervisor_image.py

1. `_role_record` (:3445) and `_prepare_role` (:3539): the closed set becomes
   `{"vps", "brain", "sbox", "workshop"}`. `_prepare_role` does NOT call any mount observation
   for workshop (nothing to observe before the record).
2. `Kernel` protocol (:174-198): add `workshop_mount_observation: Callable[[], bool]`.
3. `main` (:3786-3805): `("--serve-workshop",)` joins the serve words; role mapping
   `"workshop" if words == ("--serve-workshop",)`; `role_lease = _role_live(role)`; then
   `if words == ("--serve-workshop",): return _serve_workshop()`.
4. New functions (beside `_serve_sbox`):

       def _bench_identity(k: Kernel) -> str | None:
           """ROLE=workshop: the literal bench 1210 owner's identity and its Root export.

           None when exported (or identical already), else the fixed HOLD/FROZEN word.
           """
           state = _image_module(LIB / "safebox_state.py", "_trader_sbox_state")
           keyowner = _image_module(ADV12_KEYOWNER, "_trader_adv12_keyowner")
           try:
               keyowner.workshop_first_start(k, state)
           except keyowner.KeyOwnerHold as hold:
               return str(hold.word)
           except (OSError, ValueError, RuntimeError, k.SupervisorError):
               return str(keyowner.HELD_CUSTODY)
           return None


       def _workshop_idle() -> int:
           """No job runtime until SI14: wait for TERM/INT/HUP only; never READY."""
           wanted = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
           signal.pthread_sigmask(signal.SIG_BLOCK, wanted)
           signal.sigwait(wanted)
           return 0


       def _serve_workshop() -> int:
           k = load_kernel()
           try:
               mounted = k.workshop_mount_observation()  # before any effect
           except (OSError, k.SupervisorError):
               mounted = False
           if not mounted:
               sys.stderr.write("WORKSHOP_UNRESTORED_MOUNT\n")
               return 78
           _sbox_program()  # the census-authenticated bootstrap venv the owner probes run
           held = _bench_identity(k)
           if held is not None:
               sys.stderr.write("WORKSHOP_BENCH_" + held + "\n")
               return 78
           sys.stderr.write("WORKSHOP_BENCH_EXPORTED\n")
           return _workshop_idle()

   Unlike sbox (which continues in maintenance when unmounted), the workshop leaf has nothing
   else to serve, so an unmounted start does nothing and exits 78 (Q-B4). The role lease is
   retired by `main`'s existing finally.

### S3.3 deploy/router/adv12_keyowner.py (the leaf logic; no new file, Q-B3)

New literals and words:

    SI_OUT = Path("/data/si-out")
    EXPORT_MODE: Final = 0o444
    EXPORT_PARENT_MODE: Final = 0o755
    HELD_EXPORT_TRANSPORT: Final = "HELD_EXPORT_TRANSPORT_REFUSED"
    HELD_EXPORT_CUSTODY: Final = "HELD_EXPORT_CUSTODY_REFUSED"
    # both added to WORDS; FROZEN_KEY_CHANGED, FROZEN_KEY_MISSING, HELD_LEFTOVER are reused

New public function and helpers:

    def workshop_first_start(k: Any, state: ModuleType) -> str:
        """ROLE=workshop: derive (first start: create once) bench, then export it (S4)."""
        row = owner("bench")
        owned: list[int] = []
        try:
            directory = _export_directory(owned)            # S4 custody; HOLD otherwise
            _leftover(directory, _temporary(row.identity_name))   # ".bench.identity.new"
            exported = _existing_export(directory, row)     # None or the exported key
            try:
                key = ensure_identity(k, state, "bench", generate=exported is None)
            except KeyOwnerHold as hold:
                if exported is not None and hold.word == MISSING_IDENTITY:
                    raise KeyOwnerHold(FROZEN_KEY_MISSING) from None  # F10: never a new key
                raise
            if exported is None:
                _publish_export(state, directory, row, key)
            elif exported != key:
                raise KeyOwnerHold(FROZEN_KEY_CHANGED)      # never replaced
            return key
        except KeyOwnerHold:
            raise
        except FileNotFoundError:
            raise KeyOwnerHold(HELD_EXPORT_TRANSPORT) from None
        except (OSError, ValueError, RuntimeError):
            raise KeyOwnerHold(HELD_CUSTODY) from None
        finally:
            for fd in reversed(owned):
                with suppress(OSError):
                    os.close(fd)

- `_export_directory(owned)`: `_hold_dir(None, SI_OUT.parent, (ROOT_UID, ROOT_UID), 0o755)`
  then `_hold_dir(parent, SI_OUT.name, (ROOT_UID, ROOT_UID), EXPORT_PARENT_MODE)`; any
  KeyOwnerHold here becomes HELD_EXPORT_TRANSPORT. It never chmods, chowns, creates or lists
  si-out. A fresh 0777 mount root HOLDs (Q-B1 default). Only Q-B1 option (a), and only after an
  explicit Root ACK, would add one bounded fchmod of an EMPTY mount root.
- `_existing_export(directory, row)`: no-follow open of `bench.identity`; absent -> None;
  present -> regular, (ROOT_UID, ROOT_UID), mode EXPORT_MODE, nlink 1, 0 < size <= 1024,
  fstat == lstat identity, whole bounded pread, `parse_identity(raw, row)`; any refusal ->
  HELD_EXPORT_CUSTODY (never repaired, chmodded or deleted).
- `_publish_export(state, directory, row, key)`: the `_publish_identity` discipline with the
  export mode: `os.open(".bench.identity.new", O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,
  0o400, dir_fd=directory)`, write all of `encode_identity(row, key)`, fsync, `os.fchmod(fd,
  EXPORT_MODE)` (Root owns it, no CAP_FOWNER), fsync, `state._rename_owned_entry(directory,
  ".bench.identity.new", "bench.identity")` (renameat2 RENAME_NOREPLACE), fsync directory; on
  this call's own failure `_discard` unlinks only the inode it created; FileExistsError ->
  HELD_EXPORT_CUSTODY; then `_existing_export` must return exactly `key`.

Order inside one start (all before any job, none of which exists until SI14):
role LIVE -> `workshop_mount_observation` -> `_sbox_program` census -> si-out custody and its
leftover -> existing export read -> `ensure_identity(bench, generate=<export absent>)` (FD7
derive; first start generates once) -> export publish or byte comparison -> idle.

### S3 tests (unit, Linux DATA, tests/unit/deploy/test_adv12_keyowner.py unless noted)

Projection as today: module uid literals = test uid, `SB`/`SI`/`SI_OUT` = tmp paths, PYTHON =
test Python, real `supervisor._fork_exec` and its FD7 seam, real renameat2.

- `test_workshop_first_start_creates_one_key_and_exports_the_identical_record_root_0444`:
  spawned ["keygen", "derive"], export bytes == /data/si/keys/bench.identity bytes ==
  `encode_identity`, export 0444 nlink 1, renames exactly [(".keys.new","keys"),
  (".bench.new","bench"), (".bench.identity.new","bench.identity"), (".bench.identity.new",
  "bench.identity") in si-out].
- `test_workshop_restart_rederives_and_keeps_the_export_byte_and_inode_identical`: spawned
  ["derive"], export inode/mtime/bytes unchanged, no rename.
- `test_an_export_without_the_private_key_freezes_and_never_generates` (parametrized: keys/bench
  moved away; /data/si/keys absent; /data/si emptied): FROZEN_KEY_MISSING, spawned [], nothing
  created under /data/si, export unchanged. Mutant killed: `generate=True` always (a new key
  would appear).
- `test_a_different_existing_export_freezes_and_is_never_replaced`: FROZEN_KEY_CHANGED, export
  bytes and inode unchanged.
- `test_a_leftover_export_temporary_holds_before_any_probe` (directory, file, dangling symlink):
  HELD_LEFTOVER, spawned [], kept.
- `test_export_custody_anomalies_hold` (parametrized): si-out symlink, si-out 0775, si-out 0777
  (non-empty), si-out foreign uid (DATA fstat), /data group-writable -> HELD_EXPORT_TRANSPORT;
  export symlink, second link, mode 0644, oversize, non-canonical, wrong id/container ->
  HELD_EXPORT_CUSTODY; nothing repaired, nothing written.
- `test_a_missing_si_out_holds_and_creates_nothing`: HELD_EXPORT_TRANSPORT, no key generated
  (the custody check precedes `ensure_identity`).
- `test_the_export_noreplace_race_never_replaces`: an entry appears at bench.identity just
  before the rename: HELD_EXPORT_CUSTODY, the racing bytes kept, own temporary removed.
- `test_an_export_publication_failure_removes_only_its_own_temporary` (refused, replaced,
  vanished) mirroring the identity test.
- `test_the_export_temporary_is_created_exclusively` (O_EXCL).
- `test_the_workshop_never_lists_si_out_or_the_base` (scandir/listdir guard as in the R7 test).
- `test_the_workshop_wiring_answers_one_fixed_word` (supervisor_image `_bench_identity`, routed
  `_image_module`): every keyowner word, OSError/ValueError/RuntimeError/SupervisorError ->
  HELD_CUSTODY; the call is `workshop_first_start(k, state)`.
- tests/unit/deploy/test_adv12_pins.py
  `test_the_workshop_export_is_exactly_what_step_zero_reads`: `workshop_first_start` writes the
  export into the projected si-out, `read_bench_identity` (with `_readonly` stubbed) returns the
  same key, and `publish_pins` publishes it.
- tests/unit/deploy/test_image_supervisor.py (or test_safebox_role.py):
  - `test_workshop_role_is_in_every_closed_role_set_and_nothing_else_is` (record schema,
    prepare, main words);
  - `test_serve_workshop_order_is_mount_census_identity_then_idle` (DATA kernel: unmounted ->
    WORKSHOP_UNRESTORED_MOUNT/78 with census and identity never called; a HOLD word ->
    WORKSHOP_BENCH_<word>/78 and no idle; ready -> WORKSHOP_BENCH_EXPORTED then idle);
  - `test_workshop_idle_returns_0_on_term_without_any_child` (real signal to self).
- tests/unit/deploy/test_safebox_role.py / test_entrypoint_static.py:
  - LITERAL COFACTOR: test_safebox_role.py:93 `"vps | brain | sbox)"` becomes
    `"vps | brain | sbox | workshop)"`;
  - `test_entrypoint_workshop_branch_refuses_a_vault_key_and_keeps_the_shell_parent`: the branch
    has `--prepare-role workshop 3<&-`, `--serve-workshop 3<&- &`, `wait`, no `exec`, no `3<<`,
    no `mkdir`/`chown`, and the key refusal precedes any external command;
  - a dash run of the branch with a synthetic TRADER_VAULT_KEY: exit 78, word on stderr, no
    python started (fake PATH sentinel).

---------------------------------------------------------------------------------------------------

## S4. The si-out export record

| Item | Literal |
|---|---|
| Path | /data/si-out/bench.identity (writer: trader-workshop image Root; reader: trader-sbox Root step 0, F4) |
| Bytes | `encode_identity(owner("bench"), key)`: `{"container":"trader-workshop","format":"trader.adv12-identity.v1","id":"bench","key":"<64 lowerhex>"}` + one LF, 154 bytes, <= 1024; byte-identical to /data/si/keys/bench.identity |
| Owner / mode | root:root (native uid 0 under PA-1) 0444, regular, nlink 1 |
| Parents | /data root:root 0755 (image, Dockerfile:58) and /data/si-out root:root 0755 (mount root, no group/other write; never made so by image code: a fresh 0777 root HOLDs, Q-B1); neither writable or renameable by bench or any coder |
| Mounts | rw in trader-workshop only; ro in trader-sbox (and later trader-vps) |
| Temporary | the one fixed name /data/si-out/.bench.identity.new (O_EXCL, 0400 until written, fchmod 0444 before the rename) |
| Publication | renameat2 RENAME_NOREPLACE, fsync file and directory, post-publication reread equal to the derived key |
| No-replace | an existing export is never replaced, appended, chmodded, chowned or deleted |
| Leftover | any entry at the fixed temporary name HOLDs (HELD_LEFTOVER) and is kept for explicit recovery |
| Freeze | export present and key directory/identity missing -> FROZEN_KEY_MISSING (no generation); export differs from the derive -> FROZEN_KEY_CHANGED; both exit 78 with `WORKSHOP_BENCH_<word>`, all bytes preserved; a re-pin is only the lead's later `trader-ws trust-repin` (SI14, PLAN:906) |
| Before jobs | the export (or its identical existing copy) is complete before `_workshop_idle`; SI14's job admission must require it (PLAN:899: sictl starts no coder until both pins exist) |
| PA-2 | a 65534 owner is not provenance: step 0 HOLDs HELD_BENCH_PA2 (unchanged); the writer never tries to compensate |

---------------------------------------------------------------------------------------------------

## S5. The user's RouterOS act (USER-ONLY; nothing here is run by an assistant)

Preconditions: the image tar built from the merged source that contains S1-S4 (the next
trader-vps image version, imported by the user as usual); trader-sbox's own SI9 kit (V0-V8)
is separate and receives only the extra ro si-out mount line below. Every parameter name must
first be checked with `/console/inspect` on RouterOS 7.25 (PLAN:2106 does the same for sbox);
values in angle brackets are filled in by the kit.

    # 1. Empty mount sources on the NVMe (F8: created root-owned, mode 0777)
    /file/add type=directory name=nvme1/workshop
    /file/add type=directory name=nvme1/workshop/data
    /file/add type=directory name=nvme1/si-out
    # 1b. Q-B1 default (HOLD and report): the image never chmods a mount root. With 0777
    #     roots the first start HOLDs (WORKSHOP_BENCH_HELD_CUSTODY_REFUSED for /data/si,
    #     WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED for /data/si-out). The user-side step
    #     that makes each root root:root 0755 before the first start is Root's to name; it
    #     is not specified here and no assistant runs it.

    # 2. Own bridge and address (PLAN:239/:297); the leaf needs NO network at all
    /interface/bridge/add name=br-workshop
    /ip/address/add address=172.31.3.1/24 interface=br-workshop
    /interface/veth/add name=veth-workshop address=172.31.3.2/24 gateway=172.31.3.1
    /interface/bridge/port/add bridge=br-workshop interface=veth-workshop
    /ip/firewall/filter/add chain=forward in-interface=br-workshop action=drop comment="WORKSHOP leaf: no egress until SI14"
    /ip/firewall/filter/add chain=input in-interface=br-workshop action=drop comment="WORKSHOP leaf: no router input until SI14"
    # (both placed above every accept rule that could match br-workshop; checked with print)

    # 3. Mounts (BR3 form list= src= dst=; mode as E25)
    /container/mounts/add list=workshop src=nvme1/workshop/data dst=/data/si
    /container/mounts/add list=workshop src=nvme1/si-out dst=/data/si-out
    /container/mounts/add list=sbox src=nvme1/si-out dst=/data/si-out mode=ro   # trader-sbox kit

    # 4. Environment: ROLE only; never TRADER_VAULT_KEY in this list
    /container/envs/add list=workshop key=ROLE value=workshop

    # 5. Container (PLAN:2274 values), then start it once
    /container/add name=trader-workshop file=<image tar> interface=veth-workshop \
        root-dir=nvme1/workshop/root-<ver> mountlists=workshop envlists=workshop \
        hostname=trader-workshop start-on-boot=no restart-policy=on-failure \
        restart-interval=30s stop-time=20s memory-high=<1.875 GiB> memory-max=<2.25 GiB> \
        cpu-list=10-13 logging=yes
    /container/start [find where name=trader-workshop]

    # 6. Read-only checks
    /container/print detail where name=trader-workshop
    /log/print where message~"WORKSHOP_"
      # expected once: WORKSHOP_BENCH_EXPORTED; any other WORKSHOP_* word is a HOLD to report
      # (with 0777 mount roots left as created, a HOLD word from step 1b is the expected result)

Order against SI9: the workshop first start (export present) must precede `trader-safebox
init` in trader-sbox, because init step 0 HOLDs MISSING_BENCH without it. No assistant runs
any line above; the kit is handed to the user (Q-B12).

---------------------------------------------------------------------------------------------------

## Files (exact) and gates

Edited (all existing; no new file under this proposal unless Q-B3 chooses one):

- deploy/router/supervisor.py (S2.1) + KERNEL_SHA in deploy/router/supervisor_image.py and
  tests/unit/deploy/test_brain_clock_daemon_relay.py
- deploy/router/supervisor_image.py (S3.2)
- deploy/router/adv12_keyowner.py (S3.3/S4)
- deploy/router/entrypoint.sh (S3.1)
- deploy/router/Dockerfile (S2.2)
- tests: test_adv12_keyowner.py, test_adv12_pins.py, test_image_supervisor.py,
  test_safebox_role.py (cofactor line 93), test_entrypoint_static.py, optionally
  test_supervisor.py
- Not touched: adv12_pins.py, safebox_state.py, health.sh (Q-B7), wrappers.sh, .dockerignore,
  scripts/deploy/build_image_context.py and scripts/container_checks.py (no new image file),
  MANIFEST.toml (no row covers these files), peerauth/fsio/vault.

Local (Windows) checks possible: ruff format/check, mypy, AST hygiene, pin literals. Every new
test needs Linux.

Native selectors (not run):

- x86 Docker legs: `C:/Python314/python.exe -I scripts/linux_gate.py gate --label SI9-BENCH-LEAF`
- router legs (`router-pytest --leg A`, then `--leg B`): tests/unit/deploy/test_adv12_keyowner.py,
  tests/unit/deploy/test_adv12_pins.py, tests/unit/deploy/test_image_supervisor.py,
  tests/unit/deploy/test_safebox_role.py, tests/unit/deploy/test_entrypoint_static.py,
  tests/unit/deploy/test_supervisor.py, tests/unit/deploy/test_image_role_kernel_view.py,
  tests/unit/deploy/test_safebox_init_root.py, tests/unit/deploy/test_brain_image.py::test_kernel_source_identity_pin_tracks_final_image_bytes,
  tests/unit/deploy/test_brain_clock_daemon_relay.py (native root), tests/safebox/gate/test_held_pins.py (parity)
- container controls (image build + trader-test, later; never trader-vps):
  - C-SB-ADV12-4: real Root -> 1210 DERIVE through FD7 with no CAP_DAC_OVERRIDE /
    DAC_READ_SEARCH; 1201-1206/1221-1226 get EACCES on bench.key; the child sees only FD7.
  - C-WS-ADV12-1: fresh ROLE=workshop: one key, one identity, export root 0444; restart keeps
    inodes and spawns no generator.
  - C-WS-ADV12-2: /data/si or /data/si-out not a separate rw mount, both from one source or
    nested sources (one device, one root equal to or containing the other), or /data/sb
    present: WORKSHOP_UNRESTORED_MOUNT, nothing created.
  - C-WS-ADV12-6: fresh RouterOS 0777 mount roots: the fixed HOLD word, exit 78, both roots
    still 0777 and empty afterwards (no image chmod, Q-B1 default).
  - C-WS-ADV12-3: /data/si emptied while the export exists: FROZEN_KEY_MISSING, no new key.
  - C-WS-ADV12-4: trader-sbox step 0 reads the export from the ro mount (PA-1 uid 0, 0444).
  - C-WS-ADV12-5: TRADER_VAULT_KEY in the workshop env: WORKSHOP_VAULT_KEY_REFUSED, exit 78.

---------------------------------------------------------------------------------------------------

## Questions for Root (code and spec do not decide these)

- Q-B1 (mount roots): RouterOS creates both mount sources root-owned 0777 (F8). The keyowner
  requires /data/si exactly 0755 and step 0 requires /data/si-out without group/other write, so
  a fresh start HOLDs (HELD_CUSTODY / HELD_EXPORT_TRANSPORT).
  - DEFAULT (this proposal): HOLD and report. The image never chmods, chowns or repairs a mount
    root. The start answers its fixed word and exits 78, and the assistant reports the
    measured conflict (which root, owner and mode). This follows ACK Q2 "Never repair custody",
    ACK Q4 "HOLD and report the measured conflict; do not chmod existing output trees", and
    the engineering ACK, which does not authorize a RouterOS/container/mount change. The
    user-side step that gives each root root:root 0755 is Root's to name (S5 step 1b).
  - EXPLICIT QUESTION, not adopted without a Root ACK: option (a) would have the workshop Root
    apply the P0 `own_root` rule to each mount root. It would act ONLY when the directory is the
    mount root (st_dev differs from /data), root-owned, EMPTY and exactly 0777: one fchmod to
    0755, nothing else. The P0 `own_root` precedent was under a different authorization, so it
    does not carry over. Does Root ACK (a) for these two empty roots, or keep the HOLD?
  - The same question already applies to /data/sb in the SI9 sbox kit.
- Q-B2 (si-out writer split, F11): a root-only 0755 si-out top level means bench 1210 cannot
  create `/data/si-out/<sib>/` later. Should SI14 get a root-created bench-owned subtree (for
  example /data/si-out/bench 1210 0755, made by the workshop Root before any job) with the SF-1
  readers' paths changed accordingly, or another layout? The leaf needs only the root top level.
- Q-B3 (file): the leaf in adv12_keyowner.py (recommended: no new image file, no
  .dockerignore/context/container_checks rows) or a new deploy/router/adv12_workshop.py?
- Q-B4 (exit vs idle): HOLD exits 78 (restart-policy=on-failure restarts every 30 s, re-running
  only read-only checks and the derive, like SBOX_SBGK_*) and READY idles with no child; or
  idle on HOLD too, or exit 0 on READY (the container then stops)?
- Q-B5: a TRADER_VAULT_KEY present in the workshop env: refuse with exit 78 (recommended) or
  unset and continue?
- Q-B6: bench HOME "/" (like sbgk) now; SI14 may later need a bench home under /data/si.
- Q-B7: health: RouterOS workshop has no healthcheck-cmd (PLAN:2274), but the image's Docker
  HEALTHCHECK runs `--health`, which refuses for a workshop role (Docker shows unhealthy). Add a
  `--health-workshop` dispatch (live role only, one word) or accept it for the leaf?
- Q-B8: confirm the generation guard: the bench key is generated only when both the key
  directory and the si-out export are absent; an existing export with a missing key freezes
  (FROZEN_KEY_MISSING), as the workshop's own stand-in for PLAN:369 "never a new key".
- Q-B9: mount set: refuse only /data/sb (recommended), or also any other private mount
  (/data/state, /data/vault) appearing in the workshop?
- Q-B10: S5 scope: only the two leaf mounts and a full network drop (recommended), or add
  /home (nvme1/workshop/home) and SI14's shared mounts now to avoid a later container change?
- Q-B11: the workshop census is `_sbox_program()` (the venv whose cryptography the probes run);
  is a workshop-specific census owed now? `scripts/linux_si9_root_control.py`
  ROLE_LIBRARY_MODES also lacks safebox_state.py and the adv12 modules (earlier report).
- Q-B12: sequencing: the workshop container and its export before the trader-sbox V-steps'
  `trader-safebox init`; the sbox-side `list=sbox ... dst=/data/si-out mode=ro` line belongs to
  routeros/sbox.rsc (PLAN:2104 already lists si-out). Confirm.
- Q-B13: names to ACK: `workshop_mount_observation`, `workshop_first_start`,
  `HELD_EXPORT_TRANSPORT_REFUSED`, `HELD_EXPORT_CUSTODY_REFUSED`, stderr words
  `WORKSHOP_UNRESTORED_MOUNT`, `WORKSHOP_BENCH_<word>`, `WORKSHOP_BENCH_EXPORTED`,
  `WORKSHOP_VAULT_KEY_REFUSED`, `--serve-workshop`; and where the mount observation test lives.
