from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent
PY = R / '.venv/Scripts/python.exe'
files = [
    'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/ingest.py', 'src/trader/admin/ctl/market_source.py',
    'src/trader/admin/ctl/paper_clock_binding.py', 'src/trader/risk/market_source.py',
    'src/trader/sys/service/paper_contract_prices.py',
    'tests/unit/service/test_native_paper_contract_prices.py',
]
def run(args, **kwargs):
    return subprocess.run(args, cwd=W, check=True, **kwargs)

env = os.environ.copy()
env['MYPYPATH'] = str(W/'src')
results=[]
for label, args in (
    ('SOURCE_TEST_RUFF8', ['-m', 'ruff', 'check', *files]),
    ('SOURCE_TEST_FORMAT8', ['-m', 'ruff', 'format', '--check', *files]),
    ('SOURCE_TEST_MYPY8', ['-m', 'mypy', '--config-file', 'pyproject.toml', '--strict', *files]),
):
    command=[str(PY), '-I', '-X', 'utf8', *args]
    result=subprocess.run(command, cwd=W, env=env, capture_output=True)
    log=Q/(label+'.log')
    log.write_bytes(result.stdout+result.stderr)
    results.append({'label':label,'command':command,'exit':result.returncode,'log':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
    if result.returncode:
        raise RuntimeError((label,result.stdout.decode('utf-8',errors='replace'),result.stderr.decode('utf-8',errors='replace')))
run(['C:/Python314/python.exe','-I','-X','utf8',str(Q/'prove_whole_source_e11.py')])
proof_path=Q/'SOURCE_AND_TEST_PROOF_E11.json'
proof=json.loads(proof_path.read_text(encoding='utf-8'))
statics={'grade':'STATIC_ONLY_GREEN8','files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in files},'mypy_path':str(W/'src'),'checks':results,'native':'6_NEW_UNRUN','proof_sha256':hashlib.sha256(proof_path.read_bytes()).hexdigest()}
(Q/'SOURCE_STATIC_RESULTS_E11.json').write_text(json.dumps(statics,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
lines=text.splitlines(keepends=True)
summaries=[i for i,line in enumerate(lines) if line.startswith('- E11: مصدر سعر العقد')]
nows=[i for i,line in enumerate(lines) if line.startswith('E11 NATIVE CONTRACT PRICE SOURCE WIP CHECKPOINT:')]
rows=[i for i,line in enumerate(lines) if line.startswith('| P5 native raw1m contract-price publication |')]
assert list(map(len,(summaries,nows,rows)))==[1,1,1]
lines[summaries[0]]='- E11: مصدر سعر العقد الخام واختباراته الجديدة مكتوبة؛ الفحص الساكن للملفات الثمانية ناجح. التحديث الجاري قيمة سعرية مستقلة لا تدخل القرار أو المؤشرات، ومهلة السعر الأصلية ثابتة. الحالات الست الجديدة لم تعمل بعد؛ المراجعة والبوابة والقبول الفعلي باقية.\n'
lines[nows[0]]='E11 NATIVE CONTRACT PRICE SOURCE+TEST FREEZE: /root/e11_takeover / Root01a187fc / win-naji, codex/p5-native-contract-price from773; leases22daa+00c855+e9c7228c. Seven source files +NEW whole native test authored; Ruff/format/strictmypy8 GREEN with actualW src. SOURCE_AND_TEST_PROOF_E11.json proves268 other old function AST exact and16 exact changed-node/field inverses; ClockBinding whole original prefix byteexact. SAME original decoded KlineEvent/Receipt/frame/serving IngestSource+generation+sequence joins actual original publisher CAS; scalar SERIES(symbol,CONTRACT_PRICE) shares actual1500-bar immutable history. Witness retains exact installed price/body +existing CANDLE_BINDING fence stamp only, not unrelated Root/governing pointer. Original public/durable candle paths skip native-only scalar via defining native predicate. Consumer uses defining privateClock originals (not late aliases), exact Source/Hub/Repo/SystemClock and finite Code/globals/descriptor/lifetime fences. New6 cases UNRUN: one actual GR1/nativeClock/HTTP-WS/SystemClock/closed+forming/maxhistory/foreign-copy-counter-handler-replay-repair-age-future/lifetime scenario +5 isolated real-import privatewrapper/sharedguard donor0 controls. No age/restamp/feed/API/financial/ENTRY/READY change; product imports/native0. Earlier Ruff preparation failure/recovery/sourceWIP preserved. Current defaultPG+Root ONE integrated review/native+whole5/6 OPEN. Sync27098/status6471 retainedLOCK_HELD/liveholder/nooverride/mirrorsUNCONFIRMED; source pushed. NEXT: frozen currentPG, Root review+new6/actuallyaffected original paths; no health38/profile31/old7/104 replay. Root owns health result carrier13884; a117 unchanged.\n'
lines[rows[0]]='| P5 native raw1m contract-price publication | E11 /root/e11_takeover / Root review+native / win-naji | SOURCE+TEST8/static8GREEN; exact268oldfunction+16inverse/prefix proof. Actual raw1m lineage/CAS pricewitness and separate scalar scope; no closed-history cloning/repair or age change. NEW6 allUNRUN; currentPG/Root integratedreview/native/whole acceptance OPEN. Evidence native-contract-price-v1/SOURCE_AND_TEST_PROOF_E11.json +SOURCE_STATIC_RESULTS_E11.json. |\n'
hf.write_text(''.join(lines),encoding='utf-8',newline='')
run(['git','diff','--check'])
run(['git','add',*files,'docs/HANDOFF.md'])
run(['git','commit','-m','Bind native raw1m price DATA and add genuine owner lineage controls'])
run(['git','push'])
head=run(['git','rev-parse','HEAD'],capture_output=True,text=True).stdout.strip()
status=run(['git','status','--porcelain'],capture_output=True,text=True).stdout
assert not status,status
ready={'grade':'SOURCE_STATIC_FROZEN_NOT_NATIVE_ACCEPTANCE','head':head,'worktree':str(W),'branch':'codex/p5-native-contract-price','files':statics['files'],'proof':str(proof_path),'proof_sha256':statics['proof_sha256'],'statics':results,'selectors':proof['literal_selectors'],'new_cases':6,'current_pregate':'NEXT_REQUIRED','review':'Root integrated pending','native':'ALL6_UNRUN','remaining':'Root review/currentPG/native+affected original checks; integration/fullgates/deployment/whole5/6 OPEN'}
(Q/'FROZEN_SOURCE_AND_TEST_E11.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps(ready,indent=2))
