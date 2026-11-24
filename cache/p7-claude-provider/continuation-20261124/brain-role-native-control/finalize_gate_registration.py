from pathlib import Path
import ast,hashlib,json,subprocess
A=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-native-control')
info=json.loads((A/'gate-registration-preparation.json').read_text())
files=info['owned_files']
rows=[]; chunks=[]
for name in files:
    old=(A/'before'/name).read_bytes(); new=(A/'candidate'/name).read_bytes()
    ast.parse(new.decode('utf-8'))
    result=subprocess.run(['git','-c','core.autocrlf=false','diff','--no-index','--full-index','--','before/'+name,'candidate/'+name],cwd=A,capture_output=True)
    assert result.returncode in (0,1),(name,result.stderr)
    patch=result.stdout.replace(('a/before/'+name).encode(),('a/'+name).encode()).replace(('b/candidate/'+name).encode(),('b/'+name).encode())
    chunks.append(patch)
    rows.append({'path':name,'before_sha256':hashlib.sha256(old).hexdigest(),'sha256':hashlib.sha256(new).hexdigest(),'before_lines':len(old.splitlines()),'lines':len(new.splitlines())})
patch=b''.join(chunks);(A/'gate-registration.patch').write_bytes(patch)
def literal_keys(node):
    return {key.value for key in node.keys if isinstance(key,ast.Constant) and isinstance(key.value,str)}
control=ast.parse((A/'candidate/scripts/linux_si9_root_control.py').read_text(encoding='utf-8'))
[run]=[n for n in control.body if isinstance(n,ast.FunctionDef) and n.name=='run_brain_cli_install']
report=run.body[-1].value
assert isinstance(report,ast.Dict)
test=ast.parse((A/'candidate/tests/unit/scaffold/test_linux_gate_router.py').read_text(encoding='utf-8'))
[data]=[n for n in test.body if isinstance(n,ast.FunctionDef) and n.name=='_brain_cli_report_data']
assigned=[n for n in data.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='report' for t in n.targets)]
assert len(assigned)==1 and isinstance(assigned[0].value,ast.Dict)
observed=literal_keys(report);expected=literal_keys(assigned[0].value)
assert observed-{'resource_observations'}==expected, {'control_only':sorted(observed-expected),'test_only':sorted(expected-observed)}
source=ast.parse((A/'candidate/scripts/linux_gate.py').read_text(encoding='utf-8'))
new_names={n.name for n in source.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
old_names={n.name for n in ast.parse((A/'before/scripts/linux_gate.py').read_text(encoding='utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
record={**info,'state':'FROZEN_SOURCE_ONLY_READY_FOR_OWNER_INTEGRATION','files':rows,'patch_sha256':hashlib.sha256(patch).hexdigest(),'new_gate_functions':sorted(new_names-old_names),'report_fields_match_current_control':True,'report_fields':sorted(observed),'static':{'AST':'GREEN4','Ruff':'GREEN4','strict_mypy':'GREEN4 shadow-file, no-incremental','runtime':'UNRUN-PENDING-LINUX','mutations':'UNRUN-PENDING-LINUX'},'base_courier_semantics':'all_public=False permits existing denied/ignored filtering; all admitted public blobs remain, required13 is inclusion only','historical_release_case':'still absent from declarations and refused before S2/S3 effects','native55':'all source pins unchanged','test_or_mutant_recipes':[{'test':'test_brain_cli_job_is_one_closed_b_case_on_its_explicit_target','mutant':'remove BRAIN_CLI_NATIVE_CASE from the B-only leg check; A must be incorrectly admitted'},{'test':'test_brain_cli_retirement_proves_data_bin_absent','mutant':'remove /data/bin from brain cleanup absence verification'},{'test':'test_brain_cli_missing_public_closure_refuses_before_any_blob','mutant':'remove the required source metadata closure check; missing homes/verifier/lock reaches source reads'},{'test':'test_brain_cli_native_report_rejects_unproven_native_or_promoted_facts','mutant':'skip one corresponding closed report/native witness relation'}]}
(A/'gate-registration-record.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
(A/'gate-static-final.json').write_text(json.dumps({'ruff':json.loads((A/'gate-static-first.json').read_text()),'mypy':{'exit':0,'stdout':'Success: no issues found in 4 source files','mode':'strict/no-incremental/shadow-file source analysis only'},'AST':True,'runtime':'UNRUN-PENDING-LINUX'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'patch_sha256':record['patch_sha256'],'files':rows,'report_fields_match_current_control':True},indent=2))