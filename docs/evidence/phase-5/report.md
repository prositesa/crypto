# Phase 5: order management and reconciliation — acceptance report

Status: **OPEN**. Current owner: Codex session01a1d35d-362d / win-naji, successor to
Root01a187fc and Claude85437152 on the same source and evidence. HANDOFF is the current
work board. No Phase5 acceptance, runtime readiness or deployment is claimed by a component
pass or merge. Every exit item below remains OPEN until its actual required evidence is joined.

Current source carrier is draft [PR181](https://github.com/prositesa/crypto/pull/181),
`claude/p5-primary-receiver`. QUERY nine-source/three-test delivery is integrated
(manifest `4053ccb5`, source review closed9/open0 `2c7d77aa`). Pure V2 E2/H1 DATA
codec/derive/check is integrated with source review closed2/open0 `d544044a`;
original V1 remains held. Actual V2 same-FULL completion/replay and PROTECT completion
are not delivered. Source `65e6ae90` pre-gate passed0/207 with all2588 metadata and
2587 public raw files held (`9256752c`). Its first V2 MODEL, QUERY DATA and affected
architecture Linux measurement ended RED: 1480passed/8failed/CLEAN (`c34e7052`).
The final V1-on-QUERY negative expected the wrong error family; original H1/Q/STEP/V2
positive assertions succeeded and the original strict InvalidCommit refusal is correct.
The exact-type/message test repair `0c2bfc3b` is source-integrated with complete original
byte inverse and production held. Literal failed1 rerun on b94 passed1/CLEAN
(`c3bcbf10`), retaining original1480PASS8FAIL. The type-only Store/adapter import
cycle repair245c is integrated with runtime bodies held; its actual architecture
qualification and six other architecture causes remain open under Root. No whole
RED gate is upgraded by a bounded pass; passing unchanged evidence is not replayed.

Actual `DIAG-FUNDING-65E-A` ended RED2/0PASS/CLEAN (`17d28d88`). The original
DECISION refused before Writer after a clock snapshot publication, with the financial
graph, executable Clock and controller unchanged. A closed original-controller
publication provenance repair is being implemented; no equality, deadline or strict
write guard is waived. The genuine Stale control reached actual no-FULL/census and a
recollected FULL receipt, then failed collection; its collection cause remains unknown.
Earlier genuine no-op expiry and harness-only first-error passes are retained without
repetition. All earlier RED results and setup repairs remain in the existing evidence.

The actual ten-input native test-container prerequisite completed (`628e1138`, joined
`7addbbae`, handover `284e5571`). The original resolver caller has Root source review
closed (`19c28a51`), exact installed bytes `f3a0f927`, binding `a18c024c` and ACK
`53c6378a`. The ONE original resolver attempt completed with exit0: actual result `223e84a8`,
raw report `3301b7e7`, Root verification `3f691796`. It ran on trader-test, aarch64,
Python3.14.8/glibc2.41; its original child was bounded, reaped, group-empty with EOF.
No files were created/removed or package installed. Actual native plan `e3efd186`
and retained x86 R3 `9b44d6fc` agree on all eight closures/package versions and the
approved AnyIO4.15.1 -> 4.16.0 pin. All47 frozen inputs remain exact. The next step
has completed offline original merge0/verification0 (`8040fada`) and bounded
source-pin integration (`c6fcc224`), preserving the other56 package versions and
ctl/lab/safebox. Bounded draft PR188 at dfa328819 excludes inherited unrelated
source; its current default pre-gate passed0/9/all2487exact. Formal complete9
affected Linux scope PRE-HTTP-ANYIO-DFA-A is RUNNING; actual native HTTP, review,
final carrier and acceptance remain OPEN. Original C186 remains UNKNOWN and must
never be replayed.

Clock5 source is integrated exactly from immutable delivery-r3 pin `028ba59c`:
Memory b0d73, Native06c024, admin8fcae7, Source732de5, primarytest449d47.
Full batch `0bd4ac13` and final narrow independent session review `a79e579f`
close the source findings; actual final Mypy15 passed5 with full input identity
(`764c486a`). Root physical integration proof `3f7a3697` retains every original
failure and records the CRLF diff-envelope preparation repair separately from the
unchanged five candidate files. Only the original controller can publish successor
Clock provenance; DECISION may select the original no-effect Stale without FULL.
Strict writes, horizon, financial/head checks and exact session/close ownership
remain. Source send/aclose retain their actual preawait links; the original read
failure remains primary and custody refusal latches before any later publication.
Source37 current pre-gate passed0/207/all2588metadata+2587publicRAWexact.
Its actual genuine3 run failed collection before any test (`3fda63c8`):
CPython3.14.8 asyncio.current_task is native and has no Python __code__. Root
source-only remedy a021fdd9 preserves native immutable alias identity and full
Python-function witnesses, rejecting other callable kinds; exact inverse/static
pass (`c90d232a`), narrow review/current pre-gate and uncollected3 remain NEXT.
The initial source review applies to the unchanged portions; it is not runtime
acceptance. The earlier genuine collection cause is not claimed cured.
Current c56 run collected and executed41: 38 passed (ENC3new36 plus original
import-contract/encoding failures); genuine3 failed clock setup before the subject
because new retained ReadClient._admit static dispatch passed an extra instance.
Root exact call-only correction f86e851b has byte inverse, actual supplier
descriptor/arity AST proof and static passes (af545f45); current pre-gate and
failed3 rerun remain NEXT. The prior REDs and38 passes are retained, with no whole
gate upgrade or claimed Stale/session acceptance. E2 actual same-FULL QUERY
completion remains in progress; PROTECT and full acceptance remain OPEN.

Evidence remains under `.cache/p6-full-closure/native-execution-prerequisites-20261107/`
`native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/`
`work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/`.
HANDOFF records the exact current owner and next step.

Sources: `docs/ARCHITECTURE.md` AR-P-05 (owner of the exit names), AR-DEMO-02 (the SIM cases),
the Phase 5 plan `.cache/p5-design/PLAN.md` (tasks E0-E19, hardening H1-H5, verifier V,
acceptance of sections 9, 10 and 15, AMENDMENT 5), readme-answers rows "Phase 5 plan and its
defaults (2026-10-15)" (U1-U13 taken with the recommended defaults) and "Tests on the router
itself, never emulated" (2026-10-29).

## 1. Exit checks

The names are registered in `src/trader/config/keys.py` (`PHASE_5_EXIT_NAMES`, then the three
common names) and checked by `tests/unit/config/test_posture_and_phase_gate.py`. They are names
only: the registry holds no key for them, a config row naming one is refused, and only a
`phase_gate` row (`name`, `passed`) can record a result. A result passes only as the boolean
`true`; recording a measurement (0 duplicates, `live_writes_enabled` false, a case count) fails
closed. The first four come verbatim from the AR-P-05 exit cell; the rest are the plan's own
acceptance on top of it and make the gate stricter, never weaker.

| Exit name (`phase.05.exit.<name>`) | Passes when | Source | Status |
|---|---|---|---|
| `duplicate_orders` | 0 duplicate exposure-carrying orders in every campaign, kill test and H1 run | AR-P-05; E19; H1 | OPEN |
| `unprotected_after_recovery` | 0 positions without verified protection after any recovery | AR-P-05; E19; H2 | OPEN |
| `live_writes_enabled` | false: the transport spy on the PRODUCTION wiring (after SI9 the safe-box gate's egress spy) sees zero non-GET requests to any non-loopback origin | AR-P-05; E19; AMENDMENT 5 | OPEN |
| `required_sim_contracts` | every SIM case of AR-DEMO-02 for this phase passes (the BX-PROBE-02, 03, 04, 06, 09, 10, 11, 13 campaigns and the BX-PROBE-16 clock case) | AR-P-05; AR-DEMO-02; E19 | OPEN |
| `categorical_gate_refusals` | 0 categorical safe-box gate refusals in every campaign | AMENDMENT 5, E19 | OPEN |
| `p_file_limits` | P-file 1 (E2) under 3 s and P-file 2 (E11) at or under 3 s at the dev profile, examples never lowered | E2, E11; user 2026-10-28 «اعتمد ٣ ثوانٍ» | OPEN |
| `router_arm64_green` | the arm64 legs of E4, E5, E7-E9 and E16-E19 GREEN on the router (trader-test), never emulated | plan section 3; readme-answers 2026-10-29 | OPEN |
| `container_checks_green` | container checks of E16-E19, C1-C4 with core.sock and tool.sock (H3), C-SB1..C-SB10 GREEN | plan sections 3, 9, 10; AMENDMENT 5 | OPEN |
| `hardening_h1_pass` | H1 duplicate-order adversary done, including through gate.write (spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original), every defect fixed with a regression test, at least 8 new mutations | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h2_pass` | H2 unknown-state recovery adversary (kill -9 loop at 200, power-cut model, lying flush, CP-SBX, CP-PWR, write.status UNKNOWN across a boot-id change) done | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h3_pass` | H3 write-path containment adversary and secret canary done, with the gate adversary (envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding tricks, oversize frames, peer spoofing as vps root with uid 1012, mail.send imitating a safe-box e-mail, timing) | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h4_pass` | H4 reconciliation drift adversary, with sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders: convergence within 3 passes, never flatten on drift | plan section 10; AMENDMENT 5 | OPEN |
| `hardening_h5_pass` | H5 mutation round: every M5-01..M5-94, F-01..F-07, H1-H4 and safe-box gate mutation killed, at least 25 new | plan section 10; AMENDMENT 5 | OPEN |
| `verifier_v_pass` | V: strict gate on x86_64 twice, arm64, container, the thorough exit, the scope scan, report matches code, and the scan "no signer, no vault and no listenKey in any core module; core sends no signed or non-GET request to an exchange host" | plan section 10; AMENDMENT 5 | OPEN |
| `user_acceptance_checks` | the user-run acceptance checks of section 15 (section 6 below) | plan section 15 | OPEN |
| `regression_green` | the authoritative gate GREEN on the final Phase 5 source | AR-P-00 | OPEN |
| `docs_updated` | owner documents and this report match the code | AR-P-00 | OPEN |
| `user_approval` | the user approves closing Phase 5 | AR-P-00 | OPEN |

## 2. Already on `main`

| Delivery | Merge | What it holds |
|---|---|---|
| E0 guardrails | PR #14, `32df6e5ed` (2026-10-25) | execution and reconciliation guardrails |
| E1 vocabulary | PR #15, `2ece3f739` (2026-10-25) | execution types, native venue ports, user events |
| Durable keyless execution foundation | PR #20, `6d57d4ed0` (2026-10-30 05:42 UTC) | E2 L0 machines, dispatch plan and journal model; the pure E3 reconciliation model (`trader_domain.recon_model`); E4 store; E5 `EmergencyJournal`, volatile journal and emergency configuration; E6 FakeBinance (tests only); the keyless E7 write transport; most of E8 (`trade_endpoints`, `trade_face`, the `license` modules); E10 VenueCore and SimExchange; part of E11 (`execution/dispatch.py`, `oms.py`, `rate.py`). Per-task acceptance (a `P5-E<n>` gate GREEN) is **OPEN** for every task in this row |

E0 and E1 carry the acceptance runs recorded for them in HANDOFF; this skeleton does not
re-assess them.

The SafeBox foundation PRs on `main` (#32, #35, #37, #38, #39, #40, Codex branches named `p6-`)
are inputs to SI0-SI5 of AMENDMENT 5. Whether they meet the SI0-SI5 acceptance for Phase 5 is
**OPEN**; this report does not assess it.

### PR #20 verification (actual results)

Merge `6d57d4ed0` has parents `f4043f95f` (main with PR #54) and `937d309f7` (the PR head). Its
tree `75b79d8ffdbc31da3b4d6b5a371aade4847c7a4f` is byte-identical to the PR head tree.

- Authoritative x86_64 gate `PR20-foundation-95e558529` (strict, Python 3.14.8, image
  `trader-linux-test:c4c2f8cdce5c`), on the PR source merged with main at `95e558529`:
  verdict **RED**. Legs A and B each **43381 passed, 1 failed**; the failure was
  `tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8` (ENC-3 in
  `scripts/linux_gate.py`, a line from the router runner PR #50, not PR #20 code). Tools all
  exit 0: ruff, format (1340 files), mypy (1313 files), 32 import contracts kept, locks OK.
  Summary SHA256 `792d1bbe60d2bf79a8eff725fe5e58460810f41c2933ca974c42a321c5a25d49`.
- The ENC-3 line was fixed on main by PR #54 (`f4043f95f`). The merged tree differs from the
  gated tree only by that line and documents. Focused re-runs on the final tree,
  `pr20-final-A` and `pr20-final-B` (`tests/architecture`, `tests/unit/scaffold/test_linux_gate.py`,
  `tests/unit/scaffold/test_linux_gate_router.py`): **1596 passed** in each leg, GREEN.
  SHA256 `0f61d78a6df249297ea8f3b2a987ba4b0919a58b1735fcf9abda41acca821a6c` (A),
  `b69b86dd6c8aaa7e4a75e4b1d3bb55d5957a8ebebdc4922b63070b3cf3ec4edd` (B).
- Native arm64 on the router test container (trader-test, `trader@172.31.0.3`, aarch64,
  Python 3.14.8), `pr20-arm-95e5585`, leg B only, suites `tests/unit/execution`,
  `tests/unit/store`, `tests/unit/recon`, `tests/unit/sim`, `tests/contract/venue`,
  `tests/unit/adapters/binance`: **3002 passed, 0 failed**, GREEN (4577.5 s).
  SHA256 `63ba2a9ad7280cb597232ec805c3d2a890fd9fa8a1b118ba946ea477777b8135`.
- Copies of these summaries: `.cache/claude-85437152/p5-exit/pr20-evidence/` (the originals are
  in the `c85-pr20` worktree's `.cache/linux-gate/<label>/run-0001/`).

What this does **not** prove: no authoritative gate is GREEN on the merged PR #20 tree (the
whole gate was RED, the final tree has focused results only); the router run covered leg B of
six suites, not the arm64 spot list or leg A; nothing above is a Phase 5 exit result.

## 3. Verified GitHub merge state; acceptance remains separate

GitHub was queried on 2026-11-13. The former open-draft table was stale. These actual
merge commits are carriers; they do not fill any OPEN phase-exit cell. Original failures and
subsequent qualification remain in their existing evidence.

| PR | Scope | Actual merge commit |
|---|---|---|
| [#41](https://github.com/prositesa/crypto/pull/41) | E15 PaperVenue | `456167ed3693cd7953ca07e7b49e1a6e062150b8` |
| [#49](https://github.com/prositesa/crypto/pull/49) | SI5 gate transport/server | `58f5bcec0fd67a0c96463b803474e097c99f2a01` |
| [#52](https://github.com/prositesa/crypto/pull/52) | E11 execution foundation | `5edc5b805e2e42c1430a9148a3ed856a99452b2d` |
| [#55](https://github.com/prositesa/crypto/pull/55) | E16 control | `aa7ea411a99a419c410e0008918743d535cb1e36` |
| [#56](https://github.com/prositesa/crypto/pull/56) | SI6 guard/backstops | `ca4eb710ca047ce437ca17350544d9071624d257` |
| [#57](https://github.com/prositesa/crypto/pull/57) | MV17/MV18 trade faces | `19127d2bbc6dfb664bcdcd4dc3c9e57c7234bcff` |
| [#58](https://github.com/prositesa/crypto/pull/58) | E12 protection | `cff7bb7b1ff28c2da94e939f206b846c9941a578` |
| [#59](https://github.com/prositesa/crypto/pull/59) | E8/E9 reads and user stream | `faade573ecb11056788416ff68167606cb8d840e` |
| [#60](https://github.com/prositesa/crypto/pull/60) | E14 tools | `3756aeae8638450ec6583934d90d74951228ec86` |
| [#136](https://github.com/prositesa/crypto/pull/136) | TRAIN7 integration | `9e1b9eaf73d042515e77e7e790831d20edcb0300` |

PR83 (bounded admin reads), PR87 (retained native-risk baseline) and PR181 remain OPEN.
Their unfinished or superseded obligations must be reconciled against the final carrier;
no PR is closed or merged merely because its replacement is proposed.
The actual GitHub state receipt is `expiry-outcome/prewrite-stale-repair-v1/CURRENT_REPORT_PR_STATE.json`.

## 4. Remaining implementation and acceptance

Pure V2 E2/H1 codec/derive/check DATA is integrated as source WIP (manifest `0351238a`). Source statics and bounded integrated source review pass; first model/runtime batch is RED1480PASS8FAIL/CLEAN, with one precise negative-test expectation repair and seven architecture causes open. Original V1 bytes remain held around one insertion. V2 Store/replay source work is now claimed as a disjoint cache-only slice under accepted preflight `0bd1dcb9`; the current model/architecture measurement remains active without a pass. Actual same-FULL producer acceptance and PROTECT checkpoint completion are not delivered; typed unavailable keeps those debts pending. This is not a phase exit result.

Sources and bounded checks now exist for recovery, admin/runtime composition, PAPER intake,
protection and campaigns. The former "Not started" paragraph is historical, not current.
The following acceptance obligations remain OPEN: genuine protected PAPER order and durable
completion/replay; QUERY/V2/debt and nonflat/working recovery; default application wiring and
lifetime management; native HTTP cleanup/dependency adoption; actual SafeBox/image/role
prerequisites; full hardening/mutations/container/phase gates and integrated review; final
verified merges, required release/deployment and user acceptance. Consult current HANDOFF
for exact source owners, blockers and next steps; do not replay passed evidence without a
changed input, failed scope or concrete concern.

### External-component exit evidence

The effective Phase5 plan is `.cache/p5-design/PLAN.md`, SHA256
`d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2`.
Its EXTERNAL-COMPONENTS, HUMMINGBOT, AGENT-ENGINE-REFERENCES and COMPONENT-PHASE-EXIT
amendments allocate three direct P5 reference obligations, plus Cryptofeed's consumed
MV/KR/FV market prerequisite. Root owns final reconciliation and integrated acceptance;
original OMS/Recon/MV/KR/FV source owners retain their contracts.

| Component; frozen upstream and license | Useful completed delivery and disposition | Required remaining acceptance |
|---|---|---|
| CCXT 4.5.92, `4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082`; MIT | Root's 60 product/operation rows. Preserve native OKX `ctVal*ctMult`, exact Decimal and typed UNKNOWN/no-duplicate rules; unified fields, configurable numbers and optional retries do not replace those controls. **REFERENCE_ONLY**; private signer/executor not selected. | Final integrated review and current original consumer/capability/drill/recovery/gate/release evidence. The five recorded debt categories are existing owner work, not five new CCXT features. Evidence [C]. |
| Hummingbot 2.17.0, `9af100d6822da7d2d0291a906c730ef172284ee2`; Apache-2.0 | E11 authored 14 useful source/control comparisons; Root independently reviewed them. ACK/fill separation, durable fill idempotence, late-fill liability, weighted pools and precise contract/fee provenance are retained. Five policy/architecture alternatives rejected; later five-module assessment selected no direct P5 code. **REFERENCE_ONLY**. | Existing native/default/STREAM/QUERY/Clock/ARM/deploy consumer acceptance; no missing feature inferred from zero installed packages. Root reference review is closed for its bounded scope. Evidence [H]. |
| NautilusTrader v1.231.0, `27a8e54e7ac3c57d6cbf8891f0283dfbaee97317`; LGPL-3.0-or-later declarations with retained LGPLv3 text | Claude's 39 comparisons, E11 review and Root final disposition: 30 reference-only, 9 not selected, 0 adopted. Existing client-ID uniqueness, cancel/fill races, late-fill protection and failed-read/absence UNKNOWN controls linked. Timeout/retry-only terminal inference rejected. **REFERENCE_ONLY**. | Actual original native/default/recovery/STREAM/absence/cursor/ARM/gates/release work. The 15 historical possible-gap rows have a current-owner overlay; they are not 15 new defects. Evidence [N]. |
| Cryptofeed 3.0.4, `f3e9096d4606656474f9dce6cf730e6ba7bf680e`; AGPL-3.0-or-later metadata | Existing MV/KR/FV prerequisite: 16 primary files, 20 channel rows and 12 cases consumed for product identity, book sequence/reset/gap, event/receipt time and native units. **REFERENCE_ONLY**; current runtime adoption not selected. | Original consumed market/venue/Clock and same-capture acceptance remains with MV/KR/FV owners. Optional cross-decoder runtime work is unrun and requires separate selection; later BT/replay remains later. Evidence [F]. |

Evidence is retained under `.cache/external-components-20261107/`:

- [C] `current-phase56/ccxt/4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082/NATIVE_PRODUCT_OPERATION_MATRIX.json` (`184bee82`); source checks `19148296` and measured differences `77e6c2aa`.
- [H] `hummingbot-20261108/current-p5/INDEPENDENT_ROOT_REFERENCE_REVIEW.json` (`83b2289b`), report `917ce5e9`, and `reuse-assessment-v1/CONCRETE_REUSE_DISPOSITION.json` (`9a6e29fe`).
- [N] `nautilus-20261108/current-p5/ROOT_FINAL_REFERENCE_DISPOSITION.json` (`f9485c98`), consuming E11 review `70949e60` and current-owner overlay `3bb64fff`.
- [F] `current-phase56/cryptofeed/f3e9096d4606656474f9dce6cf730e6ba7bf680e/PHASE56_CONSUMED_IMPACT.json` (`af85e9bb`).

All four bounded reference deliveries are retained; adopted runtimes: **0**. The three direct
P5 projects and the consumed prerequisite have explicit remaining consumer/acceptance debt;
none is a whole-phase exit pass. Root's final integrated reviewer must join this checklist to
current source and acceptance evidence. Older source anchors retain their historical identities;
this documentation adds no fresh native/test credit. Root licenses and dependency metadata
were frozen for references; no incorporation, transitive/SBOM or Python3.14/ARM compatibility
clearance is claimed. Twelve later allocations and P6 OpenMausBot remain in their owning
phases. Existing qualified comparisons are reused; no install, code copy, source change or
new gate is required merely to repeat this checklist.

## 5. Retained results and known debts

- Historical23c diagnostic is RED2/PASS1/CLEAN (`0e0cfa0c`): only the harness error-preservation control passed. Instance donor restoration was a test setup defect, now source-repaired without changing the production guard. The original receiver failed earlier at the funding-pair conjunction; its prior stale-Writer refusal remains unresolved. Captured original funding predicate diagnosis and corrected failed-only controls are next; no freshness limit changed.

- The emulated arm64 results stay RED as recorded (the ARM56 timeout and the 180 s attempt);
  per readme-answers 2026-10-29 the laptop never runs emulated arm64 again, and every arm64 leg
  of this phase runs on the router.
- Actual container/role/isolation/lifecycle acceptance remains OPEN. The earlier no-root
  setup limitation is historical; current native peer/control evidence must be joined by its
  exact source and actual receipt. It does not prove deployed Root-owned roles.
- The trader-test maintenance envelope is reserved for the separately governed transport.
  An original C186 intent has UNKNOWN interrupted outcome. A later read-only observation
  confirmed the original empty task/data/runner identities (SHA256 `96d525d6a3cb3ca55121dc0e05be3a164ec885823a36e604514bd6a6b371989b`),
  not the missing deployment result. No normal router runner may truncate its held lock;
  resume native gates only after coordinated maintenance release.
- PR #41 review major: full-state persistence grows with history (`paper.py`, `venue.py`);
  tracked debt before long PAPER runs. **OPEN**.
- Unverified facts carried to the GO LIVE package (plan section 17, AR-DEMO-02): proven only
  against documented behaviour, never against the exchange with an order.

## 6. User acceptance checks (plan section 15, after V)

None has run. Each is **OPEN**.

- `ssh deploy@172.31.0.2 status` shows core RUNNING with the recon state.
- The portal shows his real account from the user-data stream (needs U1 and the container key).
- `trader-ctl core recon` shows MATCH against his real account.
- STOP LIVE and Emergency Stop answer and write audit rows (no-ops on a flat account).
- GO LIVE shows the 8 items and answers "locked until all phases pass".
- PAPER orders from the early brain appear in `trader-ctl core orders` (U3 yes); the portal never
  shows a paper balance as his account.
- U13 router measurements, user-run and read-only: clock offset and round trip from inside the
  container, NVMe fsync p99 under `/data/selftest`, time from power restore to RUNNING.

## 7. Governed remaining verification

Run only after the relevant frozen source, dependencies, literal selectors and maintenance
reservation are qualified. Use the existing orchestration and receipts; examples below do
not authorize a concurrent run or bypass a required gate.

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P5-E<n>
C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg A -- <qualified-paths>
C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg B -- <qualified-paths>
C:/Python314/python.exe -I scripts/linux_gate.py router-gate --label P5-V-ROUTER
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P5-V
```

Target-hardware legs run natively in trader-test172.31.0.3; never emulate arm64 on the laptop
and never test in the product container172.31.0.2. Hardening uses existing P5-H<n> labels.
No example above is an executed result or a Phase5 exit pass.
