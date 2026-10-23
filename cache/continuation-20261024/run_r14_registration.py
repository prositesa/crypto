import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/continuation-20261024/r14-registration'
out.mkdir()
files=['src/trader/config/keys.py','scripts/linux_gate.py','tests/unit/config/test_posture_and_phase_gate.py']
tests=[
'tests/unit/config/test_posture_and_phase_gate.py::test_phase_4_registration_requires_evidence_and_does_not_record_acceptance',
'tests/unit/config/test_posture_and_phase_gate.py::test_no_phase_4_evidence_or_human_approval_can_be_omitted',
'tests/unit/config/test_posture_and_phase_gate.py::test_phase_4_example_count_is_evidence_for_a_result_not_a_truthy_gate_value',
'tests/unit/config/test_loader_fail_closed.py::test_a_row_can_neither_pass_nor_fail_a_phase_gate',
'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist',
]
for node in tests:
    assert (root/node.split('::')[0]).exists()
commands={
'ruff-check':[str(root/'.venv/Scripts/ruff.exe'),'check',*files],
'ruff-format':[str(root/'.venv/Scripts/ruff.exe'),'format','--check',*files],
'mypy':[str(root/'.venv/Scripts/mypy.exe'),'--strict',*files],
'pytest':[str(root/'.venv/Scripts/python.exe'),'-B','-m','pytest','-q',*tests,f'--basetemp={out/"temp"}',f'--junitxml={out/"pytest.xml"}'],
}
records={}
for name,command in commands.items():
    log=out/f'{name}.log'
    with log.open('w',encoding='utf-8') as h:
        done=subprocess.run(command,cwd=root,stdout=h,stderr=subprocess.STDOUT,timeout=180)
    records[name]={'exit':done.returncode,'command':command,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
    print(name,done.returncode,log.read_text(encoding='utf-8')[-3000:],flush=True)
record={'commands':records,'files':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files},'phase4_acceptance_recorded':False}
(out/'result.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
assert all(item['exit']==0 for item in records.values())
