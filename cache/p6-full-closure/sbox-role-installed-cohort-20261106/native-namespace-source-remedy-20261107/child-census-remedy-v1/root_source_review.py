from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/p6-arm-installed-role'; Q=Path(__file__).resolve().parent
HEAD='17e86d23221752ab2bddcdad597b763c54ec4948'
def git(*a): return subprocess.check_output(['git',*a],cwd=WORK)
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain')
assert git('diff','--name-only','0ee9d5b22',HEAD).decode().splitlines()==['docs/HANDOFF.md']
p=WORK/'scripts/linux_si9_root_control.py'; t=WORK/'tests/unit/scaffold/test_linux_si9_root_control.py'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='9911ab69801d453fd330f0674c2a3a802251a1cf603689b7f0d30b2ce683043a'
assert hashlib.sha256(t.read_bytes()).hexdigest()=='bb4e714a55592df03fca717540ee0a0b98bf8f13ce155c10c18ce640e9b10cf1'
old=ast.parse(git('show','252423760:scripts/linux_si9_root_control.py').decode('utf-8')); new=ast.parse(p.read_text(encoding='utf-8'))
oc=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='_RoleChildren'); nc=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='_RoleChildren')
om={n.name:n for n in oc.body if isinstance(n,ast.FunctionDef)}; nm={n.name:n for n in nc.body if isinstance(n,ast.FunctionDef)}
for name in ('_signal_children','retire'): assert ast.dump(om[name])==ast.dump(nm[name])
inverse=copy.deepcopy(new); inverse.body=[oc if isinstance(n,ast.ClassDef) and n.name=='_RoleChildren' else n for n in inverse.body if not (isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id in {'_ROLE_PROC_LIMIT','_ROLE_PROC_BIRTH_INDEX','_ROLE_NATIVE_LONG_BYTES','_ROLE_PROCFS_MAGIC'} for a in n.targets))]
assert ast.dump(inverse)==ast.dump(old)
ot=ast.parse(git('show','252423760:tests/unit/scaffold/test_linux_si9_root_control.py').decode('utf-8')); nt=ast.parse(t.read_text(encoding='utf-8'))
added={'test_role_native_proc_record_matches_actual_self_parent_and_birth','test_role_proc_record_refuses_malformed_data','test_role_disappeared_census_entry_cannot_ignore_actual_live_foreign_process'}
nt.body=[n for n in nt.body if not(isinstance(n,ast.FunctionDef) and n.name in added)]; assert ast.dump(nt)==ast.dump(ot)
raw=Q/'frozen-0ee9/P6-ROLE-CENSUS-AFFECTED9-0EE9-X86-result.json'; r=json.loads(raw.read_text(encoding='utf-8'))
assert r['qualified'] is True and r['before']==[] and r['after']==[] and r['image_before']==r['image_after']
assert r['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':9}
log=Q/'frozen-0ee9/P6-ROLE-CENSUS-AFFECTED9-0EE9-X86.log'
assert hashlib.sha256(log.read_bytes()).hexdigest()==r['log_sha256']=='46c0bd75b449d6c30c54f541636a96555364d28f451e3530a8f2b53fa29262a7'
review={
 'status':'INDEPENDENT_INTEGRATED_CENSUS_COMPONENT_SOURCE_REVIEW_CLOSED_ZERO_FINDINGS',
 'author':'E11','reviewer':'Root01a187fc / win-naji','source_head':'0ee9d5b226d8975f5cb24a81048ab14f0b7b224c','current_doc_head':HEAD,
 'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'whole_test_sha256':hashlib.sha256(t.read_bytes()).hexdigest(),
 'whole_source_inverse':'Restore only _RoleChildren and remove four new constants to recover exact original252 module AST; all original other code including timer/Root fence/source/prefix/installed case unchanged.',
 'whole_tests_inverse':'Remove only three appended functions (seven literal new cases), exact original whole test AST recovered; two old actual process causals are reused affected scope.',
 'reviewed':['Only native ECHILD, with WNOWAIT, admits initial empty child state before enabling subreaper; PID/PPID data never authorizes signalling.',
 'Native procfs magic + self PID/readlink/one namespace/status/birth, anchored nofollow directory and bounded stat reads with held/named metadata checks; only fixed /proc paths and actual numeric enumeration, no caller path/PID command.',
 'Positive process births and same owner/self identity rechecked; missing, denied, malformed or changed reads refuse. Disappearing foreign entry ignored only if native P_PID ECHILD and pidfd_open ESRCH both prove unowned/gone.',
 'Empty observed census must agree with native P_ALL ECHILD. Original waitpid-before-kill unreaped-child ownership, final ECHILD, subreaper restoration and timer/pidfd/retirement methods are AST exact.',
 'Whole new tests include real self metadata, five malformed data and actual live-foreign-process refusal; original escaped-session and pre-existing-child tests are unchanged affected causals.'],
 'actual_x86_affected9':'Strict9 PASS/no skips or deselection, raw46c0bd75 on original0ee/2410/ZIP3218a9ad, archive+image held; source only and changed platform still needs ARM.',
 'evidence_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
 'remaining':'ONE official current-head ordinary ARM9 validates actual router kernel before any installed-role release. All three old installed namespaces remain retirement UNCONFIRMED, never deleted/adopted/replayed. Full gates/review/merge/image/release/deploy/phase acceptance remain open.',
 'installed_attempt_released':False,'native_Root_or_phase_accepted':False,
}
out=Q/'ROOT_CENSUS_SOURCE_REVIEW.json'; assert not out.exists(); data=(json.dumps(review,indent=2)+'\n').encode('utf-8'); out.write_bytes(data)
print(json.dumps({'status':review['status'],'sha256':hashlib.sha256(data).hexdigest()}),flush=True)
