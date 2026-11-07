"""Read only: preserve the original collector failure and judge its actual own report."""
from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import tarfile

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-arm-installed-role'
LABEL='P6-ROLE-CENSUS-56DC-ARM'; HEAD='56dc0bb0edeed822e3e54732cf77e7acbd966e71'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(o): return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
caller=Q/'run_installed_once.py'; assert sha(caller)=='fb93117267edc8d84e8af0406916eb9f5275b575b0885533e7b4ad6b203dae26'
original=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert original['state']=='RED_OR_HELD' and original['exit']==0
assert original['findings']==['missing/ambiguous official own summary']
assert original['source_before']==original['source_after'] and original['packet_before']==original['packet_after']
assert original['caller_sha256_before']==original['caller_sha256_after']==sha(caller)
assert sha(Q/(LABEL+'.log'))==original['log_sha256']=='0f55e95ed6ff6c86645553d480c20404120cd09806bd32f1cb7e9b58b61bacdc'
gate=WORK/'scripts/linux_gate.py'; assert sha(gate)=='4c7931aea59a92c75abce25cd63936500bb6d9e382c1b09064429d70bcb6e765'
source=gate.read_text(encoding='utf-8'); tree=ast.parse(source)
cache=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_root_role_cache')
main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='router_role_main')
assert '"--git-common-dir"' in ast.get_source_segment(source,cache)
assert 'return common.parent / ".cache"' in ast.get_source_segment(source,cache)
newdir=next(n for n in ast.walk(main) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='new_run_directory')
assert ast.dump(newdir.args[1])==ast.dump(ast.parse('_root_role_cache() / "linux-gate"',mode='eval').body)
common=Path(subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=WORK,text=True).strip()).resolve()
assert common==ROOT/'.git'
run=common.parent/'.cache/linux-gate'/LABEL/'run-0001'
assert list(run.parent.glob('run-*/summary.json'))==[run/'summary.json']
summary=json.loads((run/'summary.json').read_text(encoding='utf-8'))
original_predicates=runpy.run_path(str(caller))['result_findings']
assert original_predicates(summary)==[]
native_lines=[l.removeprefix('LINUX-GATE-RESULT ') for l in (Q/(LABEL+'.log')).read_text(encoding='utf-8').splitlines() if l.startswith('LINUX-GATE-RESULT ')]
assert len(native_lines)==1
native=json.loads(native_lines[0])
for key in ('root_control','root_control_source','complete','steps'): assert native[key]==summary[key]
assert 'ROOT-ROLE-NAMESPACE-REMOVED' in (Q/(LABEL+'.log')).read_text(encoding='utf-8')
assert summary['namespace_removed'] is True and summary['root_control']['cleanup']=='COMPLETE'
frozen=Q.parent/'frozen-current-56dc'
m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8'))
assert m['head']==HEAD and m['file_count']==2410
expected={n:d for n,d in m['files'].items() if n!='deploy/router/bootstrap.toml'}
assert len(expected)==2409
courier=run/'courier'; binding=json.loads((courier/'binding.json').read_text(encoding='utf-8')); payload=json.loads((courier/'role-payload.json').read_text(encoding='utf-8'))
assert (courier/'binding.json').read_bytes()==canonical(binding)
assert (courier/'role-payload.json').read_bytes()==canonical(payload)
inputs=summary['pack']['role_inputs']
assert sha(courier/'binding.json')==inputs['binding_sha256']=='01885504deacd74c906a5fabd02205bc2fdf48318e1cea3c5b1898e18eb65124'
assert sha(courier/'router-pack.tar.gz')==binding['pack_sha256']==inputs['source_pack_sha256']
assert sha(courier/'payload.tar.gz')==binding['payload_sha256']==inputs['payload_pack_sha256']
assert sha(courier/'role-payload.json')==binding['role_manifest_sha256']
actual={}; sizes={}
with tarfile.open(courier/'router-pack.tar.gz','r:gz') as archive:
    for member in archive.getmembers():
        assert member.isdir() or member.isfile()
        if member.isfile():
            assert member.name not in actual
            stream=archive.extractfile(member); assert stream is not None; data=stream.read()
            actual[member.name]=hashlib.sha256(data).hexdigest(); sizes[member.name]=len(data)
assert set(actual)=={'job.json',*('work/'+name for name in expected)}
assert {n.removeprefix('work/'):h for n,h in actual.items() if n.startswith('work/')}==expected
assert binding['source']=={n:{'sha256':h,'size':sizes[n]} for n,h in actual.items()}
assert payload['head']==HEAD and payload['source_files']==expected
assert payload['source_sha256']==hashlib.sha256(canonical(expected)).hexdigest()==summary['root_control']['source_sha256']
packet=json.loads((ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-namespace-current-v1/ARTIFACT_PACKET.json').read_text(encoding='utf-8'))
assert payload['artifacts']==binding['payload']==packet['files']
side={}
with tarfile.open(courier/'payload.tar.gz','r:gz') as archive:
    for member in archive.getmembers():
        assert member.isfile() and member.name not in side
        stream=archive.extractfile(member); assert stream is not None; data=stream.read()
        side[member.name]={'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)}
assert side==packet['files'] and len(side)==7
guard=json.loads((run/'source-guard.json').read_text(encoding='utf-8')); assert guard['held'] is True and guard['head']==HEAD and guard['inputs']==inputs
out={'status':'QUALIFIED_ACTUAL_INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY','reviewer':'Root01a187fc / win-naji','original_collector_result_sha256':sha(Q/'RESULT.json'),'original_collector_status_preserved':'RED_OR_HELD; fixed caller looked under CONTEXT cache although original installed Gate intentionally uses canonical Git-common cache. Native was EXIT0/GREEN. No replay or raw mutation.','official_summary_path':str(run/'summary.json'),'official_summary_sha256':sha(run/'summary.json'),'original_predicate_findings':[],'canonical_cache_path_proof':'Original pinned Gate _root_role_cache uses Git common .git parent; router_role_main explicitly calls new_run_directory(label,_root_role_cache()/linux-gate). Unique own canonical report and raw native object agree.','path_producer_AST_sha256':hashlib.sha256((ast.dump(cache)+ast.dump(newdir)).encode()).hexdigest(),'source_head':HEAD,'full_git_files':2410,'native_source_files':2409,'actual_retained_source_tar_sha256':sha(courier/'router-pack.tar.gz'),'actual_retained_payload_tar_sha256':sha(courier/'payload.tar.gz'),'actual_binding_sha256':sha(courier/'binding.json'),'every_tar_source_file_matches_frozen_git':True,'every_payload_matches_actual_packet':True,'native_report':summary['root_control'],'namespace_removed':True,'source_index_physical_zip_packet_caller_before_after_held':True,'raw_log_sha256':original['log_sha256'],'previous_three_installed_namespaces_retired':False,'pytest_leg_accepted':False,'slot_or_init_or_final_image_accepted':False,'phase_accepted':False,'next':'Record exact component delivery and actual native packet/source identity. Future callers must use the original canonical cache producer. Actual Root ciphertext import/init/pins/genesis/STATE/normal startup and current full gates/verified merge/release/deploy remain.'}
p=Q/'ACTUAL_CANONICAL_REPORT_QUALIFICATION.json'; assert not p.exists(); raw=(json.dumps(out,indent=2)+'\n').encode('utf-8'); p.write_bytes(raw)
print(json.dumps({'status':out['status'],'evidence_sha256':hashlib.sha256(raw).hexdigest(),'source_tar':out['actual_retained_source_tar_sha256'],'payload_tar':out['actual_retained_payload_tar_sha256'],'namespace_removed':True}),flush=True)
