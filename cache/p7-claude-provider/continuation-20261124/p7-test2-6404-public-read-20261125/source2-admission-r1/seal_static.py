"""Successor static/proof preparation only; no Linux or target execution."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO');W=C/'.cache/integration/worktrees/p7-target-witness-source2-01a20b62';A=Path(__file__).resolve().parent
OLD='eb3a3c84b5046b2d43835fff85c08f6625cc8a44'
h=lambda raw:hashlib.sha256(raw).hexdigest()
git=lambda *args:subprocess.run(['git','-C',str(W),*args],capture_output=True,check=True).stdout
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py')
proof={}
for path in paths:
    old=git('show',OLD+':'+path);new=(W/path).read_bytes();ot,nt=ast.parse(old),ast.parse(new)
    defs=lambda tree:{n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    od,nd=defs(ot),defs(nt);changed=[name for name in od if ast.dump(od[name],include_attributes=False)!=ast.dump(nd[name],include_attributes=False)]
    expected=['_target_process_witness_command','check_target'] if path==paths[0] else ['test_target_process_witness_uses_same_single_check_and_original_validation']
    assert changed==expected,(path,changed)
    proof[path]={'before_head':OLD,'before_sha256':h(old),'after_sha256':h(new),'changed_existing_definitions':changed,'new_definitions':[name for name in nd if name not in od],'all_other_definition_AST_held':True}
    if path==paths[0]:
        value=lambda tree:ast.literal_eval(next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_TARGET_PROCESS_WITNESS_SOURCE').value)
        assert value(ot)==value(nt)
        literal=value(nt);assert h(literal.encode())=='120ca1c079dcd74845af41beb638470f9617c87ae2293ffaecf00313c86bf66a';compile(literal,'<target-witness>','exec')
rounddir=A/'static-final';rounddir.mkdir(exist_ok=False)
checks=[]
for i,args in enumerate((['ruff.exe','check','--no-cache',*paths],['ruff.exe','format','--check','--no-cache',*paths],['mypy.exe','--cache-dir',str(rounddir/'mypy'),*paths]),1):
    command=[str(C/'.venv/Scripts'/args[0]),*args[1:]];run=subprocess.run(command,cwd=W,capture_output=True,text=True,encoding='utf-8');log=rounddir/f'check-{i}.txt';log.write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'command':command,'exit':run.returncode,'log':str(log),'sha256':h(log.read_bytes())});assert run.returncode==0,(i,run.stdout,run.stderr)
spec=importlib.util.spec_from_file_location('p7_review_packaging',A.parent/'review_packaging_status.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
actual=module.matching_review_status(OLD)
assert actual['findings']==['P2-TARGET-WITNESS-OBSERVES-BEFORE-TARGET-ADMISSION']
erratum={'purpose':'IMMUTABLE_PRIOR_PACKET_METADATA_CORRECTION','prior_packet_manifest':'d1da1904962b62f01655be15056bca9396a1b9a68b7b86fcf00063423dcbbb00','prior_packet_ZIP':'9f888596c943ff13f60f2938ff43723a6b1190bbad91c5c5b23908ce1b121ced','prior_claim':'SAME review PENDING','actual_matching_head_review':actual,'correction':'The matching-head complete OPEN1 review was already included in the packet; metadata PENDING was wrong. Source/archives/payload bytes remain immutable.','prevention':'review_packaging_status.py reads matching-head/sourcepin/status/findings before packaging; concrete OPEN findings proceed within existing lease without RootACK.'}
(A/'PRIOR_PACKET_REVIEW_STATUS_ERRATUM.json').write_text(json.dumps(erratum,indent=2)+'\n',encoding='utf-8')
record={'status':'SUCCESSOR_ADMISSION_SOURCE2_STATIC_GREEN2_RUNTIME_UNRUN','native_producer_sha256':h(literal.encode()),'native_producer_and_existing_parser_unchanged':True,'proof':proof,'checks':checks,'prior_actual_review':actual,'successor_review':'PENDING_FOR_NEW_SUCCESSOR_HEAD_NOT_YET_COMMITTED','old_Linux17':'09caa694 preserved; unchanged16 outcomes reuse intended, changedhealthy1+newactualnegative2 need changedLinux3','no_timestamp_or_FD_retirement_change':True,'runtime_network_or_target_executed':False}
(A/'STATIC_AND_REUSE_PROOF.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'proof':str(A/'STATIC_AND_REUSE_PROOF.json'),'sha256':h((A/'STATIC_AND_REUSE_PROOF.json').read_bytes()),'source_proof':proof}))
