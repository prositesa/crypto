import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-paper-system-settings'; Q=Path(__file__).parent
BASE='7305554b2a004cdde476e38533cc408a360fb8d0'
FILES=['src/trader/adapters/paper/venue.py','src/trader/risk/engine.py','src/trader/risk/native_paper.py',
       'src/trader/sys/service/paper_financial_source.py','src/trader/sys/service/paper_order_records.py','src/trader/sys/service/paper_settings.py']
def run(*args,env=None):
    r=subprocess.run(args,cwd=W,env=env,capture_output=True)
    if r.returncode: raise RuntimeError(r.stdout.decode('utf-8','replace')+r.stderr.decode('utf-8','replace'))
    return r.stdout
def nodes(raw):
    source=raw.decode('utf-8'); lines=source.splitlines(keepends=True); result={}
    def walk(body,prefix=''):
        for n in body:
            if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+n.name
                if not isinstance(n,ast.ClassDef): result[name]=(ast.dump(n,include_attributes=False),''.join(lines[n.lineno-1:n.end_lineno]))
                walk(n.body,name+'.')
    walk(ast.parse(source).body); return result
assert run('git','rev-parse','HEAD').decode().strip()==BASE
allowed={
'src/trader/adapters/paper/venue.py':{'PaperVenue._local_clock','PaperVenue.set_leverage'},
'src/trader/risk/engine.py':{'_read_native_paper_setting_inputs','_complete_native_paper_setting_read'},
'src/trader/risk/native_paper.py':{'_complete_native_paper_journal_issuer'},
'src/trader/sys/service/paper_order_records.py':{'NativePaperOrderRecords.begin_settings','NativePaperOrderRecords.end_settings','NativePaperOrderRecords.enter_system','_system_stage','_system_outcome_json'},
'src/trader/sys/service/paper_settings.py':set(),
'src/trader/sys/service/paper_financial_source.py':{
'NativePaperFinancialSource.economic_in_task','NativePaperFinancialSource.capture_economic_clock','NativePaperFinancialSource.context','NativePaperFinancialSource.submit_economic','NativePaperFinancialSource._run_economic','NativePaperFinancialSource.enroll_economic','NativePaperFinancialSource._prepare_economic_commit','NativePaperFinancialSource.latest','NativePaperFinancialSource.install','_economic_worker_current','_economic_operation_current'}}
proof={'grade':'ACTUAL_SYSTEM_SETTING_FLOW_SOURCE_WIP_NOT_READY','base':BASE,'native':0,'modules':[],
       'statics':[],'genuine_positive':'UNRUN; UID authors actual controlled native P4 fixture',
       'open':['genuine approved P4→setting FULL→readback/audit→OUTCOME control',
               'closed port foreign/copied/code/withdrawal controls and source integrated review',
               'new Risk read/Plan defining-role alias inventory before source-ready',
               'PAPER SYSTEM restart recovery with no stage/CREATED cleanup exact producer',
               'current pre-gate / focused native / final one train / default composition']}
for rel in FILES:
    old=run('git','show',f'{BASE}:{rel}'); current=(W/rel).read_bytes(); before,after=nodes(old),nodes(current)
    changed=[n for n in before if before[n]!=after.get(n)]
    assert set(changed)<=allowed[rel],(rel,changed)
    proof['modules'].append({'path':rel,'sha256':hashlib.sha256(current).hexdigest(),'declared_changed_old':changed,
                             'old_function_byte_ast_exact':len(before)-len(changed),'new_functions':sorted(set(after)-set(before))})
assert not run('git','diff','--name-only',BASE,'--','src/trader/store','src/trader_domain')
assert not run('git','diff','--name-only',BASE,'--','tests')
proof['unchanged_inputs']={'all_Store': 'exact own730/de8 supplier; UID owns', 'all_Domain':'exact own730; original financial math unchanged',
                           'all_tests':'exact730, existing22newcontrols UNRUN'}
env=dict(os.environ,MYPYPATH=str(W/'src'))
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*FILES]),
                    ('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES]),
                    ('mypy',[str(R/'.venv/Scripts/mypy.exe'),*FILES,'--follow-imports=silent'])]:
    output=run(*args,env=env); p=Q/f'SETTING_FLOW_{label}.log'; p.write_bytes(output)
    proof['statics'].append({'argv':args,'exit':0,'path':str(p),'sha256':hashlib.sha256(output).hexdigest()})
hf=W/'docs/HANDOFF.md'; text=hf.read_text(encoding='utf-8')
line=next(x for x in text.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
text=text.replace(line,'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; actual coordinator.prepare→original SettingsWriter→genuine actor-owned SystemLedger→native TX1/TX2→original Venue.set_leverage/Core/economic FULL→actual Source physical receipt/result/readback/original audit→SYSTEM OUTCOME FULL now AUTHORED. Source setting READ is DATA-only on exact original coordinator Task, finance5part currentness/owner/lifetime protected, original pending P4/hash/H5/fresh packet+policy.fast explicit (no H1/fixedfalse). Setting fundingcut captured BEFORE original transition and preserved exactUTC; no age/restamp/budget/math change. Original read/write/report timeout keys bound, original PRIMARY receipt path stays separate. Ruff/format/mypy6 GREEN/source-only, Domain/UIDStore/alltests byteexact730; actual newgenuine/hostile/GC/cancel/recovery/native/currentPG/review/default remainOPEN. UID authors genuine controlled actual StageA/intake P4 fixture in owned ledger test; no fakeapproval/UNKNOWNOperating positive. Current H5 completion9828 and actual actor730 retained; new Risk read/Plan role alias/recovery inventory explicitly open before source-ready. No finaltrain/operational/ACK/default claim; sourceWIP checkpoint for parallel test work, not ready. Q SETTING_FLOW_SOURCE_WIP.json.',1)
row=next(x for x in text.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
text=text.replace(row,'| P5 native PAPER SYSTEM setting producer | E11 actor/Runtime/coordinator/Source/Risk; UID2Store+ledger genuine test; Rootreview/native | Actual complete normal source path AUTHORED (original SettingsWriter, genuine SYSTEM, LEVERAGE economic FULL/result/readback/audit, OUTCOME FULL); Ruff/format/mypy6 GREEN only. Domain/Store/test exact730; newgenuine+hostile/recovery/currentPG/native/integratedreview/default OPEN; role inventory explicit before ready. ONEfinaltrain only when truly ready. |',1)
line=next(x for x in text.splitlines() if x.startswith('- E11:'))
text=text.replace(line,'- E11: كُتب المسار الفعلي لإعداد الرافعة وحفظ نتيجتها وقراءتها وتدقيقها، وفحوص الملفات الستة الساكنة ناجحة. UID يجهّز اختبار موافقة P4 الحقيقي؛ الاختبار التشغيلي وضوابط الرفض والاستعادة والمراجعة والدمج النهائي ما زالت باقية، ولا تُحسب الكتابة وحدها قبولًا.',1)
hf.write_text(text,encoding='utf-8',newline='\n')
ag=W/'AGENTS.md'; ag.write_text(ag.read_text(encoding='utf-8')+'\nA pre-ENTRY setting consumes the actual latest P4 plus fresh H5/policy facts,\nnot a fictitious committed H1. Retain the real economic FULL before separately\ncommitting its typed result/readback/audit OUTCOME; target equality is not proof.\nContext-manager wrappers used in closed defining namespaces must retain the\nactual defining globals/Code, including cleanup of a failed aenter.\n',encoding='utf-8',newline='\n')
run('git','add',*FILES,'AGENTS.md','docs/HANDOFF.md'); run('git','diff','--cached','--check')
run('git','commit','-m','WIP compose original native PAPER setting and physical outcome flow')
proof['head']=run('git','rev-parse','HEAD').decode().strip(); run('git','push','origin','codex/p5-native-paper-system-settings')
raw=(json.dumps(proof,indent=2)+'\n').encode('utf-8'); (Q/'SETTING_FLOW_SOURCE_WIP.json').write_bytes(raw)
assert not run('git','status','--porcelain')
print(json.dumps({'head':proof['head'],'proof_sha256':hashlib.sha256(raw).hexdigest(),
                  'old_exact':sum(x['old_function_byte_ast_exact'] for x in proof['modules'])}))
