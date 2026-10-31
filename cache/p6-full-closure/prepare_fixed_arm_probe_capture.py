import ast,hashlib,json,pathlib
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');D=ROOT/'.cache/p6-full-closure';source=D/'frozen_router_capture.py';target=D/'frozen_router_risk_probe_capture.py';assert not target.exists()
raw=source.read_bytes();text=raw.decode('utf-8');needle='for selector in selectors:\n';assert text.count(needle)==1
selector='tests/probes/test_public_risk_arm.py::test_native_arm_public_risk_cold_diagnostic'
text=text.replace(needle,'assert selectors == '+repr(['-m','probes','-s',selector])+'\nfor selector in ['+repr(selector)+']:\n',1)
text=text.replace("state='RUNNING',qualified=False,phase_closed=False,","state='RUNNING',qualified=False,phase_closed=False,diagnostic_facts_only=True,original_failure_resolved=False,",1)
text=text.replace("state='QUALIFIED_ROUTER_FOCUSED_ONLY' if qualified else 'RED_OR_UNQUALIFIED'","state='QUALIFIED_NATIVE_DIAGNOSTIC_FACTS_ONLY' if qualified else 'RED_OR_UNQUALIFIED'",1)
ast.parse(text);target.write_text(text,encoding='utf-8',newline='\n')
(D/'arm-cold-risk-diagnostic-20261101/probe-capture-derivation.json').write_text(json.dumps({'base_wrapper_sha256':hashlib.sha256(raw).hexdigest(),'new_wrapper_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'change':'Only permit exact explicit single probe selector/-m probes/-s for AST validation; all actual official CLI/pack/source/cleanup predicates remain, state explicitly diagnosticfacts only, no original failure upgrade.','selector':selector,'native_executed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'new_wrapper':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}))
