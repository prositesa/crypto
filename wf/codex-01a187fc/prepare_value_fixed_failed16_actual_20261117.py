from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest()
C=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/history-value-test1-integration-20261117-v1/COMMITTED_SOURCE.json';c=json.loads(C.read_bytes())
assert c['source_head']=='878034bf6824dd666333eb283c92d1c145c139f0' and c['source_tree']=='932e2161aadb76ff6069f0191abd0ac2a51e3377'
p=R/'_wf/codex-01a187fc/run_factory_actual_failed16_20261117.py';s=p.read_text(encoding='utf-8');m=ast.parse(s)
values={n.targets[0].id:ast.literal_eval(n.value) for n in m.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('HEAD','TREE','SELECTORS','LABEL')}
healthy='tests/unit/service/test_native_paper_inputs.py::test_real_factory_reduction_captures_once_without_public_reads_or_financial_write'
ordered=(healthy,*(n for n in values['SELECTORS'] if n!=healthy));assert len(ordered)==8
s=s.replace("HEAD="+repr(values['HEAD']),"HEAD="+repr(c['source_head'])).replace("TREE="+repr(values['TREE']),"TREE="+repr(c['source_tree']))
s=s.replace('p5-factory-offloop-failed16-a','p5-factory-value-fixed-failed16-a').replace('p5-factory-offloop-failed16','p5-factory-value-fixed-failed16').replace(values['LABEL'],'DIAG-P5-FACTORY-VALUE-FIXED-FAILED16-A')
s=s.replace('SELECTORS='+repr(values['SELECTORS']),'SELECTORS='+repr(ordered))
assert "'--',*SELECTORS]" in s;s=s.replace("'--',*SELECTORS]","'--','--maxfail=1',*SELECTORS]")
s=s.replace("'scope':'DIAGNOSTIC_NOT_QUALIFYING'","'scope':'DIAGNOSTIC_FAILED16_HEALTHY_FIRST_STOP_AT_FIRST_FAILURE_NOT_QUALIFYING'")
s=s.replace("'expected_cases':16,'wrapper_sha256'","'expected_cases':16,'healthy_first':True,'maxfail':1,'value_test1_integration':'bfedc6291e943f5d0a5c759e588b2aef16a18cbc7560919d4a2f6669c0fc1e1e','value_test1_type':'8c0194e587b0f31ea15f98272bbc30e24804bbdf778fa597a82066daa1779835','previous_healthy1_RED':'8b5fb229671917fd774dd5fc0210153631204c0c38c5b3d8f49be34fff78c6b3','wrapper_sha256'")
ast.parse(s);q=p.with_name('run_factory_value_fixed_failed16_actual_20261117.py');assert not q.exists();q.write_bytes(s.encode('utf-8'));print('RUNNER',sha(q.read_bytes()),flush=True)
