"""Qualify the tool-selected H3 delta on exact current product/H3 inputs."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys

sys.dont_write_bytecode=True
ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
HEAD='7e2838cc6e33be51d3b06f397e8c8be823f7d04d'
BASE='66c41697261b75bc448963fbf715cef07573b12e'
PG_HEAD='7e2838cc6e33be51d3b06f397e8c8be823f7d04d'
PARENT=CANON/'.cache/integration/frozen'
AREA=CANON/'.cache/integration/p5-continuity-20261124/cycle-current-a1-qualification'
sys.path.insert(0,str(CANON/'_wf/claude-85437152'))
spec=importlib.util.spec_from_file_location('wf',CANON/'_wf/claude-85437152/qualify.py')
wf=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=wf
spec.loader.exec_module(wf)
gs=importlib.util.spec_from_file_location('g',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
guard=importlib.util.module_from_spec(gs)
gs.loader.exec_module(guard)

def git(*args):
    return guard.git(ROOT,*args)

def docker(leg,when,out):
    args=['docker','ps','--format','{{json .}}']
    if when=='after': args.insert(2,'-a')
    result=subprocess.run(args,capture_output=True,timeout=60)
    (out/('docker-'+when+'.stdout.txt')).write_bytes(result.stdout)
    (out/('docker-'+when+'.stderr.txt')).write_bytes(result.stderr)
    assert result.returncode==0
    rows=[json.loads(line) for line in result.stdout.decode('utf-8').splitlines()]
    if when in ('before','dispatch'):
        def other(row):
            labels=row.get('Labels','')
            return any(('trader.linux-gate.label='+tag) in labels for tag in ('P6-','P7-','DIAG-P6-','DIAG-P7-','PRE-P6-','PRE-P7-'))
        own_or_unknown=[row for row in rows if not other(row)]
        assert len(rows)<6 and len(own_or_unknown)<4,'Root4/global6 actualDockercapacityrefused'
    else:
        assert not any(label(leg).casefold() in json.dumps(row).casefold() for row in rows)
    (out/('docker-'+when+'.json')).write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'rows':rows},indent=2)+'\n',encoding='utf-8')

def label(leg): return 'P5-CYCLE-CURRENT-7e2838-'+leg
def paths(leg):
    return PARENT/label(leg),AREA/label(leg)

def prepare(leg):
    frozen,out=paths(leg)
    pg_dir=CANON/'.cache/integration/p5-continuity-20261124/integrated-p5-current/PG-P5-COMBINED-7e2838'
    pg=json.loads((pg_dir/'result.json').read_text(encoding='utf-8'))
    pg_plan=json.loads((pg_dir/'plan.json').read_text(encoding='utf-8'))
    assert pg['head']==PG_HEAD and pg['exit']==0 and wf.receipt.unchanged(pg['before'],pg['after'])
    assert not git('diff',HEAD,PG_HEAD,'--','src','scripts','tests')
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==sha for p,sha in pg_plan['tools'].items())
    assert frozen.resolve().parent==PARENT.resolve() and not frozen.exists()
    out.mkdir(parents=True,exist_ok=False)
    docker(leg,'before',out)
    result=guard.runner(['git','-C',str(ROOT),'worktree','add','--detach',str(frozen),HEAD])
    (out/'worktree-add.stdout.txt').write_bytes(result.stdout)
    (out/'worktree-add.stderr.txt').write_bytes(result.stderr)
    before=wf.receipt.ident(frozen)
    assert before['head']==HEAD and before['detached'] and not before['status_porcelain']
    args=['C:/Python314/python.exe','-I',str(CANON/'_wf/claude-85437152/pregate.py'),str(frozen),'--base',BASE,'--affected-only']
    reused_scope=None
    scope=subprocess.run(args,cwd=frozen,capture_output=True,text=True,encoding='utf-8')
    (out/'scope.stdout.txt').write_text(scope.stdout,encoding='utf-8')
    (out/'scope.stderr.txt').write_text(scope.stderr,encoding='utf-8')
    assert scope.returncode==0 and 'PREGATE GREEN ' in scope.stdout
    required=wf.receipt.selected_scope(scope.stdout,leg,native=False)
    expected=['tests/unit/config/test_native_history_architecture.py']
    assert required==expected,(leg,required)
    plan={'scope':'AUTHORITATIVE_AFFECTED_DELTA_CYCLE_A1_ONLY_NOT_PHASE','head':HEAD,'base':BASE,'label':label(leg),'leg':leg,'target':'x86','before':before,
          'required':required,'full_static_reused':{'head':PG_HEAD,'exit':0,'all_product_scripts_and_tests_byte_identical':True,'only_out_of_scope_difference':None,'tool_hashes_equal':True,'archive':'6613aea7928b70cdc217d58a4f8e191ce616101e15503de3d6c4245b539af55a'},
          'pre_args':args,'identical_tree_scope_reused':reused_scope,'phase_acceptance':False}
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')

def run(leg):
    frozen,out=paths(leg)
    plan=json.loads((out/'plan.json').read_text(encoding='utf-8'))
    docker(leg,'dispatch',out)
    pre=subprocess.CompletedProcess(plan['pre_args'],0,(out/'scope.stdout.txt').read_text(encoding='utf-8'),(out/'scope.stderr.txt').read_text(encoding='utf-8'))
    return wf.receipt.run_receipted(frozen,label(leg),['pytest','--leg',leg,'--label',label(leg),'--',*plan['required']],delta=BASE,pre=pre,expected=plan['before'])[0]

def finish(leg):
    frozen,out=paths(leg)
    plan=json.loads((out/'plan.json').read_text(encoding='utf-8'))
    receipt=json.loads((CANON/'.cache/integration/receipts'/(label(leg)+'.json')).read_text(encoding='utf-8'))
    assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert wf.receipt.unchanged(plan['before'],receipt['before']) and wf.receipt.unchanged(plan['before'],receipt['after'])
    assert wf.terminal_summary(frozen,argparse.Namespace(label=label(leg),target='x86'),receipt)
    summary=json.loads(next((frozen/'.cache/linux-gate'/label(leg)).glob('run-*/summary.json')).read_text(encoding='utf-8'))
    (out/'terminal-summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    docker(leg,'after',out)
    archive,digest=wf.archive_logs(out,frozen,label(leg))
    (out/'archive.json').write_text(json.dumps({'path':str(archive),'sha256':digest})+'\n',encoding='utf-8')
    wf.cleanup(frozen,PARENT,ROOT,plan['before'])
    assert not frozen.exists()
    (out/'cleanup.json').write_text(json.dumps({'removed':True,'owned_containers_absent':True,'exit':receipt['exit'],'phase_acceptance':False})+'\n',encoding='utf-8')
    print(json.dumps({'leg':leg,'exit':receipt['exit'],'archive':digest,'frozen_removed':True}))

if __name__=='__main__':
    mode,leg=sys.argv[1:]
    assert leg=='A'
    if mode=='prepare': prepare(leg)
    elif mode=='run': raise SystemExit(run(leg))
    elif mode=='finish': finish(leg)
    else: raise ValueError(mode)
