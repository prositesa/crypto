"""Persist exact qualifying GREEN and current ownership without promoting the phase."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
coord = root / '.cache/market-data-recorder-20261124'
local = root / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
target = canon / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
target.mkdir(parents=True, exist_ok=True)
qual = json.loads((canon / '.cache/integration/qualifications/P5-GUARD-FINAL-f5fe-B-20261124/result.json').read_text())
assert qual['status'] == 'GREEN' and qual['head'] == 'f5fe5c5c4e0e32f77ef6fc6920062ee44cdccdee'
assert qual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and qual['worktree_removed']
assert hashlib.sha256(Path(qual['archive']).read_bytes()).hexdigest() == qual['archive_sha256']
assert qual['required'] == ['tests/unit/risk/test_paper_guard_source.py']

def module(name, p):
    spec = importlib.util.spec_from_file_location(name, p)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', canon / '_wf/codex-01a20b61/checked_commit.py')

def replace(text, prefix, line):
    lines = text.splitlines(keepends=True)
    index, = [i for i, value in enumerate(lines) if value.startswith(prefix)]
    lines[index] = line + '\n'
    return ''.join(lines)

note = ('- **P5-LEGACY-GUARD-COLLECTION-GREEN-20261124:** Sourcef5fe5c5c4e0e32f77ef6fc6920062ee44cdccdee actual shared full affected x86 B GREEN71/2.30s/no skips, pre-gate/fence0/A[]; clean unchanged archive6694fc1f2ded8e4b18319807a7792ca612220d096a909a776b930c1704d577b4 and owned freeze removed. Exact testSHA974422ef013e3f871e444353c98abab3e13cbce47b3b186f11e888ecbc7b991e. Canceled fake donor/three retired repr variants gone; retained opaque repr, genuine copy/math/money/freshness/lifecycle assertions remain. Constructor regression now checks real missing-registration capture refusal. Original77a9 actual70PASS/1RED/bb499 and d3 preGate-only oracleRED8b3fe held, no waiver. Component lease RELEASED to P6 for contextual current-source join; full combined review/qualification/native/all18 phase exits remain OPEN.')
current = ('- **Current P5 source:** Carrier sourcef5fe5c5 includes reviewed financial9615/prod073f and controlledcrossc5af plus actual71GREEN guard-collection correction. Financial C0bb30/genuineguardd117/strict-only causal2550 and old16/legacy2 reused. Original crossed consumer still reaches Core protection debt. Separate Core b20 product is C0/014835ab but actual diagnostic443fa095 RED1/31.44s: normal plan CALC_FAILURE/None-liq leaves2.958s, EMERGENCY dispatch enters with1.130s maximum before TX2/capture; FIRST error retained READ Timeout before funding reader, later lifetime/retirement errors secondary. READ chain one capture/job, real inner Store Writer hop; its sync/queue/body costs UNMEASURED, no repeated replay or TTL causation inferred. Source b20 not yet integrated. Root approved test-only already-held saved engine facts + original builder exception forwarding; claim1fc6022, no product/Domain edits or native. Normal SL/TP known-NONE versus absent liquidation fact remains OPEN. Public215 all4qualifications/C0/official8file deployment complete; six OS-FLOCK workers and new stored stream/ratio/Deribit data verified. Full history/DVOL coverage/night catchup and monitor remain OPEN. Dedicated capacity3 oneeachP5test3/P6test/P7test2; currentP6join/fullgates/mutations/integratedreview/release/deploy/all18exitsOPEN.')
path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
text = replace(text, '- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:**', note)
text = replace(text, '- **Current P5 source:**', current)
path.write_text(text, encoding='utf-8', newline='\n')
path = root / 'docs/spec/mistakes-ledger.md'
text = path.read_text(encoding='utf-8')
text += ('\n\nGuard collection correction terminal result (2026-11-24): exactf5fe5c5 full shared affected Linux B GREEN71/2.30s, no failure/skip; pre-gate/fence0/A[] and unchanged source/frozen cleanup verified, archive6694fc1f2ded8e4b18319807a7792ca612220d096a909a776b930c1704d577b4. Earlier actual77a9 RED and d3 pre-gate refusal remain preserved. This closes only this collection/constructor regression component, not combined source or Phase5.\n')
path.write_text(text, encoding='utf-8', newline='\n')
commit.pipeline(root, 'docs: record complete guard regression qualification', ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'],
    'HEAD:claude/p5-path-merge', guard.runner, expected_head='f5fe5c5c4e0e32f77ef6fc6920062ee44cdccdee')
root_head = guard.git(root, 'rev-parse', 'HEAD')
assert not guard.git(root, 'status', '--porcelain')

for name in ('test_paper_guard_source.before.py', 'source-proof.json', 'ruff-static.json', 'mypy-static.json',
             'original-qualifying-red-77a9.json', 'constructor-source-proof.json', 'constructor-static.json',
             'constructor-preparation-original.py', 'constructor-preparation-error.txt', 'pregate-refusal-d3c8.json',
             'minimal-ruff-static.json'):
    data = (local / name).read_bytes()
    (target / name).write_bytes(data)
    assert (target / name).read_bytes() == data
(target / 'qualifying-green-f5fe.json').write_text(json.dumps(qual, indent=2) + '\n', encoding='utf-8')
(target / 'final-source-proof.json').write_text(json.dumps(dict(source=qual['head'],
    root_docs_head=root_head, source_sha256='974422ef013e3f871e444353c98abab3e13cbce47b3b186f11e888ecbc7b991e',
    actual_outcomes=dict(passed=71, failed=0, skipped=0), review='Root direct test-only review; integrated combined review remains open',
    full_phase5=False), indent=2) + '\n', encoding='utf-8')

assert guard.git(coord, 'branch', '--show-current') == 'codex/p5-coordination-20261124'
assert not guard.git(coord, 'status', '--porcelain')
guard.git(coord, 'fetch', 'origin', 'main')
guard.git(coord, 'merge', '--ff-only', 'origin/main')
base = guard.git(coord, 'rev-parse', 'HEAD')
path = coord / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
text = replace(text, '- **Current P5 source:**', current)
assert '- **P5-LEGACY-GUARD-COLLECTION-GREEN-20261124:**' not in text
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note + '\n\n', 1)
text = replace(text, '| P5-FILL-PROTECTION-20261124 |',
    '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | b20 C0/014835ab; exact changed case443fa095 RED1/31.44: normal plan None-liq refusal leaves2.958s; fallback enters with≤1.130s before TX2/capture. FIRST retained READ Timeout occurs before latefunding reader; later lifetime/retirement group secondary. Actual sync/queue/body costs unknown; no guessed bottleneck or horizon increase. Root ACK saved immutable engine facts + exact original builder error test-only probe, claim1fc6022/staticGREEN, next ONE changed x86 pending; no product/Domain/native edits. Normal verified SL/TP and all phase gates OPEN. |')
text = replace(text, '| WaveB and8 entry/restart speed items |',
    '| WaveB and8 entry/restart speed items | Root Codex01a20925 | Static deliveries integrated/released; financial predecessor correction9615/C0bb30/genuineguardd117 and controlledcrossc5af incorporated. Current actual delayed-fill bottleneck is separate protection/READ path, not the resolved economic predecessor. All8 before/after performance measurements and final qualifying gates remain OPEN. |')
path.write_text(text, encoding='utf-8', newline='\n')
commit.pipeline(coord, 'docs: share qualified guard correction and measured protection blocker', ['docs/HANDOFF.md'],
    'HEAD:main', guard.runner, expected_head=base)
main_head = guard.git(coord, 'rev-parse', 'HEAD')
assert guard.git(coord, 'rev-parse', 'origin/main') == main_head
assert not guard.git(coord, 'status', '--porcelain')

path = canon / '.cache/integration/public-market-20261124/production-public-654a-observation-result.json'
public = json.loads(path.read_text(encoding='utf-8'))
public.update(deribit_actual_stored_data='production-deribit-existing.json:773 compressed files current UTC day; latest actual trades ts1795532781583 observed15:06UTC; no provider requests',
              historical_catchup_complete=False, phase5_acceptance=False)
path.write_text(json.dumps(public, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
path = canon / '.cache/integration/p5-continuity-20261124/current-v7.json'
state = json.loads(path.read_text(encoding='utf-8'))
state.update(p5_root_head=root_head, main_pointer_head=main_head,
    p5_last_actual_diagnostic='Coreb20 archive443fa095 RED1/31.44 first retainedREAD timeout before pair reader; ≤1.130s beforeTX2/capture, sync/queue/body durations unknown',
    p5_financial_review='9615C0bb30 immutable; Coreb20C0 014835ab/sourceonly, neither combined nor runtimeaccepted',
    p5_current_block='Normal SLTP None liquidation status basis needs actual saved engine facts; Core test-only first builder error/savedfacts probe approved under1fc6022, productb20 held. Full18/currentP6join/native/mutations/review/release/deploy OPEN',
    p5_guard_collection='f5fe exact shared affected x86B71GREEN/2.30s/A[]/archive6694fc1f/clean+ownedfreezeremoved; exact test974422ef releasedP6; no source/product waiver',
    p5_next_source='Core savedfacts test-only successor after claim1fc6022; actualb20productunchanged. No native/Domain correction authorized before actualfacts.',
    next='Consume Core changed diagnostic actualbuildererror/savedenginefacts; decide minimal normalprotection correction. Preserve currentfullsource lease coordination and all18 exit scope.',
    phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps(dict(status='PUBLISHED', root_head=root_head, main_head=main_head, guard_component='GREEN71', phase5=False)))
