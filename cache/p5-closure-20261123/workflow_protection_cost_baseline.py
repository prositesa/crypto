"""Frozen diagnostic baseline on x86 or Phase5's own native target.

All receipts, Gate execution, archives and cleanup use the one shared toolchain.
Configuration is saved once after the actual source/review/full-static delivery.
"""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
NODE='tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat'
BASE='905abcc568d3c453d246d533acc8bfc4e333bc2e'
PARENT=CANON/'.cache/integration/frozen'
sys.path.insert(0,str(CANON/'_wf/claude-85437152'))

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    sys.modules[name]=value
    spec.loader.exec_module(value)
    return value

wf=module('cost_wf',CANON/'_wf/claude-85437152/qualify.py')
guard=module('cost_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')

def save(path,value):
    path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')

def docker_capacity(out,phase):
    result=subprocess.run(['docker','ps','--format','{{json .}}'],capture_output=True)
    (out/(phase+'.stdout.txt')).write_bytes(result.stdout)
    (out/(phase+'.stderr.txt')).write_bytes(result.stderr)
    assert result.returncode==0
    rows=[json.loads(line) for line in result.stdout.decode().splitlines()]
    def other_phase(row):
        value=next((p.split('=',1)[1] for p in row.get('Labels','').split(',') if p.startswith('trader.linux-gate.label=')),'')
        return any(p in {'P6','P7'} for p in value.replace('_','-').split('-'))
    count=sum(not other_phase(row) for row in rows)
    save(out/(phase+'.json'),{'utc':datetime.now(timezone.utc).isoformat(),'rows':rows,'global_running':len(rows),'root_family_or_unknown':count})
    assert len(rows)<6 and count<4,'Measured Root4/global6 Docker capacity refused'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('prepare','run','finish'))
    parser.add_argument('config',type=Path)
    args=parser.parse_args()
    raw=args.config.read_bytes()
    config=json.loads(raw)
    head,label,target=config['head'],config['label'],config['target']
    assert re.fullmatch('[0-9a-f]{40}',head)
    assert re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{1,119}',label)
    assert target in {'x86','test3'},'Phase5 native target only; no borrowing'
    source=Path(config['source']).resolve(strict=True)
    frozen=PARENT/label
    out=CANON/'.cache/integration/p5-continuity-20261124/writer-cost-baseline'/label
    if args.mode=='prepare':
        state=wf.receipt.ident(source)
        assert not state['status_porcelain']
        guard.runner(['git','-C',str(source),'merge-base','--is-ancestor',head,state['head']])
        assert not guard.git(source,'diff',head,state['head'],'--','src','tests','scripts'),'Source successor changes code, not only documentation'
        assert not guard.git(source,'diff',BASE,head,'--','src','scripts')
        assert guard.git(source,'diff','--name-only',BASE,head,'--','tests').splitlines()==[NODE.split('::')[0]]
        assert hashlib.sha256((source/NODE.split('::')[0]).read_bytes()).hexdigest()==config['test_sha256']
        review=Path(config['review_path'])
        assert hashlib.sha256(review.read_bytes()).hexdigest()==config['review_sha256']
        pg=json.loads(Path(config['pg_result']).read_text(encoding='utf-8'))
        assert pg['head']==head and pg['exit']==0
        out.mkdir(parents=True,exist_ok=False)
        if target=='x86':
            docker_capacity(out,'capacity-prepare')
        assert frozen.resolve().parent==PARENT.resolve() and not wf.receipt.present(frozen)
        assert not frozen.is_symlink() and not frozen.is_junction()
        result=guard.runner(['git','-C',str(source),'worktree','add','--detach',str(frozen),head])
        (out/'worktree-add.stdout.txt').write_bytes(result.stdout)
        (out/'worktree-add.stderr.txt').write_bytes(result.stderr)
        before=wf.receipt.ident(frozen)
        assert before['head']==head and before['detached'] and not before['status_porcelain']
        tools={str(CANON/'_wf/claude-85437152'/name):hashlib.sha256((CANON/'_wf/claude-85437152'/name).read_bytes()).hexdigest() for name in ('qualify.py','pregate.py','run_with_receipt.py')}
        save(out/'plan.json',{'config':config,'config_sha256':hashlib.sha256(raw).hexdigest(),'head':head,'label':label,'target':target,'before':before,'source':str(source),'source_state':state,'source_code_equals_frozen_head':True,'frozen':str(frozen),'tools':tools,'scope':'DIAGNOSTIC_NOT_QUALIFYING','node':NODE,'router_reason':'User requires current path performance baseline with actual router load BEFORE any performance-source repair. Same current product and original5s/6s; bounded observer overhead NOT_ISOLATED. No phase/native qualification.'})
    elif args.mode=='run':
        plan=json.loads((out/'plan.json').read_text(encoding='utf-8'))
        assert plan['config_sha256']==hashlib.sha256(raw).hexdigest()
        for name,digest in plan['tools'].items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,'Shared tool changed; preserve and reassess'
        if target=='x86':
            docker_capacity(out,'capacity-dispatch')
            command=['pytest','--leg','B','--label',label,'--',NODE]
        else:
            command=['router-pytest','--target','test3','--leg','B','--label',label,'--',NODE]
        code,_=wf.receipt.run_receipted(frozen,label,command,diagnostic=True,expected=plan['before'])
        raise SystemExit(code)
    else:
        plan=json.loads((out/'plan.json').read_text(encoding='utf-8'))
        receipt=json.loads((CANON/'.cache/integration/receipts'/(label+'.json')).read_text(encoding='utf-8'))
        assert receipt['state']=='TERMINAL' and receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
        assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
        assert wf.receipt.unchanged(plan['before'],receipt['before']) and wf.receipt.unchanged(plan['before'],receipt['after'])
        assert wf.terminal_summary(frozen,argparse.Namespace(label=label,target=target),receipt),'Original summary/complete native cleanup required; preserve unresolved run'
        summary_path,=list((frozen/'.cache/linux-gate'/label).glob('run-*/summary.json'))
        save(out/'terminal-summary.json',json.loads(summary_path.read_text(encoding='utf-8')))
        if target=='x86':
            actual=subprocess.run(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{json .}}'],capture_output=True)
            (out/'owned-docker-after.stdout.txt').write_bytes(actual.stdout)
            (out/'owned-docker-after.stderr.txt').write_bytes(actual.stderr)
            assert actual.returncode==0 and not actual.stdout.strip(),'Owned diagnostic container cleanup unproven'
        archive,digest=wf.archive_logs(out,frozen,label)
        save(out/'archive.json',{'path':str(archive),'sha256':digest})
        wf.cleanup(frozen,PARENT,source,plan['before'])
        assert not wf.receipt.present(frozen)
        save(out/'cleanup.json',{'removed':True,'terminal_exit':receipt['exit'],'target':target,'qualified':False})
        print(json.dumps({'head':head,'label':label,'exit':receipt['exit'],'archive_sha256':digest,'removed':True,'qualified':False}))

if __name__=='__main__':
    main()
