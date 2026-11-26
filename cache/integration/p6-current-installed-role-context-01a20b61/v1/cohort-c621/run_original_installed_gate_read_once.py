"""Same original receipted installed-role API as13918; new exact source and label."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent
SOURCE=C/'.claude/worktrees/p6-phase-join-01a20b61'
HEAD='c6215877fa3c4d28f21400c34db16c9cf4cc7ef4'
CODE='e9f4821e4ac92dca2b56e7210bcab0f3e0d957b9'
LABEL='DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126'
PARENT=C/'.cache/integration/frozen'
FROZEN=PARENT/LABEL
OUT=A/'runs'/LABEL
NATIVE=C/'.cache/linux-gate'/LABEL
V11=C/'.cache/integration/p6-default-native-control-01a20b61/v11-current-tls-preparation'

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(name,value):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as stream: json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
def retained(filename,name):
    binding=json.loads((C/'.cache/integration/p6-source17-observations-01a20b61/v1/native-current/BINDINGS.json').read_bytes())
    assert sha(V11/filename)==binding['retained_files'][filename]
    return load(V11/filename,name)

def main():
    assert '--execute' in sys.argv,'Explicit one execution required'
    q=load(C/'_wf/claude-85437152/qualify.py','b346_original_q')
    before=q.receipt.ident(SOURCE)
    assert before['head']==HEAD and not before['status_porcelain']
    qualification=C/'.cache/integration/qualifications/QUAL-P6-H3-E9F4-B-20261126/result.json'
    qual=json.loads(qualification.read_bytes())
    assert qual['head']==CODE and qual['status']=='GREEN' and qual['leg_launched'] is True and qual['gate_exit']==0
    publication=json.loads((A/'CANONICAL-PUBLICATION.json').read_bytes())
    assert publication['source_head']==HEAD and publication['source_before_after_held'] and publication['canonical_private_all_bytes_equal']
    cleanup=C/'.cache/integration/p6-critical-executor-01a20b61/v1/installed-role-2b9-namespace-only-r3/OFFICIAL-OWNED-CLEANUP.json'
    assert sha(cleanup)=='3d5cce87996c3ba474594d634b48a19da4f82defe89e091c4b26d350dca7ca0f'
    prior=json.loads(cleanup.read_bytes())
    assert prior['owned_frozen_removed'] is True and not Path(prior['path']).exists()
    inspected=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-current-installed-role-context-01a20b61/v1/cohort-b346/ACTUAL-B346-INSTALLED-ROLE-INSPECTION.json')
    assert sha(inspected)=='e9bd668d7a5c4c448b91921d76f49c7316d89f54f292df138b5dfe09ae21a8ff'
    inspected_data=json.loads(inspected.read_bytes())
    assert inspected_data['namespace_removed'] and inspected_data['official_q_cleanup_owned_frozen_removed']
    changed=q.receipt.git(SOURCE,'diff','--name-only',CODE,HEAD).stdout.splitlines()
    assert changed and all(name.startswith('docs/') for name in changed),'Only current documentation differs from tested H3 CODE'
    current_metadata=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p6-current-installed-role-context-01a20b61\\v1\\cohort-c621\\ACTUAL-C621-INSTALLED-METADATA-INSPECTION.json')
    assert sha(current_metadata)=='0557149b60de1391af4ea74a26615b29c1cfb6cc96f79a13f7a62cdc41598875'
    current_metadata_data=json.loads(current_metadata.read_bytes())
    assert current_metadata_data['namespace_removed'] and current_metadata_data['official_q_cleanup_owned_frozen_removed']
    assert not FROZEN.exists() and not OUT.exists() and not NATIVE.exists()
    OUT.mkdir(parents=True)
    entry=retained('run_current_diagnostic.py','b346_original_load_owner')
    bindings=retained('native_bindings.py','b346_original_public_load')
    courier=retained('native_courier.py','b346_original_finite_record_copy')
    entry.SOURCE=SOURCE
    args=['router-pytest','--target','test','--leg','A','--root-control','sbox-installed-gate-read','--label',LABEL]
    data={'scope':'ORIGINAL_NATIVE_COMPONENT_RECEIPT_NOT_PHASE_OR_PYTEST_QUALIFICATION','label':LABEL,'source_head':HEAD,'frozen':str(FROZEN),'case':'sbox-installed-gate-read','target':'test','args':args,'router_specific_reason':'Actual installed Root/aarch64/UID1010 roles, fixedFD3, filesystem and capability boundaries require the dedicated test; no emulation','original_outer_seconds':180,'build_head':'2d850c3e4bd4969f5de2d05129fb5c458cdfa300','canonical_publication_sha256':sha(A/'CANONICAL-PUBLICATION.json'),'current_A_archive_sha256':qual['archive_sha256'],'maximum_native_invocations':1,'new_build_jobs':0,'phase_accepted':False}
    save('recorded-one.json',{'authority':'Root6 delegated whole-goal ONE next original installed gate-read after metadata terminal/archive/ownedcleanup on the same coherent c621 source','head':HEAD,'label':LABEL,'changed_input':'distinct original H3 dropped App UID1001/1010, KEY_MISSING and purpose/revocation boundaries; accepted bootstrap18 and metadata15 are retained without replay','prior_actual_maintenance_archive':'8d738b238d8e52ec8bd70b635170a70af3d31457f62e6d7c73e71177a47b93a0','actual_previous_custody_cleanup_sha256':sha(cleanup),'original_receipt_arguments':args,'original_root_seconds':180,'maximum_native_calls':1,'actual_A_qualified_source':str(qualification),'phase_accepted':False})
    primary=None;secondary=[];frozen_before=None;removable=False;created=False;started=False;code=3
    with entry.LoadOwner(LABEL,bindings) as observer:
        try:
            data['load_before_at_read']=observer('before',OUT)
            PARENT.mkdir(parents=True,exist_ok=True)
            q.receipt.git(C,'worktree','add','--detach',str(FROZEN),HEAD)
            created=True;frozen_before=q.receipt.ident(FROZEN)
            assert frozen_before['detached'] and frozen_before['head']==HEAD and not frozen_before['status_porcelain']
            started=True
            code,receipt=q.receipt.run_receipted(FROZEN,LABEL,args,diagnostic=True,expected=frozen_before)
            data.update(receipt_return=code,receipt=receipt)
            if code or receipt.get('exit')!=0: raise RuntimeError('Original installed-role receipt failed; retain exact raw evidence and owned freeze')
            summary_path=courier._one_summary(FROZEN,LABEL)
            summary=json.loads(summary_path.read_bytes())
            guard=json.loads((summary_path.parent/'source-guard.json').read_bytes())
            gate=load(FROZEN/'scripts/linux_gate.py','b346_original_actual_result_judge')
            inputs=summary['pack']['role_inputs']
            findings=gate.root_role_findings(summary,inputs,gate_read=True)
            assert findings==[] and summary['verdict']=='GREEN' and summary['complete'] is True and summary['namespace_removed'] is True
            assert guard['held'] is True and guard['head']==HEAD and guard['inputs']==inputs
            assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and q.receipt.unchanged(frozen_before,q.receipt.ident(FROZEN))
            data.update(original_summary=str(summary_path),original_verdict=summary['verdict'],original_qualification=summary['qualification'],original_findings=findings,original_namespace_removed=True)
            removable=True
        except BaseException as error:
            primary=error;data.update(error_type=type(error).__name__,error=str(error))
        finally:
            if observer.output is not None:
                try: data['load_after_at_read']=observer('after',OUT)
                except BaseException as error: secondary.append(error);removable=False
            if created:
                try: courier._copy_native_records(q,NATIVE,OUT)
                except BaseException as error: secondary.append(error);removable=False
            try:
                data.update(native_invocation_requested=started,created_frozen=created,secondary_error_types=[type(error).__name__ for error in secondary])
                save('operation.json',data)
            except BaseException as error: secondary.append(error);removable=False
            try:
                archive,digest=q.archive_logs(OUT,FROZEN,LABEL)
                data.update(archive=str(archive),archive_sha256=digest)
            except BaseException as error: secondary.append(error);removable=False
            if removable and primary is None and not secondary:
                try:
                    q.cleanup(FROZEN,PARENT,SOURCE,frozen_before)
                    data['owned_frozen_removed']=not FROZEN.exists()
                except BaseException as error: secondary.append(error)
            else: data['owned_frozen_removed']=False
            try: save('terminal.json',data)
            except BaseException as error: secondary.append(error)
        if primary is not None:
            if secondary:
                prior_cause=primary.__cause__
                raise primary from BaseExceptionGroup('original native evidence/observer retirement',([prior_cause] if prior_cause is not None else [])+secondary)
            raise primary
        if secondary: raise BaseExceptionGroup('original native evidence/observer retirement',secondary)
    print(json.dumps({'label':LABEL,'receipt_exit':code,'head':HEAD,'archive_sha256':data.get('archive_sha256'),'original_namespace_removed':data.get('original_namespace_removed'),'owned_frozen_removed':data.get('owned_frozen_removed'),'phase_accepted':False}))

if __name__=='__main__': main()
