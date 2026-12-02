# Phase 18 security hardening

Phase status: OPEN. Owner: Root Codex 01a2376f-1d38 / win-naji.
Source: preserved `claude/p18-lane` bf9069ae6b, ordinarily composed with main.
Decision: P18-RESUME-TEST6-20261202 (PR274, main d0b8f78507).
Native target: test6, shared with P16 after x86 and official capacity admission.
Formal phase prerequisites: none (PHASE-EXIT-DEPENDENCY-ONLY-20261202).

## Evidence and implemented repairs

- Kimi's scanner and Claude's byte/proc/SQLite, diagnostic-log and untrusted-text work are retained. Historical lane x86 A/B each passed3931 on bf9069ae6b; these are scoped historical results, not qualification of this successor. Canonical logs: `.cache/claude-85437152/lanes-20261112/linux-runs/run-p18-{A,B}.txt`.
- Historical native diagnostic B passed3927/failed4. The actual first cause was the fixture interpreter's hashed venv pathname matching ENCODED_SECRET, before its intended assertions. `test_proc_sweep.py` now launches the same interpreter through a short relative symlink, keeps all scanner findings, compiles embedded child code, and adds a hash-bearing-path causal case. The old RED remains preserved in `router-run-p18.txt`; the repair is unrun.
- The separately preserved f880f93 archive scanner is reused with a bounded declared tar skip and cumulative global PAX metadata limit. Synthetic GNU-base256/PAX size2**60 cases and cap-removal controls cannot execute an unbounded skip. New source/tests pass syntax, ruff and formatting; Linux behavior remains unrun.
- P6 released the original diagnostic-install and JsonLog custody-binding hunk plus paired fixtures. The actual NativeVault registered callback now reaches stderr and stdout; three keyless temporary-vault tests and four opt-in existing fixtures are built. The released adjacent retry hunk retains the same original owner/consumed descriptor and binds before every successful state return; repeated refusal/recovery is covered by a new fourth keyless test, unrun.
- New `admin/audit/verification.py` reuses the original Store snapshot and native verified prefix: incremental daily verification at00:30UTC, explicit full verification, one active read, cancellation cleanup and retained completed result. Twelve direct Store cases are built, unrun. It does not install an external anchor or claim scheduler/stdout/mail integration.
- Integrated source review found and repaired ZIP metadata allocation before limits, XZ/zstd decoder budgets, final-file symlink/FIFO races, anchored byte-tree traversal/relative paths, diagnostic I/O locks/error visibility and URI-scheme validation. These are source-reviewed repairs with static checks; they are not Linux/native results.
- The released original JsonLog constructor now applies the generic scanner before its retained transport scrubber and after the native registered mask. Direct stdout tests cover all original canary/venue tables, short registered values, parseable JSON, safe metadata and output errors; behavior UNRUN.
- A typed `CHAIN_ANCHOR` output and CORE-source SafeBox mail template are built with 36 genuine Store/Outbox controls. Only validated public receipt fields reach this output; the ordinary diagnostic sink keeps its hash masking. No authenticated Core mail transport, scheduler or delivery is claimed.
- The original 124-row injection corpus now has bounded direct parser/ToolWatch P1/P2 controls (zero child starts). Actual fake-CLI/all-provider P1/P2, P4 prompt canary coverage and P5 supplier/prompt integration remain OPEN. The separate P17 browser strip candidate has source review/static typecheck only; actual React renderer acceptance remains OPEN.
- P6 released the original `Anchor.save(full=True)` keyword extension: daily callers can select the original incremental verified-prefix path while legacy callers keep full verification. Nine genuine Store controls are built; Linux behavior remains UNRUN. The existing WriterThread startup already performs full chain verification and is reused after restore.
- The worker-only `deps/locks/recorder.lock`, its original manifest subset and read-only environment metadata checker are built from the accepted websockets17.2 pins. Offline lock verification passes; current installed-worker observation and governed deployment remain OPEN. This checker proves metadata closure only, never installed-file integrity.
- Decision PR274 is merged with exact-head verification. It changes three coordination documents only and supplies no product acceptance. Sync attempts retain the existing shared lock; no lock was broken.

## Current source review and static association

The ce50691ee2 integrated independent source review is CLOSED0 high/medium findings for the retained/new scanner, archive/byte/proc/SQLite repairs, diagnostic sink, scoped JsonLog/NativeVault custody wiring, card URL lint and audit helper. It does not accept unimplemented integration, Linux/native tests, the image or the phase. The canonical structured record is `.cache/integration/p18-resume-20261202/integrated-review.json`. The same reviewer accepted the released Anchor/worker delta at a92f848970 with CLOSED0 high/medium findings; the later stdout/typed-anchor/template/corpus delta at e84daf93c0 is also CLOSED0. Linux behavior remains UNRUN.

The exact ce50691ee28e0cd6ce3e836142dab0648f142156 source passed the full official static pre-gate (EXIT0, derived B44/A10); `.cache/integration/p18-resume-20261202/static-current.json` pins its tree, scope and verified log. This follows the preserved975d2bf845 RED5 and repairs only its fwalk cleanup typing, archive-observer SupportsIndex normalization, redundant cast and readonly-property test narrowing. Linux/native acceptance remains UNRUN, with x86 capacity admission pending. The a92f848970 successor pre-gate was RED2: one worker SimplePath typing defect (repaired) and an old adopted-source manifest digest incorrectly treated as a current-file pin. The historical P5 evidence is preserved; the valid-work workflow repair is with P6. The e84daf93c0 pre-gate likewise retains the historical-pin blocker and found two intentional-invalid-fixture arg-type annotations; a scoped test-only annotation repairs them without changing inputs or behavior. No old RED is relabelled.

## One remaining-work list

| Contract | Remaining actual work and acceptance |
|---|---|
| FN15 secret sinks | Qualify the repaired proc cases and retained/new sweeps; qualify the installed native diagnostic custody and original stdout scanner wiring; prove canaries across original DB/journals, portal JSON/SSE, mail, brain frames, proc, faulthandler and release/image inputs. Prompt refusal already exists on main; do not introduce a second predicate or financial writer. |
| FN16 key lifecycle | Reuse existing permission truth table. Prove actual permission-flip protection and changed-fingerprint entry refusal through existing SafeBox ownership; no Core poll/countdown/key-generation duplicate. |
| FN17 portal/TLS | Original native peer matrix; Host/Origin/CSRF/revoke/exact-CSP and shared inert-text corpus; actual P17 React/build-input security and original SafeBox TLS renewal client. P17 owns frontend/portal leaves; P6/P7 own shared composition. |
| FN18 real isolation | Complete original image seccomp via enosys, service capabilities/dumpable, uid coverage, noexec/proc/socket checks and positive core-under-filter proof. Preserve recorder uid1000 and original image hashes. RouterOS/noexec/image lifecycle steps remain user-only. |
| FN19 supply chain | Reuse original CLI/model locks and canaries; qualify the new worker lock/metadata checker and observe the actual hash-locked worker venv through its data owner; retain required Grok/model pins, knowledge-batch hashes, frontend dependency provenance and immutable package manifest. P8/P17/P6 owners retain their source leases. |
| FN20 external text/authority | Integrate retained card lint into the actual card loader, finish deterministic P1–P5 corpus properties and original BOOK authority-resolution checks. No second grammar, authority or model call. |
| FN21 durable integrity | Qualify new audit helper, compose actual scheduler/manual/daily-mail transport and external-anchor installation/comparison; qualify the typed stdout/template controls and full-after-restore source association. Preserve incremental daily scope; the released `Anchor.save(full=False)` uses the original verified prefix; its default remains full. Reuse the original full Store-startup verification after restore with exact-source evidence. Reuse original importer fresh CHECKSUM/zip limits/dataset hash and recorder sealed-day integrity. |
| FN22 network/threat model | Six-asset table, reference-existence test and guarded user-only hygiene kit are built. Actual 7.25 syntax/rule inventory, ordered SafeBox host/Core port egress and WAN/throwaway-canary observations remain OPEN; do not operate RouterOS or inspect real env values. |
| V18 closure | Finish retained mutations once, exact-source full x86/native train, this single integrated review, impact-qualified repairs, actual merge/tree association, authorized qualified release/deploy, canonical memory/evidence and owned cleanup. Native start→PAPER order→durable result→restart/recovery must be actual evidence or explicitly reused with unchanged-input proof. |

No distinct external-project allocation was found for P18 in the approved allocation blocks; security qualification of P17's adopted frontend dependencies is retained. No historical diagnostic, static pass, missing runtime surface or UNKNOWN row is phase GREEN.

## Six real assets

These references identify the covering controls; their presence does not pass them.

| Asset | Covering check | Remaining evidence |
|---|---|---|
| Exchange keys and vault | `tests/security/test_secret_sinks.py::test_every_fn15_canary_is_found_once_and_fully_redacted` | Actual registered custody across all sinks and native isolation OPEN. |
| Money and positions | `tests/security/test_no_withdraw_path.py::test_a_financial_escape_path_is_refused_in_source_and_in_egress_logs` | Preserve original P5 order/risk/protection and unchanged-input association. |
| Portal control | `tests/safebox/approve/test_page.py::test_a_post_without_or_with_a_wrong_csrf_token_is_refused` | SafeBox page control exists; actual full P17 frontend/Core attack surface OPEN. |
| Durable data | `tests/unit/store/test_e4_audit.py::test_anchor_detects_a_swapped_database_history_and_writes_no_receipt` | Scheduler/full-after-restore and off-box anchor composition OPEN. |
| AI provider accounts | `tests/safebox/attestd/test_spawn_profile.py::test_environment_credentials_and_parent_injection_names_are_refused` | Retain native UID/socket/profile/canary and accepted installed-source evidence. |
| Router administration | `deploy/router/routeros/hygiene.rsc` / FN22-ROUTER | user-only evidence OPEN: actual syntax, ordered egress/WAN and throwaway canary observations. |

The user-only kit has a batch-import refusal. Changing firewall/VPN/backup/canary blocks need the actual router syntax and ordered rule inventory; no generic replacement or raw credential-bearing export is supplied. The [RouterOS 7.25 inspect schema](https://manual.mikrotik.com/docs/7.25/cli-reference/console/inspect/) and [encrypted-backup documentation](https://manual.mikrotik.com/docs/getting-started/configuration-management/backup/) support preparation only, not execution acceptance.
