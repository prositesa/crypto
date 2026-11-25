"""Metadata-only final RETURN2 packet after actual matching source C0; no code execution."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO');W=C/'.cache/integration/worktrees/p7-target-witness-source2-01a20b62';A=Path(__file__).resolve().parent;P=A.parent
OUT=P/'source2-return-final';OUT.mkdir(exist_ok=False)
h=lambda raw:hashlib.sha256(raw).hexdigest()
git=lambda *args:subprocess.run(['git','-C',str(W),*args],capture_output=True,check=True).stdout
CODE='53273bd3d0af12ccabe84f97cc61ba5d7d422948';BASE='dd5b00d725712447edc6f3834208ada9f68d7805'
returned=git('rev-parse','HEAD').decode().strip();assert returned.startswith('1bb15f86eb') and not git('status','--porcelain').strip()
delta=git('diff','--name-only',CODE,returned).decode().splitlines();assert set(delta)=={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py');pins={}
for name in paths:
    current=git('show',returned+':'+name);assert current==git('show',CODE+':'+name)==(W/name).read_bytes()
    before=git('show',BASE+':'+name);dest=OUT/'source'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(current)
    pins[name]={'before_sha256':h(before),'after_sha256':h(current),'bytes':len(current),'mode_and_blob':git('ls-tree',returned,'--',name).decode().strip()}
changed=git('diff','--name-only',BASE,returned).decode().splitlines();assert set(changed)==set((*paths,'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'))
spec=importlib.util.spec_from_file_location('p7_return_review_status',P/'review_packaging_status.py');statusmod=importlib.util.module_from_spec(spec);spec.loader.exec_module(statusmod)
status=statusmod.matching_review_status(CODE);assert status['status']=='ACTUAL_SOURCE_CLOSED0_IN_STATED_SCOPE' and status['findings']==[]
review=Path(status['records'][-1]['path']);assert h(review.read_bytes())=='689d9d324e33772e875b393f6f70b2734ceae1a401df41912f99841d2f9640da'
native=ast.literal_eval(next(n for n in ast.parse((W/paths[0]).read_bytes()).body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_TARGET_PROCESS_WITNESS_SOURCE').value)
assert h(native.encode())=='120ca1c079dcd74845af41beb638470f9617c87ae2293ffaecf00313c86bf66a'
(OUT/'source2.patch').write_bytes(git('diff','--binary',BASE,returned,'--',*paths))
(OUT/'native-producer.py.txt').write_text(native,encoding='utf-8')
folders=(P/'source2-claim',P/'source2-static/final',A/'static-final',A/'runtime-5327',A/'pregate-5327')
for folder in folders:
    for path in folder.iterdir():
        if path.is_file():
            relative=path.relative_to(P);dest=OUT/'evidence'/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
for path in (A/'STATIC_AND_REUSE_PROOF.json',A/'PRIOR_PACKET_REVIEW_STATUS_ERRATUM.json',A/'ADMISSION_SOURCE2_DELTA.patch',review,P/'review_packaging_status.py'):
    dest=OUT/'evidence'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
archives=[]
for folder in (P/'source2-pregate-eb3',P/'source2-runtime-eb3',A/'pregate-5327',A/'runtime-5327'):
    value=json.loads((folder/'ARCHIVE.json').read_bytes());path=Path(value['archive']);assert h(path.read_bytes())==value['sha256']
    with zipfile.ZipFile(path) as saved:assert saved.testzip() is None
    dest=OUT/'original-archives'/path.name;dest.parent.mkdir(exist_ok=True);dest.write_bytes(path.read_bytes());archives.append({'path':str(path),'sha256':value['sha256']})
record={'format':'p7.target-witness.source2.explicit-return.v1','status':'BOTH_SOURCE_PATHS_RETURNED_EXCLUSIVELY_TO_ROOT_P6_NO_P7_WRITER','return_owner':'RootP6 / Codex01a20b61 / win-naji','writer_stopped':'/root/p7_6404_read_prepare / P7-TARGET-WITNESS-SOURCE2 / Codex01a20b62','release_sha256':'a947f67416222819399a1643035e1226a79e3e6d2a015ae289aa5a19238f0cb5','claim':'a536e8f1e9','afterclaim_sync':'66058 terminalLOCK_HELD1 before source edits','returned_head':returned,'returned_tree':git('rev-parse','HEAD^{tree}').decode().strip(),'tested_reviewed_CODE':CODE,'tested_CODE_tree':'c56eb8f64f5e40954e3f14e78a85e764bda7795f','base':BASE,'branch':'codex/p7-target-witness-source2-01a20b62','worktree':str(W),'source2':pins,'docs_only_return_paths':delta,'all_source_code_modes_blobs_held_vsCODE':True,'all_other_non_docs_held_vsbase':True,'native_literal_sha256':h(native.encode()),'full_original_PG':'GREEN0/strictMypy2/fence0/B14/requiredA13; actual runtime B14/A13 UNRUN','actual_Linux_old17':'09ca17PASS0.86s scoped old unchanged producer/parser/default evidence; old admission finding not closed by that run','actual_Linux_changed3':'050a3PASS0.77s including healthy overlap1 and two composite negative before/after controls; NOT20 independent cases; no independent protected-only/RootOS/native proof','SAME_review':status,'review_sha256':h(review.read_bytes()),'archives':archives,'source2_patch_sha256':h((OUT/'source2.patch').read_bytes()),'owned_diagnostic_frozen_and_labelled_containers':'Both original diagnostic cleanup/absence records held','incident737_and664':'Immutable, no new API attributed; future TOOL_SOURCE separately identified/tested/reviewed and bound by owner','no_more_source_writes':True,'no_native_actualSSH_read_or_effect_acceptance':True,'no_whole_B14_A13_HYG_phase_release_deploy_acceptance':True,'normal_finish_sync':'Parent coordinated normal pass, no duplicate helper sync','payload':{str(path.relative_to(OUT)).replace('\\','/'):h(path.read_bytes()) for path in OUT.rglob('*') if path.is_file()}}
(OUT/'MANIFEST.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
packet=OUT/'P7-TARGET-WITNESS-SOURCE2-RETURN.zip'
with zipfile.ZipFile(packet,'x',compression=zipfile.ZIP_DEFLATED) as saved:
    for path in OUT.rglob('*'):
        if path.is_file() and path!=packet:saved.write(path,str(path.relative_to(OUT)).replace('\\','/'))
with zipfile.ZipFile(packet) as saved:
    assert saved.testzip() is None and len(saved.namelist())==len(set(saved.namelist()))
    for name in saved.namelist():assert saved.read(name)==(OUT/name).read_bytes()
    count=len(saved.namelist())
archive_record={'manifest_sha256':h((OUT/'MANIFEST.json').read_bytes()),'packet':str(packet),'sha256':h(packet.read_bytes()),'unique_CRC_byteverified_members':count,'returned_head':returned,'CODE':CODE,'all_source_writes_stopped':True}
(OUT/'PACKET_ARCHIVE.json').write_text(json.dumps(archive_record,indent=2)+'\n',encoding='utf-8');print(json.dumps(archive_record))
