# P7 handoff to the shared runtime owner

Owner: P7 Codex01a20b62; recipient: P6 Codex01a20b61, 2026-11-24.
Status: **six files released; current shared integration and actual acceptance OPEN**.
P6 acknowledged the request and retains Root/release/image/native55 ownership.
This document does not transfer that lease or adopt the old cached proposal.

The approved P7-S3 design uses the existing privileged operation owner and its
bounded child lifecycle. The cached `install-invocation` proposal's terminal
`UNKNOWN_HELD` latch and broad restart hold must not be imported wholesale.
No new installation authority, general command transport or second ledger is needed.

## Current adoption, 2026-11-24

P6 requested six P7 files for the current shared-runtime join. P7 released their
exact bytes from `5473b3f73be0ce62546a682ea7746266244cd49c` and freezes those
source/hunk bytes while P6 integrates. The existing eight shared IMAGE/importer
paths remain P6-owned. The four measured overlapping files must preserve both
current schema/physical protections and the P7 intake; no old-base overwrite is
authorized. The canonical manifest is
`continuation-20261124/p6-adoption-release.json`, SHA256
`93f0b6911d67518dace5bc7b4d304c32030c1383141fabcfb67fbbd0e8966d72`.

Static Git comparison at immutable P6 VERSION
`2bef18ef11b2427c3e8e84553a976cd298f12029` confirms the installer, its two direct
test files, builder and verifier are byte-identical to the released source.
`tests/unit/deploy/test_release_tool_cli.py` is adapted for actual native facts,
RELEASES DATA and the declared Root-port handoff; its current SHA256 is
`8e7838d9925a10d374258c4dd4ccf0f09a8eb706f8c6f46546e1078a87a81ff4`. All original tests are
retained. The comparison receipt is `p6-adoption-comparison-2bef.json`, SHA256
`93423e665bcf45d44e8e909c197254cb769279fed22130d853f00aa841392835`.
This is an input comparison, not execution or qualification of the joined source.
The original5473 GREEN evidence retains its exact source/input scope.

P6 acknowledged the adoption on main and requested no further P7 source write.
Bounded independent inspection of the P7-facing joined Root operation is complete:
zero new concrete production defects, all11 source pins match, and actual child
ownership, deadline, native UID/birth, EOF/reap and installed-result handling remain.
Canonical `shared-join-review-2bef18ef11.json` SHA256
`16fcd1d36218d255e330930708d1ff8dbc10c3fb4bf4d218868bea6d200b79a5`
and its Markdown companion SHA256
`59ba141638747143a79337b44c48d3b3e5230505a8e86f8f7b3486b0a8bd6d19`
record this inspection; no duplicate review or new gate is requested.

The official native selector/runner adoption remains the existing P5/P6 dependency:
tracked `linux_gate.py` and `linux_si9_root_control.py` at2bef do not yet dispatch
`cli-installed`. P6 owns the new closed helper; the existing two runner files remain
with Root/P5. Normal uid1000 pytest does not supply privileged native55 evidence.

The user's later dedicated-target decision assigns new P7 native jobs to
`--target test2` / `trader-test2`; P5 uses test3 and P6 uses test. Existing global
max2 native jobs, measured load, actual target locks and P5 first-ready PAPER
priority remain. Historical P7 test2 receipts keep their actual recorded target;
no past receipt is relabeled and no active frozen run is moved.

## Concrete inputs delivered

- The12 hunk set applies cleanly in isolated candidate
  `5473b3f73be0ce62546a682ea7746266244cd49c`; exact patch/target hashes are in the
  hunk index and canonical `applied-source-proof.json`. The production S1/S2
  delta has independent source review0 and x86 affected B2168/A350 GREEN.
- All4 new causal source mutants were killed on x86, with intended test IDs,
  source identity and byte-verified archives. Native affected qualification is
  separate from native55 and actual role/runtime acceptance.
- All5 required pure wheels are staged in canonical
  `.cache/p7-claude-provider/continuation-20261124/native-payloads/`.
  `native-payloads.json` binds exact names/sizes/SHA256 to unchanged
  `requirements-dev.lock` SHA256
  `33182bebdb2df06c289e6d806a95e1340d0b76b96901b54ff1b6f7ae449cfa46`.
  They were retrieved from official PyPI using isolated pip and required hashes;
  no payload was installed or executed. The same five bytes are now also staged
  at the current helper's fixed `continuation-20261117/native-control/wheels/`
  input path, after confirming it was absent. Exclusive copies preserve all
  originals; `native55-fixed-wheel-placement.json` SHA256
  `d3c50cdc4b62f6d88422e8c777fe637585cb43dc5d9e4da1a62047767c1c7bb3`
  records exact hashes and owned placement. Courier adoption stays with P5/P6.
- `native55-source-refresh.json` compares all11 cached proposal inputs with
  candidate5473. Eight are unchanged; only the installer, intake producer and
  installer test file hashes changed. Its SHA256 is
  `1a416f6c84285766d05a9f594d03f04ee35629d24bc88bfdf53ad100f6535b0d`.
  The21 native helper ASTs/native55 remain unchanged; a whole-file pin still
  needs the actual new bytes. This comparison grants no runner authority.

## Required producer/consumer behavior

| Boundary | Existing observation and required integration |
|---|---|
| Deploy intake | The P7 `trader_release` hunk records a bounded closed Claude bundle as DATA, with `ROOT_INSTALL_PENDING`. Deploy UID1003 cannot assert installed truth or become Root. The receipt is advisory; a pending DATA file is not an authenticated install request. |
| Explicit privileged request | The original release/control owner must invoke the original brain Root supervisor through its authenticated role transport. Use fixed approved provider/version/path selection and existing request validation. Do not add a file watcher, arbitrary command/path, deploy-UID elevation, implicit startup install or retry based on intake presence. |
| Operation/process lifetime | Reuse the actual operation/child owner, cancellation, reaper/EOF/timeout handling and existing supervisor lifecycle (`InstallationOwner`, `_InstallationRun`, `_fork_exec` in the current shared source). Bind actual child ownership and prevent duplicate concurrent execution. P6 determines exact signatures on its coherent current source; old-base fragments are not interfaces. |
| Installation | The original `install_from_intake` validates external bytes once against IMAGE approval, then the root-owned installer performs the existing no-follow/UID/mode/lock/no-replace/fsync/tree checks. Reconcile physical installed truth after interrupted completion; never promote a partial/unknown tree. Preserve owned cleanup and rollback, without a permanent new terminal latch for the whole service. |
| Activation | The real Claude consumer pins `/data/bin/claude_cli/2.1.292/bin/claude`; it does not consume an unused `current` link. The currently empty decider tree pin must come from actual approved installed-tree measurement and original release admission. The offline candidate digest does not supply that measurement. |
| Native55 | Reconcile the official closed Root-control runner, actual source/IMAGE pins, validated payload placement and bounded cleanup. Existing normal `test/test2/test3` pytest routing does not implement the missing P7 Root control. Cached source review or staged wheels are insufficient execution evidence. |
| Account/canary | Once the actual image/UID/no-tools/portal path is ready, prepare the one official portal sign-in session at P7/P8 acceptance. Preserve credential isolation, budgets, classified status and the actual first canary; no early sign-in or provider request is implied by this handoff. |

Actual default composition, S01–S26/security/mutations, B12 role/container checks,
restart/recovery and rollback remain required. The original5/6 acceptance order,
full phase gates, integrated final review, verified exact-head merge/release/deploy
and user-only RouterOS/account/LIVE acts are unchanged. An unmet row stays explicit
in HANDOFF and the phase report.
