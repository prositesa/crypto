"""Ordinary existing isolated runner on current clean published claim; no actual edits."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == '18c7e3b6'+git('rev-parse','HEAD')[8:]
assert git('status','--porcelain') == ''
meta = runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
paths = [p for p in subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0') if p]
assert len(paths) == 969
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
freeze = {'head':git('rev-parse','HEAD'),'pins':{p:sha(root/p) for p in paths},
    'shared_memory_pins':{str(memory/p):sha(memory/p) for p in ('MEMORY.md','project_ai-trader-desktop.md')},
    'ignored_extra_file_pins_hash_only_no_config_content':{'.claude/settings.local.json':sha(root/'.claude/settings.local.json')}}
assert meta['inventory']() == set(paths)|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
before = here/'before-repair2.json'
assert not before.exists()
before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
def stable():
    assert all(sha(root/p) == d for p,d in freeze['pins'].items())
    assert all(sha(Path(p)) == d for p,d in freeze['shared_memory_pins'].items())
    assert all(sha(root/p) == d for p,d in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    assert meta['inventory']() == set(freeze['pins'])|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
    assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == freeze['head'] and git('status','--porcelain') == ''
stable()
sys.path.insert(0,str(root))
from scripts import linux_gate as gate
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert gate._image_id(image) == image
label='R11-GUARD-IMPORT-RUNTIME-REPAIR2'
command=('/opt/venv/bin/python','-I','/src/.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1/import-runtime-v21/run_repair2_linux.py')
spec=gate.ContainerSpec(image=image,command=gate.inner_command('run',rest=command),network=False,
    mounts=(gate.source_mount(root),gate.Mount(target=gate.SCRATCH)),labels=gate._labels(label,'run'))
start=here/'repair2-start.json'
assert not start.exists()
start.write_text(json.dumps({'freeze_sha256':sha(before),'candidate_sha256':sha(here/'candidate.json'),
    'host_helper_sha256':sha(Path(__file__)),'inner_helper_sha256':sha(here/'run_repair2_linux.py'),
    'normal_docker_argv':gate.create_args(spec,'RUNNER_ASSIGNS_SLOT'),'no_product_import_on_host':True},indent=2)+'\n',encoding='utf-8')
result=gate._single('run',spec,label,gate.PYTEST_TIMEOUT_S)
stable()
out=here/'repair2-host-result.json'
assert not out.exists()
out.write_text(json.dumps({'exit':result,'all969_same2_inventory970_hash_only_and_head_stable':True,
    'start_sha256':sha(start),'whole_or_actual_acceptance':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':result}))
raise SystemExit(result)
