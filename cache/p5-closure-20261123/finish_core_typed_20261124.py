"""Record actual diagnostic and reviewed source in the ordinary working-carrier merge."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json
import re

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124/core-typed-union'
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
before = '3a85bf7560f865c2abaf3fb5af1becf111519077'
incoming = 'c8f4aef259ce1c7d3cbb881007204fe839b36f25'
assert guard.git(root, 'rev-parse', 'HEAD') == before
assert guard.git(root, 'rev-parse', 'MERGE_HEAD') == incoming
assert guard.git(root, 'diff', '--name-only', '--diff-filter=U').splitlines() == ['docs/HANDOFF.md']
assert not guard.git(root, 'diff', incoming, '--', 'src', 'tests', 'scripts')
source = guard.git(root, 'diff', before, '--name-only', '--', 'src', 'tests').splitlines()
assert len(source) == 11

handoff = root / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
pattern = r'<<<<<<< HEAD\n.*?=======\n.*?>>>>>>> c8f4aef259ce1c7d3cbb881007204fe839b36f25\n'
row = ('| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | '
       'Exact1b6 source/C0a713/fullPG46B+A1 GREEN, ordinarily integrated with financial9615/crossc5af/guard71. '
       'Changed14 diagnostic RED13PASS/1FAIL, archive1937d099/clean/frozen+containers removed: typed constructors and both clock refusals now pass; '
       'genuine normal cover fails TX2 retained publish timeout, later physical-read expiry/retirement debt. Firstfill-to-plan2.062s and dispatch at3.801s leave1.199s of original5s. '
       'Queue/body/replay cost unmeasured: cache-only cost proposal next, no TTL changes/guess repair/native. Accepted stop, genuine SourceOrder emergency, full46B/A1/currentP6/all18 remain OPEN. |\n')
text, count = re.subn(pattern, lambda _: row, text, flags=re.S)
assert count == 1 and '<<<<<<<' not in text and '>>>>>>>' not in text
phase_row = ('| Phase5 full closure | Root Codex01a20925 / win-naji | Current source exactCore1b6 (released docs c8), '
             'C0a713/fullstatic46B+A1; financial9615/controlledcrossc5af/guard71 preserved. Actual changed14 RED13PASS/1FAIL1937d099; '
             'normal protection TX2 retained publish time/cost is next, no numeric-root/typed/clock-fixture failure remains in those13 controls. '
             'Normal cover/genuine emergency/currentP6join/fullx86+native/container/hardening/mutations/verifiedmerges/release/deploy/all18 OPEN. '
             'Native exclusively test3; no native job active. |\n')
lines = text.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('| Phase5 full closure |')]
assert len(indices) == 1
lines[indices[0]] = phase_row
text = ''.join(lines)
note = ('- **P5-TYPED-SOURCE-INTEGRATED-AND-DIAGNOSTIC14-20261124:** Root ordinarily integrates clean releasedc8/source1b6 over3a85, '
        'preserving all financial9615/controlledcrossc5af/guard71 bytes and both histories. Sole Handoff board-row conflict resolved to actual current result; '
        'all stages saved in .cache/integration/p5-continuity-20261124/core-typed-union. Source/tests/scripts equal incoming/source1b6. '
        'Same source review CLOSED0 a713706858114c9ae444e98877faee38e11c74f155e100d3364644de90936af6; official fullPG0/46B+A1 archive04f0b22e. '
        'Root bounded changed14 ran while review completed in parallel per existing per-slice policy, without waiving review before merge. '
        'Actual DIAG-P5-TYPED-1b6f8e-B RED13PASS/1FAIL31.09s pytest (runner33.6s), no skips/deselection, clean unchanged archive1937d0993c991957c7c6964eb60e6937e5e4cc6361933efbac21c909f615e038; '
        'owned frozen leaf and containers removed. Typed fixture/initialclock/foreigngenesis controls pass; consumer reaches actual calculatedNONE/ProtectionPlan then PROTECT_STOP claim_sent_async retained FULL publish TimeoutError. '
        'Firstfill590957570618, plan593019921531, dispatch594758123944, original deadline595957570618: dispatch leaves1.199446674s. '
        'Writer later reports physical-read deadline expiry and unretired source debt; observed stack includes publish_pending/loads_strict/nesting_depth, but queue/body/duplicate-replay cost is NOT measured or assigned as cause. '
        'Next cache-only bounded cost-observation proposal, then measured repair under one lease. No TTL renewal/increase, safety removal, source-authority fence, duplicate native job or phase qualification. '
        'Normal accepted stop, actual SourceOrder fallback, whole46B/A1/currentP6join/all18 remain OPEN.\n\n')
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
handoff.write_text(text, encoding='utf-8', newline='\n')

report_path = root / 'docs/evidence/phase-5/report.md'
report = report_path.read_text(encoding='utf-8')
paragraphs = report.split('\n\n')
matches = [i for i, p in enumerate(paragraphs) if p.startswith('Current checkpoint (2026-11-24):')]
assert len(matches) == 1
paragraphs[matches[0]] = (
    'Current checkpoint (2026-11-24): Phase5 OPEN; all18 authoritative exits remain unaccepted. Root Codex01a20925 owns full closure. '
    'The current working carrier adopts clean Corec8/source1b6 while preserving reviewed financial9615, controlled-crossc5af and actual71GREEN guardf5fe. '
    'Transient calculated-NONE and strict typed projections retain original numeric/unknown/mark/declared-stop/clock/deadline/FULL rules. '
    'Original codec baseline97dc and current codec controls are preserved. Same integrated source review CLOSED0a713; official fullstatic0 selects46B paths/A1. '
    'Actual changed14 diagnostic DIAG-P5-TYPED-1b6f8e-B is RED13PASS/1FAIL (pytest31.09s), clean unchanged/archive1937d099/owned frozen and containers removed. '
    'Typed construction and initial-clock/foreign-genesis controls now pass. Genuine protection reaches calculatedNONE/ProtectionPlan but times out in TX2 retained FULL publication; '
    'later physical-read expiry/retirement debt remains, with queue/body/replay cost unmeasured. No deadline or safety is waived. '
    'Normal accepted cover, actual SourceOrder emergency acceptance, current P6 prerequisite join, full x86/router/container gates, hardening/mutations, verified merges/release/deploy and delegated closure approval remain OPEN. '
    'Earlier native8-pass source6c383c937c and reference components stay source-specific. Canonical evidence .cache/integration/p5-closure-20261123/fill-protection-20261124; HANDOFF owns live claims. '
    'Historical sections and older-main tables do not replace this current18-exit scope.'
)
report_path.write_text('\n\n'.join(paragraphs), encoding='utf-8', newline='\n')

allowed = {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md', *source}
assert set(guard.git(root, 'diff', before, '--name-only').splitlines()) <= allowed
proof = {'before': before, 'incoming': incoming, 'source': '1b6f8efa639002eb262e15287c3481e97032db7b',
         'source_tests_scripts_equal_incoming': True, 'resolved_only': 'docs/HANDOFF.md board row',
         'changed_source_sha256': {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in source},
         'diagnostic': 'RED13PASS/1FAIL1937d099', 'review': 'CLOSED0_SOURCE_ONLY a7137068', 'phase_acceptance': False}
(area / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
spec = importlib.util.spec_from_file_location('c', canon / '_wf/codex-01a20b61/checked_commit.py')
commit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(commit)
commit.pipeline(root, 'Merge reviewed typed protection repair and record actual TX2 timeout',
                sorted(allowed), 'HEAD:claude/p5-path-merge', guard.runner, expected_head=before)
head = guard.git(root, 'rev-parse', 'HEAD')
assert guard.git(root, 'rev-list', '--parents', '-n', '1', 'HEAD').split()[1:] == [before, incoming]
assert not guard.git(root, 'status', '--porcelain')
proof.update(head=head, clean_pushed=True)
(area / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
state_path = canon / '.cache/integration/p5-continuity-20261124/current-v7.json'
state = json.loads(state_path.read_text(encoding='utf-8'))
state.update(p5_root_head=head,
             p5_current_block='Actual normal protection TX2 retained FULL publication TimeoutError; queue/body/replay costs unmeasured, later physical-read expiry/retirement debt. Typed/clock13 controls nowPASS.',
             p5_financial_review='Current1b6 sourceC0a713; inherited financial9615/bb30, b20/014835, b31/efbc preserved immutable.',
             p5_last_actual_diagnostic='1b6 DIAG-P5-TYPED-1b6f8e-B RED13PASS/1FAIL31.09s/1937d099; clean unchanged/frozen+containers removed; no native.',
             p5_next_source='Cache-only bounded cost observation proposal; one fixing owner after measured cause. No TTL/deadline increase or guessed code fix.',
             next='Measure actual TX2 publish cost/queue/body once, fix measured cause, then currentP6join and full46B/A1/final gates; all18 OPEN.',
             updated_utc=datetime.now(timezone.utc).isoformat())
state_path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': head, 'status': 'ORDINARY_WORKING_CARRIER_MERGE_CLEAN_PUSHED', 'phase_acceptance': False}))
