from pathlib import Path
import ast,hashlib,json,subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
f=p/'candidate/scripts/linux_gate.py';s=f.read_text(encoding='utf-8');a='        artifacts[_BRAIN_APPROVED_LEAF] = approved_bundle';assert s.count(a)==1;s=s.replace(a,a+'\n        if _public_source_metadata() != sealed:\n            raise InfraError("approved brain CLI source binding changed during artifact capture")');f.write_text(s,encoding='utf-8',newline='\n')
f=p/'candidate/tests/unit/scaffold/test_linux_gate_retire.py';s=f.read_text(encoding='utf-8');a='''    # _ROOT_ROLE_START (was 8d0e376f): the binding-format check also admits
    # linux-gate.release-native-bootstrap-binding.v1; every check after it is unchanged.''';assert a in s;s=s.replace(a,'''    # Approved vendor case: exact case+leaf+size+SHA permits its one large payload row.
    # Source rows32MiB, outer payload128MiB, namespaces, native timers and writes stay fixed.''');f.write_text(s,encoding='utf-8',newline='\n')
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_retire.py')
args=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--no-incremental','--cache-dir',str(p/'mypy-cache')]
for name in paths:args.extend(('--shadow-file',name,str(p/'candidate'/name)))
args.extend(paths)
r=subprocess.run(args,cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124',capture_output=True,text=True,encoding='utf-8')
(p/'GATE_MYPY_FIRST.json').write_text(json.dumps({'command':args,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr},indent=2)+'\n',encoding='utf-8')
print(r.stdout+r.stderr)