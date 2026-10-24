"""Prepare only a cached report/claims draft from existing pinned evidence."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).parent
REPORT = ROOT / '.claude/worktrees/codex-phase4-integration/docs/evidence/phase-4/report.md'
FINAL = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-FINAL'
BASE = ROOT / '.cache/continuation-20261024'
HEAD = 'dddaf3b50576d68acd9c160b73c90c92e42835b2'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


original = REPORT.read_bytes()
limits = original[original.index(b'## Limit label and shipped values'):original.index(b'## Ceiling authority and bounded proof')]
h5 = original[original.index(b'## Phase 5 handoff'):original.index(b'Evidence index:')]
manifest = load(FINAL / 'manifest.json')
assert manifest['head'] == HEAD and len(manifest['files']) == 1278
assert sha(FINAL / 'manifest.json') == '3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783'
assert sha(REPORT) == manifest['files']['docs/evidence/phase-4/report.md']
public_path = BASE / 'r12-public-smoke-lifetime/runs/P4-R12-PUBLIC-FINAL/actual/result.json'
public = load(public_path)
assert sha(public_path) == 'cce277ac3450b09331bb7832049bfb7cb7a84e72a70e95effe229b332a30d78a'
assert public['actual_cli_exit'] == 1 and public['whole_run_cumulative_weight'] == 56
assert public['native_cli_seconds_rounded'] == 147.2 and public['raw_is_ASCII'] is True
assert public['source_head'] == HEAD and public['all_source_files_unchanged'] is True
batch_dir = BASE / 'final-integrated-batch-review/dddaf3b505'
dispositions = load(batch_dir / 'original1031-disposition-review.json')
assert dispositions['counts']['original_obligations'] == 1031
assert dispositions['counts']['unresolved_original_rows'] == 0
assert dispositions['counts']['total_unique_accepted_payloads'] == 1005
qualified_path = BASE / 'h4-execution/acceptance/source-bound-obligations-final-dddaf3.json'
qualified = load(qualified_path)
assert sha(qualified_path) == '968210460cda630545b8da3ebe99558e6c8d44138792239c536734fb09898ad3'
assert qualified['source_bound_mutation_obligations_closed'] is True
assert qualified['H4_gate_green'] is False and qualified['phase_acceptance'] is False

prefix = '''# Phase 4 report: risk engine and public diagnostics

2026-10-24 final delivery draft: frozen source `dddaf3b50576d68acd9c160b73c90c92e42835b2`,
1278 files, manifest `3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783`.
**Phase 4 remains OPEN at this draft checkpoint.** The final same-tree gate pair, thorough
statistics and formal acceptance publication are pending; no pending result is treated as GREEN.

## What is implemented

Pure kernels cover limits, inputs, statistics, portfolio loss, sizing, leverage, liquidity,
state, reservations and independent approval verification. Venue and aggregate state stay
separate; reductions retain their own path. `RiskEngine` supplies `evaluate`, `recheck`,
`dry_run` and minimum-size feasibility with serialized book admission and audited publication.
Its memory-backed risk-store composition does not prohibit existing durable virtual accounts.

KR12 adds typed Kraken collateral/FX facts and venue-scoped USD conversion. USDT haircut
quantities do not borrow FX factors. Stale FX tightens entry headroom; loss trips use the last
fresh price or par. Reference flow uses adverse valuation; trip NAV units use last-price
valuation, so stored trip-ledger R−E can change. Activation grants no state slot or trading
authority; missing accounts stay estimated, held faults stay held, and mail is an injected port.

`ctl risk check` composes the native public hub, virtual account, owned sources and R11 engine
over one repository/clock bundle, then calls `dry_run`, creating no executable approval or
reservation. Static books validate before genesis. Listing retries stay within the original
deadline/shared budget and publication fences. Missing corrected time remains a not-run
failure; a supported native invalidation now refreshes time through the native probe.
The read-only lifetime meter preserves quotas and counts uncertain sends, subtracting each
proved-never-sent refund once even after the rolling window expires.

'''
middle = '''## Ceiling authority and bounded proof

Core uses the minimum working limit, guard step and published ceiling, with independent
verification and the existing 2% fence, 3000 ms facts age and 2000 ms authority margin.
Guard dependency controls passed **174 native cases**. Actual literal INDEP02 omitted both
HUMAN checks, emitted quantity 15 and was caught by unchanged FakeGuard; baseline/restoration
passed. Preview facts remain **"OFFLINE (dry run)"**, conferring no LIVE authority.

The accepted **first1005** table preserves original snapshots and raw unsuccessful trials.
The final source review reconciles **1031 original obligations**: 1015 causally covered,
14 documented equivalences and two approved supersessions. Required M0-8 spellings and alias
links reduce to 984 distinct task-fault payloads; 20 new own faults and actual INDEP02 yield
1005 unique complete payloads. Equivalences, supersessions and rechecks add no kill credit.
All four CTX faults have actual accepted evidence; old hold prose is retained as history.
The lead accepted this final-source obligation closure in receipt `96821046...`;
its H4 gate/full-acceptance and whole-phase flags remain false pending final exit evidence.

KR12 passed **84 focused Linux cases**; all **14 original KR12 mutations** reached their
named causal assertions with exact restoration. R12's historical 299-case union and its
7-failure/2-pass public-boundary baseline remain saved; the boundary repair passed 13 native
cases. The final supported-clock invalidation controls passed **2 cases**; the lifetime
meter passed **16** (8 new, 8 affected). Earlier unsupported-clock failures remain recorded.
ARM64 passed **1102 cases on A70**; reuse is explicitly bound to unchanged financial/guard
sources and the reviewed clock/meter delta, not relabelled as a fresh final-tree execution.

## Run commands and actual public result

Run from the project root; public diagnostics require no API key:

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk limits
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-V1-FINAL
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-V2-FINAL
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P4-V-ARM
C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics tests/unit/risk/test_risk_math_properties.py tests/unit/risk/test_engine_limit_properties.py tests/unit/risk/test_engine_gate_properties.py
```

`check` accepts PAPER/SIMULATION and optional `--book`, `--limits`, `--equity`, `--wait-s`;
LIVE is refused. Exits remain 0 approved/clipped, 1 rejection, 3 only unverifiable inputs,
2 usage and 4 not run. Actual `limits` exited 0. Earlier exit-4 runs, including A70's 119.4 s
run with weight UNKNOWN, remain unchanged; no exit was remapped.

The final unwrapped public run produced the native **REJECTED verdict, exit 1**, ASCII output
in **147.2 s**, with actual whole-run lifetime charged weight **56**, sampled after resource
teardown. The plan's below-40 engineering expectation was **not met**; this does not introduce
a new mandatory product threshold or alter quota, timeout, freshness or financial limits.
The native verdict includes stale-intent, calculation, liquidity and mapping refusals;
it is not an approval or a claim of production readiness.

Three production observations remain missing: rolling 24h quote volume, last trade price,
and an independent predicted/last-settled funding pair. The same run recorded four optional
read TIMEOUTs: `risk_listing`, `schedule`, `klines`, `depth`. Positive fixtures supply no
evidence that those missing production facts were obtained.

## Remaining formal exit evidence

At this checkpoint, `P4-V1-FINAL`, `P4-V2-FINAL` and the final thorough run have no adopted
terminal result in this report. V requires two authoritative gates on one coherent frozen
tree and actual statistics for **40 current properties** (22 math, 12 limits, 6 gates),
10,000 passing examples each. Earlier thorough/ARM evidence keeps its original source labels.
The combined final source/evidence review has no source issues or unresolved original
mutation rows; its formal batch close, current report and phase-exit publication await the
required gate/statistics outcomes, including INV-02/05/06/17 and GUARD-FENCE evidence.

The existing phase-exit API consumes five boolean results: `invariants_green`, `property_cases`,
`regression_green`, `docs_updated`, `user_approval`. Numeric 10000 is not a valid replacement
for `property_cases=true`; detailed statistics belong in its evidence envelope. Existing
recorded user authorization supports verified publication/merge and does not replace missing
gate evidence. The pure API writes no runtime database or LIVE unlock.

'''
tail = '''Evidence index: `.cache/continuation-20261024/phase4-report-proposal/final-delivery-claims.json`.
One combined final batch closes delivery after the actual exit evidence is complete;
the cancelled per-slice review blocking is not reintroduced. No future safe-box publisher,
router deployment, LIVE runtime or Phase 5 acceptance is claimed.
'''
draft = prefix.encode() + limits + middle.encode() + h5 + tail.encode()
out = HERE / 'final-delivery-draft.md'
if out.exists():
    history = HERE / 'history/pre-source-bound-closure'
    history.mkdir(parents=True, exist_ok=True)
    old_copy = history / out.name
    if not old_copy.exists():
        old_copy.write_bytes(out.read_bytes())
    previous_claims = HERE / 'final-delivery-claims.json'
    old_claims = history / previous_claims.name
    if previous_claims.exists() and not old_claims.exists():
        old_claims.write_bytes(previous_claims.read_bytes())
out.write_bytes(draft)
assert limits in draft and h5 in draft
assert sha(REPORT) == manifest['files']['docs/evidence/phase-4/report.md']

evidence_paths = {
    'final_manifest': FINAL / 'manifest.json',
    'public_actual': public_path,
    'clock2': BASE / 'r12-clock-repair/final-verification.json',
    'meter16': BASE / 'r12-lifetime-weight-proposal/final/native-verification.json',
    'first1005': BASE / 'h4-execution/acceptance/first1005.json',
    'source_bound_obligation_closure': qualified_path,
    'original1031_review': batch_dir / 'original1031-disposition-review.json',
    'final_batch_snapshot': batch_dir / 'batch-review-snapshot.json',
    'final_runtime_binding': batch_dir / 'runtime-evidence-review.json',
    'phase_exit_api': batch_dir / 'phase-exit-workflow.json',
    'guard174': BASE / 'linux-archives/P4-GUARD-REPAIRED-V2/source/.cache/linux-gate/P4-GUARD-REPAIRED-NATIVE/run-0001/summary.json',
    'kr12_native84': BASE / 'linux-archives/KR12-FOCUSED-0691ca070/source/.cache/linux-gate/KR12-FOCUSED-NATIVE/run-0001/summary.json',
    'arm_a70_host': BASE / 'linux-archives/P4-INTEGRATED-A70/arm64-P4-V-ARM-result.json',
    'arm_a70_native': BASE / 'linux-archives/P4-INTEGRATED-A70/source/.cache/linux-gate/P4-V-ARM/run-0001/summary.json',
    'kr12_14_runtime_review': BASE / 'h4-execution/packs/kr12-14-0691/mv14-runtime-review.json',
    'defaults': FINAL / 'source/config/settings/defaults.export.toml',
}
acceptance = load(evidence_paths['first1005'])
assert acceptance['total_accepted'] == 1005
indep = [r for r in acceptance['kill_table'] if 'INDEP02' in r['id']]
assert len(indep) == 1
claims = {
    'status': 'CACHE_ONLY_FINAL_DELIVERY_DRAFT_PHASE_OPEN_NO_ACCEPTANCE_WRITE',
    'checkpoint_utc': datetime.now(timezone.utc).isoformat(),
    'source_head': HEAD, 'manifest_sha256': sha(FINAL / 'manifest.json'),
    'source_files': 1278, 'existing_report_sha256': sha(REPORT),
    'draft_sha256': sha(out), 'word_count': len(draft.decode().split()),
    'limits_label_table_full_section_byte_exact': True,
    'limits_section_sha256': hashlib.sha256(limits).hexdigest(),
    'H5_handoff_full_section_byte_exact': True,
    'H5_section_sha256': hashlib.sha256(h5).hexdigest(),
    'no_tracked_source_docs_or_git_writes': True, 'tests_network_project_imports': 0,
    'evidence': {k: {'path': str(p.relative_to(ROOT)), 'sha256': sha(p)} for k, p in evidence_paths.items()},
    'verified_bounded_claims': {
        'guard_native': 174, 'literal_INDEP02_actual': indep,
        'kr12_native': 84, 'kr12_original_mutations': 14,
        'first1005_unique_complete_payloads': 1005,
        'original_dispositions': dispositions['counts'],
        'root_source_bound_obligations': {
            'closed': True, 'receipt_sha256': sha(qualified_path),
            'H4_gate_green': False, 'H4_full_acceptance': False, 'phase_acceptance': False,
            'new_executions': 0, 'new_credit': 0,
        },
        'clock_native': 2, 'meter_native': 16,
        'ARM': {'passed': 1102, 'source': 'a70bb5ec662869300df12c7ccb26ac5d44cfc024',
                'final_applicability': 'Bounded unchanged financial/guard source and reviewed reversible quota/clock delta reasoning; never fresh FINAL execution.'},
        'public': {'exit': 1, 'verdict': 'REJECTED', 'ASCII': True, 'seconds': 147.2,
                   'whole_run_lifetime_weight': 56, 'sampled_after_resource_teardown': True,
                   'below40_engineering_expectation_met': False,
                   'below40_is_new_mandatory_product_requirement': False,
                   'missing_production_observations': ['rolling24h_quote_volume', 'last_trade_price', 'independent_predicted_last_settled_funding_pair'],
                   'optional_TIMEOUTs': ['risk_listing', 'schedule', 'klines', 'depth'],
                   'positive_production_facts_or_live_acceptance': False},
    },
    'pending_at_root_draft_checkpoint_not_polled': {
        'P4-V1-FINAL': {'tool_session': 74198, 'terminal_result': None},
        'P4-V2-FINAL': {'tool_session': 88293, 'terminal_result': None},
        'thorough40': {'tool_session': 23033, 'terminal_result': None,
                       'required_passing_examples_each': 10000,
                       'property_counts': {'math': 22, 'limits': 12, 'gates': 6}},
        'root_H4_gate_full_acceptance': None,
        'combined_final_batch_formal_close': None,
        'formal_phase_exit_verdict': None,
    },
    'phase_exit_results_DRAFT_NOT_EVALUABLE': dict.fromkeys([
        'invariants_green', 'property_cases', 'regression_green', 'docs_updated', 'user_approval']),
    'phase_acceptance': False,
    'update_rules': [
        'Root fills terminal evidence only after actual raw results and source pins are verified.',
        'Do not rewrite bounded first1005 or prior RED/INFRA labels; publish a separate final-source acceptance.',
        'Use boolean evidence results and separate numeric property statistics; never fabricate a DB writer or LIVE unlock.',
        'Retain 56 and its below40 engineering expectation miss without inventing a new product ceiling.',
        'Preserve exact limit label/table and H5 handoff bytes when adopting the tracked report.',
        'Existing human authorization is already recorded; no routine permission question or per-slice review stall is introduced.',
    ],
    'helper_sha256': sha(Path(__file__)),
}
claims_out = HERE / 'final-delivery-claims.json'
claims_out.write_text(json.dumps(claims, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': claims['status'], 'report_sha256': sha(out),
                  'claims_sha256': sha(claims_out), 'words': claims['word_count'],
                  'limits_byte_exact': True, 'H5_byte_exact': True}))
