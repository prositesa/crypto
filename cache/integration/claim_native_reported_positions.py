from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reported-positions'
B = 'codex/p5-native-reported-positions'
BASE = '845c63c79d7697a48cb1c447537af32e97752b91'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1'
inputs = json.loads((R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/POSITION_SUPPLIER_INPUT_PINS.json').read_text(encoding='utf-8'))
assert hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest() == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
for path, digest in inputs.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', BASE + ':' + path], cwd=R)).hexdigest() == digest
assert not W.exists()
assert subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/' + B], cwd=R).returncode == 1
subprocess.run(['git', 'worktree', 'add', '-b', B, str(W), BASE], cwd=R, check=True)
for path in ('src/trader/store/repos/recon_positions.py', 'tests/unit/store/test_native_recon_positions.py'):
    assert not (W / path).exists()
claim = ('CLAIM BEFORE SOURCE: Root01a187fc / win-naji, exact P6 handback845c63c79d7697a48cb1c447537af32e97752b91. Own ONLY NEW src/trader/store/repos/recon_positions.py and NEW WHOLE tests/unit/store/test_native_recon_positions.py, canonical cache/memory stays original CRYPTO. P6 keeps Source/recon/current financial/Clock/physical FULL and absence proof, E11 OMS/order-machine/precontext, UID PAPER. Effective P5 a370c679 E3/E13/E17 and AM5 private SQL-only no CEX-write scope. Deliver actual fixed original Writer/Clock reported-position pending mapper: exact same active FULL writer, complete declared scope and all real prior row CAS checked BEFORE any mutation, original insert_pending/replace_pending/audit ROW_REPLACE only. Preserve exact reported quantities/direction/prices/PnL/nulls and row revision; preserve existing owned_trade_id, new unknown staysNone. NO DELETE/absence inference/fakezero/trade authority/ledger/cash/schema/base changes. Missing rows remain untouched; Source alone supplies actual opaque same-pass/native account/Guard/cover authorization and POSITION_ABSENT proof. Return row DATA, no readiness. Controls real original ownership-history/Portfolio read +CAS/rollback/foreign/scope/null/unchanged semantics. Native UNRUN/HOLD until Claude TRAIN6E explicit release; source/statics now. Root normal sync25119 is already running, no completion/cache-mirror claim. Next inspect exact models/base/reader before source; source/native/fullreview/MAIN/phase acceptance OPEN.')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
i = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
lines.insert(i + 2, '- **ROOT reported-position pending supplier CURRENT:** ' + claim)
i = next(i for i, x in enumerate(lines) if x.startswith('| P5 E13/E17 native reconciliation runtime |') or x.startswith('| E13/E17 native reconciliation runtime |'))
lines.insert(i + 1, '| Native reported-position SQL pending supplier | Root01a187fc / P6 Source consumer / win-naji | ' + claim + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('## Summary for the user') or x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- Root استلم منتج كتابة المراكز المبلّغ عنها داخل نفس معاملة Source في ملفين جديدين؛ لا استنتاج غياب ولا مركز صفري مخمّن، والاختبارات الفعلية مؤجلة للدفعة الشاملة.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim native reported-position pending supplier'], ['git', 'push', '-u', 'origin', B]]:
    subprocess.run(args, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
Q.mkdir(exist_ok=False)
(Q / 'CLAIM.json').write_text(json.dumps({'claim_head': head, 'base': BASE, 'branch': B, 'worktree': str(W), 'input_pins': inputs, 'claim': claim}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'claim_head': head, 'worktree': str(W), 'branch': B}))
