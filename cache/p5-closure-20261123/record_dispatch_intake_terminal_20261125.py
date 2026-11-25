from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = '9293092b1c04326f45c75337787ac59c4ff4391d'
H = '526c0c6748faaeadd15f01533ee0355ecf78a90c'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('dispatch_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('dispatch_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
records = {}
for suffix in ('NEW4', 'B', 'NB'):
    label = 'DIAG-P5-DISPATCH-526c0c-' + suffix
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
load_area = A / 'native-load-observations/DIAG-P5-DISPATCH-526c0c-NB'
samples = [json.loads(p.read_text()) for p in sorted(load_area.iterdir()) if p.suffix == '.json' and p.name[:3].isdigit()]
assert len(samples) == 1 and samples[0]['status'] == 'TIMEOUT_INCOMPLETE' and samples[0]['exit'] is None
assert not (load_area / 'terminal.json').exists()
load = dict(complete=False, successful_samples=0, original_samples=samples, attribution='UNKNOWN', native_protection_reached=True)
out = A / 'dispatch-intake-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(dict(head=H, records=records, native_load=load, native_protection_reached=True, all_current_runtime_receipts_terminal_archived_owned_cleanup=True, phase_acceptance=False), indent=2) + '\n')
msg = ('Current526c0c67 combined source actual static27B/A25 GREEN9e5f3c29 and SAME C0 8a01be58 held. All3 original diagnostics TERMINAL/archived/owned frozen+remote cleanup. NEW4 boundedGREEN4/108.98s pytest/111.3runner/archive88162c0b, genuine interventions/byte oracles held. Fill x86 RED1/29.51s pytest/32.0runner/archivecd413001/topa33b: preGuard .418318933+.251849711=.670168644s, first physicalreaddeadline in checkpoint consume/origin/history read. Native RED1/98.48s pytest/102.7runner/archive87ac0149/topa33b reaches protection this time: preGuard2.367207818+1.255604513=3.622812331s, first physical deadline initialcheckpoint origin/_event/query. Passing initial intake once is not proof of the earlier STALE cause; lazy returned-facts formatter correctly did not run on success. No protection pass/savings. Load first SSHTimeout25/zero successful samples remains UNKNOWN. Existing prelude physical cap4 captured only origin/barrier/two checkpoint reads, DROPPED23 x86 async Writer.run calls and3 native calls; failing checkpoint publication is outside those retained four. Next Root direct small test-only measurement claim: same observer bounded cap32 plus publication method label, no product/source/clock/read/query/retry/assertion changes; original unchanged product526 independent C0 retained, final integrated review debt explicit. This reuses existing timing framework and has unisolated overhead;32 covers prior observed27/7 calls only, future overflow still UNKNOWN. Fresh B/NB diagnostics only; current NEW4GREEN4 unchanged and retained. Normal sync watcher34441 COMPLETE0/attempt1 at05:44:16UTC: main6117aa9f, up177/down0/conflicts0/skipped55742/routerdrift5/refused161860deletions; original output kept, no fullalignment/deployment. Old window38436 ended20 actual lock refusals. All18/requiredA25/B27/broaderLinux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current526c static27B/A25/source C0 GREEN, NEW4 boundedGREEN4; protection x86/native RED and all runs archived/cleaned. Root bounded existing observer coverage next, all final acceptance/merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Current526c four genuine primary-source controls boundedGREEN4/88162c0b; unchanged product evidence retained. Native initial intake passed this run, prior STALE not causally explained or relabelled.\n',
 '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
 '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current526c NEW4 boundedGREEN4, protection x86/native RED; all archived/cleaned. Existing observer cap4 dropped23/3 calls; Root bounded coverage32 measurement next, all18OPEN. Auto sync completed34441. |\n',
 '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current526c first deadlines x86 checkpoint consume and native initialcheckpoint; failed publish not in first4 captured calls. Root expands existing finite measurement only, real5s6s held. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Product526c source/C0 held; no further speculative decode cache. Root test_native_paper_fill_protection.py bounded existing physical observer cap/label measurement, no product change/new profiler. |\n',
 '| P5-NATIVE-INTAKE-CACHE-20261125 |': '| P5-NATIVE-INTAKE-CACHE-20261125 | Root Codex01a20925 / NAJI | Current native passed first intake and reached protection; lazy facts not emitted on success, earlier STALE cause remains unproven. Original finite probe f3ea retained unchanged, author lease returned. |\n',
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
c.pipeline(R, 'docs: record model outcomes and disjoint measured cause claims', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_live_runtime_jobs=0, p5_dispatch_intake_terminal=dict(head=H, results=str(out / 'results.json'), all_terminal_archived_owned_cleanup=True, primary_green=4, protection_x86_native='RED', native_protection_reached=True, load_complete=False), updated_utc=datetime.now(timezone.utc).isoformat(), next='Root small test-only existing physical observer cap32/publication label, unchanged product526 C0 held; original B/NB diagnostic measurement, retain unchanged NEW4GREEN4. All18OPEN.')
value['p5_dispatch_intake_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', sessions={}, observed_receipt_states={s: 'TERMINAL' for s in records}, receipts=records)
value['p5_next_code_proposals'] = dict(source_owner='Root', measurement='Existing test_native_paper_fill_protection.py finite physical cap/label coverage only', source_or_runtime_permission=False, no_product_change=True)
progress=A/'sync-dispatch-intake-checkpoint-20261125/progress.json';sync=json.loads(progress.read_text());assert sync['state']=='COMPLETE' and sync['exit']==0
value['p5_result_sync']=dict(session=34441,progress_path=str(progress),snapshot=sync,full_alignment_or_deployment=False)
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_dispatch_intake_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, primary_green=4, runtime_jobs=0, phase_acceptance=False)))
