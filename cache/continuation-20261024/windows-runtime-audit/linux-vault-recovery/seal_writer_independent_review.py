"""Bounded independent source review receipt; no imports/tests/crypto execution."""
from pathlib import Path
import ast
import hashlib
import json
import difflib

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).with_name('transaction-owner-candidate')
READY=BASE/'proof/source-ready.json'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
ready=json.loads(READY.read_text(encoding='utf-8'))
files={}
for rel, pin in ready['files'].items():
    p=BASE/rel
    assert sha(p.read_bytes())==pin['sha256']
    files[rel]=dict(pin)
original=ROOT/'.cache/si-impl/SI3/candidate/tree/src/trader_safebox/vault/filevault.py'
assert sha(original.read_bytes())=='333ecd0ca6f3ae08f86a02894ff002abfffd3a09d6131bb686f6ab1aad9f0396'
oldtree=ast.parse(original.read_text(encoding='utf-8'))
newpath=BASE/'src/trader/admin/vault/filevault.py'
newtree=ast.parse(newpath.read_text(encoding='utf-8'))
old={n.name:n for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
new={n.name:n for n in newtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
kernel=[]
for name in ready['retained32']['original32_names']:
    before=ast.dump(old[name],include_attributes=False)
    after=ast.dump(new[name],include_attributes=False)
    assert before==after,name
    kernel.append({'name':name,'ast_exact':True,'sha256':sha(after.encode())})
assert len(kernel)==32
errors_old=BASE/'proof/errors-dcdb-preimage.py'
errors_now=BASE/'src/trader/admin/vault/errors.py'
old_errors=ast.parse(errors_old.read_text(encoding='utf-8'))
new_errors=ast.parse(errors_now.read_text(encoding='utf-8'))
doc_changes=[]
for a,b in zip(old_errors.body,new_errors.body,strict=True):
    if isinstance(a,ast.ClassDef) and isinstance(b,ast.ClassDef):
        if ast.get_docstring(a)!=ast.get_docstring(b):
            doc_changes.append(a.name)
        if a.body and isinstance(a.body[0],ast.Expr) and isinstance(a.body[0].value,ast.Constant) and isinstance(a.body[0].value.value,str):a.body=a.body[1:]
        if b.body and isinstance(b.body[0],ast.Expr) and isinstance(b.body[0].value,ast.Constant) and isinstance(b.body[0].value.value,str):b.body=b.body[1:]
    assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
assert doc_changes==['VaultUnavailableError']
findings=[
 {'id':'L6-WRITER-REVIEW-01','priority':'P1','status':'OPEN_AUTHOR_CONFIRMED','path':'src/trader/admin/vault/filevault.py','function':'_prepare_update / _publish','lines':[1392,1421,1131,1140],
  'issue':'Rotation seals and directly publishes the candidate without the documented pre-publication open under NEXT. The sole new-candidate path has no authentication/readback step.',
  'authority':'Approved transaction-owner-proposal says new complete index verified with next before commit; Linux report research[1] section8 line174 requires verify it opens with K2.',
  'evidence':'_prepare_update returns data,generation directly after seal_index_file; _publish only chooses create/replace and applies mechanical outcome. Existing open_index_file uses are in old-current authentication, not the newly sealed candidate.',
  'minimal_repair':'Rotation only: authenticate exact candidate bytes with (target,) and namespace, require planned generation and selected genuine target identity before returning for _publish. Keep retained32 untouched.',
  'meaningful_control':'Wrong-key and corrupt candidate returned by the sealer must be rejected before publication; existing rotation success values/generation/old-history proof remains. No fabricated native baseline or tests executed by this reviewer.'},
 {'id':'L6-WRITER-REVIEW-02','priority':'P2','status':'OPEN_SENT_TO_AUTHOR_AND_ROOT','path':'src/trader/admin/vault/filevault.py','function':'FileVault.store/fetch/exists/delete/names/create/open','lines':[1582,1603,1627,1651],
  'issue':'Public validation runs outside the clearing/rebuild boundary. Invalid raw names/prefixes remain in native validator and FileVault frames; store retains its Secret/self argument references. create/open likewise retain raw args if cls construction fails before their del statements.',
  'authority':'Approved owner lifecycle requires no path/key/blob/index/callback/foreign-exception retention in own outward error frames. SECURITY/no-input-echo and existing L6 capture_locals controls establish the relevant failure boundary.',
  'evidence':'store constructs _Operation with validate_entry_name(name) before _run_owner and before del; read methods call validate_entry_name/prefix before _closed_read; create/open invoke cls before their argument cleanup. validate_entry_name raises directly with a live name local. No runtime assertion or exploit claim is donated.',
  'minimal_repair':'Route offered names/prefixes through closed capture/validation; preserve InvalidNameError and fixed text, discard native validator exception context, delete public raw/reference-bearing args before outward raise. Ensure create/open constructor-refusal paths also clean their public frame.',
  'meaningful_control':'Invalid-name/prefix and constructor-context public canaries must not appear in capture_locals traceback; caller Secret remains caller-owned/unwiped. No need to replay old1429.'}
]
checks=[
 {'area':'authenticated_generation_and_restore','result':'NO_OTHER_SOURCE_FINDING','evidence':'_scan_managed authenticates each member, checks canonical u64 filename matches authenticated generation, at most11; _prepare_restore takes max only authenticated selected/current/prev/managed generations and checks overflow before nonce; raw corrupt current header is unused. _retain_restore_source preserves valid source before replacing corrupt primary/prev.'},
 {'area':'backup_ten_plus_previous_and_recovery_bound','result':'NO_OTHER_SOURCE_FINDING','evidence':'_link_current_backup prunes existing11 to10 before adding, then prunes again; canonical unknown names refuse, no broad sweep. The only recovery overage is11, not unbounded. Identity checked immediately before unlink; all retained member FDs close with transaction.'},
 {'area':'held_parent_authenticated_fd_and_lock_identity','result':'NO_OTHER_SOURCE_FINDING','evidence':'_owner_parent retains every validated ancestor FD; _lock_owner owns a new independent OFD, validates empty regular0600uid/nlink1, and matches named lock inode after flock. _load_owner_current authenticates exact oldFD under held parent after lock. Original32 kernels unchanged.'},
 {'area':'duration_and_resources','result':'NO_OTHER_SOURCE_FINDING_NATIVE_PENDING','evidence':'One monotonic5s deadline, exact native nonnegative/nondecreasing clock values, EINTR/wake retries do not reset, Event wait bounded by remaining and25ms. Reverse once-only descriptor closing includes lock release; performed-then-raised close never retried.'},
 {'area':'publication_outcomes','result':'NO_OTHER_SOURCE_FINDING_NATIVE_PENDING','evidence':'_apply_outcome treats attempted publication/final-barrier absence as uncertain; successful primary+barrier plus later history or close failure remains committed-cleanup. No automatic rollback/reapply. Export tracks its own exclusive ciphertext publication. Precommit backup side effects are not falsely described as allnames unchanged.'},
 {'area':'secret_lifetimes','result':'FINDING_02_OPEN_OTHER_PATHS_REVIEWED','evidence':'Normal operation/read failures clear own config/operation/Secret and opened index references before outward fixed errors; _closed_read(check) and _rotate_index wipe only internally opened temporary Secrets. Caller store Secret is not consumed. No raw master held in FileVault; no SAFE_BOX/AEAD/HKDF imports.'},
]
receipt={
 'status':'BOUNDED_INDEPENDENT_SOURCE_REVIEW_CHANGES_REQUESTED_2_NO_NATIVE_EXECUTION',
 'reviewer':'/root/kr4_review','author':'/root/handoff_audit','source_ready':{'path':str(READY),'sha256':sha(READY.read_bytes())},'files_before_after':files,
 'scope':'Only the53new owner definitions/associated tests and32kernel-preservation seam. Not a fresh review/replay of old1429 or fullL6/SI3/ARM acceptance.',
 'authority':{'proposal_sha256':'b609e238086fb5732201ecbf6c633fea2a9dde9d34f74c5f11fd5271783bd21a','extracts_sha256':'13499c9d114bccab8fc5f06bbf57cb62bc60572261439fef6ba63574d66c15e2','format_source_ready_sha256':'356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1'},
 'retained32_AST_exact':kernel,'errors_qualification':{'dcdb_preimage_sha256':sha(errors_old.read_bytes()),'new_sha256':sha(errors_now.read_bytes()),'only_AST_difference':'VaultUnavailableError docstring whitespace; all other AST exact'},
 'findings':findings,'other_bounded_checks':checks,
 'acceptance_debts_preserved':ready['acceptance_open']+['New owner fixtures explicitly require /vault-test uid1000 trusted mount. Default gate provisioning is not assumed equivalent; ROOT must bind actual supported setup.','Existing IO source test covers first/current role and normal error paths; source review does not donate actual coverage for unexecuted50SIGKILL/native5s/fork controls.'],
 'actions':{'source_writes':0,'Git_docs':0,'imports_tests_native_mutants_processes_network_credentials':0},
 'exact_NEXT':'ROOT/author review and repair only findings01/02 with precise source/test delta; preserve this frozen108b receipt and32kernel ASTs. Rebind independent delta afterward; actualWT mypy/native/checkpoint remain ROOT-controlled.'}
for rel,pin in files.items():assert sha((BASE/rel).read_bytes())==pin['sha256']
path=BASE/'proof/kr4-independent-review.json'
assert not path.exists()
path.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(path),'sha256':sha(path.read_bytes()),'findings':len(findings),'original_kernel_nodes_exact':len(kernel)}))
