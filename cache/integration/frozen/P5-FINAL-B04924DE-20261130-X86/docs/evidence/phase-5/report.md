# Phase 5: execution, durable PAPER and recovery

Status: **OPEN**. Owner: Root Codex01a20925 / win-naji; PR216.
This report records verified components and the remaining final acceptance.
It replaces the obsolete progress narrative; earlier reports remain in Git history.

## Implemented path

The default service starts PAPER, creates one original PRIMARY intent, obtains the
existing risk reservation and executes through the same owned execution interfaces.
The original order, fills, money, protection and audit are committed durably.
Physical restart recovers the same files and original order identity through QUERY;
a possible earlier send never becomes permission to submit a replacement order.

Native execution retains its original Source/Store/Writer lifetimes across awaits.
A terminal order state is distinguished from completion of its producer's durable
QUERY/FULL work. Cancellation joins that original owner under the existing deadline.
Public market and funding facts retain their original freshness and lineage checks.
PAPER has local execution evidence; LIVE retains its independent real account checks.

The implementation remains under `src/trader/execution`, `src/trader/risk`,
`src/trader/store/repos` and `src/trader/sys/service`; PAPER uses the existing
`src/trader/adapters/paper` engine. No second financial ledger or live executor
was adopted from an external framework.

## Retained protection repair

Source checkpoint: `466e708cbec6d515b75c516a52e05a327ce11c9e`.
The complete original initial protection operation took **17.181013392 seconds**
on test3, including both FULL checkpoints and original producer retirement.
The bounded calibration used a single isolated PAPER setting of90 seconds;
its pass is calibration evidence, not acceptance of the previous10-second default.
There were28 actual load samples on16 CPUs, host load1 between0.63 and2.19.
Twice the completed work, rounded upward5 seconds, selects **35000 ms**.
Market/funding freshness, order TTL, UTC checks, financial limits and FULL remain.
The independent6-second SYSTEM operations completed within their original bound.

The real old10/new35 cold-start control first refused at
`PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED`: the all-settings fingerprint also
changed the policy and seed identifiers. Compatibility accepts only that precise
absent-row/default-version transition with every other setting, version and seed
origin unchanged. The original complete financial comparison still applies and
returns the stored policy without rewriting financial history.

Approved orders retain the interval in their original durable plan, including an
old resting order filled after upgrade. First-fill times and original deadlines
are preserved; the new default never retrospectively extends an old order.

Integrated source review: CLOSED0, no open findings, on all12 joined file pins.
Review: `.cache/p5-closure-20261123/review/phase5-protection-verify-default-r1-integrated-source-review.json`.
Linux AFTER controls: **42 passed,0 failed**,199.13 seconds, source466e708c.
They include real SENT/OUTCOME SIGKILL recovery, the old-default upgrade, nonflat
recovery, fill protection and strict rejection of other financial/config changes.
Receipt: `DIAG-P5-PROTECT-UPGRADE-466E70-XB-R1`; owned freeze removed.
Actual35 native critical packet: **16 passed,2 failed** on source466e708c,
including nonflat recovery and the old-default upgrade;108 load samples had no
errors. A bounded passive packet then passed CP4 OUTCOME and measured the remaining
quality refusal: guard facts age10.989716013s exceeded their unchanged10s bound.
The fixture now includes production MARKET before its positive decision.
The three original controls passed on Linux62d6. Native quality/invalidate passed;
probe alone reached APPROVED then returned Stale at commit. Linux reproduced the
same failure: original GLOBAL_NO_TRADE with61/61 breadth feeds stale while its
fixture had paused DATA. Resuming after that synthetic pause then consumed the real canary clear hold: the
original account/guard aged62.686669680s beyond10s and the intent expired. Probe now
keeps production MARKET and the existing per-collect quote/funding/depth producers
live throughout; only its synthetic quiet preparation is skipped. No timestamp,
real age limit, clock/CAS or FULL oracle changed. Original probe passed on Linux
and test3 at82c317 (native49.86s,12 load samples/errors0), without a temporary observer.
Quality/invalidate retain their native2 passes at62d6; their specialized ASTs are
exactly held by the probe-only repair. These are focused components, not whole
acceptance or relabelling of the original RED job. CP4 success
is retained; its earlier intermittent market refusal is not falsely called repaired.
An error-only traceback witness preserves that future original predicate.

## Current integration result

Current checked head: `251b83e890849f62934a2b4a573a501c7e55ff34`;
product source tree: `b0841f74c0fd95d028bb2899ec49f6c498122791`.
Official affected-scope qualification passed **86 tests on x86**. The same eight
paths on test3 completed **84 passed,1 failed,1 error** in3517.91 seconds.
Both frozen sources stayed clean and unchanged; the official workflow archived
their logs and removed their owned frozen worktrees. The native load observer
recorded350 samples with0 errors from before qualification through its return.

The remaining failure class is resource retirement: an unclosed TCP transport
was collected at the setup of the noop-expiry test, and an unclosed loopback
socket was collected during the quality case. Their allocation and original
owner are **UNKNOWN**; an equal file descriptor does not establish identity.
The reports name no functional assertion failure, but a hook warning can mask
an earlier exception, so the quality body's success is not inferred.
The original rollback, probe, observed-reception, QUERY and Store cases passed.
Receipt: `QUAL-P5-FINALFIX-251B-NATIVE-B-R1`; x86 counterpart:
`QUAL-P5-FINALFIX-251B-XB-B-R1`. These are focused results, not phase acceptance.

One evidence-linked remaining list is in
`exit-evidence.json` → `current_closure_result.next`: measure the original
contiguous prefix's transport birth and physical retirement, repair only the
proven cause and verify its affected scope; then the one final train, exact-head
review association, ordinary merge and closure publication. Existing GREEN
components and unchanged mutation evidence are retained.

## Retained dependency repair

The carrier now adopts13 exact files from approved PR188 head
`8119dbe877d38fed758b2d083db196b6a8bbb43e`: AnyIO4.15.1 becomes4.16.0 with the
already approved pure-wheel hash. The other56 package versions/hashes, standalone
SafeBox lock, product source tree and Tool5e remain unchanged. The existing
native resolution, release-age records and real peer-EOF controls are reused;
their earlier results do not qualify this new composition.

The native prefix identified allocation10901 in the original debt testcase:
its owning loop generation40 closed with that stream still present, without an
observed close or physical retirement. The next noop setup finalized the same
transport. Across the run there were2381 allocations and2380 physical retirements;
observer errors/overflow were0. The precise original HTTP request is not inferred.
AnyIO4.16 includes the upstream connected-stream cancellation cleanup for the
source gap present in4.15.1. Existing caller-cancellation and deadline guards stay.

Two other failures in this diagnostic are separate: the committed-settings case
refused its initial Phase3 match, and rollback's initial preparation exhausted its
original90-second wait with shown MD-52 breadth failure. Both passed the earlier
uninstrumented native qualification. Their raw initial predicates require narrow
measurement on the dependency composition; no new budget or fabricated health
has been introduced. Current checks and the required final train remain OPEN.

## Accepted scope decisions

The51-item SIMPLIFY-P5-CLOSURE-20261127 amendment is authoritative.
There is no separate evidence-join campaign or second final verification.
COIN-M/dated settings scenarios, duplicate golden journal/reorder material,
the3-second property target and standalone speed rows were explicitly removed.
Real safety, known mutations and original financial/order invariants remain.

PAPER price-gap catch-up moves to Phase13. Affected results carry a durable
INCOMPLETE flag; lab and learning must exclude them from training, promotion and
counted results. Recovery does not invent trading that occurred while offline.

The LIVE case of complete PRIMARY loss after fill but before stop installation
moves to Phase6 SI9 as a mandatory UI/backend GO LIVE blocker. Its approved fix
must automatically protect, reconstruct ownership from the bot account's real
exchange history and manage the position under normal risk limits. New entries
remain blocked until coherence is restored; no manual-prefix ownership shortcut
was approved.

Installed-image C3/C4 checks, the private-stream join and U13 router measurements
belong to Phase6, with installed checks before any key entry. Their owner and
acceptance conditions remain explicit; Phase5 claims none of their completion.

Deployment is approved OptionB: merge plus required native GREEN closes Phase5;
Core installs once with the Phase6 image. Phase5 performs no production reimage,
production tests, LIVE activation, credential entry or RouterOS change.

Codex owns the approved post-PR216 risk-limit and one-writer dead-code changes
under P6-ALL-TO-CODEX-20261129.
Those later changes are neither reverted nor silently implemented here.
USDT/USDC-margined crypto perpetuals are the approved product scope; COIN-M
checks remain refusing. Unused products do not become new Phase5 features.

## Exit rows

The machine-readable authority is `exit-evidence.json`, with exactly18 exit rows.
The rows below remain formally OPEN until the final train and publication finish.
No component count or source review alone sets phase acceptance.

| Exit key | Retained proof and final obligation |
|---|---|
| duplicate_orders | Original identities/UNKNOWN/no-duplicate controls; final suite. |
| unprotected_after_recovery | Owned fill/cover/FULL/cold recovery; actual35 native and final suite. |
| live_writes_enabled | PAPER no-real-send contract; LIVE remains development locked. |
| required_sim_contracts | Existing same-engine SIM/PAPER contracts; final suite. |
| categorical_gate_refusals | Original conformance/classifier/no-retry controls; final suite. |
| p_file_limits | All property laws/examples retained;3-second target removed by decision. |
| router_arm64_green | One final fullB plus encoding/file-I/O A subset on test3. |
| container_checks_green | P5 real-UID/tool/Core evidence retained; installed checks belong to P6. |
| hardening_h1_pass | Original hardening/financial cases and approved mutations. |
| hardening_h2_pass | Original real-child kill/recovery evidence and final scope. |
| hardening_h3_pass | Existing keyed/OS/egress evidence; retain original G06 limits. |
| hardening_h4_pass | Measured D1-D7 repairs and their unchanged controls. |
| hardening_h5_pass | Known mutations plus approved current coverage for50 undefined roles. |
| verifier_v_pass | The same single final whole workflow, not a second campaign. |
| user_acceptance_checks | Default E2E/STOP/status/recon and GO LIVE lock evidence. |
| regression_green | The same final exact-source whole x86/native train. |
| docs_updated | Final report, result ledger, HANDOFF and canonical memory. |
| user_approval | Existing delegated approval, recorded only after actual acceptance. |

Historical undefined mutant roles stay UNKNOWN historically; the user's per-role
current-contract approval does not invent old mutation results. All defined
mutations, current killing controls and the40 new H1/H2/H4 controls remain.
Unchanged GREEN is reused unless a relevant input, failure or concrete doubt changes.

## External components

The17-project allocation remains in readme-answers. Phase5 owns three reference
obligations; future-phase obligations are preserved in their allocated phases.
There are **0 external runtime code adoptions** in this Phase5 delivery.
The consumed Cryptofeed market-data comparison is a prerequisite, not a new engine.

| Project | Disposition and concrete bounded delivery |
|---|---|
| CCXT | REFERENCE_ONLY: pinned native capability/identity/precision/error/UNKNOWN matrix; no copied private signer or transport. |
| Hummingbot | REFERENCE_ONLY: completed lifecycle/fill/cancel/reconciliation and connector comparisons, with native control conclusions. |
| NautilusTrader | REFERENCE_ONLY: completed event/order-state/differential reference disposition; no Rust or second live engine. |
| Cryptofeed prerequisite | REFERENCE_ONLY: consumed feed/book/gap/resync impact comparison; existing native data ownership retained. |

Pinned licenses and useful comparison evidence are in the existing canonical
`phase-exit-audit-20261126/root-component-evidence.json` and its linked artifacts.
CCXT MIT, Hummingbot Apache-2.0 and NautilusTrader LGPL scope were assessed before
any incorporation; reference-only does not imply code copying or redistribution.
The CCXT5/Nautilus15 pre-LIVE readiness debts remain with their actual later owners.
There is no claim that all17 projects were installed or their later phases closed.

## Final acceptance and publication

The current required final train is **PENDING** behind the resource-retirement
cause above. The earlier b670 whole x86 was GREEN, but its native train remained
RED with11 unique failures. Those historical results and the earlier0e56 train
stay distinct; none qualifies a different source. Current main
`1cf091f8f5727b22d369a8af1c2dacef51e29e1a` is included in the checked carrier.
After the measured resource repair, fetch current main and freeze the exact
clean composition; no final head or expected collection count is assigned yet.
Retain one GREEN full pre-gate, then run one whole x86 gate and the native A subset
plus three serial B shards on test3, each below6 hours. The shared qualifier owns
collection identity, receipts, exact-source join, byte-verified archive and cleanup.
No test3 slot is yielded between final shards. Other phases keep their own targets.

Merge only after required whole/native GREEN and the integrated final review,
using ordinary merge with exact-head matching. Verify the merged source tree.
Record the actual pure `evaluate_phase_exit(5, results)`18-boolean verdict only
when every row has its required evidence; it writes no runtime database or LIVE grant.
Then publish the final source/result association, delegated closure approval,
OptionB release, HANDOFF answer/lease releases and canonical memory; sync.
Source remains OPEN until those acts finish. Production history and test3 ownership
are preserved; only verified owned temporary work is removed.

Carried obligations remain explicit: PR41 persistence growth and section17
UNVERIFIED facts; the existing CCXT5/Nautilus15 before-LIVE debts with their
actual later owners; and the approved SI9/P6, PAPER replay/P13 and U13/P20 or
GO LIVE transfers. These are carried debts, not new Phase5 blocking features
or claims of completion. P5 keeps durable INCOMPLETE/exclusion, actual money,
FULL, ownership, protection, isolation and deadline guards. Core installs once
with the Phase6 image under approved OptionB; no production-data writes.
All other PRs stay OPEN by the user decision; containment/successor evidence
is retained without automatic closing. PR216 ordinary merge remains authorized.
