# SI9 ADV12 key-owner ABI proposal (sbgk1011, bench1210, Root0 pins.json)

Grade: BOUNDED SOURCE PROPOSAL ONLY. Nothing was edited, committed, built, deployed or run on
Docker/router. Not production init, not a key move, not RouterOS/container/mount, not LIVE.

Inputs (read in full):
- ROOT_SI9_ENGINEERING_ACK.json sha256 c49baf5537a39f270475f9dc2daab470e07aa8d9bc1a8003cfa6f14935c604aa (key_provenance)
- ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json sha256 1c5aa56b2e4234788650c644d44fc2ad58590c9443baab58b153dbd6fadbae00 (C5_complete_pins, file_owner, delivery)
- .cache/si-design/PLAN.md sha256 7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d
- docs/spec/readme-answers.md at origin/main 1102b10ca: NO user decision mentions sbgk, bench key, ADV-12 or pins.
- Source: e62ebcc17 (git objects), plus the consumer parser already on claude/p6-si9-init ed9357846
  (peerauth ADV12_PEERS / parse_held_pins / require_init_pins), which the producers must satisfy.

Scope kept: first-start identity producers + Root0 pins publication only. No sbgk service (gk.py is
SI22), no signing service, no approval keys, no PA-2 offer changes, no SI22 policy, no repin.

---------------------------------------------------------------------------------------------------

## 1. Existing primitives (path:line at e62ebcc17 unless noted)

| # | Where | What it is / why it matters |
|---|---|---|
| E1 | src/trader_safebox/gate/peerauth.py:77-84 `_new_key` | `Ed25519PrivateKey.generate()`; returns raw32 private + raw32 public. The only SafeBox raw32 Ed25519 identity generator, bound to the PA-2 offer path. Supplement parser_lease: offers/key generation "must NOT start generating sbgk/bench peer.key as a substitute". |
| E2 | peerauth.py:109-110 `_canonical`, :122-130 `_object` | `json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=True)` with NO trailing LF; `_object` refuses bytes != `_canonical(value)`. pins.json bytes must be exactly this form. |
| E3 | peerauth.py:238-263 `_parse_pins`, :266-276 `_pins_bytes`, :50 `CONTAINER_PEERS`, PINS_MAX_BYTES 16384 | The closed format-1 table `{format:1,pins:{id:{container,key}},seq>=0}`. `CONTAINER_PEERS` has no sbgk/bench. |
| E4 | peerauth.py:310-378 `pin_offers` (final_mode 0o600 at :368) | Writes pins.json through fsio.write_atomic = 0600 + replace. Not the Root0 0400 no-replace publication; must not be reused for ADV12. |
| E5 | peerauth.py:167-169 `_PRIVATE_POLICY` | Existing private Ed25519 identity file form: `peer.key`, KEY_BYTES 32 raw, `final_mode=0o600`. |
| E6 | ed9357846 peerauth.py:64 `ADV12_PEERS`, :72 `INIT_PIN_IDS`, :284 `parse_held_pins`, :295 `require_init_pins` | Consumer: `{"trader-sbox":{"sbgk"},"trader-workshop":{"bench"}}`; both rows required, nonzero, distinct, own container; PA-1 needs no PA-2 rows, PA-2 needs every CONTAINER_PEERS row. |
| E7 | src/trader_safebox/fsio.py:201 `_FINAL_MODES = {0o600, 0o640, 0o644}`, :365 `os.replace` | No 0400, replace semantics, no chown: unusable for 1011 custody or Root0400 no-replace. |
| E8 | deploy/router/safebox_state.py:198-210 `_rename_owned_entry` | `renameat2(..., 1)` = RENAME_NOREPLACE, "Native Linux no-replace publication". |
| E9 | safebox_state.py:213-249 `_publish_directory`, :252-267 `_child_directory` | mkdir temp 0700, held fd, fchown, fsync, NOREPLACE rename, fsync parent. `_child_directory`/`_directory` (:182) require `(st_uid, st_gid) == (uid, uid)`. |
| E10 | safebox_state.py:270-282 `_regular`, :285-297 `_read`, :74 `snapshot` | No-follow open, exact owner/mode, nlink 1, fstat==lstat snapshot; bounded pread with unchanged snapshot. |
| E11 | safebox_state.py:300-348 `_record`, :67-71 `canonical` | Root 0400 O_EXCL temp + NOREPLACE + "import immutable metadata differs" on a different existing record. `canonical` appends "\n" and `_record` takes a Mapping, so it cannot emit pins.json bytes (E2). Header: "IMAGE standalone namespace; no Core or SafeBox package import." |
| E12 | deploy/router/supervisor_image.py:538-551 `_portal_command`, :554-631 `ensure_tls` | Existing image-root first-start key owner: the OWNER uid (portal) generates the key via fixed `/usr/bin/openssl` under `ServiceSpec(owner).command()`, `umask=0o077`, into an owner 0700 temp dir made only if the target is absent, then renamed into place; never logs the key. |
| E13 | supervisor_image.py:2306-2353 `_REGISTRY_PROBE`, :2430-2543 `_installed_registry` (:2443 `k._fork_exec(..., track_pidfd=True)`) | Fixed `-c` probe executed by the census-authenticated /opt/sbox-bootstrap venv under the ServiceSpec uid drop; bounded stdout, 60 s deadline, pidfd retirement. |
| E14 | deploy/router/supervisor.py:122-130 `_UIDS`, :242-316 `ServiceSpec` (`command()` :289, setpriv :301) | `_UIDS` = sshd 0, core, sbox 1010, portal, brain-helper, attestd, runners. No sbgk 1011, no bench 1210. supervisor_image.py:45 `KERNEL_SHA` pins supervisor.py bytes (`load_kernel` :323). |
| E15 | supervisor_image.py:3606-3630 `_serve_sbox` | Mount observation (writes SBOX_UNRESTORED_MOUNT but continues), `_sbox_program()` census (:3528), `os.chown(run, 1010, 1010)` (:3618, CAP_CHOWN assumed), then `k.take_root_key(3)` (:3626). |
| E16 | supervisor_image.py:3360; entrypoint.sh:6-7; Dockerfile:109-110 | Roles closed to `{"vps","brain","sbox"}` / `case $ROLE in vps \| brain \| sbox`; only uid 1010 is created. No ROLE=workshop, no 1011/1210 users. |
| E17 | deploy/router/brain_release.py:57 `_SPKI_PREFIX = 302a300506032b6570032100`, :67 `_PIN_MODE = 0o400`, :713-726 and :796-818 | Root 0400 first-use pin with "SAFEBOX approval key changed" refusal. Pattern precedent only (approval key is NOT ADV12 provenance). |
| E18 | src/trader_safebox/vault/keys.py:225-244 `_new_private`, :360 `KeyManager`; approve/keys.py:15,32 | Vault-held (sbox 1010, tvk1) PKCS8 keys and the approval key. Excluded by the ACK ("Not approval key"). |
| E19 | src/trader_safebox/sbx.py:123 `TRUST_DIR=/data/sb/trust`, :626-629 | Daemon reads pins only `if PEER_AUTH == "key"` (PEER_AUTH is "uid", peerauth.py:37). |
| E20 | PLAN.md :238, :297, :357-359, :367, :369, :483-484, :899, :2099, :2103, :2271-2273, :2441 | uids sbgk 1011 / bench 1210; workshop holds "the bench verdict key"; mount table si-out / si-release / sb-inbox; "the bench key under /data/si/keys at root 0400"; "sbox never creates a vault, sbox.db, pins.json or STATE by itself"; PA-2 keys/pinning; ADV-12: supervisor "pins sbgk's key at sbox's first start and the bench key at the workshop's first start", root 0400, later different key refused + SI freeze; SI9 owns the sbgk pin and the uid table 1010-1013/1201-1226; SI14 owns ROLE=workshop and "the bench key pin"; SI22 owns gk.py. PLAN gives NO sbgk private-key path. |

Consequences: (a) no existing primitive both generates an ADV12 key and is allowed to (E1 forbidden,
E18 excluded); (b) the only no-replace Root0400 writer is safebox_state's (E8-E11), IMAGE-only;
(c) the ensure_tls/registry-probe pair (E12/E13) is the existing shape for "owner uid generates,
image root custodies"; (d) Root may lack CAP_DAC_OVERRIDE / DAC_READ_SEARCH (ACK health: "Actual
Router DAC override/U26/native Root owed; never grant capability just to pass"), so Root0 must never
need to read or traverse 1011-owned private bytes; it relies only on CAP_CHOWN (already used, E15).

---------------------------------------------------------------------------------------------------

## 2. sbgk1011 producer (ROLE=sbox image root, trader-sbox)

Literal owner row (image literal, never caller input): id `sbgk`, container `trader-sbox`,
owner uid/gid 1011/1011.

When: Root0 inside `_serve_sbox` (E15) AFTER `k.sbox_mount_observation()` returned True and
`_sbox_program()` passed, BEFORE `k.take_root_key(3)` (no tvk1 in hand). Not mounted: no filesystem
effect, result UNAVAILABLE_UNMOUNTED (no key is ever created on the per-version root-dir).

Custody (proposal, see Q1/Q2):

| Path | Owner | Mode | Notes |
|---|---|---|---|
| /data/sb | root:root | 0755 | existing expectation (safebox_state.py:808) |
| /data/sb/keys | root:root | 0711 | NEW; published once by NOREPLACE directory publication |
| /data/sb/keys/sbgk | root:1011 | 0750 | owner reads, cannot create/unlink/rename entries (no owner-side regeneration by replacement) |
| /data/sb/keys/sbgk/sbgk.key | 1011:1011 | 0600 | regular, nlink 1, exactly 32 bytes: raw Ed25519 private (E5 form) |
| /data/sb/trust | root:root | 0700 | TRUST_DIR (E19); created by NOREPLACE directory publication if absent |
| /data/sb/trust/sbgk.identity | root:root | 0400 | regular, nlink 1, <= 1024 bytes, immutable (no-replace) |

Generator: Ed25519 via `cryptography` with the same calls as E1 (`Ed25519PrivateKey.generate()`,
`private_bytes_raw()`, `public_bytes(Encoding.Raw, PublicFormat.Raw)`), in a fixed `-c` probe held
in the NEW IMAGE module and executed by `/opt/sbox-bootstrap/venv/bin/python -I -B` as uid 1011
through `k.ServiceSpec("sbgk", ...).command()` + `k._fork_exec(..., track_pidfd=True)` with the
E13 lifetime (60 s deadline, stdout <= 65 bytes, pidfd kill/reap). The probe imports no
trader_safebox module (PA-2 generator authorization untouched). Root0 never holds private bytes.
Alternative generator: fixed `/usr/bin/openssl genpkey -algorithm ED25519` as the owner (E12); see Q12.

First start (only when ALL are absent: /data/sb/keys/sbgk, sbgk.identity, any `sbgk` row in an
existing pins.json, and no leftover temporary per Q5):
1. Hold dirfd K=/data/sb/keys (O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC; fstat == lstat; root:root 0711).
2. `mkdirat(K, ".sbgk-<32 lowerhex>", 0700)`; open no-follow; same (dev, ino) as the mkdir; `fchown(1011, 1011)`; fsync.
3. KEYGEN probe as 1011: opens that directory no-follow, requires its own uid, mode 0700 and no entries; creates `sbgk.key` with O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC 0600; writes 32 bytes; fsync file and directory; prints exactly `<64 lowerhex public>\n`; exit 0.
4. After reap: Root0 `fchown(tmp, 0, 1011)` (CAP_CHOWN), `fchmod(tmp, 0750)` (now owner); entries must be exactly {"sbgk.key"}; lstat `sbgk.key` = regular, 1011:1011, 0600, nlink 1, size 32; stdout must match `^[0-9a-f]{64}\n$` and not be 64 zeros.
5. fsync tmp; `renameat2(K, ".sbgk-x", K, "sbgk", RENAME_NOREPLACE)` (E8); fsync K. EEXIST: refuse, never overwrite.
6. DERIVE probe (below) must equal step 4's key, then write `sbgk.identity` with the E11 discipline at bytes level (O_EXCL temp 0400, write, fsync, NOREPLACE, fsync dir, post snapshot equality).

Every later ROLE=sbox start:
- Check /data/sb/keys/sbgk is root:1011 0750 with entries exactly {"sbgk.key"} and the key file is 1011:1011 0600 nlink 1 size 32 (stat only; Root0 is the directory owner, so no DAC override is needed).
- DERIVE probe as 1011: open `sbgk.key` no-follow/non-blocking, fstat own uid, nlink 1, size 32, read 33 bytes -> exactly 32, `Ed25519PrivateKey.from_private_bytes(raw).public_key()` raw -> prints `<64 lowerhex>\n`. Result D.
- identity present and == D: READY_IDENTITY(D). identity present and != D: FROZEN_KEY_CHANGED.
- identity absent but key dir present (crash after step 5): write identity(D) no-replace, then READY.
- pins.json present and its `sbgk` row != D: FROZEN_KEY_CHANGED.
- key dir absent while identity or a pins `sbgk` row exists: FROZEN_KEY_MISSING; never regenerate.
- any other custody/format anomaly (symlink, nlink != 1, owner/mode/size, extra entry, non-canonical identity): HELD_CUSTODY_REFUSED; never repair, chmod, chown or delete.
- Output to stderr is a fixed word only, never key bytes or native error text.

Published public identity (sbgk.identity), IMAGE canonical form = safebox_state.canonical
(sorted keys, compact, ASCII, allow_nan False, one trailing LF), closed 4 fields:

    {"container":"trader-sbox","format":"trader.adv12-identity.v1","id":"sbgk","key":"<64 lowerhex raw32 Ed25519 public>"}\n

(149 bytes). Reader: Root0 only (root 0700 directory). The key value is exactly the pins.json
`key` value (supplement: "64lowerhex Ed25519 raw32public").

---------------------------------------------------------------------------------------------------

## 3. bench1210 producer (ROLE=workshop image root, trader-workshop)

Same generic producer, second literal row: id `bench`, container `trader-workshop`, owner
uid/gid 1210/1210, K=/data/si/keys (PLAN:367), dir /data/si/keys/bench root:1210 0750,
`bench.key` 1210:1210 0600 32 bytes, identity /data/si/keys/bench.identity root:root 0400 (Q1, Q3:
PLAN:367 says the bench key is "root 0400", which conflicts with a 1210-owned file).
Precondition: /data/si is the workshop's separate private data mount (SF-P), and the producer runs at
the workshop Root's first start before any bench or coder job (PLAN:899).

Publication for trader-sbox Root0: an export copy `<SHARED>/bench.identity`, root:root 0444 in a
root 0755 directory, bytes identical in form to the sbgk record with container
`trader-workshop`, id `bench`, written no-replace, on a mount that is rw for the workshop Root and
ro for trader-sbox. The path and mount are NOT determined by code or spec (Q4).

Blocking facts at e62ebcc17: no ROLE=workshop (E16), no kernel `_UIDS` row for bench (E14), no
trader-workshop container, no cross-container mount; RouterOS/container/mount acts are not
authorized; SI14 owns ROLE=workshop (E20). Proposal: ship the generic producer with the bench literal
row and its tests (source only), no ROLE=workshop wiring and no 1210 user now. Until a genuine
workshop first start publishes it, Root0 reports MISSING_BENCH_IDENTITY and explicit init stays HELD
("missing genuine keys HOLD actual init"). Never a local, fake or sbox-generated bench key (Q6).

---------------------------------------------------------------------------------------------------

## 4. Root0 PinTable publication (/data/sb/trust/pins.json, trader-sbox)

Who/when (recommended, Q7): Root0 in the explicit `--sbox-init` client (supplement C4), as its step 0,
before INIT_BASIS and INIT_INTENT, so `intent.pins_sha256` hashes the exact published bytes and the
held fd becomes descriptor slot 5 (C3/C5 order). If step 0 fails, no intent or basis is written.

Inputs:
1. sbgk: `sbgk.identity` opened as safebox_state `_regular(trust_fd, "sbgk.identity", 0, 0o400, single=True)` + `_read(fd, 1024)`, parsed closed/canonical, id/container literal, AND equal to this start's DERIVE result.
2. bench: `<SHARED>/bench.identity` (Q4): no-follow dirfd and openat, regular, nlink 1, <= 1024 bytes, exact closed canonical record, id `bench`, container `trader-workshop`. Under PA-1 (identical uid maps) also st_uid 0, mode 0444, directory root-owned without group/other write; under PA-2 content checks only (owner reads as 65534).
3. PEER_AUTH "uid": exactly these two rows. PEER_AUTH "key": HOLD (Q9).

Checks: both keys `^[0-9a-f]{64}$`, not all zeros, distinct.

Bytes (E2 canonical, NO trailing LF, = peerauth `_pins_bytes`), example 250 bytes:

    {"format":1,"pins":{"bench":{"container":"trader-workshop","key":"<B>"},"sbgk":{"container":"trader-sbox","key":"<S>"}},"seq":1}

`seq` = 1 recommended (pin_offers convention: empty table 0, first write +1; Q10).

Custody: /data/sb/trust root:root 0700 (created via safebox_state `_publish_directory(mount_fd,
"trust", 0)` if absent); pins.json root:root 0400, nlink 1, <= 16384 bytes, written with the E11
discipline at bytes level: O_EXCL temp 0400 in the same directory, write all, fsync, renameat2
RENAME_NOREPLACE (E8), fsync directory, post-publication snapshot equality.

Existing pins.json: `_regular(trust_fd, "pins.json", 0, 0o400, single=True)` + `_read(fd, 16384)`.
Bytes equal to the expected table: no-op, return the held fd (idempotent). A `sbgk` or `bench` key
differs: FROZEN_KEY_CHANGED. Any other difference: HELD_PINS_DIFFER. Never replace, never append a
row, never bump seq.

Freeze recording: fixed refusal word plus init HOLD only; Root0 cannot write sbox.db, so
PEER_KEY_CHANGED/SI_FREEZE ledger rows and the URGENT e-mail stay with their SI owner (Q8).

Self-consistency: the IMAGE module cannot import trader_safebox at runtime; the tests prove the
produced bytes pass `peerauth.parse_held_pins` and `require_init_pins(peer_auth="uid")` (E6), and
the daemon's init handler re-parses the held descriptor anyway.

---------------------------------------------------------------------------------------------------

## 5. New files (exact paths) and existing files called without editing

NEW (the only files this slice would author):
- N1 `deploy/router/adv12_keyowner.py`: IMAGE standalone (no trader/trader_safebox import). The literal OWNERS table (sbgk, bench), the KEYGEN and DERIVE probe texts, the identity record codec (`trader.adv12-identity.v1`), `ensure_identity(k, owner_id, *, state)` returning one fixed result word plus the key hex, and the fixed refusal words.
- N2 `deploy/router/adv12_pins.py`: IMAGE standalone. `read_identity(...)`, `pins_bytes(sbgk, bench, seq)`, `publish_pins(k, *, state, peer_auth)` returning the held read-only fd and the exact bytes.
- N3 `tests/unit/deploy/test_adv12_keyowner.py`
- N4 `tests/unit/deploy/test_adv12_pins.py`

Existing, called WITHOUT editing:
- deploy/router/safebox_state.py: `canonical`, `snapshot`, `_rename_owned_entry`, `_publish_directory`, `_regular`, `_read`, passed in as the module that supervisor_image already loads with `_image_module` (the `state` parameter), so no second copy of renameat2 code exists.
- deploy/router/supervisor.py through the Kernel object: `ServiceSpec`, `_fork_exec`, `NativeClock`, `sbox_mount_observation`.
- /opt/sbox-bootstrap/venv/bin/python and its hash-locked `cryptography` wheel, after `_sbox_program()`.
- src/trader_safebox/gate/peerauth.py `parse_held_pins`, `require_init_pins`, `_pins_bytes`: tests only.
- Not touched: peerauth offer/pin code, fsio.py, vault/*, approve/*, sbx.py, MANIFEST.toml (IMAGE files have no MANIFEST rows).

Wiring the producers needs edits to EXISTING files. They are not producer files, so each needs your
explicit OK (Q11); without them the producers exist but do not run and init stays HELD:
- W1 deploy/router/supervisor.py `_UIDS` += `"sbgk": 1011` (and HOME "/" like sbox), plus supervisor_image.py `KERNEL_SHA` refresh.
- W2 deploy/router/supervisor_image.py: `_serve_sbox` calls `ensure_identity(k, "sbgk", state=...)` between `_sbox_program()` and `take_root_key(3)`; the `--sbox-init` client calls `publish_pins` before INIT_BASIS/INIT_INTENT.
- W3 deploy/router/Dockerfile: `groupadd --gid 1011 sbgk; useradd --uid 1011 --gid 1011 --home-dir / --no-create-home --shell /usr/sbin/nologin sbgk; usermod --password '*' sbgk` (PLAN:2103 uid table) and `COPY --chmod=0644 adv12_keyowner.py adv12_pins.py /usr/local/lib/trader-vps/`.
- W4 scripts/deploy/build_image_context.py (file list near :61), scripts/container_checks.py (rows like :86 and :114), tests/unit/deploy/test_image_context.py (list near :202).
- No bench wiring (no ROLE=workshop, no 1210 user, no `_UIDS` bench row) unless Q6 says otherwise.

---------------------------------------------------------------------------------------------------

## 6. Tests and native selectors

Unit tests run as the runner uid (1000 on trader-test). The owner uid/gid come from the module literal
table, which tests monkeypatch to the current uid; the fake Kernel `ServiceSpec.command()` returns argv
unchanged. Crypto, renameat2 and no-follow checks are real (Linux legs). Nothing is mocked to "verified".

N3 `tests/unit/deploy/test_adv12_keyowner.py`:
- `test_first_start_generates_one_owner_key_and_publishes_its_derived_identity` (file 0600/32 bytes, dir 0750, identity bytes exact, key equals `from_private_bytes(raw).public_key()`)
- `test_restart_rederives_and_never_runs_the_generator` (KEYGEN spawn count 0; inode/mtime/bytes unchanged)
- `test_identity_without_key_freezes_and_never_regenerates`
- `test_pins_row_without_key_freezes_and_never_regenerates`
- `test_key_rewritten_in_place_freezes`
- `test_crash_after_key_publication_recovers_the_same_identity`
- `test_custody_anomalies_are_held_never_repaired` (parametrized: symlink at keys dir / owner dir / key; nlink 2; wrong uid, gid or mode; size 31 or 33; extra entry; non-canonical, oversize, wrong id or container identity)
- `test_unmounted_private_data_creates_nothing`
- `test_probe_output_and_lifetime_refusals_publish_nothing` (nonzero exit, deadline, non-hex, zero key, 66 bytes, missing LF)
- `test_each_role_produces_only_its_literal_owner` (no caller-chosen id, path or uid)
- `test_module_imports_no_trader_package_and_no_pa2_generator` (AST import check; `peerauth._new_key`/`write_offer` patched to raise)
- `test_leftover_temporary_policy` (per Q5)

N4 `tests/unit/deploy/test_adv12_pins.py`:
- `test_bytes_are_the_existing_format1_table_and_complete_for_init` (`parse_held_pins` + `require_init_pins(peer_auth="uid")`; bytes == `_pins_bytes`)
- `test_publication_is_root0400_single_link_no_replace_and_idempotent`
- `test_different_existing_table_freezes_and_stays_byte_identical`
- `test_missing_or_invalid_identity_holds_and_writes_nothing` (missing bench, zero, equal keys, wrong id/container, missing LF, extra field, oversize, symlink, hardlink, PA-1 wrong owner/mode)
- `test_noreplace_race_never_replaces` (pins.json appears between check and rename: EEXIST, original kept)
- `test_pins_sha256_is_over_the_exact_held_bytes_without_lf`
- `test_key_mode_without_peer_rows_holds` (per Q9)

Mutations: generator runs although the key dir exists; identity written from probe stdout without
DERIVE equality; pins written with os.replace; pins bytes with a trailing LF; zero or duplicate key
accepted; O_NOFOLLOW dropped; a PA-2 offer accepted as an sbgk/bench source.

Parity control that must stay GREEN: `tests/safebox/gate/test_held_pins.py` (ed9357846), in particular
`test_no_offer_ever_generates_an_adv12_key` and `test_the_original_pins_and_offer_parsers_never_accept_adv12_rows`.

Native selectors (not run here):
- x86 Docker legs: `C:/Python314/python.exe -I scripts/linux_gate.py gate --label SI9-ADV12`
- router legs: `scripts/linux_gate.py router-pytest --leg A -- tests/unit/deploy/test_adv12_keyowner.py tests/unit/deploy/test_adv12_pins.py tests/safebox/gate/test_held_pins.py`, then the same with `--leg B`
- affected only if W1-W4 land: tests/unit/deploy/test_image_context.py, test_container_checks.py, test_image_supervisor.py, test_safebox_role.py
- container checks (image build plus trader-test, later): C-SB-ADV12-1 real uid 1011 custody, EACCES for 1010/1012/1013/1000, restart keeps inode and identity; C-SB-ADV12-2 unmounted /data/sb creates nothing; C-SB-ADV12-3 Root without CAP_DAC_OVERRIDE/DAC_READ_SEARCH completes (never grant a capability to pass).

---------------------------------------------------------------------------------------------------

## 7. Questions for Root (code and spec do not determine these)

- Q1 Paths. PLAN has no sbgk private-key path. Accept /data/sb/keys (root 0711) / sbgk (root:1011 0750) / sbgk.key and /data/sb/trust/sbgk.identity (root 0400)? For bench: /data/si/keys/bench/bench.key and /data/si/keys/bench.identity?
- Q2 sbgk private file: st_uid 1011 (literal "owned by sbgk1011"), mode 0600 (E5/E12 precedent) or 0400, raw32 (E1/E5 form) or PKCS8 DER (E18/openssl form)? The owner can rewrite its own file in place; that is detected by the next DERIVE and freezes. Accept, or use root:1011 0440 (owner cannot alter, deviates from "owned by")?
- Q3 bench custody: PLAN:367 says "/data/si/keys at root 0400" (root-owned; how would bench 1210 use it, an inherited fd?) vs the ACK's "bench1210 verdict key". Which?
- Q4 bench cross-container publication: no mount exists. si-out (rw workshop (bench) / ro sbox) lets the bench uid write it; a dedicated root-only mount needs a RouterOS act (not authorized). Which literal path, owner, mode, and the PA-2 handling?
- Q5 A leftover `.sbgk-<hex>` temporary after a crash before publication (never published, so no pin exists): remove it only when it is the exact pattern, exact identity and contains at most {"sbgk.key"}, then regenerate (recommended), or always HOLD?
- Q6 Sequencing: init needs the bench pin, but ROLE=workshop and its container are SI14 (after SI10/SI12/SI13/FN30) and need a RouterOS act. Confirm SI9 production init stays HELD (MISSING_BENCH_IDENTITY) until a genuine workshop first start, and SI9 ships only the source-level bench producer. Or authorize a minimal ROLE=workshop first-start dispatch now?
- Q7 pins.json is written inside the explicit `--sbox-init` client before INIT_INTENT (PLAN:369, recommended) or at an ordinary ROLE=sbox start once both identities exist (PLAN:899 "first start")?
- Q8 Freeze: fixed refusal plus init HOLD only, or also stop the ordinary sbox serve? PEER_KEY_CHANGED/SI_FREEZE ledger rows and the URGENT e-mail need sbox/SI owners (Root0 cannot write sbox.db): deferred to SI22/SI24?
- Q9 PA-2: pins.json is written once (no-replace). If PEER_AUTH becomes "key", must the first table already hold every CONTAINER_PEERS row from offers (HOLD until then), or is that outside SI9 minimal?
- Q10 seq of the first table: 1 (pin_offers convention, recommended) or 0?
- Q11 Wiring W1-W4 in existing files (supervisor.py `_UIDS` + KERNEL_SHA, supervisor_image.py call sites, Dockerfile 1011 user + COPY, image-context rows): authorized under the existing file_owner lease, or keep this slice to N1-N4 only (producer present but not run, init HELD)?
- Q12 Generator: bootstrap-venv `cryptography` probe as 1011 (recommended; same algorithm and raw32 form as E1; E13 precedent) or fixed `/usr/bin/openssl genpkey` as the owner (E12 precedent; PKCS8 DER 48 bytes)?
- Q13 DERIVE at every ROLE=sbox start (one Python child as 1011 per start) or only at init/pins publication?
- Q14 Should an identity record carry a proof-of-possession signature (bench especially)? Recommended no: ADV-12 is image-pinned trust on first use, with distinctness checks and freeze on change.
