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
- New `admin/audit/verification.py` reuses the original Store snapshot and native verified prefix: incremental daily verification at00:30UTC, explicit full verification, one active read, cancellation cleanup and retained completed result. Twelve direct Store cases are built, unrun. It does not install an external anchor or claim scheduler/stdout/mail integration.
- Decision PR274 is merged with exact-head verification. It changes three coordination documents only and supplies no product acceptance. Sync attempts retain the existing shared lock; no lock was broken.

## One remaining-work list

| Contract | Remaining actual work and acceptance |
|---|---|
| FN15 secret sinks | Qualify the repaired proc cases and retained/new sweeps; integrate actual registered-value custody into diagnostic output and scanner into original stdout/JsonLog; prove canaries across original DB/journals, portal JSON/SSE, mail, brain frames, proc, faulthandler and release/image inputs. Prompt refusal already exists on main; do not introduce a second predicate or financial writer. |
| FN16 key lifecycle | Reuse existing permission truth table. Prove actual permission-flip protection and changed-fingerprint entry refusal through existing SafeBox ownership; no Core poll/countdown/key-generation duplicate. |
| FN17 portal/TLS | Original native peer matrix; Host/Origin/CSRF/revoke/exact-CSP and shared inert-text corpus; actual P17 React/build-input security and original SafeBox TLS renewal client. P17 owns frontend/portal leaves; P6/P7 own shared composition. |
| FN18 real isolation | Complete original image seccomp via enosys, service capabilities/dumpable, uid coverage, noexec/proc/socket checks and positive core-under-filter proof. Preserve recorder uid1000 and original image hashes. RouterOS/noexec/image lifecycle steps remain user-only. |
| FN19 supply chain | Reuse original CLI/model locks and canaries; verify actual worker venv freeze/hash-locked installation, required Grok/model pins, knowledge-batch hashes, frontend dependency provenance and immutable package manifest. P8/P17/P6 owners retain their source leases. |
| FN20 external text/authority | Integrate retained card lint into the actual card loader, finish deterministic P1–P5 corpus properties and original BOOK authority-resolution checks. No second grammar, authority or model call. |
| FN21 durable integrity | Qualify new audit helper, compose actual scheduler/manual/full-after-restore/stdout/daily-mail and external-anchor comparison. Preserve incremental daily scope; unchanged Anchor.save is full-scan. Reuse original importer fresh CHECKSUM/zip limits/dataset hash and recorder sealed-day integrity. |
| FN22 network/threat model | Prepare the six-asset control table and user-run hygiene/WAN/throwaway-canary checks, with SafeBox host allowlist and Core port-only egress. Do not operate RouterOS or inspect real env values. |
| V18 closure | Finish retained mutations once, exact-source full x86/native train, this single integrated review, impact-qualified repairs, actual merge/tree association, authorized qualified release/deploy, canonical memory/evidence and owned cleanup. Native start→PAPER order→durable result→restart/recovery must be actual evidence or explicitly reused with unchanged-input proof. |

No distinct external-project allocation was found for P18 in the approved allocation blocks; security qualification of P17's adopted frontend dependencies is retained. No historical diagnostic, static pass, missing runtime surface or UNKNOWN row is phase GREEN.
