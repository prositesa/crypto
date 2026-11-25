from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = 'd07b1f827935347ca7cbbd9f9ebdfe592b11fac1'
H = 'f808ca3d8984d5fab41b70da134597673d59ca99'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('job_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('job_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
records = {}
for suffix in ('B', 'NB'):
    label = 'DIAG-P5-JOB-f808ca-' + suffix
    area = A / 'writer-cost-baseline' / label
    receipt = json.loads((C / '.cache/integration/receipts' / (label + '.json')).read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area / 'cleanup.json').read_text())['removed']
    summary = json.loads((area / 'terminal-summary.json').read_text())
    assert summary['head'] == H
    step = summary['steps']['pytest-B']
    measured = json.loads((area / 'after-measured.json').read_text())
    records[suffix] = dict(label=label, exit=receipt['exit'], archive_sha256=json.loads((area / 'archive.json').read_text())['sha256'], outcomes=step['report']['outcomes'], runner_seconds=step['seconds'], failures=step['report']['failures'], owned_frozen_removed=True, async_spans=measured['protection_prelude']['async_spans'], errors=measured['errors'])
assert all(row['exit'] == 1 and row['outcomes'] == {'failed': 1} for row in records.values())
load_area = A / 'native-load-observations/DIAG-P5-JOB-f808ca-NB'
samples = [json.loads(p.read_text()) for p in sorted(load_area.iterdir()) if p.suffix == '.json' and p.name[:3].isdigit()]
assert sum(row['exit'] == 0 for row in samples) == 5
assert any(row.get('status') == 'TIMEOUT_INCOMPLETE' for row in samples) and not (load_area / 'terminal.json').exists()
out = A / 'protection-job-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(dict(head=H, records=records, all_terminal_archived_owned_cleanup=True, native_load=dict(complete=False, successful_samples=5, timeout_incomplete=True, attribution='UNKNOWN', original_samples=samples), phase_acceptance=False), indent=2) + '\n')
msg = ('Current f808ca3d exact four pure-data protection Writer scopes: actual full static32B/Aempty GREEN/a11331a8 and SAME C0 1af14bd2 retained. Both original changed Fill diagnostics TERMINAL/archived/owned frozen+native cleanup, RED1 each/topa33b. X86 30.11s pytest/32.6runner/archive6e26201d, preGuard .629605068+.277231337=.906836405s; first physical-read deadline at publish_checkpoint post-FULL _sync/_fingerprint1304/2668. Native test3 99.86s pytest/104.2runner/archive3c10a1f3, preGuard2.534429294+1.366158562=3.900587856s; first physical-read deadline at initial publish_checkpoint/check_checkpoint/_origin/_event/read_events. No protection pass or causal savings claim. Load observer5 successful samples then Timeout25/INCOMPLETE, originals retained, no terminal observation fabricated. No runtime jobs remain. Primary a3b boundedNEW4GREEN4 retained unchanged. Next Core CACHE-only claimed path paper_risk.py: source-prove actual repeated identical model JSON for same declared field/type across persisted setting phases within one physical job, then narrowly reuse pure strict/canonical model decoding with existing detached helper. Existing actual d62 origin CPU profile model15/.304311693s and native/current reached history identify work, not15equal or current savings; preserve every outer setting/approval/H5/wire/current/real authority check and normal behavior. If no duplicate is source-provable, report that before any candidate. No new profiler/framework/clock/guard/DB cache. Root source/runtimes. Auto normal sync succeeded attempt2, original skipped52651/refused159006/routerdrift5 explicit. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current f808ca static/source C0 GREEN, Fill x86/native both RED physical-read deadline; all results archived/owned cleanup. All final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current f808ca protection x86/native RED; no live runs, archived/owned cleanup. Core CACHE next setting pure-model repeated-input proof/repair; primary boundedGREEN4 retained, all18OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | X86 post-FULL checkpoint sync deadline, native initialcheckpoint origin/read_events deadline; current four job scopes alone did not resolve protection. Real5s6s held, no causal speedup claim. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI; Core CACHE author | Claimed paper_risk.py CACHE-only actual identical setting-model input proof then minimal existing detached decode reuse, all outer real checks held. No15equal inference/new profiler/framework/authority or DB cache. Root source/runtime. |\n',
}
p = R / 'docs/HANDOFF.md'
lines = p.read_text().splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
lines = p.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(lines), newline='\n')
c.pipeline(R, 'docs: preserve protection deadlines and claim measured model work', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_live_runtime_jobs=0, p5_protection_job_terminal=dict(head=H, results=str(out / 'results.json'), all_terminal_archived_owned_cleanup=True, protection_x86_native='RED', load_complete=False), updated_utc=datetime.now(timezone.utc).isoformat(), next='Core CACHE setting model exact-input proof/minimal detached decode reuse if proved; preserve all real outer checks/5s6s. Root source/runtime; all18OPEN.')
value['p5_protection_job_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', sessions={}, observed_receipt_states={s: 'TERMINAL' for s in records}, receipts=records)
value['p5_next_code_proposals'] = dict(source_owner='Root', author='p5_waveb_core CACHE_ONLY', scope='paper_risk.py setting strict canonical per-field model exact-input proof/reuse', source_or_runtime_permission=False, no_authority_cache=True)
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_protection_job_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, runtime_jobs=0, protection_x86_native='RED', phase_acceptance=False)))
