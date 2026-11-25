from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = 'f54e4e7238cd9b77b745e67ba526cf9a7acfe60f'
H = '92fe26c4712fddadec53fa39c6fccc98709b3ce5'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('model_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('model_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
records = {}
for suffix in ('NEW4', 'B', 'NB'):
    label = 'DIAG-P5-MODEL-92fe26-' + suffix
    area = A / 'writer-cost-baseline' / label
    receipt = json.loads((C / '.cache/integration/receipts' / (label + '.json')).read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area / 'cleanup.json').read_text())['removed']
    summary = json.loads((area / 'terminal-summary.json').read_text())
    assert summary['head'] == H
    step = summary['steps']['pytest-B']
    records[suffix] = dict(label=label, exit=receipt['exit'], archive_sha256=json.loads((area / 'archive.json').read_text())['sha256'], outcomes=step['report']['outcomes'], runner_seconds=step['seconds'], failures=step['report']['failures'], owned_frozen_removed=True)
    if suffix != 'NEW4':
        measured = json.loads((area / 'after-measured.json').read_text())
        records[suffix].update(async_spans=measured['protection_prelude']['async_spans'], errors=measured['errors'])
assert records['NEW4']['exit'] == 0 and records['NEW4']['outcomes'] == {'passed': 4}
assert records['B']['exit'] == records['NB']['exit'] == 1
load_area = A / 'native-load-observations/DIAG-P5-MODEL-92fe26-NB'
samples = [json.loads(p.read_text()) for p in sorted(load_area.iterdir()) if p.suffix == '.json' and p.name[:3].isdigit()]
assert len(samples) == 1 and samples[0]['status'] == 'TIMEOUT_INCOMPLETE' and samples[0]['exit'] is None
assert not (load_area / 'terminal.json').exists()
load = dict(complete=False, successful_samples=0, original_samples=samples, attribution='UNKNOWN', native_protection_reached=False)
out = A / 'setting-model-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(dict(head=H, records=records, native_load=load, native_protection_reached=False, all_current_runtime_receipts_terminal_archived_owned_cleanup=True, phase_acceptance=False), indent=2) + '\n')
msg = ('Current 92fe26c4 setting-model data reuse actual static23B/Aempty GREEN569afa8a and SAME source C0 3ab7253b retained. All3 changed original diagnostics TERMINAL/archived/owned frozen+remote cleanup. NEW4 GREEN4/114.95s pytest/117.7runner/archiveaff1e944; bounded diagnostic only, all original interventions and byte oracles held. Fill x86 RED1/30.09s pytest/32.8runner/archivef976560d/topa33b: preGuard .477536234+.269372255=.746908489s; first physical-read deadline during publish_checkpoint/check_checkpoint/origin/current-order read374. Native RED1/52.42s pytest/56.5runner/archivebb7fd7ae/topa8c3f8c5 BEFORE protection at market_refresh._actual_primary115 initial intake STALE_MARKET_DATA; zero observed protection spans/jobs, so no native protection or speedup conclusion. Fixture ALREADY has live peer and original production observation; do not duplicate them or guess a quiet-peer fix. Native load first SSHTimeout25 with zero successful samples, original gap explicit. No live runtime jobs remain. Next disjoint claims: Core CACHE paper_risk.py/paper_protection.py exact dispatch JSON pure decoding proof and minimal existing detached reuse if proved; original DispatchRecord API unchanged, every outer validation/I/O/currentness/FULL/deadline held. Existing actual d62 from_body45/.236374376s inclusive not45equal/savings; source-prove same dispatch text at reached observation/helper callsites before candidate. SourceReuse CACHE test_native_paper_market_refresh.py initial-intake causal facts/production lifecycle comparison and minimal source-proven fixture repair; no new profiler/framework, clock/TTL lift, stamp refresh or repeated unchanged GREEN. Root source/adoption/combined review/run train; all18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN. Automatic sync watcher38436 continues actual lock-only retries independently, no override/deployment claim.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current 92fe26 static/source C0 GREEN, NEW4 boundedGREEN4; x86 protection RED, native STALE initial intake before protection. All runs archived/cleaned; all final acceptance/merge/release/deploy OPEN.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Current 92fe genuine four primary-source scenarios boundedGREEN4/aff1e944; unchanged evidence retained. Native initial-intake fixture and product protection remain separate open causes.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current 92fe NEW4 boundedGREEN4; x86 protection deadline and native initial-intake STALE open, all runs archived/cleaned. Core dispatch DATA and SourceReuse fixture causes disjoint; all18OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current 92fe x86 checkpoint origin deadline; native did not reach protection due initial STALE. Do not infer savings/pass; real5s6s held. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI; Core CACHE author | Claim only Store paper_risk.py/paper_protection.py exact dispatch text pure-model reuse with existing detached helper if source-proven. Keep public DispatchRecord API/all real checks, no45equal/authority/DB cache. Root source/runs. |\n',
}
p = R / 'docs/HANDOFF.md'
lines = p.read_text().splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
anchor, = [i for i, line in enumerate(lines) if line.startswith('| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |')]
assert not any(line.startswith('| P5-NATIVE-INTAKE-CACHE-20261125 |') for line in lines)
lines.insert(anchor + 1, '| P5-NATIVE-INTAKE-CACHE-20261125 | Root Codex01a20925 / NAJI; SourceReuse CACHE author | Claim only tests/unit/service/test_native_paper_market_refresh.py causal initial-intake facts and source-proven production fixture repair; live peer/observe already present. Preserve real clocks/TTL/guard/assertions, no source writes/runtime without Root. |\n')
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
lines = p.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(lines), newline='\n')
c.pipeline(R, 'docs: record model outcomes and disjoint measured cause claims', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_live_runtime_jobs=0, p5_setting_model_terminal=dict(head=H, results=str(out / 'results.json'), all_terminal_archived_owned_cleanup=True, primary_green=4, x86_protection='RED', native_protection='NOT_REACHED_INITIAL_INTAKE_STALE', load_complete=False), updated_utc=datetime.now(timezone.utc).isoformat(), next='Core CACHE exact dispatch decode proof/repair in two Store files; SourceReuse CACHE native initial-intake fixture facts/repair in market_refresh test. One owner per path; Root combined source/review/runs; all18OPEN.')
value['p5_setting_model_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', sessions={}, observed_receipt_states={s: 'TERMINAL' for s in records}, receipts=records)
value['p5_next_code_proposals'] = dict(source_owner='Root', dispatch_data='p5_waveb_core CACHE_ONLY: paper_risk.py/paper_protection.py', native_intake='p5_system_source_reuse CACHE_ONLY: test_native_paper_market_refresh.py', source_or_runtime_permission=False, no_authority_cache=True)
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_setting_model_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, primary_green=4, runtime_jobs=0, phase_acceptance=False)))
