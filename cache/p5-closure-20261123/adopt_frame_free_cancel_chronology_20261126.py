"""Adopt the measured Core clock repair and its exact immutable source packet."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '347172e4bab30d699e7f1012b3600bb18b55d7e8'
BASE = 'aac99c98808153600eaa330195478700c9e1ef5e'
S = R / '.cache/p5-frame-free-cancel-chronology-20261126/repair-v1'
D = A / 'frame-free-cancel-chronology-20261126/repair-v1'
MH = '1f09559a624ae78ab27fc88db424df8a65dea22592572c168ffb4cf862b8d604'

def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = mod('core_clock_adopt_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('core_clock_adopt_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
D.mkdir(parents=True, exist_ok=False)
subprocess.run([sys.executable, '-I', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(S / 'manifest.json'), MH, str(D)], check=True)
manifest = json.loads((D / 'manifest.json').read_text())
pending = {}
for row in manifest['files']:
    name = row['path']
    assert hashlib.sha256((R / name).read_bytes()).hexdigest() == row['before_sha256']
    data = (D / Path(row['candidate']).relative_to(S)).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row['candidate_sha256']
    pending[name] = data
assert set(pending) == {'src/trader_domain/venue_core.py', 'tests/unit/sim/test_venue_core.py'}
for name, data in pending.items():
    (R / name).write_bytes(data)
status = ('Adopt exact Core chronology packet1f09559a/patch405364bd on AAC: actual cancel and cancel_conditional read the injected Clock once, refuse backwards time before mutation, and advance only canonical operation time after the real cancellation. Actual prior EX18/4fec6cac failed CoreSnapshot updated_ns>last_time; its original validation remains unchanged. No advance/observe/matching, market/frame timestamp or budget refresh, money/funding/position change. Two existing-file parametrized regression tests cover four actual cases: stale-frame cancellation exports/restores without executing other ready work, and rewind leaves whole state unchanged. Author AST/Ruff/Mypy2 PASS; runtime UNRUN. Same integrated reviewer will cover this joined delta plus the explicit 8eb/0738/AAC small review debt. Root owns official static and original failed EX18 plus tool-selected affected scope; previously passed RC28/20fresh/filled/recovery/CPC retained. Native5s and all18/full qualification/mutations/review/merge/release/deploy OPEN.')
for rel, prefix in [('docs/HANDOFF.md', '- **Current P5 source:**'), ('docs/evidence/phase-5/report.md', 'Current checkpoint (')]:
    p = R / rel
    lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = ('- **Current P5 source:** ' if rel.endswith('HANDOFF.md') else 'Current checkpoint (2026-11-26): ') + status + '\n'
    p.write_text(''.join(lines), encoding='utf-8', newline='\n')
p = R / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
for prefix, text in [
    ('- **P5 RECOVERY JOIN REPAIR CLAIM,', '- **P5 RECOVERY JOIN REPAIR CLAIM, 2026-11-26:** SAME cache writer returned exact Core chronology packet1f09559a, source custody now Root Codex01a20925/win-naji. No active source writer. SAME financial reviewer extends actual d341 review by Core clock repair plus outstanding small 8eb/0738/AAC changes. Root owns official static, original EX18 and mandatory tool-selected scope; passed RC28/20fresh/filled/recovery/CPC reused without optional replay. No new acceptance item, profiler or framework; full phase remains OPEN.\n'),
    ('| Phase5 full closure |', '| Phase5 full closure | Root Codex01a20925 / win-naji | Core cancel chronology repair adopted; actual-source static/review/runtime pending. Retain passed RC28/20fresh/filled/recovery/CPC. Native5s, all18, full gates/mutations/final review/merge/release/deploy OPEN. |\n')]:
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = text
p.write_text(''.join(lines), encoding='utf-8', newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
old = p.read_text(encoding='utf-8')
title = '### P5-FRAME-FREE-CANCEL-OPERATION-CHRONOLOGY-20261126'
assert title not in old
p.write_text(old + '\n\n' + title + '\n\nActual EX18 archive4fec6cac reached the retained economic handoff and real cancel, then durable capture correctly rejected updated_ns greater than the engine last_time. Cancel had used the injected Clock for its row while leaving canonical operation chronology at the previous market observation. Fix both original cancellation methods with one actual Clock read, backwards-time refusal before mutation and canonical operation time advancement on cancellation. Keep CoreSnapshot validation; do not use advance/observe or create a market frame to repair operation chronology. Existing-file regression controls verify no other ready order/trigger executes, no market timestamp/budget/money/funding state changes, roundtrip remains valid and a clock rewind leaves whole state unchanged. Previous RED and passed unrelated controls stay preserved.\n', encoding='utf-8', newline='\n')
c.pipeline(R, 'fix: preserve canonical operation time for frame-free cancellation', [*pending, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md'], None, g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
proof = {'base': BASE, 'head': head, 'clean': not g.git(R, 'status', '--porcelain'), 'paths': [{'path': n, 'sha256': hashlib.sha256(data).hexdigest()} for n, data in pending.items()], 'manifest_sha256': MH, 'before_all_exact': True, 'runtime': False}
(D.parent / 'adopted-source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_frame_free_cancel_chronology_union=proof)
value['p5_current_source_review'].update(current_head=head, status='OPEN_CORE_CHRONOLOGY_PLUS_SMALL_AAC_DELTA')
value['p5_carrier_pr'].update(head=head, push_state='COMMITTED_PUSH_PENDING')
p.write_text(json.dumps(value, indent=2) + '\n')
g.runner(['git', '-C', str(R), 'push', 'origin', 'HEAD:claude/p5-path-merge'])
value = json.loads(p.read_text())
value['p5_carrier_pr']['push_state'] = 'PUSHED'
p.write_text(json.dumps(value, indent=2) + '\n')
print(json.dumps(proof))
