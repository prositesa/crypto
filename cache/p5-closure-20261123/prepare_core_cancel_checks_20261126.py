"""Record actual results and prepare only original EX18; Core tests are in official B scope."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '5097539a1fcb21593d44a5d764289c2b93140140'
ROOT_HEAD = '0221ea0b2c30a1f42254b547d844a3f3ab391092'
BASE = 'aac99c98808153600eaa330195478700c9e1ef5e'
LABEL = 'DIAG-P5-CORE-CANCEL-509753-EX18-B'
PG = A / 'integrated-p5-current/PG-P5-CORE-CANCEL-509753/result.json'
REVIEW = C / '.cache/p5-closure-20261123/review/p5-financial-509753.json'
RH = '5650278ede3cdf1fef591a7ad850bd885b015fec5f36f2f77eabd4c84a3144db'
def mod(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    v = importlib.util.module_from_spec(s)
    s.loader.exec_module(v)
    return v
g = mod('core_checks_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('core_checks_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == ROOT_HEAD and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', H, ROOT_HEAD, '--', '.', ':(exclude)docs/**')
assert json.loads(PG.read_text())['exit'] == 0
assert hashlib.sha256(REVIEW.read_bytes()).hexdigest() == RH
review = json.loads(REVIEW.read_text())
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings']
status = ('Core cancellation repair509753 passed official full static PG727a3f0c; SAME integrated source review5650278e CLOSED0 covers all actual d341..509 non-doc4 including prior small AAC debt. Ordinary current mainc2ac merged as0221ea0b before runtime: only documentation conflicts, all tracked non-doc bytes equal509753, parallel P6/P7 updates preserved and original stages saved. Reuse exact509 static/review for byte-identical executable inputs; no extra static replay for documentation. Required official legB is tool-selected15 paths including architecture/hardening/all unit-sim; new Core4 controls run there once, not in another optional diagnostic. Only original failed EX18 runs separately because not in selected scope. RC28/20fresh/filled/recovery/CPC are not manually selected again. Both runtime checks PREPARED/UNRUN; no pass inferred. Native5s and all18/full phase gates/mutations/final train/merge/release/deploy remain OPEN.')
for rel, prefix in [('docs/HANDOFF.md', '- **Current P5 source:**'), ('docs/evidence/phase-5/report.md', 'Current checkpoint (')]:
    p = R / rel
    lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
    i, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[i] = ('- **Current P5 source:** ' if rel.endswith('HANDOFF.md') else 'Current checkpoint (2026-11-26): ') + status + '\n'
    p.write_text(''.join(lines), encoding='utf-8', newline='\n')
p = R / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
i, = [i for i, line in enumerate(lines) if line.startswith('| Phase5 full closure |')]
lines[i] = '| Phase5 full closure | Root Codex01a20925 / win-naji | Core repair current fullstatic GREEN727a3f0c / integrated C0 5650278e, main documentation conflicts resolved/code exact509. Required tool-selected B15 plus original failed EX18 next; no separate Core4 replay. Native5s/all18/final gates/mutations/merge/release/deploy OPEN. |\n'
p.write_text(''.join(lines), encoding='utf-8', newline='\n')
c.pipeline(R, 'docs: record reviewed Core repair and reuse unchanged check inputs', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], None, g.runner, expected_head=ROOT_HEAD)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_live_runtime_jobs=0)
value['p5_current_source_review'].update(status='CLOSED0_SOURCE_REVIEW_ONLY', current_head=H, path=str(REVIEW), sha256=RH, runtime=False)
value['p5_carrier_pr'].update(head=head, push_state='COMMITTED_PUSH_PENDING')
value['p5_core_cancel_current_checks'] = {'source_head': H, 'merged_docs_head': ROOT_HEAD, 'all_non_docs_exact': True, 'static': 'GREEN727a3f0c', 'review': RH, 'runtime': 'PREPARING_REQUIRED_B15_AND_ORIGINAL_EX18', 'core4_separate_replay': False}
p.write_text(json.dumps(value, indent=2) + '\n')
g.runner(['git', '-C', str(R), 'push', 'origin', 'HEAD:claude/p5-path-merge'])
value = json.loads(p.read_text())
value['p5_carrier_pr']['push_state'] = 'PUSHED'
p.write_text(json.dumps(value, indent=2) + '\n')
p = C.parent / '.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md'
old = p.read_text(encoding='utf-8')
lines = old.splitlines(keepends=True)
prefix = '- P5-PAPER-LOCAL-OPERATING-VERIFIED-20261125:'
i, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
lines[i] = prefix + ' ' + status + ' Current docs head' + head + '. P5 only; missed25Nov target, no LIVE/user-only acts.\n'
assert p.read_text(encoding='utf-8') == old
p.write_text(''.join(lines), encoding='utf-8', newline='\n')
config = json.loads((A / 'cancel-report-handling-20261126/EX18-aac.json').read_text())
config.update(head=H, context_reference=BASE, expected_source_changes=['src/trader_domain/venue_core.py'], expected_test_changes=['tests/unit/sim/test_venue_core.py'], label=LABEL, pg_result=str(PG), review_path=str(REVIEW), review_sha256=RH)
config['review_scope_note'] = 'Actual joined source509 integrated C0; current main already ordinarily merged with all non-documentation bytes identical. Original failed EX18 only; Core4 are included once in separate official tool-selected B15, not optional replay. Prior passed controls retained. This diagnostic is not final phase qualification.'
D = A / 'frame-free-cancel-chronology-20261126'
P = D / 'EX18.json'
assert not P.exists()
P.write_text(json.dumps(config, indent=2) + '\n')
subprocess.run([sys.executable, '-I', str(R / '.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'), 'prepare', str(P)], check=True)
print(json.dumps({'docs_head': head, 'source_head': H, 'config': str(P), 'review': RH, 'runtime': 'PREPARED_UNRUN'}))
