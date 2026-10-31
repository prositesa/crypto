from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
PATH = ROOT / '.cache/p6-full-closure/phase5-dependency-verification-20261031.json'
original = PATH.read_bytes()
old = json.loads(original.decode('utf-8'))
assert old['verified_at_utc'] == '2026-10-31T01:15:01.510470+00:00'
backup = PATH.with_name('phase5-dependency-verification-20261031.pre-current-v2.json')
assert not backup.exists()
backup.write_bytes(original)
handoff = (ROOT / 'docs/HANDOFF.md').read_bytes()
left = next(line for line in handoff.decode('utf-8').splitlines() if 'PHASE 5 STILL NOT BUILT AFTER THESE PRs' in line)
assert 'SI9' in left
subprocess.run(['git', 'merge-base', '--is-ancestor', '58f5bcec0fd67a0c96463b803474e097c99f2a01', 'HEAD'], cwd=WORK, check=True)
value = {
    'format': 'p6.phase5-dependency-verification.v2',
    'verified_at_utc': datetime.now(timezone.utc).isoformat(),
    'source': 'Fresh actual gh pr view49,66,69 this turn; original66 head/body facts reused only on same0b78 source. Current canonical HANDOFF SI9 still-not-built line re-read. No credential/transcript/foreign source edit.',
    'previous_receipt_sha256': hashlib.sha256(original).hexdigest(), 'previous_receipt_preserved_at': str(backup),
    'si5': {'PR': 49, 'state': 'MERGED', 'head': '4ea23a2e70018593062d6d65f6a890a0f1613463',
        'merge': '58f5bcec0fd67a0c96463b803474e097c99f2a01', 'merged_at': '2026-10-31T04:46:46Z',
        'integrated_in_PR48_ancestry_verified': True, 'ordinary_import': '5ebde5478c0b928faa5f79e97a1284ae170f053c'},
    'pr66': {'url': 'https://github.com/prositesa/crypto/pull/66', 'state': 'OPEN', 'draft': True,
        'head': '0b78cac3db5e034cf3de7ceb76cfdeefd1aca434', 'updated_at': '2026-10-30T19:14:43Z',
        'body_explicit_left_reused_same_head': 'manual.py/charter.py, pairing/devices/cards/root wrappers; exact previous source proof retained.',
        'actual_approved_charter_permission_composition_complete': False},
    'si9': {'canonical_handoff_sha256': hashlib.sha256(handoff).hexdigest(),
        'current_still_not_built_line_sha256': hashlib.sha256(left.encode('utf-8')).hexdigest(),
        'completed_confirmed_export_and_DB_sequence_composition': False,
        'owner': 'Claude85437152 Phase5; existing partial export/readers/key custody credited; no takeover.'},
    'router_runner_PR69': {'state': 'MERGED', 'head': '7642c585ec8af9be8147f9c66e76cb46b983a2c1',
        'merge': '7e3a8ca7aaef6715dca1ffb544f095c08653c4a4', 'merged_at': '2026-10-31T02:14:31Z',
        'old_DRAFT_claim_historical_only': True, 'native_target_acceptance_not_implied': True},
    'remaining_from_phase5_for_current_p6_integration': ['SI7 approved charter/permission-store actual composition', 'SI9 confirmed export/DB-sequence actual composition'],
    'qualified_phase6_dependency_complete': False,
    'limits': 'Existing ceilings/consent/permission/key-custody and partial CharterStore work credited. SI5 completion is not wholePhase5 orPhase6 completion. Root currentCLOCK/STATUS/native/factory/gates/release work also remains; actualtarget test-window BUSY is infrastructure, not missingSI5.'
}
assert PATH.read_bytes() == original
PATH.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = hashlib.sha256(PATH.read_bytes()).hexdigest()
path = WORK / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode('utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM', '| P6 Phase5 authority producer dependencies |'):
    at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(at) == 1
    addition = ' Fresh same-path Phase5 dependency receiptv2 ' + pin[:12] + ': actualPR49 MERGED58f5/importancestryheld, PR66same0b78 OPEN/DRAFT/charterleft, SI9currenthandoffnotbuilt; PR69VERIFIEDMERGED7e3 (oldDRAFTreceipt preservedhistorical). No whole5/6 closure orforeigntakeover.'
    lines[at[0]] = lines[at[0]][:-2] + addition + ' |' if prefix.startswith('|') else lines[at[0]] + addition
assert path.read_bytes() == before
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): refresh verified Phase 5 integration dependencies'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'receipt_sha256': pin, 'SI5': 'MERGED', 'SI7_SI9_complete': False}))
