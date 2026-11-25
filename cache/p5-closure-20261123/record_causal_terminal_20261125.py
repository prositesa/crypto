from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = '4ff9fc5ac752897dc728f46b0b43a99a589c9bab'
H = 'd62a92644cfe9334328df94a4fc113c4ca1370a4'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('causal_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('causal_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
records = {}
for suffix in ('NEW4', 'B', 'NB'):
    label = 'DIAG-P5-CAUSE-d62a92-' + suffix
    area = A / 'writer-cost-baseline' / label
    receipt = json.loads((C / '.cache/integration/receipts' / (label + '.json')).read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area / 'cleanup.json').read_text())['removed']
    archive = json.loads((area / 'archive.json').read_text())
    summary = json.loads((area / 'terminal-summary.json').read_text())
    report = summary['steps']['pytest-B']
    records[suffix] = {'label':label, 'exit':receipt['exit'], 'archive_sha256':archive['sha256'], 'outcomes':report['report']['outcomes'], 'failures':report['report']['failures'], 'runner_seconds':report['seconds'], 'owned_frozen_removed':True}
    if suffix != 'NEW4':
        measured = json.loads((area / 'after-measured.json').read_text())
        records[suffix].update(async_spans=measured['protection_prelude']['async_spans'], finite_cpu_profiles=measured['finite_cpu_profiles'])
rows = json.loads((A / 'writer-cost-baseline/DIAG-P5-CAUSE-d62a92-NEW4/complete-primary-cause.json').read_text())
ends = [row for row in rows if row['reason'] == 'original_scenario_exit']
assert len(ends) == 4
for row in ends:
    assert not row['refusal_observation_overflow']
    assert any(item['function'] == 'ExecEngine._preconditions' and item['risk_code'] == 'NTC.STALE_MARKET_DATA' for item in row['captured_refusal_returns'])
load = json.loads((A / 'native-load-observations/DIAG-P5-CAUSE-d62a92-NB/terminal.json').read_text())
assert load['samples'] == 24 and load['observed_terminal_receipt']
area = A / 'causal-observer-terminal-20261125'
area.mkdir(exist_ok=False)
startup = {'failed_monitor_starts':2, 'error':'FileNotFoundError', 'missing':'original receipts before run dispatch', 'tool_chunks':['c5d8dc','106475'], 'tests_not_started_at_failed_launch':True, 'fix':'checked_configure_prepare --monitor-after-receipt verifies actual source-bound receipt and stdout before starting monitor', 'checked_guard_sha256':hashlib.sha256((R / '.cache/p5-closure-20261123/checked_configure_prepare.py').read_bytes()).hexdigest(), 'guarded_monitor_sessions':[72699,52410], 'guarded_monitor_terminal_exit':0, 'test_replayed':False}
(area / 'results.json').write_text(json.dumps({'head':H,'records':records,'original_primary_reports':rows,'native_load':load,'monitor_start_refusals':startup,'all_terminal_archived_owned_cleanup':True,'phase_acceptance':False,'performance':'INCLUSIVE_NONADDITIVE; OBSERVER_OVERHEAD_NOT_ISOLATED; NO_CAUSAL_SPEEDUP_OR_NATIVE_COST_ATTRIBUTION'},indent=2)+'\n')
message = (
    'Current d62a9264 test observers/product b2dcca, full static delta GREEN2B/Aempty/ac631596, sourceC0 80f43f99. '
    'All three changed diagnostics TERMINAL RED, archived, owned frozen/native runs cleaned; no live Root runtime jobs. '
    'NEW4 RED4/eebbf78d: actual preconditions977 then submit688 refuse STALE; judged quality already global NO_TRADE +symbol DISCONNECTED/gate_openFalse/STALENTC. '
    'Judged-report asof ages .044-.794s are below limits but upstream quote ages/cause remain UNKNOWN; H5 is not the captured first refusal route. '
    'Two diagnostic RuntimeErrors per case preserved; no cap/overflow; actual captured facts are bounded, not universal completeness. '
    'X86 RED1/33.79s pytest/36.2s runner/archive db7d622e, physical deadline at begin_stage after instrumented commit4.075674+origin2.790059s. '
    'Retained CPU profile COMPLETE:6 observed-capture checks/encode_transition6 (.930s inclusiveCPU x86); origin COMPLETE1 with PaperRisk.from_bytes19 (.736s inclusive)/origin_bindings19. '
    'JOURNAL_WRITER profiler AssertionError BOTH -> UNKNOWN, no costs inferred. Native RED1/127.77s pytest/132.1s runner/archive9e70a7d5; instrumented retained CPU8.067s, commit27.222s then completion/lifetime/cancellation errors; origin UNREACHED. '
    '24 actual load samples; observer overhead NOT_ISOLATED, no product speedup/regression attribution or cache authority inferred. '
    'ROOT named next: SOURCE-QUALITY-FIRST-REFUSAL-20261125 SourceReuse CACHE actual qualityproducer/fixture lifecycle repair; RETAINED-PURE-REPEAT-20261125 Core CACHE eliminate proven repeated pure work via existing job scopes with real FULL/parent/currentness/read budgets held. '
    'No new profiler framework, guessed TTL, restamp, protection lift, or author source/runtime permission. '
    'Two monitor launches initially refused missing receipts before any tests; automatic receipt-before-monitor guard added, guarded reruns terminal0; no tests replayed. '
    'All18/original broader B/A/fullLinux/native/hardening/mutations/final review/verified merge/release/deploy OPEN.'
)
for file, prefixes in (
    ('docs/HANDOFF.md', ('- **Current P5 source:**', '| Phase5 full closure |', '| P5-FILL-PROTECTION-20261124 |', '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |', '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |')),
    ('docs/evidence/phase-5/report.md', ('Current checkpoint (2026-11-24):',)),
):
    path = R / file
    lines = path.read_text().splitlines(keepends=True)
    for prefix in prefixes:
        index, = [i for i,line in enumerate(lines) if line.startswith(prefix)]
        lines[index] = prefix + (' Root Codex01a20925 / NAJI | ' + message + ' |\n' if prefix.startswith('|') else ' ' + message + '\n')
    path.write_text(''.join(lines),newline='\n')
path = R / 'docs/spec/mistakes-ledger.md'
path.write_text(path.read_text() + '\n\n### 2026-11-25 — Start diagnostic monitors only after the original run receipt exists\n\nRoot launched two copied monitors before dispatching their actual runs; both refused FileNotFoundError for absent receipts and no test had started. Preserve those failures. The existing checked orchestration tool now has --monitor-after-receipt: it reads the real config/receipt, verifies exact head and diagnostic scope and original stdout existence before invoking the monitor. After dispatch the guarded monitor processes both terminated0 against original terminal receipts. This extends the existing dependency-order guard; no receipt was fabricated and no test was replayed.\n',newline='\n')
c.pipeline(R, 'docs: record actual causal facts and receipt-first monitor guard', ['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R,'rev-parse','HEAD')
path = A / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_causal_observer_terminal={'head':H,'results':str(area / 'results.json'),'all_terminal_archived_owned_cleanup':True,'source_first_refusal':'PRECONDITIONS_ALREADY_NO_TRADE_DISCONNECTED_STALE','retained_repeat_count':6,'writer_profile':'UNKNOWN_ASSERTIONERROR','native_origin':'UNREACHED','observer_overhead':'NOT_ISOLATED'},updated_utc=datetime.now(timezone.utc).isoformat(),next='SourceReuse qualityproducer/fixture lifecycle CACHE repair and Core retained pure-repeat existing-scope CACHE repair; Root source ACK/static/actual review/changed original diagnostics next. All18/full acceptance OPEN.')
value['p5_causal_observer_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},receipts={key:{name:row[name] for name in ('label','exit','archive_sha256','outcomes','owned_frozen_removed')} for key,row in records.items()})
value['p5_next_code_proposals']={'source_owner':'Root','quality_first_refusal':'p5_system_source_reuse CACHE_ONLY','retained_pure_repeat':'p5_waveb_core CACHE_ONLY','new_profiler_framework':False,'source_or_runtime_permission':False}
path.write_text(json.dumps(value,indent=2)+'\n')
(C / '.cache/p5-closure-20261123/record_causal_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'source':H,'all_terminal':True,'live_runtime_jobs':0,'phase_acceptance':False}))
