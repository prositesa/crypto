from pathlib import Path
import ast
import datetime
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
M=O/'metadata-remedy-v1'
frozen=json.loads((M/'FROZEN.json').read_text(encoding='utf-8'))
head=frozen['head']
assert head.startswith('9eefe790c')
F=R/'.claude/worktrees/run-timing-metadata-9eef-x86'
assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=F)
prior=json.loads((O/'ROOT_ACTUAL_WHOLE_CONFIG_RESULT.json').read_text(encoding='utf-8'))
selectors=[e['id'] for e in prior['failures'] if 'test_no_banned_import' not in e['id']]
assert len(selectors)==10
selectors += ['tests/unit/config/test_defaults.py::test_default_equals_the_user_decision[exec.recv_window_write_ms]','tests/unit/config/test_defaults.py::test_default_equals_the_user_decision[exec.acceptance_margin_ms]','tests/unit/config/test_properties.py::test_a_value_is_accepted_only_if_it_has_the_documented_type_of_the_key']
assert len(selectors)==len(set(selectors))==13
for selector in selectors:
    path,function=selector.split('::')
    function=function.split('[',1)[0]
    tree=ast.parse((F/path).read_text(encoding='utf-8'))
    assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function for n in tree.body)
label='DIAG-TIMING-METADATA-9EEF-X86-A'
args=['pytest','--leg','A','--label',label,'--',*selectors]
(M/'ROOT_EXACT13_PREFLIGHT.json').write_text(json.dumps({'head':head,'worktree':str(F),'command':args,'scope':'EXACTfailed10+new2defaultcases+affectedindependenttypeproperty, no unchanged3457replay','grade':'DIAGNOSTIC_NOT_QUALIFYING','architecture':'Separate actualRED config/native_runtime import boundary remainsOPEN, no skip/exemption/wholeGREEN','product':'Exact9e32; metadata/codeoracles originalbodiesunchanged'},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Root metadata successor9eefe790c clean/pushed; allproductexact9e32, alltestfunction/assertion inversesheld, independentdefault/type entries/glossaryprose corrected/staticallyGREEN. STARTONLY {label} exactfailed10+new2decisioncases+affectedtypeproperty13selectors onOWNdetachedfrozen run-timing-metadata-9eef-x86; no unchanged3457or16replay. Actual whole3457PASS11FAIL remainsREDhistorical/currentwholeunaccepted, separatearchitecture1REDunderUIDaudit; no testexception or fullREADY. Current9e32defaultPG separatelyrunning, sourceMARKETd9c6 samebatchCLOSED0_SOURCE/all17UNRUN, E11servicefiniteclockfixinprogress. ActualfirstPRIMARY/P4/result/restart/default/full5/6 remainopen.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('static2GREEN, exactfailed10+new2+affectedproperty UNRUN.','static2GREEN, exactfailed10+new2+affectedproperty13 actualdiagnostic RUNNING.',1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Run only failed and changed execution timing metadata controls'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R,capture_output=True,text=True,encoding='utf-8')
(M/'ROOT_EXACT13_OUTER.stdout.log').write_text(run.stdout,encoding='utf-8')
(M/'ROOT_EXACT13_OUTER.stderr.log').write_text(run.stderr,encoding='utf-8')
print(run.stdout[-4800:]+run.stderr[-1000:])
raise SystemExit(run.returncode)
