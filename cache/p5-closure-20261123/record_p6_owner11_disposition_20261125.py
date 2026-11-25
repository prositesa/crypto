from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import hashlib
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

g = module('disposition_git', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('disposition_commit', canon / '_wf/codex-01a20b61/checked_commit.py')
before = g.git(root, 'rev-parse', 'HEAD')
assert before == '9cb52ce135fb4ef3f90a5b0b0ef35100c5ad5c4e'
assert not g.git(root, 'status', '--porcelain')
matrix_path = area / 'p6-owner11-current-disposition-20261125/current-matrix.json'
matrix = json.loads(matrix_path.read_text())
assert matrix['root_head'] == before
exact = [row['path'] for row in matrix['rows'] if row['matches_old_after']]
assert len(exact) == 5
released = ['src/trader/config/keys.py', 'tests/unit/config/test_posture_and_phase_gate.py']
assert all(next(row for row in matrix['rows'] if row['path'] == name)['matches_old_before'] for name in released)
text = '- **P5 OWNER11 CURRENT DISPOSITION, 2026-11-25 / TO P6:** Actual current9c matrix is C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/p6-owner11-current-disposition-20261125/current-matrix.json, SHA ' + hashlib.sha256(matrix_path.read_bytes()).hexdigest() + '. Five old fac9 after-files are already BYTE-EXACT adopted in published P5: paper_clock_binding, paper_protection, paper_clock, paper_protection_source, test_native_paper_market_clock. Reuse current published source/history; do not apply those old hunks twice. Root explicitly RELEASES ONLY existing fac9/ba751 Phase6 hunks in src/trader/config/keys.py and tests/unit/config/test_posture_and_phase_gate.py to P6; both before hashes still match and no P5 writer is active there. NEW phase6 exit document remains P6 separate scope. Current native_paper.py and paper_financial_source.py stay P5-owned with contextual HYG already included; no stale whole-file copy or extra lease. Current receiver_reads.py includes the old HYG observation/lifetime changes plus genuine setup/F1 and is actively leased to Core for measured A3 repair, so do not overwrite it; consume current P5 source and coordinate only an actual missing hunk. No all-eleven approval prerequisite; this resolves idle P5 ownership for the two remaining exact-before paths without granting product/native/phase acceptance.\n'
path = root / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
assert not any(row.startswith('- **P5 OWNER11 CURRENT DISPOSITION,') for row in rows)
index, = [i for i, row in enumerate(rows) if row.startswith('- **Current P5 source:**')]
rows[index:index] = [text, '\n']
old = 'Its frozen tree/evidence are preserved; no native failure/pass or cleanup fabricated'
new = 'Its original evidence is archived74525ece and own frozen tree removed after the existing official cleanup source branch plus complete BUSY terminal log proved own cleanup; no native failure/pass or foreign-holder cleanup fabricated'
assert ''.join(rows).count(old) == 1
path.write_text(''.join(rows).replace(old, new), encoding='utf-8', newline='\n')
path = root / 'docs/evidence/phase-5/report.md'
raw = path.read_text(encoding='utf-8')
assert raw.count(old) == 1
path.write_text(raw.replace(old, new), encoding='utf-8', newline='\n')
c.pipeline(root, 'docs: release remaining idle Phase 6 owner hunks', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
head = g.git(root, 'rev-parse', 'HEAD')
value_path = area / 'current-v7.json'
value = json.loads(value_path.read_text())
value.update(p5_root_head=head, updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_owner11_disposition'] = {'matrix':str(matrix_path), 'sha256':hashlib.sha256(matrix_path.read_bytes()).hexdigest(), 'already_exact_after':exact, 'released_existing_hunks':released, 'native_and_financial_owner':'P5', 'receiver_owner':'P5 Core current A3 CACHE author', 'source_modified':False, 'phase_acceptance':False}
value['p5_current_diagnostics'].update(state='INFRA_BUSY_BEFORE_TESTS_ARCHIVED_OWNED_CLEANUP', archive_sha256='74525ece13d5c54aa99c189f2a2d02ad72e13bb47eee835ac33f312ef00b68f9', owned_frozen_removed=True, original_gate_summary_present=False)
value['root_latest_sync']={'session':84350,'job':'sync-current-A3-native-busy-20261125','terminal':False,'last_single_sync_session':83909,'last_single_sync_exit':1,'last_single_sync_result':'LOCK_HELD','override':False}
value_path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'released_existing_hunks':released,'already_exact_after':len(exact),'source_modified':False}))
