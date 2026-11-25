from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = 'f808ca3d8984d5fab41b70da134597673d59ca99'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('job_static_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('job_static_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
area = A / 'integrated-p5-current/PG-P5-JOB-f808ca'
pg = json.loads((area / 'result.json').read_text())
archive = json.loads((area / 'archive.json').read_text())
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
stdout = (area / 'stdout.txt').read_text()
scope_b = int(re.search(r'leg B on the (\d+) affected paths:', stdout)[1])
scope_a = json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])', stdout)[1])
rp = R / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw = rp.read_bytes()
review = json.loads(raw)
digest = hashlib.sha256(raw).hexdigest()
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert not review['findings'] and review['combined_source_review_complete']
sync_area = A / 'sync-current-a3b-terminal-20261125'
sync_progress = json.loads((sync_area / 'progress.json').read_text())
assert sync_progress['state'] == 'COMPLETE' and sync_progress['exit'] == 0 and sync_progress['attempt'] == 2
msg = (f'Current f808ca3d four pure-data protection Writer job scopes: actual full frozen static delta GREEN0/{scope_b}B/A{scope_a}/archive{archive["sha256"]}, owned frozen removed; SAME actual source review CLOSED0/{digest}. Original full-file AST held after removing only four scopes and import; reader budget enters first; no authority-cache or shared job frame. Census/recheck already covered by outer frames remain unchanged. ROOT RUN CLAIM changed original Fill diagnostics DIAG-P5-JOB-f808ca-B (Linux x86) and -NB (native test3 only); read-only native load observations with actual gaps explicit, receipt-before-monitor. No current runtime pass or performance claim. Primary a3b NEW4GREEN4/a8c78813 retained: its scenario never calls the four changed methods; all required affected paths remain tool-selected for later qualification. Prior Fill x86/native physical-read failures remain until actual new outcomes. Automatic normal sync current-a3b-terminal completed0 on attempt2 at04:40:20UTC; original report up2945/down0/conflicts0/skipped52651/routerdrift5/refused159006deletions retained, main observed0fa133dc at that sync, no broader alignment/deployment claim. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': f'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current f808ca static{scope_b}B/A{scope_a}/source C0 GREEN; original changed Fill x86/test3 diagnostics next. Primary boundedGREEN4 retained, all final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current f808ca static/source C0 GREEN, original changed Fill x86/test3 claimed. Primary boundedGREEN4 retained; all18/final acceptance OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Four actual Writer scopes current full static/source C0 GREEN; original Fill x86/native result next. All prior I/O/current/FULL/parent/read budgets/5s6s unchanged. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Current f808ca/f01b7c7b four callbacks static/source C0 GREEN; Root owns original changed diagnostics, no authority cache or redundant census frames. Author lease returned. |\n',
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
c.pipeline(R, 'docs: bind protection job source checks and runtime claim', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_protection_job_static=dict(head=H, exit=0, B=scope_b, A=scope_a, archive_sha256=archive['sha256'], frozen_removed=True), p5_protection_job_review=dict(head=H, sha256=digest, status='CLOSED0_SOURCE_REVIEW_ONLY'), p5_protection_job_runs=dict(head=H, state='CLAIMED_NOT_STARTED', labels=['DIAG-P5-JOB-f808ca-' + s for s in ('B', 'NB')]), updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_protection_job_scope_union']['independent_review'] = 'CLOSED0_SOURCE_REVIEW_ONLY'
value['p5_checkpoint_sync'] = dict(state='COMPLETE', session=70971, exit=0, attempts=2, progress_path=str(sync_area / 'progress.json'), full_alignment_or_deployment=False)
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/record_protection_job_static_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source=H, B=scope_b, A=scope_a, review_sha256=digest, phase_acceptance=False)))
