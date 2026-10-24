from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');h4=root/'.cache/continuation-20261024/h4-execution'
driver=h4/'harness-create-proposal';base=h4/'harness-v2-scratch-only'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((driver/'source-review.json').read_bytes())=='079b0f82b80685ac1a719be868edb45a053d53ad1f8389893762be793f9da581'
def fn(path,name):return next(n for n in ast.parse(path.read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name==name)
for file,names in {'inner.py':['classify','run_command','processes','junit'],'host.py':['execute','load_gate','workspace','project_path'],'common.py':['inside','inventory','check_manifest','node_matches']}.items():
    for name in names:assert ast.dump(fn(driver/file,name),include_attributes=False)==ast.dump(fn(base/file,name),include_attributes=False)
out=h4/'packs/create-source-validation';out.mkdir()
review={'status':'ROOT_INDEPENDENT_SOURCE_REVIEW_CLOSED_NATIVE_CONTROLS_REQUIRED','author_review_sha256':sha((driver/'source-review.json').read_bytes()),'independent_root_read':'Root read actual diffs of all four scripts and full host.prepare gate-import/output ordering. Exact literal absent scratch path only, existing native scanner SHA and one exact primary, full1257 baseline inventory/absence, sealed compile-valid candidate, exclusive create after absence backup/journal, actual scanner full SRC_CODE membership plus AST/hash before/after and no scratchimport claim. Only matching known private candidate removed; unexpected bytes retained as debt; interruption validates absence/candidate/bundle before removal and aborts for fresh run. Strict classify/hostexecute/resource/testenv unchanged, no general source creation or exception-class waiver.','H4_credit':0,'phase_acceptance':False}
(out/'root-source-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
def cmd(catalogue,bundle):return [sys.executable,'-I',str(driver/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(driver/catalogue),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','harness-validation']
bad=h4/'bundles/CREATE-SOURCE-WRONG-EXISTING-PIN';assert not bad.exists()
r=subprocess.run(cmd('control-wrong-existing-pin.json',bad),capture_output=True,text=True,encoding='utf-8',errors='replace')
(out/'wrong-existing-pin.log').write_text(r.stdout+r.stderr,encoding='utf-8')
assert r.returncode!=0 and 'wrong existing scanner source pin' in r.stderr and not bad.exists()
negative={'status':'EXPECTED_PREPARE_REFUSAL_BEFORE_GATE_IMPORT_OUTPUT_OR_NATIVE','exit':r.returncode,'log_sha256':sha((out/'wrong-existing-pin.log').read_bytes()),'native_tests_executed':0,'output_created':False,'H4_credit':0}
(out/'wrong-existing-pin-refusal.json').write_text(json.dumps(negative,indent=2)+'\n',encoding='utf-8')
bundle=h4/'bundles/CREATE-SOURCE-HARMLESS-VALIDATION';assert not bundle.exists()
subprocess.run(cmd('control-harmless-comment.json',bundle),check=True)
raw=(bundle/'bundle.json').read_bytes();data=json.loads(raw)
release={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':1,'root_source_review':review['independent_root_read'],'root_independent_source_receipt_sha256':sha((out/'root-source-review.json').read_bytes()),'wrong_existing_pin_actual_refusal_sha256':sha((out/'wrong-existing-pin-refusal.json').read_bytes()),'purpose':'Pristine source absence/nativeASTPASS, harmlesssealednewcomment SURVIVED, actualSRC_CODE membership+AST/hash/noimport, removal+fullrestore then fresh originalASTPASS required.0H4credit.','H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'CREATE-SOURCE-HARMLESS-VALIDATION','bundle_sha256':sha(raw),'negative':negative,'H4_credit':0}),flush=True)
