from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '526c0c6748faaeadd15f01533ee0355ecf78a90c'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('dispatch_static_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('dispatch_static_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
area = A / 'integrated-p5-current/PG-P5-DISPATCH-526c0c'
pg = json.loads((area / 'result.json').read_text())
archive = json.loads((area / 'archive.json').read_text())
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
stdout = (area / 'stdout.txt').read_text()
count_b = int(re.search(r'leg B on the (\d+) affected paths:', stdout)[1])
paths_a = json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])', stdout)[1])
assert count_b == 27 and len(paths_a) == 25
review_raw = (R / '.cache/p5-closure-20261123/review/p5-financial-8314.json').read_bytes()
review = json.loads(review_raw)
digest = hashlib.sha256(review_raw).hexdigest()
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert not review['findings'] and review['combined_source_review_complete']
old_sync = json.loads((A / 'sync-protection-job-terminal-20261125/progress.json').read_text())
assert old_sync['state'] == 'BOUNDED_WINDOW_ENDED_STILL_PENDING' and old_sync['attempt'] == 20
new_sync_path = A / 'sync-dispatch-intake-checkpoint-20261125/progress.json'
new_sync = json.loads(new_sync_path.read_text())
msg = ('Current526c0c67 combined dispatch DATA/initial-intake facts: actual full frozen static GREEN0/27B/A25/archive' + archive['sha256'] + ', owned frozen removed; SAME actual source review CLOSED0/' + digest + '. These27B/25A remain required runtime debt, not passes or a waived scope. Root complete old Store AST/7 original byte arguments and fixture original calls/predicates held; existing deepcopy per scoped return, public API and all outer real checks/5s6s held. ROOT RUN CLAIM changed original DIAG-P5-DISPATCH-526c0c-NEW4/B/NB, exact frozen source/receipt-before-monitor; native ONLYtest3, capacity checked by tool. Finite early-intake facts format only on original failed predicate, no new clock/read/retry and no final-judge packet inference. Prior92 primary boundedGREEN4/aff1e944, x86 protectionRED/f976560d, native earlySTALE/bb7fd7ae retained; no current runtime/savings. Normal sync window38436 ended20 actual lock refusals; fresh single watcher34441 continues automatically. Read-only OS proof found live official sync_state.py watch holder434008/pythonw, lock lastwritten05:09:37UTC; process started2026-11-23T15:57:47UTC. Initial unprivileged CIM access refusal was UNKNOWN, not absence; authorized readonly query verified command mentions sync/watch without printing args. No process/lock override or deployment. All18/required affectedLinux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current526c combined static27B/A25/source C0 GREEN; runtime scope remains debt. Original changed NEW4/Fill x86/test3 claimed; all final acceptance/merge/release/deploy OPEN.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Prior92 NEW4 boundedGREEN4/aff1e944 retained source-bound. Current dispatch parser changes a reached input, so fresh four controls claimed; no current control/phase credit.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current526c combined static/source C0 GREEN, original changed diagnostics next;27B/A25 and all18/final acceptance OPEN. Sync watcher34441 continues actual lock retries. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current526c private dispatch DATA reuse/finite initial facts actual combined source gates GREEN; original x86/test3 outcomes pending, real5s6s held. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Seven-site DATA decoder actual combined static/source C0 GREEN; Root owns changed diagnostics, no authority/DB cache or public API change. |\n',
    '| P5-NATIVE-INTAKE-CACHE-20261125 |': '| P5-NATIVE-INTAKE-CACHE-20261125 | Root Codex01a20925 / NAJI | Finite original collect-return facts actual combined static/source C0 GREEN; source-aligned initial observe/intake kept, actual native measurement pending. No guessed repair/clock/read/retry. |\n',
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
c.pipeline(R, 'docs: bind combined source checks and automatic sync continuation', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_dispatch_intake_static=dict(head=H, exit=0, B=27, A=paths_a, archive_sha256=archive['sha256'], frozen_removed=True), p5_dispatch_intake_review=dict(head=H, sha256=digest, status='CLOSED0_SOURCE_REVIEW_ONLY'), p5_dispatch_intake_runs=dict(head=H, state='CLAIMED_NOT_STARTED', labels=['DIAG-P5-DISPATCH-526c0c-' + s for s in ('NEW4', 'B', 'NB')]), p5_result_sync=dict(session=34441, progress_path=str(new_sync_path), snapshot=new_sync, previous_window=old_sync), updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_dispatch_intake_union']['independent_review'] = 'CLOSED0_SOURCE_REVIEW_ONLY'
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_dispatch_intake_static_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, B=27, A=25, review_sha256=digest, phase_acceptance=False)))
