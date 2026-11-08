from pathlib import Path
import ast,hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-funding';head='e05887609c060030bf3e1147958f02121e3ec8e4';base='0f2f789f78803384a96a1e8a1cf30ca693b0f8f1'
g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip();assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
assert set(g('diff','--name-only',base,head).splitlines())=={'AGENTS.md','docs/HANDOFF.md','tests/unit/service/test_paper_funding.py'}
pgp=r/'.cache/integration/funding40-native-window/PG_FUNDING40_0F2_RECEIPT.json';pg=json.loads(pgp.read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
tool=r/'_wf/claude-85437152/pregate.py';assert hashlib.sha256(tool.read_bytes()).hexdigest()==pg['before']['tool_sha256']
for f,expected in pg['before']['plans'].items():assert hashlib.sha256((r/f).read_bytes()).hexdigest()==expected
file='tests/unit/service/test_paper_funding.py';t=ast.parse((w/file).read_text(encoding='utf-8'));name='test_actual_wire_pair_and_unrelated_updates';node=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name);assert not node.decorator_list
label='ROOT-FUNDING-FENCE-DIAG3-E058-ARM';cmd=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',file+'::'+name]
q=r/'.cache/integration/funding40-native-window';out=q/'FENCE_DIAG3_PREPARED_JOB.json';assert not out.exists();out.write_text(json.dumps({'head':head,'command':cmd,'grade':'DIAGNOSTIC_ONE_ORIGINAL_FAILED_CASE_ONLY_NOT_ACCEPTANCE','static_reuse':'Actual0f2 default169GREEN; ALLproduct/package/tool/plans exact; only original connection/fence diagnostics and platformlesson doc, current1 Ruff/format/mypyGREEN and literal/markerpreflight','original_scope':'Sameactualwire/setup/waits/rates/assertions, failurecontext enrichedwithactual public connection metadata only; no newsource/guard behavior','other_cases':'39UNRUN, notinvoked'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(cmd,cwd=r).returncode)
