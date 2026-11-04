import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');O=pathlib.Path(__file__).parent;C=B/'.cache/p6-full-closure'
p=C/'frozen_router_status_current_policy_capture.py';s=p.read_text(encoding='utf-8')
selectors=json.loads((O/'NATIVE-SELECTORS.json').read_text(encoding='utf-8'))
a="assert selectors == ['tests/unit/service/test_brain_status_current.py']";assert s.count(a)==1
q=O/'frozen_router_main84.py';q.write_text(s.replace(a,'assert selectors == '+repr(selectors)),encoding='utf-8')
old=ast.parse(s);new=ast.parse(q.read_text(encoding='utf-8'))
assert [ast.dump(n) for n in old.body if isinstance(n,ast.FunctionDef)]==[ast.dump(n) for n in new.body if isinstance(n,ast.FunctionDef)]
(O/'ROUTER-WRAPPER-SCOPE-PROOF.json').write_text(json.dumps({'original_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'current_sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'only_change':'exact current dependency selectors asserted; all functions/command/policy/resource/source/pack checks unchanged','projection_only_not_full_image_acceptance':True,'first_prepare_shell_quoting_failure_and_missing_script_stop_preserved':'No native process ran during either stop'},indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(q),str(B/'.claude/worktrees/wf_9d669769-6a3-9'),str(B/'.cache/p6-current-main84-affected1'),'P6-MAIN84-CURRENT-ARM',*selectors],check=True)
