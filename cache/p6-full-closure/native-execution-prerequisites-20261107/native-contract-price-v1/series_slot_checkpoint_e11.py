from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-contract-price'
P=Path(__file__).parent
Q=P/'series-slot-remedy-v1'
Q.mkdir(exist_ok=True)
OLD='7496a219d2d4f35ed4262c749dfb1e3142a56f2a'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
def functions(raw):
    tree=ast.parse(raw.decode('utf-8'))
    return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
source='src/trader/sys/service/paper_contract_prices.py'
test='tests/unit/service/test_native_paper_contract_prices.py'
delta={}
for relative,allowed in ((source,{'_price_scope'}),(test,{'_closed_reader_controls'})):
    before=functions(git('show',OLD+':'+relative))
    after=functions((W/relative).read_bytes())
    assert before.keys()==after.keys()
    changed={name for name in before if before[name]!=after[name]}
    assert changed==allowed,(relative,changed)
    delta[relative]={'changed_only':sorted(changed),'all_other_function_AST_exact7496':True}
(Q/'FIXED_DELTA_INVERSE.json').write_text(json.dumps({'grade':'SOURCE_ONLY_NO_NATIVE_CAUSE_CLAIM','before_source':OLD,'delta':delta,'cause':'SERIES_SLOT_SELF_REVIEW_E11.json in parent','code':'defining original descriptor/type/class slot check before __get__; no donated property executes; same real-owner restoration'},indent=2)+'\n',encoding='utf-8')
oldproof=(P/'prove_whole_source_e11.py').read_bytes()
(Q/'prove_whole_source_e11.py').write_bytes(oldproof)
subprocess.run(['C:/Python314/python.exe','-I','-X','utf8',str(Q/'prove_whole_source_e11.py')],cwd=W,check=True)
files=[p['path'] for p in json.loads((Q/'SOURCE_AND_TEST_PROOF_E11.json').read_text(encoding='utf-8'))['files']]
env=os.environ.copy()
env['MYPYPATH']=str(W/'src')
checks=[]
for label,args in (
    ('SOURCE_TEST_RUFF8',['-m','ruff','check',*files]),
    ('SOURCE_TEST_FORMAT8',['-m','ruff','format','--check',*files]),
    ('SOURCE_TEST_MYPY8',['-m','mypy','--config-file','pyproject.toml','--strict',*files]),
):
    command=[str(R/'.venv/Scripts/python.exe'),'-I','-X','utf8',*args]
    run=subprocess.run(command,cwd=W,env=env,capture_output=True)
    log=Q/(label+'.log')
    log.write_bytes(run.stdout+run.stderr)
    checks.append({'label':label,'exit':run.returncode,'command':command,'log':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
    if run.returncode:
        raise RuntimeError((label,run.stdout.decode('utf-8',errors='replace'),run.stderr.decode('utf-8',errors='replace')))
(Q/'STATIC_RESULTS_E11.json').write_text(json.dumps({'grade':'STATIC_ONLY_GREEN8','checks':checks,'native':'ALL6_UNRUN'},indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines(keepends=True)
nows=[i for i,line in enumerate(lines) if line.startswith('E11 NATIVE CONTRACT PRICE SOURCE+TEST CURRENT_PG FREEZE:')]
rows=[i for i,line in enumerate(lines) if line.startswith('| P5 native raw1m contract-price publication |')]
summary=[i for i,line in enumerate(lines) if line.startswith('- E11: مصدر سعر العقد الخام')]
assert list(map(len,(nows,rows,summary)))==[1,1,1]
lines[nows[0]]=lines[nows[0]].replace('SOURCE+TEST CURRENT_PG FREEZE:','SERIES-SLOT SOURCE FREEZE:').replace('Current defaultPG_PRICE_7496 actualGREEN171/CLEAN/unchanged tool+plans+source at7496;', 'HISTORICAL defaultPG_PRICE_7496 GREEN171/CLEAN/unchanged at7496 retained before new source-only series-field finding/remedy; currentPG NEXT.').replace('cumulative510files/490py affected command retained,', 'Historical cumulative510files/490py affected command retained,').replace('NEXT: Root ONE source review+new6/actuallyaffected original paths on frozen source7496;', 'Self-review finding dynamic OwnedSeries.contract_price getter remedied: exact defining _CONTRACT_SERIES_SLOTS owner/class slot check then original descriptor __get__, no dynamic field lookup. Same real-owner property returning actual price pointer refuses before donor and healthy restoration retained; same Rule59 DATA clarification, no new framework/nativeRED. All other service functions and actual whole native case/child bodies AST exact7496; current static8/inverse268+16 GREEN in series-slot-remedy-v1. NEXT: currentPG then Root ONE integrated source review/new6+actuallyaffected original paths;')
lines[rows[0]]=lines[rows[0]].replace('CurrentPG7496GREEN171/CLEAN;', 'HistoricalPG7496GREEN171/CLEAN; source-only series slot/getter finding fixed+same-owner donor0 control, current static8/inverseGREEN/currentPG NEXT;').replace('source7496, HF-only resultcarrier qualified.', 'old7496 preserved; current series-slot-remedy-v1 checkpoint not native accepted.')
lines[summary[0]]='- E11: مصدر سعر العقد الخام واختباراته الست مكتوبة وفحوص الملفات الثمانية الساكنة ناجحة. أُصلح من مراجعة المصدر فحص واصف حقل السعر قبل القراءة وأضيف ضابط عدم تشغيل الخاصية المزروعة. فحص ما قبل البوابة الجديد والمراجعة والتشغيل الفعلي باقية؛ PR167 مسودة.\n'
hf.write_text(''.join(lines),encoding='utf-8',newline='')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
changed=git('diff','--name-only').decode().splitlines()
assert set(changed)=={'AGENTS.md','docs/HANDOFF.md',source,test},changed
subprocess.run(['git','add',*changed],cwd=W,check=True)
subprocess.run(['git','commit','-m','Guard native price series slot before any dynamic getter'],cwd=W,check=True)
subprocess.run(['git','push'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip()
assert not git('status','--porcelain')
proof=Q/'SOURCE_AND_TEST_PROOF_E11.json'
ready={'grade':'SOURCE_STATIC_FROZEN_NATIVE_UNRUN','head':head,'worktree':str(W),'source_scope':'Same7source+whole NEWtest; sole delta versus7496 _price_scope+new defining-descriptor metadata and same-owner property helper; AGENTS/HF only otherwise','proof':str(proof),'proof_sha256':hashlib.sha256(proof.read_bytes()).hexdigest(),'checks':checks,'fixed_delta':str(Q/'FIXED_DELTA_INVERSE.json'),'case_count':6,'native':'ALL6_UNRUN','current_pregate':'NEXT','review':'Root ONE integrated SOURCE pending','pr':'https://github.com/prositesa/crypto/pull/167','remaining':'CurrentPG/Root source review/native6+affected original architecture/callees/fullgates/integration/phase5/6 acceptance OPEN'}
(Q/'REVIEW_READY_E11.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'ready':str(Q/'REVIEW_READY_E11.json'),'sha256':hashlib.sha256((Q/'REVIEW_READY_E11.json').read_bytes()).hexdigest(),'native':'ALL6_UNRUN'},indent=2))
