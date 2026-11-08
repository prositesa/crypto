from pathlib import Path
import ast,hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/root-close-model8-226';q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1/model-paired-lineage-remedy'
head='226aa7521e6c04b1573f93cc2e29ddc157c0e96a';g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
pg=json.loads((q/'PREGATE_RESULT.json').read_text(encoding='utf-8'));assert pg['head']==head and pg['terminal_exit']==0 and pg['clean_after']
assert hashlib.sha256((r/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['tool_sha256']
assert g('rev-parse','HEAD^{tree}')==g('rev-parse',head+'^{tree}')
p=q/'SELECTORS.json';assert hashlib.sha256(p.read_bytes()).hexdigest()=='b866a7a67ccffa0c9cfc0fa64c21fca7bb094e5a1e72da2e135e91c0256d59b1';selectors=json.loads(p.read_text(encoding='utf-8'));assert len(selectors)==8
f=w/'tests/unit/execution/test_native_trade_close.py';assert hashlib.sha256(f.read_bytes()).hexdigest()=='7a9b2e755ba063e86a3d8413a6870a43b3ab7fa8ec9d8b4f9319d9cf36122798'
t=ast.parse(f.read_text(encoding='utf-8'));names={n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
for selector in selectors:
    node=names[selector.split('::')[1].split('[')[0]]
    assert '[neutral]' not in selector and '[single]' not in selector
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            v=ast.literal_eval(d.args[0]);v=v.split(',') if isinstance(v,str) else v;assert 'request' not in v
label='ROOT-MODEL8-226-ARM';cmd=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',*selectors]
out=q/'ROOT_MODEL8_PREPARED_JOB.json';assert not out.exists();out.write_text(json.dumps({'head':head,'command':cmd,'source_review':'Root inspected exactfixture delta; original Sim thinchild/coexistence/cancel-noop lineage only, no Protection/guard changes','scope':'MODEL8 only; exact prior2passes not replayed, no actualSource authority','reused_static':'Author currentclean226 defaultPG159 GREEN/toolde21, exactwholetracked tree/test bytes; no passedstatic replay for temporary location','native':'8UNRUN before invocation'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(cmd,cwd=r).returncode)
