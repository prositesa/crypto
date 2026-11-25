"""One authorized original receipted x86 diagnostic, archive before owned cleanup."""
from pathlib import Path
import argparse
import ast
import hashlib
import importlib.util
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
W=C/'.cache/integration/worktrees/p7-target-witness-source2-01a20b62'
A=Path(__file__).resolve().parent
LABEL='DIAG-P7-TARGET-WITNESS-EB3A3C8-X86-20261125'
HEAD='eb3a3c84b5046b2d43835fff85c08f6625cc8a44'
TREE='d70533dbc7fff86ae1e2b80927f7f617727aa832'
PARENT=C/'.cache/integration/frozen'
F=PARENT/LABEL
OUT=A/'source2-runtime-eb3'
NAMES=(
 'test_target_process_witness_default_retains_original_command_return_and_single_call',
 'test_target_process_witness_uses_same_single_check_and_original_validation',
 'test_target_negative_validation_cannot_be_overridden_by_process_witness',
 'test_target_process_witness_rejects_incomplete_or_changed_schema',
 'test_target_process_witness_rejects_duplicate_missing_and_oversize_records',
 'test_actual_target_witness_own_child_session_pidfd_and_complete_ancestry',
 'test_actual_target_witness_expired_timer_refuses_during_full_capture',
 'test_actual_target_witness_close_attempts_all_fds_and_preserves_primary',
 'test_actual_target_witness_changed_ancestor_refuses_without_uid_or_pid_mock',
)

def main():
 spec=importlib.util.spec_from_file_location('p7_witness_original_qualify',C/'_wf/claude-85437152/qualify.py')
 q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
 source=q.receipt.ident(W)
 if source['head']!=HEAD or source['tree']!=TREE or source['status_porcelain']:
  raise RuntimeError('Exact clean pushed source required')
 if q.receipt.present(F) or OUT.exists():raise RuntimeError('Fresh owned names required')
 OUT.mkdir(exist_ok=False)
 q.receipt.git(C,'worktree','add','--detach',str(F),HEAD)
 before=q.receipt.ident(F)
 if before['head']!=HEAD or before['tree']!=TREE or not before['detached'] or before['status_porcelain']:
  raise RuntimeError('Exact clean detached diagnostic source required; preserve')
 tree=ast.parse((F/'scripts/linux_gate.py').read_bytes())
 node=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_TARGET_PROCESS_WITNESS_SOURCE')
 literal=ast.literal_eval(node.value)
 if hashlib.sha256(literal.encode()).hexdigest()!='120ca1c079dcd74845af41beb638470f9617c87ae2293ffaecf00313c86bf66a':
  raise RuntimeError('Exact fixed native literal changed; preserve')
 nodes=['tests/unit/scaffold/test_linux_gate_router.py::'+name for name in NAMES]
 args=['pytest','--leg','B','--label',LABEL,'--',*nodes]
 q.receipt.write_json(OUT/'COMMAND.json',{'purpose':'ONE_AUTHORIZED_X86_DIAGNOSTIC_NOT_NARROWED_QUALIFYING_B','head':HEAD,'tree':TREE,'source':str(W),'frozen':str(F),'argv':args,'network':False,'expected_parameterized_outcomes':17,'source_before':before,'authorization':'RootP7 explicit followup','native_or_target_or_effect':False})
 code,receipt=q.receipt.run_receipted(F,LABEL,args,diagnostic=True,expected=before)
 after=q.receipt.ident(F)
 held=q.receipt.unchanged(before,after)
 leaves=q.collected_logs(F/'.cache/linux-gate'/LABEL,'linux-gate')
 q.receipt.write_json(OUT/'RESULT.json',{'exit':code,'receipt':receipt,'source_held':held,'after':after,'actual_gate_leaves':sorted(leaves),'qualification_or_phase_acceptance':False,'runtime_was_Linux_x86_only':True})
 if not leaves:raise RuntimeError('Actual runner leaves absent; preserve all')
 archive,digest=q.archive_logs(OUT,F,LABEL)
 with zipfile.ZipFile(archive) as saved:
  if saved.testzip() is not None or any(name not in saved.namelist() for name in leaves):
   raise RuntimeError('Actual Gate leaves not archived; preserve all')
  count=len(saved.namelist())
 q.receipt.write_json(OUT/'ARCHIVE.json',{'archive':str(archive),'sha256':digest,'unique_crc_members':count,'actual_gate_leaves':sorted(leaves),'archived_before_cleanup':True})
 command=['docker','ps','-aq','--filter','label=trader.linux-gate='+LABEL]
 containers=subprocess.run(command,cwd=C,capture_output=True,text=True,encoding='utf-8',check=False)
 q.receipt.write_json(OUT/'OWNED_CONTAINERS.json',{'command':command,'exit':containers.returncode,'ids':containers.stdout.splitlines(),'stderr':containers.stderr,'scope':'THIS_LABEL_ONLY_AT_READ'})
 if not held or not q.terminal_summary(F,argparse.Namespace(label=LABEL,target='x86'),receipt):
  raise RuntimeError('Terminality/source guard refused; preserve frozen source')
 if containers.returncode or containers.stdout.strip():raise RuntimeError('Owned container absence unproven; preserve')
 q.cleanup(F,PARENT,W,before)
 q.receipt.write_json(OUT/'CLEANUP.json',{'owned_frozen_removed':not q.receipt.present(F),'incident737_untouched':True,'actual_archive_sha256':digest,'owned_containers_absent_at_read':True,'source2_ownership':'Retained pending actual result triage/review/RETURN','no_native_or_phase_acceptance':True})
 print(json.dumps({'exit':code,'archive':str(archive),'sha256':digest,'members':count,'output':str(OUT),'owned_frozen_removed':not q.receipt.present(F)}))
 return code

if __name__=='__main__':raise SystemExit(main())
