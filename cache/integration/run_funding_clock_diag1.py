from pathlib import Path
import ast,hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-funding';head='e2098e4127fed4a6ef72adb484fd9e014803f7bd';base='9c5825d9e0aba6dd321d7d5f84394cdcca767950'
g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip();assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
assert set(g('diff','--name-only',base,head).splitlines())=={'docs/HANDOFF.md','tests/unit/service/test_paper_funding.py'}
pgp=r/'.cache/integration/funding38-native-window/PG_FUNDING38_RUNNER_9C5_RECEIPT.json';pg=json.loads(pgp.read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
tool=r/'_wf/claude-85437152/pregate.py';assert hashlib.sha256(tool.read_bytes()).hexdigest()==pg['before']['tool_sha256']
for f,expected in pg['before']['plans'].items():assert hashlib.sha256((r/f).read_bytes()).hexdigest()==expected
file='tests/unit/service/test_paper_funding.py';t=ast.parse((w/file).read_text(encoding='utf-8'));name='test_actual_wire_pair_and_unrelated_updates';node=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name);assert not node.decorator_list
label='ROOT-FUNDING-CLOCK-DIAG1-E209-ARM';cmd=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',file+'::'+name]
q=r/'.cache/integration/funding38-native-window';out=q/'CLOCK_DIAG1_PREPARED_JOB.json';assert not out.exists();out.write_text(json.dumps({'head':head,'command':cmd,'grade':'DIAGNOSTIC_ONE_ORIGINAL_FAILED_CASE_ONLY_NOT_ACCEPTANCE','static_reuse':'Actual9c default169GREEN; ALLproduct/package/tool/plans exact; onlyfailure diagnostics+stdlibasdict import, current1 Ruff/format/mypyGREEN and literal/markerpreflight','original_scope':'Sameactualwire/setup/waits/rates/assertions, failurecontext enrichedwithactualpublicClockmetadata only; no newsource/guard behavior','other_cases':'37UNRUN, notinvoked'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(cmd,cwd=r).returncode)
