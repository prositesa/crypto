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
Q=P/'admin-clock-alias-remedy-v1'
Q.mkdir(exist_ok=True)
BEFORE='dc75a5b43b395b678cd5497e48f80a4e54271786'
SOURCE='src/trader/admin/ctl/market_source.py'
TEST='tests/unit/service/test_native_paper_contract_prices.py'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
def functions(raw):
    result={}
    def visit(tree,prefix=''):
        for node in getattr(tree,'body',()):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name=prefix+node.name
                if not isinstance(node,ast.ClassDef):
                    result[name]=ast.dump(node,include_attributes=False)
                visit(node,name+'.')
    visit(ast.parse(raw.decode('utf-8')))
    return result
fixed={}
for relative,expected in (
    (SOURCE,{'_make_contract_source_context','_make_contract_source_context.context'}),
    (TEST,{'_closed_reader_controls'}),
):
    old=functions(git('show',BEFORE+':'+relative))
    now=functions((W/relative).read_bytes())
    assert old.keys()<=now.keys()
    changed={name for name in old if old[name]!=now[name]}
    assert changed==expected,(relative,changed)
    fixed[relative]={'old_nodes_changed_only':sorted(changed),'all_other_old_function_AST_exact':True,'added_functions':sorted(now.keys()-old.keys())}
old_test=ast.parse(git('show',BEFORE+':'+TEST).decode('utf-8'))
new_test=ast.parse((W/TEST).read_text(encoding='utf-8'))
def constant(tree,name):
    return next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))
assert constant(old_test,'_PREIMPORT_CLOCK_CONTROL')==constant(new_test,'_PREIMPORT_CLOCK_CONTROL')
compile(constant(new_test,'_PREIMPORT_ADMIN_ALIAS_CONTROL'),'<genuine-native-admin-alias-child>','exec')
for helper in ('_native_bundle_values','_nq_root_context','_nq_paper_bundle_current'):
    assert functions(git('show',BEFORE+':'+SOURCE))[helper]==functions((W/SOURCE).read_bytes())[helper]
fixed_proof={'grade':'PRICE_IR_01_FIXED_SOURCE_ONLY','original_review':str(P/'INTEGRATED_REVIEW_FFDB_OPEN1_SOURCE_ONLY.json'),'review_sha256':hashlib.sha256((P/'INTEGRATED_REVIEW_FFDB_OPEN1_SOURCE_ONLY.json').read_bytes()).hexdigest(),'before_head':BEFORE,'delta':fixed,'old_helpers_and_ABI':'original native-values/root-context/current helper AST exact; no body edits','controls':'Each actual admin alias changed before first price consumer import on genuine original SystemClock/Core/GR1/nativeClock/Source; original healthy owner binding restored. Same real-price control covers each alias after binding, donor delegates valid original DATA but must never execute. Whole original6 retained +new2 =8ALLUNRUN. New children reuse existing whole-process600s bound; all original Writer/async30s/price4s remain exact.','native':'ALL8_UNRUN_NO_PRE_FIX_NATIVE_RED'}
(Q/'FIXED_DELTA_PROOF_E11.json').write_text(json.dumps(fixed_proof,indent=2)+'\n',encoding='utf-8')
proof_script=(P/'prove_whole_source_e11.py').read_text(encoding='utf-8')
assert 'assert len(tests) == 2' in proof_script
proof_script=proof_script.replace('assert len(tests) == 2','assert len(tests) == 3')
proof_script=proof_script.replace("proof['case_count'] = 1 + len(parameters[0]['values'])", "proof['case_count'] = 1 + sum(len(row['values']) for row in parameters)")
proof_script=proof_script.replace("assert proof['case_count'] == 6", "assert proof['case_count'] == 8")
proof_script=proof_script.replace("'ALL6_UNRUN'", "'ALL8_UNRUN'")
proof_script=proof_script.replace('ALL native6 UNRUN','ALL native8 UNRUN')
(Q/'prove_whole_source_e11.py').write_text(proof_script,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-X','utf8',str(Q/'prove_whole_source_e11.py')],cwd=W,check=True)
proof_path=Q/'SOURCE_AND_TEST_PROOF_E11.json'
proof=json.loads(proof_path.read_text(encoding='utf-8'))
files=[row['path'] for row in proof['files']]
env=os.environ.copy()
env['MYPYPATH']=str(W/'src')
checks=[]
for label,args in (
    ('SOURCE_TEST_RUFF8',['-m','ruff','check',*files]),
    ('SOURCE_TEST_FORMAT8',['-m','ruff','format','--check',*files]),
    ('SOURCE_TEST_MYPY8',['-m','mypy','--config-file','pyproject.toml','--strict',*files]),
):
    command=[str(R/'.venv/Scripts/python.exe'),'-I','-X','utf8',*args]
    result=subprocess.run(command,cwd=W,env=env,capture_output=True)
    log=Q/(label+'.log')
    log.write_bytes(result.stdout+result.stderr)
    checks.append({'label':label,'exit':result.returncode,'command':command,'log':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
    if result.returncode:
        raise RuntimeError((label,result.stdout.decode('utf-8',errors='replace'),result.stderr.decode('utf-8',errors='replace')))
(Q/'STATIC_RESULTS_E11.json').write_text(json.dumps({'grade':'STATIC_GREEN8_ONLY','checks':checks,'native':'ALL8_UNRUN'},indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines(keepends=True)
now=[i for i,l in enumerate(lines) if l.startswith('E11 NATIVE CONTRACT PRICE ALIAS REMEDY CLAIM:')]
row=[i for i,l in enumerate(lines) if l.startswith('| P5 native raw1m contract-price publication |')]
summary=[i for i,l in enumerate(lines) if l.startswith('- E11: مراجعة مسودةPR167')]
assert len(now)==len(row)==len(summary)==1
lines[now[0]]='E11 NATIVE CONTRACT PRICE ALIAS REMEDY SOURCE FREEZE: /root/e11_takeover / Root01a187fc / win-naji, SAME PR167/branch codex/p5-native-contract-price; precodeclaim198971f91 pushed then normalSync22466 terminalLOCK_HELD/nooverride/mirrorsUNCONFIRMED. PRICE-IR-01 integratedP2 OPEN1 historicalsourceffdb/carrierdc75/reviewa0a5 retained. Exact finite guard in NEW context compares BOTH actual admin namespace aliases is_native_paper_market_bundle/native_paper_market_bundle_values to defining _CONTRACT_CLOCK_ROLES originals BEFORE old native-values/root-context/current calls. All old helper bodies/ABI/source ownership/math/age/legacy paths AST exact. Same Rule59 actual global-operand clarification. Original6 cases/oracles preserved, helper extended actual bound-price alias donor0+healthyread restoration; NEW2 real interpreter controls construct original SystemClock/Core/GR1/nativeClock/Source BEFORE alias change/first price import, same genuine healthy binding restored. Shared whole-process600s existing helper only; original Writer/async30s/price4s unchanged. Whole7source+test Ruff/format/strictmypy8 GREEN; old268+16inverse/originalClockprefix exact. Evidence admin-clock-alias-remedy-v1/{SOURCE_AND_TEST_PROOF_E11,FIXED_DELTA_PROOF_E11,STATIC_RESULTS_E11}.json. Native8ALLUNRUN/no fabricatedbeforeRED; historicalPGffdbGREEN171 preserved, currentPG NEXT. SAME reviewer remedy closure then Root nativequeue/affectedinputs/fullintegration/phase5/6 OPEN. NEXT currentPG/newheadfreeze, SAME review follow-up (no duplicate review/new expansion/no authornative).\n'
lines[row[0]]='| P5 native raw1m contract-price publication | E11 /root/e11_takeover / SAME reviewer/Root native / win-naji | PRICE-IR-01 finite alias guard+genuine beforeimport/afterbinding controls authored; static8/inverse268+16 GREEN. Original6 preserved +new2 =8ALLUNRUN. CurrentPG/SAMEreviewclosure/native/whole5/6 OPEN. Proof admin-clock-alias-remedy-v1; historical ffdb/reviewOPEN1/PG retained. |\n'
lines[summary[0]]='- E11: إصلاح مرجعي الساعة فيPR167 مكتوب وفحوص الملفات الثمانية ناجحة. ضوابط قبل الاستيراد تستخدم GR1 وساعة وSource أصلية، ومعها استعادة القراءة بعد الربط؛ الحالات الثماني لم تعمل بعد. فحص ما قبل البوابة الجديد وإغلاق نفس المراجعة والتشغيل الفعلي باقية.\n'
hf.write_text(''.join(lines),encoding='utf-8',newline='')
changed=git('diff','--name-only').decode().splitlines()
assert set(changed)=={SOURCE,TEST,'AGENTS.md','docs/HANDOFF.md'},changed
subprocess.run(['git','diff','--check'],cwd=W,check=True)
for args in (['add',*changed],['commit','-m','Fence actual admin clock aliases before native price helper calls'],['push']):
    subprocess.run(['git',*args],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip()
assert not git('status','--porcelain')
ready={'grade':'SAME_PRICE_IR_01_SOURCE_REMEDY_FROZEN_NOT_NATIVE_ACCEPTANCE','head':head,'worktree':str(W),'proof':str(proof_path),'proof_sha256':hashlib.sha256(proof_path.read_bytes()).hexdigest(),'fixed_delta':str(Q/'FIXED_DELTA_PROOF_E11.json'),'fixed_delta_sha256':hashlib.sha256((Q/'FIXED_DELTA_PROOF_E11.json').read_bytes()).hexdigest(),'checks':checks,'selectors':proof['literal_selectors'],'case_count':8,'old6':'Preserved UNRUN; actual helper adds both alias restrictive controls, old whole case+old5child selector/payload/oracles exact','new2':'Fresh native interpreter genuine GR1/Clock/Source before first consumer import; both alias donor0/healthy binding restoration','current_pregate':'NEXT','review':'SAME reviewer PRICE-IR-01 closure pending','native':'ALL8_UNRUN','pr':'https://github.com/prositesa/crypto/pull/167','sync':'22466 LOCK_HELD; branch pushed; mirrorsUNCONFIRMED/nooverride'}
(Q/'REVIEW_READY_E11.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'ready':str(Q/'REVIEW_READY_E11.json'),'sha256':hashlib.sha256((Q/'REVIEW_READY_E11.json').read_bytes()).hexdigest(),'native':'ALL8_UNRUN'},indent=2))
