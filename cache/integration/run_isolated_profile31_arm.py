from pathlib import Path
import ast,json,subprocess,sys,hashlib
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/root-profile-native31-codec';q=r/'.cache/integration/profile31-native-window'
head='8b50759d7ca2577adfc88ee9c7aebb0b6d0295c0'
g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
pg=json.loads((q/'PG_ISOLATED_PROFILE31_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
folder=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/mv20-profile-data-v1/market-fidelity-integration-v1/preimport-accessor-remedy-v1'
old=json.loads((folder/'NATIVE30_PREP.json').read_text(encoding='utf-8'));selectors=[item['selector'] for item in old['cases']]
new='tests/unit/service/test_paper_profiles.py::test_actual_mixed_core_configuration_uses_original_value_codecs_without_float_hashing'
selectors.insert(1,new)
t=ast.parse((w/'tests/unit/service/test_paper_profiles.py').read_text(encoding='utf-8'));names={n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};cases=0
for selector in selectors:
    node=names[selector.split('::')[1]];count=1
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            value=ast.literal_eval(d.args[0]);value=value.split(',') if isinstance(value,str) else value;assert 'request' not in value
            assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
    cases+=count
assert cases==31
label='ROOT-PROFILE31-8b50-ARM'
cmd=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',*selectors]
p=q/'PROFILE31_NATIVE_PREPARED.json';assert not p.exists();p.write_text(json.dumps({'head':head,'command':cmd,'cases':cases,'AST_and_reserved_preflight':True,'failed_original_positive_FIRST':True,'native':'UNRUN beforethisinvocation'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(cmd,cwd=r).returncode)
