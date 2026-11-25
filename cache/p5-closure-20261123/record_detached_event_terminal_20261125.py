from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = '30e9f9dec24aeb3f123d2f28b603339ff4aa1d70'
H = 'a3b670eee484d97024a89e825953a0ad656b950a'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('event_terminal_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('event_terminal_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
records = {}
for suffix in ('NEW4', 'B', 'NB'):
    label = 'DIAG-P5-EVENT-a3b670-' + suffix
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
load = json.loads((A / 'native-load-observations/DIAG-P5-EVENT-a3b670-NB/terminal.json').read_text())
assert load['samples'] == 18 and load['observed_terminal_receipt'] and load['not_causal_load_attribution']
out = A / 'detached-event-terminal-20261125'
out.mkdir(exist_ok=False)
(out / 'results.json').write_text(json.dumps(dict(head=H, records=records, native_load=load, all_current_runtime_receipts_terminal_archived_owned_cleanup=True, phase_acceptance=False), indent=2) + '\n')
msg = ('Current a3b670ee actual static23B/Aempty GREEN55fc771b and SAME source C0 40b0452e retained. All three changed original diagnostics TERMINAL, archived, owned frozen/remote cleanup. NEW4 GREEN4/102.22s pytest/104.8runner/archivea8c78813: genuine ownFull, two actual foreign-write interventions and own rollback all passed, bounded diagnostic only. Protection x86 RED1/28.04s pytest/30.7runner/archive11fe897a/topa33b, preGuard .427004410+.293536999=.720541409s, first actual physical-read deadline during consume_checkpoint/check_checkpoint/protection_origin/_event/read_events. Native test3 RED1/101.26s pytest/105.6runner/archive425239d5/topa33b, preGuard2.432268138+1.389193257=3.821461395s, first actual physical-read deadline in publish_checkpoint/check_checkpoint/protection_origin/read_items. Real5s/SYSTEM6s held. Native readonly observer completed18 successful samples and observed terminal; shared host/cgroup view is not causal CPU/speedup attribution. No runtime jobs remain. Source inspection now proves existing pure-data job scope covers observation/origin but not checkpoint/read-delivery/publish/census callbacks, each dispatched through actual owner.run; no nested scope in _sync/_consume. Core CACHE-only next substantial repair: establish existing per-job pure-data scope at these proven physical Writer boundaries, preserve every read/current/FULL/parent/replay/clock/guard check and separate each callback; no authority cache or global/reentrant scope redesign. Root owns adoption/runtime. Auto normal sync completed attempt10; original busy/skip/deletion-refusal/drift report retained, later canonical Git observed main clean/up-to-date; no deployment or full router alignment claim. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current a3b670 static/source C0 GREEN, NEW4 boundedGREEN4; protection x86/native RED physical read deadline. All final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Current a3b NEW4 genuine four scenarios GREEN4/a8c78813, owned cleanup; bounded diagnostic retained, no whole-phase credit.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current a3b NEW4 boundedGREEN4, protection x86/native RED; all runs archived/cleaned. Core physical Writer job-scope repair next, all18/final acceptance OPEN. Auto sync completed attempt10. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current a3b first physical-read deadlines: x86 checkpoint consume, native checkpoint publish. Existing real5s6s held; source-proven uncovered physical Writer callbacks next. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI; Core CACHE author | Claim Core CACHE-only existing pure-data scopes on actual protection Writer job callbacks in paper.py, based on a3b terminal causes. Preserve all real checks/independent callback frames, no authority cache or global reentrancy. Root source/runs. |\n',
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
c.pipeline(R, 'docs: record current protection outcomes and own job-scope repair', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_live_runtime_jobs=0, p5_detached_event_terminal=dict(head=H, results=str(out / 'results.json'), all_terminal_archived_owned_cleanup=True, primary_green=4, protection_x86_native='RED', load_complete=True), updated_utc=datetime.now(timezone.utc).isoformat(), next='Core CACHE author: existing pure-data scope on source-proven actual protection Writer callbacks; Root adoption/runtime. Real5s6s unchanged, all18OPEN.')
value['p5_detached_event_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP', sessions={}, observed_receipt_states={s: 'TERMINAL' for s in records}, receipts=records)
value['p5_detached_risk_event_union']['independent_review'] = 'CLOSED0_SOURCE_REVIEW_ONLY'
value['p5_next_code_proposals'] = dict(source_owner='Root', author='p5_waveb_core CACHE_ONLY', scope='Existing job pure-data frame on actual protection callbacks in paper.py', source_or_runtime_permission=False, no_authority_cache=True)
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_detached_event_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, primary_green=4, runtime_jobs=0, phase_acceptance=False)))
