import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024/linux-runtime-reconciliation'
pdir=base/'l6-arm64-proposal'
b=base/'l6-arm64-append-candidate'
pdir.mkdir(parents=True,exist_ok=True)
(b/'proof').mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
logical='scripts/linux_gate.py'
original=wt/logical
assert sha(original)=='a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24'
text=original.read_text(encoding='utf-8')
tree=ast.parse(text)
node=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ARM64_SPOT_TESTS')
old=ast.literal_eval(node.value)
assert len(old)==13
append=(
 'tests/unit/vault/test_linux_vault_vectors.py',
 'tests/unit/vault/test_file_vault_io.py',
 'tests/unit/vault/test_linux_cli.py',
 'tests/unit/transport/test_signing_rsa.py',
 'tests/unit/vault/test_process_guard.py',
)
assert not set(old)&set(append)
modules=[]
for name in append:
    path=wt/name
    assert path.is_file()
    t=ast.parse(path.read_text(encoding='utf-8'))
    calls=[n for n in ast.walk(t) if isinstance(n,ast.Call)]
    forbidden=[ast.unparse(n.func) for n in calls if isinstance(n.func,ast.Attribute) and n.func.attr in {'skip','skipif','xfail','importorskip'}]
    assert forbidden==[],(name,forbidden)
    assert not any(isinstance(n,(ast.Assign,ast.AnnAssign)) and any(isinstance(x,ast.Name) and x.id=='pytestmark' for x in (n.targets if isinstance(n,ast.Assign) else [n.target])) for n in t.body)
    assert not any(isinstance(n,ast.Name) and n.id in {'given','settings'} for n in ast.walk(t))
    test_functions=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    assert all(not {'real_vault','windows_fake_backend','windows_real'}&{a.arg for a in n.args.args} for n in test_functions)
    modules.append({'path':name,'sha256':sha(path),'bytes':path.stat().st_size,'top_level_test_functions':len(test_functions),'skip_xfail_calls':0,'module_skip_mark':False,'Hypothesis_settings_changes_or_draws':False})
coverage={
 append[0]:{'axis':'KAT/format','witnesses':['test_shared_tvk1_vector_is_literal_parse_and_render','test_shared_structural_header_does_not_claim_authentication','test_shared_opaque_envelope_vector_and_native_selected_owner','test_shared_empty_index_file_vector','test_shared_entry_vector','test_derived_roles_preserve_current_first_identity_and_caller_master_ownership'],'meaning':'The same public fixture reaches native header/endian layout, HKDF/AEAD opaque/index/entry and key-role composition; no old1429 suite replay needed just to select this architecture frontier.'},
 append[1]:{'axis':'native IO/flock/publication/rotation','witnesses':['test_real_busy_path_observes_the_original_five_second_deadline','test_two_processes_open_independent_lock_descriptions_and_lose_no_update','test_sigkill_during_each_publication_stage_keeps_a_complete_primary','test_ten_generation_backups_and_interrupted_prune_are_recoverable','test_rotation_reseals_all_entries_and_removes_managed_old_key_history','test_rotation_authenticates_its_complete_next_key_candidate_before_publication'],'work':'Existing whole module necessarily includes50 fork/SIGKILL cases and the genuine5s busy case. Child poll/join limits remain10s and do not become more lenient under emulation. No new iterations or timeout override.'},
 append[2]:{'axis':'FIFO intake and actual Linux CLI composition','witnesses':['test_real_fifo_factory_closes_fd_wipes_both_masters_and_never_initializes','test_registered_masker_is_the_context_and_keymanager_output_owner','test_actual_ctl_factory_routes_guard_then_fifo_then_native_initialization','test_public_prefix_refusal_keeps_key_fd_owned_by_caller','test_derivation_cannot_swap_which_original_masters_are_registered_and_wiped'],'meaning':'Real POSIX FIFO descriptor intake, native FileVault initialization/ctl composition, master ownership and public-route isolation; no secret/credential file or live account is read.'},
 append[3]:{'axis':'native signing primitives and wire encoding','witnesses':['test_the_signature_equals_an_independent_rfc_8017_computation','test_the_documented_pkcs8_forms_load_and_sign_the_same','test_a_signed_read_carries_a_signature_that_verifies_over_the_transmitted_string','test_the_rsa_and_the_ed25519_flows_differ_only_in_the_key'],'meaning':'Native cryptography RSA/PKCS8/SHA256/base64 and Ed25519 calls with an independent integer RFC8017 oracle. It builds requests only; no transport or exchange operation. One module-scoped RSA2048 fixture, not paid/account work. This is primitive/encoding ARM coverage, not a new claim of integrated encrypted-RSA or remote acceptance.'},
 append[4]:{'axis':'native Linux process guard','witnesses':['test_native_kernel_state_is_protected_and_repeated_setup_is_safe','test_each_native_failure_refuses_without_foreign_error_or_retained_detail'],'work':'Two real kernel positive subprocesses plus nine existing causal failure subprocesses; child bound30s. Host pytest process settings are unchanged.'},
}
proposal={'status':'SOURCE_ONLY_MINIMAL_APPEND_FIVE_PROPOSAL_NO_ARM_EXECUTION','source_path':logical,'preimage_sha256':sha(original),'claim_release':'ROOT task06e5074ac/canonicalebb02; manual18449 actualEXIT0/up5/down0/conflicts0. Cache candidate only, no tracked application.','plan':{'path':str(root/'.cache/linux-design/PLAN.md'),'sha256':sha(root/'.cache/linux-design/PLAN.md'),'lines':[86,183],'meaning':'Tasks touching vault/crypto require ARM and fixed list gains vault/signing modules.'},'original13_prefix':list(old),'append_only_paths':list(append),'module_guards':modules,'coverage':coverage,'why_five':'One public KAT/format module, one native transactional owner IO module, one real FIFO/CLI composition module, one signature/encoding module covering RSA and Ed25519, and one Linux guard module. Each adds a requested independent portability frontier. Extra full format/header/intake/cohort files would duplicate these spot boundaries; their x86 acceptance and broader L6 completion are retained separately.','explicit_exclusions':['tests/unit/vault/test_vault_contract.py retains Windows parameters','tests/unit/vault/test_private_half.py retains a Windows-only fixture','tests/unit/vault/test_keypairs_rsa.py retains Windows-only cases','tests/unit/vault/test_windows_vault.py and test_windows_real.py are Windows-specific','No new selector syntax such as file::node because the existing module-existence guard takes actual paths.'],'work_size':{'top_level_new_test_functions':sum(x['top_level_test_functions'] for x in modules),'known_crash_parameters':50,'known_guard_subprocesses':11,'known_real_busy_seconds':5,'new_actual_collected_count':None,'duration':'Unknown until official ARM run. Do not promise a wall time or change5400s/slots/profile to fit. Existing approved13 entries necessarily rerun as the unchanged authoritative spot prefix on changed Linux-vault source; no new unique-credit donation from earlier1102.'},'affected_scaffold_conditions':[{'node':'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist','effect':'Now checks all18 real module paths; no test change needed.'},{'node':'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_check_needs_a_report_and_refuses_any_skip','effect':'Unchanged: every selected test must run with no skips, actual report/exit agreement. Preserve this assertion and all generic reporting checks.'}],'no_other_source_scope':['No baseline, ledger, quotas, resources, slots, timeouts, PASSED_FLOOR, profiles, settings, test producer or dependency changes.','Shared vault conftest real_vault is not autouse and none of the five consumes it. Windows-only helper declarations are not invoked. Static marker inspection is not runtime proof; any actual ARM skip/failure remains RED.'],'next':'Independent source peer/apply/checkpoint then unchanged official linux_gate.py arm64 on immutable source. Required full strict/L6/L7/deployment acceptance remains separate.'}
(pdir/'proposal.json').write_text(json.dumps(proposal,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
before=b/'proof/before.py'
assert not before.exists(); before.write_bytes(original.read_bytes())
p=b/'source'/logical;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists()
new_tuple='ARM64_SPOT_TESTS: Final = (\n'+''.join('    '+repr(name)+',\n' for name in (*old,*append))+')\n'
lines=text.splitlines(keepends=True)
lines[node.lineno-1:node.end_lineno]=[new_tuple]
p.write_text(''.join(lines),encoding='utf-8')
fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
assert fmt.returncode==0
p.write_bytes(fmt.stdout)
ck=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(b/'proof/format-binary-stdin.log').write_bytes(fmt.stderr)
(b/'proof/ruff-binary-stdin.log').write_bytes(ck.stdout+ck.stderr)
assert ck.returncode==0,(ck.stdout+ck.stderr).decode('utf-8')
z=ast.parse(p.read_text(encoding='utf-8'));norm=copy.deepcopy(z)
new_node=next(n for n in norm.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ARM64_SPOT_TESTS')
values=ast.literal_eval(new_node.value)
assert values[:13]==old and values[13:]==append and len(values)==18
new_node.value=copy.deepcopy(node.value)
assert dump(tree)==dump(norm)
patch=''.join(difflib.unified_diff(before.read_text(encoding='utf-8').splitlines(keepends=True),p.read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+logical,tofile='b/'+logical))
(b/'proof/append-only.patch').write_text(patch,encoding='utf-8')
ready={'status':'FROZEN_ARM64_APPEND_ONLY_ONE_FILE_SOURCE_RUFF_GREEN_NATIVE_PENDING','source_root':str(b/'source'),'file':{'path':logical,'before_sha256':sha(before),'sha256':sha(p),'bytes':p.stat().st_size},'proposal_path':str(pdir/'proposal.json'),'proposal_sha256':sha(pdir/'proposal.json'),'append_paths':list(append),'original13_prefix_exact':True,'whole_module_AST_exact_after_only_tuple_reversal':True,'all_other_constants_and_functions_exact':True,'checks':{'Ruff_binary_logical':ck.returncode,'format_binary_logical':fmt.returncode,'source_marker_checks':'5modules no skip/xfail/module marks or Hypothesis draws/settings; no Windows fixture consumers','imports_native_pytest_mypy':0},'patch_sha256':sha(b/'proof/append-only.patch'),'conditions':'ROOT independent source peer, apply/checkpoint, then actual official ARM with strict no-skip. No claimed ARM or phase acceptance, no resource/policy change.','actions':{'tracked_source_Git_docs':0,'product_imports_tests_native_mypy':0}}
out=b/'proof/source-ready.json'
out.write_text(json.dumps(ready,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'proposal_sha256':sha(pdir/'proposal.json'),'source_ready':str(out),'source_ready_sha256':sha(out),'gate_sha256':sha(p),'new_module_function_count':proposal['work_size']['top_level_new_test_functions'],'append_paths':list(append)},indent=2))
