from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
q = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1').resolve()
assert q.is_relative_to(R.resolve())
q = Path('\\\\?\\' + str(q))
b = (q / 'ECONOMIC_IDENTITY_SOURCE_OPEN1_PROPOSAL.json').read_bytes()
assert hashlib.sha256(b).hexdigest() == '07fc4474d4c52102867d4a350f40c7aedcbbfe96c8d170a45edc390d5adadae0'
d = json.loads(b)
assert d['source'] == 'a119bc98bf81673427c5124189ab92399d525611'
ack = {'grade': 'PRECISE_SOURCE_REPAIR_LEASE_NOT_ACCEPTANCE', 'source': d['source'],
       'proposal_sha256': hashlib.sha256(b).hexdigest(),
       'owner': 'UID / existing p5-paper-system-journal branch; E11 integrates ordinary frozen successor',
       'nodes': d['preferred_minimum_lease']['product_nodes_only'],
       'relations': 'G0=prior graph/full.previous_digest; G1=actual machine graph. UNCHANGED requires G1=G0. P0=prior machine publication; P1=actual current receipt/Source/machine publication. Parent=P0; P1 distinct P0. Graph and publication identities are never aliases.',
       'precision': ['Keep existing strict physical registries/member/body/Writer/backend and original eight-tuple ABI; third item actual graph G1.',
                     'Validate actual P0/P1 digest shapes and advancing P1 != P0 alongside exact Source/current-machine joins; retain all original unchanged graph/root ledger and machine contents checks.',
                     'Idempotence uses same actual physical receipt and installed machine/graph; do not add expiry, send permission or post-FULL SQL currentness checks.',
                     'Leave correct current_digest/commit producer and all schemas/math/limits/Domain untouched.',
                     'New genuine FULL -> next original sameWriter capture + independent G/P, tamper/refusal/cancellation/reopen controls. Preserve old SYSTEM assertions. Add precise prevention rule and actual ledger finding in same fix commit.'],
       'qualification': 'Static/inverse then coherent frozen union official pre-gate/full affected qualification. No source-ready/native/phase claim from this lease.'}
(q / 'ROOT_ECONOMIC_IDENTITY_REPAIR_LEASE.json').write_text(json.dumps(ack, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/CLAUDE/ROOT: Full economic identity proposal07fc4474 READ; Root independently inspected actual current_digest/publish_economic_pending/Store verifier/Risk accountant. PRECISE two-node repair RELEASED to UID: Store.verify_economic_commit and Risk._account_economic_physical ONLY plus genuine independent G/P and next original sameWriter capture controls in owned new test. G1=G0 for UNCHANGED; actual parent=P0, new publicationP1 joins Source/current machine separately and P1!=P0; eight-tuple third value actual graphG1, self._digest remains G1. All physical registry/member/body/Writer/backend/root/unchanged graph witnesses held; no post-FULL expiry or fake permission, correct producer/schema/math unchanged. ROOT_ECONOMIC_IDENTITY_REPAIR_LEASE.json saved; add actual ledger finding/prevention samefix. Keep a119 immutable; freeze successor for ordinary E11 union after inverse/static; no PG/native until coherent source. This source preflight finding is not blamed for earlier TCP failures, and all previous receipts retain their original scope.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Release precise graph and publication identity repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('Two-node repair lease recorded; source/native acceptance remains open.')
