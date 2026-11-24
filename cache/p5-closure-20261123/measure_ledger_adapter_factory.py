"""Measure the exact schema constructor within the already measured capture_source path."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,subprocess,sys
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');canon=Path('C:/Users/NSDAA/CRYPTO')
sys.path.insert(0,str(canon/'_wf/claude-85437152'))
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
wf=module('w',canon/'_wf/claude-85437152/qualify.py');g=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py');capacity=module('capacity',root/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py')
label='DIAG-P5-LEDGER-ADAPTER-FACTORY-97bd3d-B';head='97bd3d752ffd97a68c971750e651315f61df9ece';parent=canon/'.cache/integration/frozen';frozen=parent/label;out=canon/'.cache/integration/p5-continuity-20261124/ledger-adapter-factory'/label
code='''import sys,json,time
sys.path.insert(0,"/work/src")
from pydantic import TypeAdapter
from trader_domain.risk_reservations import ReservationLedger
rows=[]
for index in range(5):
 wall=time.perf_counter_ns();cpu=time.thread_time_ns()
 adapter=TypeAdapter(ReservationLedger)
 rows.append({"sample":index,"thread_cpu_ns":time.thread_time_ns()-cpu,"wall_ns":time.perf_counter_ns()-wall})
print("ADAPTER-FACTORY-MEASUREMENT "+json.dumps({"class":"trader_domain.risk_reservations.ReservationLedger","scope":"CONSTRUCTOR_ONLY_AFTER_IMPORT_NO_DATA_OR_PRODUCT_CALLS","samples":rows}))
'''
mode=sys.argv[1]
if mode=='prepare':
 state=wf.receipt.ident(root);assert state['head']==head and not state['status_porcelain']
 out.mkdir(parents=True,exist_ok=False);capacity.docker_capacity(out,'prepare-capacity')
 assert frozen.resolve().parent==parent.resolve() and not wf.receipt.present(frozen)
 result=g.runner(['git','-C',str(root),'worktree','add','--detach',str(frozen),head]);(out/'add.stdout.txt').write_bytes(result.stdout);(out/'add.stderr.txt').write_bytes(result.stderr)
 before=wf.receipt.ident(frozen);assert before['head']==head and before['detached'] and not before['status_porcelain']
 (out/'plan.json').write_text(json.dumps({'head':head,'label':label,'before':before,'code':code,'code_sha256':hashlib.sha256(code.encode()).hexdigest(),'scope':'DIAGNOSTIC_NOT_QUALIFYING','purpose':'Partition measuredcapture_source CPU before any proposed TypeAdapter cache; actual native parent-stage/load baseline already8926 recorded. No DATA fixture, SQL, write, production clock or guards.'},indent=2)+'\n',encoding='utf-8')
elif mode=='run':
 plan=json.loads((out/'plan.json').read_text(encoding='utf-8'));capacity.docker_capacity(out,'dispatch-capacity')
 exit_code,_=wf.receipt.run_receipted(frozen,label,['run','--label',label,'--','/opt/venv/bin/python','-c',code],diagnostic=True,expected=plan['before']);raise SystemExit(exit_code)
elif mode=='finish':
 plan=json.loads((out/'plan.json').read_text(encoding='utf-8'));receipt=json.loads((canon/'.cache/integration/receipts'/(label+'.json')).read_text(encoding='utf-8'))
 assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
 assert wf.terminal_summary(frozen,argparse.Namespace(label=label,target='x86'),receipt)
 actual=subprocess.run(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{json .}}'],capture_output=True);assert actual.returncode==0 and not actual.stdout.strip()
 (out/'owned-docker-after.stdout.txt').write_bytes(actual.stdout);(out/'owned-docker-after.stderr.txt').write_bytes(actual.stderr)
 archive,digest=wf.archive_logs(out,frozen,label);(out/'archive.json').write_text(json.dumps({'path':str(archive),'sha256':digest})+'\n',encoding='utf-8')
 wf.cleanup(frozen,parent,root,plan['before']);(out/'cleanup.json').write_text(json.dumps({'removed':not wf.receipt.present(frozen),'exit':receipt['exit'],'qualified':False})+'\n',encoding='utf-8');print(json.dumps({'archive':digest,'exit':receipt['exit'],'removed':True}))
else: raise ValueError(mode)
