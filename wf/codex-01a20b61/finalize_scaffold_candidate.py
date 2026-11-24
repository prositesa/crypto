"""Prove the precise candidate footprint and preserve its existing control semantics."""
from pathlib import Path
import ast,difflib,hashlib,json,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
m=json.loads((O/'MANIFEST.json').read_bytes());reports=json.loads((O/'RUFF.json').read_bytes());assert all(r['check_exit']==0 for r in reports);assert json.loads((O/'MYPY.json').read_bytes())['exit']==0
def node_map(raw):
    return {n.name:n for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def dump(n):return ast.dump(n,include_attributes=False)
pins={};patch=[];proofs={}
for path in m['files']:
    old=(O/'before'/path).read_bytes();new=(O/'source'/path).read_bytes();a=ast.parse(old);b=ast.parse(new);oldnodes=node_map(old);newnodes=node_map(new)
    changed={n for n in oldnodes.keys()&newnodes.keys() if dump(oldnodes[n])!=dump(newnodes[n])};added=set(newnodes)-set(oldnodes);removed=set(oldnodes)-set(newnodes)
    if path.endswith('linux_si9_root_control.py'):
        def without(tree):return ast.dump(ast.Module(body=[n for n in tree.body if not(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ROLE_LIBRARY_MODES' for t in n.targets))],type_ignores=[]))
        assert without(a)==without(b) and not changed and not added and not removed
        def modes(tree):return ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ROLE_LIBRARY_MODES' for t in n.targets)))
        before,after=modes(a),modes(b);expected={'portal_tls.py','safebox_tls.py','safebox_web.py','sbox_release.py','sbox_tls_control.py'};assert after.keys()-before.keys()==expected and all(after[k]==v for k,v in before.items())
        docker={}
        for line in (R/'deploy/router/Dockerfile').read_text(encoding='utf-8').splitlines():
            words=line.split()
            if words and words[0]=='COPY' and words[-1]=='/usr/local/lib/trader-vps/':
                mode=[int(x.removeprefix('--chmod='),8) for x in words if x.startswith('--chmod=')];assert len(mode)==1;docker.update(dict.fromkeys([x for x in words[1:-1] if not x.startswith('--')],mode[0]))
        assert after==docker and all(after[n]==0o644 for n in expected)
        proofs[path]={'only_assignment_changed':'ROLE_LIBRARY_MODES','old16entries_held':len(before),'actual_IMAGE_rows':len(after),'new5paths':sorted('deploy/router/'+n for n in expected),'all_functions_classes_other_statements_held':True,'ROLE_REQUIRED_SOURCE_comprehension_unchanged_and_includes_all_library_names':True}
    elif path.endswith('test_linux_gate_precondition.py'):
        assert changed=={'s3_env'} and added=={'test_s2_s3_preconditions_sit_before_their_effects'} and removed=={'_segment','test_s1_is_untouched_and_s2_s3_sit_before_their_effects'}
        before=oldnodes['test_s1_is_untouched_and_s2_s3_sit_before_their_effects'];after=newnodes['test_s2_s3_preconditions_sit_before_their_effects'];before.name=after.name;before.body=before.body[1:];assert dump(before)==dump(after)
        raw=new.decode().replace('                    "scripts/linux_default_ca_control.py",\n','',1);assert dump(node_map(raw)['s3_env'])==dump(oldnodes['s3_env'])
        proofs[path]={'removed_snapshot_assertions':1,'unused_snapshot_only_helper_removed':'_segment','all_remaining_S2_S3_before_effect_assertions_exact':True,'s3_fixture_adds_only_actual_new_declared_script':True,'all_other_definitions_exact':True,'renamed_case':['test_s1_is_untouched_and_s2_s3_sit_before_their_effects','test_s2_s3_preconditions_sit_before_their_effects']}
    elif path.endswith('test_linux_gate_retire.py'):
        assert not changed and added=={'test_historical_clean_program_and_closed_retirement_routes_hold'} and removed=={'test_clean_fence_success_path_and_other_cases_are_unchanged'}
        f=newnodes['test_historical_clean_program_and_closed_retirement_routes_hold'];g=oldnodes['test_clean_fence_success_path_and_other_cases_are_unchanged'];assert dump(f.body[0])==dump(g.body[0]);assert [dump(n) for n in f.body[1:]]==[dump(n) for n in g.body[5:]]
        proofs[path]={'retired_whole_source_segment_snapshot_dictionary_removed':True,'actual_historical_CLEAN_program_pin_held':True,'all_route_selector_job_assertions_exact':True,'all_other_definitions_exact':True,'renamed_case':['test_clean_fence_success_path_and_other_cases_are_unchanged','test_historical_clean_program_and_closed_retirement_routes_hold']}
    else:
        assert changed=={'_approved_bootstrap_metadata_functions','test_public_loader_refuses_oid_mismatch_and_metadata_drift'} and added=={'test_approved_payload_metadata_refuses_duplicate_json_keys'} and not removed
        before=oldnodes['test_public_loader_refuses_oid_mismatch_and_metadata_drift'];after=newnodes['test_public_loader_refuses_oid_mismatch_and_metadata_drift'];assert [dump(n) for n in before.body[:-2]]==[dump(n) for n in after.body[:-2]];assert dump(before.body[-1])==dump(after.body[-1])
        proofs[path]={'mock_accepts_actual_metadata_keywords_but_same_drift_result':True,'pure_extraction_adds_real_pairs_dependency_only':True,'new_external_duplicate_JSON_key_negative':True,'all_existing_approved_large_payload_positive_negative_AST_exact':True,'all_other_definitions_exact':True}
    pins[path]={'before_sha256':sha(old),'after_sha256':sha(new),'before_bytes':len(old),'after_bytes':len(new)};patch.append(''.join(difflib.unified_diff(old.decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
raw=''.join(patch).encode();(O/'SCAFFOLD.full.patch').write_bytes(raw)
record={'status':'CACHE_STATIC_GREEN_REAL_PRODUCER_TABLE_REPAIR_AND_FIXTURE_RECONCILIATION_RUNTIME_UNRUN','base':m['base'],'files':pins,'proofs':proofs,'patch_sha256':sha(raw),'ruff4_green':True,'strict_mypy4_shadow_files_green':True,'actual_linux_failure':'P6-DEFAULT-H3-4C23-B-20261124 structured original progress; full terminal owned byRoot, no result relabel','source_runtime_native_ssh_windows_product_execution':False,'tracked_source_or_shared_tool_written':False,'scripts_linux_gate_py_changes':False,'current_p7_native55_or_program_changed':False}
(O/'SOURCE-GUARD.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
(O/'MANIFEST.json').write_bytes((json.dumps({**m,'status':record['status'],'files':pins,'patch_sha256':sha(raw)},indent=2,sort_keys=True)+'\n').encode())
members={str(p.relative_to(O)).replace('\\','/'):p.read_bytes() for p in O.rglob('*') if p.is_file() and not any(part in {'mypy','before-format'} for part in p.relative_to(O).parts) and p.suffix not in {'.zip'}}
zpath=O/'DELIVERY.zip'
with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(members.items()):z.writestr(name,data)
with zipfile.ZipFile(zpath) as z:assert z.testzip() is None and set(z.namelist())==set(members) and all(z.read(n)==d for n,d in members.items())
print(json.dumps({'source_guard_sha256':sha((O/'SOURCE-GUARD.json').read_bytes()),'patch_sha256':sha(raw),'manifest_sha256':sha((O/'MANIFEST.json').read_bytes()),'archive_sha256':sha(zpath.read_bytes()),'crc_members':len(members),'paths':list(pins)}))
