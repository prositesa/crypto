"""Host orchestration for original native Linux runner with offline public artifact mounts."""
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
SOURCE=ROOT/'.claude/worktrees/p8-source-b5'
OUTPUT=ROOT/'.cache/phase8-kimi-assignment-20261106/continuation-20261117/actual-build/run-b5'
DRIVER=ROOT/'_wf/claude-85437152/p8_actual_build.py'
LABEL='P8-ACTUAL-BUNDLES-B5'
HEAD='b5c765bd165bb0fe46e6fcf96929b5e33c025196'


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    return subprocess.check_output(['git','-C',str(SOURCE),*args]).decode('utf-8').strip()


def identity():
    return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'index_sha256':hashlib.sha256(git('ls-files','-s').encode()).hexdigest(),'status':git('status','--porcelain')}


def main():
    before=identity()
    assert before['head'] == HEAD and not before['status']
    assert not OUTPUT.exists(), 'NEW_OUTPUT_REQUIRED'
    OUTPUT.mkdir()
    gatefile=SOURCE/'scripts/linux_gate.py'
    pins={str(p):sha(p) for p in (gatefile,DRIVER,Path(__file__))}
    pg=ROOT/'.cache/phase8-kimi-assignment-20261106/continuation-20261117/actual-build/pregate-a682.log'
    assert 'PREGATE GREEN (static)' in pg.read_text(encoding='utf-8'), 'PREGATE_REQUIRED'
    spec=importlib.util.spec_from_file_location('p8_frozen_original_runner',gatefile)
    assert spec and spec.loader
    gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
    tag,key=gate.runner_tag('amd64',SOURCE)
    assert gate._image_exists(tag), 'QUALIFIED_IMAGE_REQUIRED'
    image_id=gate._image_id(tag)
    assert image_id.startswith('sha256:')
    mounts=(gate.source_mount(SOURCE),gate.Mount(target=gate.SCRATCH),gate.Mount(target='/p8-input',source=str(ROOT/'.cache/p8-cli-artifacts'),kind='bind',readonly=True),gate.Mount(target='/agy-input',source=str(ROOT/'.cache/continuation-20261024/phase8-gemini-continuation/artifact-20261030'),kind='bind',readonly=True),gate.Mount(target='/p8-tools',source=str(DRIVER.parent),kind='bind',readonly=True),gate.Mount(target='/p8-out',source=str(OUTPUT),kind='bind'))
    command=gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','/p8-tools/p8_actual_build.py'))
    actual=gate.ContainerSpec(image=tag,command=command,network=False,mounts=mounts,labels=gate._labels(LABEL,'run'))
    receipt={'status':'STARTED','before':before,'pins':pins,'image':tag,'image_id':image_id,'network':False,'provider_program_executed':False}
    record=OUTPUT/'HOST_RECEIPT.json'; record.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    code=gate._single('run',actual,LABEL,gate.PYTEST_TIMEOUT_S)
    after=identity(); receipt.update({'exit':code,'after':after,'source_unchanged':before==after,'pins_unchanged':all(sha(Path(p))==h for p,h in pins.items()),'status':'TERMINAL'})
    record.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    if code or before!=after or not receipt['pins_unchanged']: raise SystemExit(code or 1)


if __name__=='__main__':
    main()
