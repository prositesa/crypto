"""ROOT-only single diagnostic launch on the exact immutable cd796 archive.

This host is NOT a gate. Import/AST review creates no native process. Execute
once after review; native-once is an exclusive attempt marker, including INFRA.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1]
ARCHIVE = CACHE / 'linux-archives/P6-PACKAGE-OWNERSHIP-CORRECTED-SOURCE'
SOURCE = ARCHIVE / 'source'
PLAN = HERE / 'plan.json'
PLAN_SHA = '8c502c80b98ad9bcfdf079ed2cf59aa3aa6a55360e26b6a0f62114c2da29887b'
LABEL = 'P6-COLD-PUBLIC-RISK-DIAGNOSTIC-ONE'
GATE_SHA = '447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e'
EXPECTED_HEAD = 'cd7969c8d223cf103c8fdb9036901e738084c2d4'
EXPECTED_IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'


class Infra(RuntimeError):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with path.open('x', encoding='utf-8') as handle:
        handle.write(json.dumps(value, sort_keys=True, indent=2) + '\n')


def inventory():
    result = {}
    for path in sorted(SOURCE.rglob('*')):
        relative = path.relative_to(SOURCE)
        if relative.parts[0] == '.cache':
            continue
        if path.is_symlink() or path.is_junction():
            raise Infra('cold source symlink/junction unsupported')
        if path.is_file():
            result[relative.as_posix()] = digest(path)
    return result


def load_gate():
    sys.dont_write_bytecode = True
    name = '_cold_risk_pinned_official_gate'
    spec = importlib.util.spec_from_file_location(name, SOURCE / 'scripts/linux_gate.py')
    if spec is None or spec.loader is None:
        raise Infra('cannot load pinned official gate')
    gate = importlib.util.module_from_spec(spec)
    # Standard import registration only; no module clearing/reloading/stubbing.
    sys.modules[name] = gate
    spec.loader.exec_module(gate)
    if gate.ROOT.resolve() != SOURCE.resolve():
        raise Infra('gate ROOT differs from cold archive')
    return gate


def main():
    if len(sys.argv) != 1:
        raise Infra('no arguments: this launch is fixed to exactly one cd796 diagnostic')
    if HERE != Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p6-e1-package-ownership-repair/cold-risk-probe').resolve():
        raise Infra('run from canonical cache only')
    if digest(PLAN) != PLAN_SHA:
        raise Infra('reviewed plan bytes differ')
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    if plan['head'] != EXPECTED_HEAD or plan['attempts'] != 1 or not plan['diagnostic_only']:
        raise Infra('authority or diagnostic scope differs')
    manifest_path = ARCHIVE / 'manifest.json'
    zip_path = ARCHIVE / 'source.zip'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest['head'] != EXPECTED_HEAD or manifest['files'] != plan['source_files']:
        raise Infra('source manifest identity differs')
    if digest(manifest_path) != plan['archive_manifest_sha256']:
        raise Infra('manifest bytes differ')
    if digest(zip_path) != manifest['archive_sha256'] or digest(zip_path) != plan['archive_zip_sha256']:
        raise Infra('source ZIP differs')
    if manifest['files']['scripts/linux_gate.py'] != GATE_SHA:
        raise Infra('official gate source differs')
    for name in ('observer','probe'):
        if digest(HERE / f'{name}.py') != plan[f'{name}_sha256']:
            raise Infra(f'{name} bytes differ')
    before = inventory()
    if before != manifest['files'] or len(before) != 1417:
        raise Infra('full archive source inventory differs before launch')
    # Every invocation, including INFRA, consumes this exclusive one-attempt path.
    out = HERE / 'native-once-v2'
    out.mkdir(exist_ok=False)
    native = out / 'native-output'
    native.mkdir()
    save(out / 'source-before.json', before)
    bindings = {'plan':digest(PLAN),'manifest':digest(manifest_path),
                'zip':digest(zip_path),'observer':digest(HERE/'observer.py'),
                'probe':digest(HERE/'probe.py'),'host':digest(__file__)}
    result = {'kind':'COLD_PUBLIC_RISK_DIAGNOSTIC_ONLY','status':'INFRA',
              'head':EXPECTED_HEAD,'source_file_count':1417,'bindings':bindings,
              'approved_attempts':1,'autoretry':False,'official_gate_accepted':False,
              'runtime_probe_accepted':False,'full_phase_accepted':False}
    code = 3
    try:
        gate = load_gate()
        if (gate.CONTAINER_USER,gate.CONTAINER_UID,gate.MEMORY_LIMIT,gate.SLOT_COUNT) != ('1000:1000',1000,'4g',6):
            raise Infra('official default UID/resource/slot profile differs')
        tag,key = gate.runner_tag('amd64')
        image = gate._image_id(tag)
        if (tag,key,image) != (plan['image_tag'],plan['image_key'],EXPECTED_IMAGE):
            raise Infra('reviewed existing official image differs; no build/pull')
        command = gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','/cold-risk-probe/probe.py'))
        spec = gate.ContainerSpec(
            image=image,command=command,network=False,
            mounts=(gate.source_mount(SOURCE),gate.Mount(target=gate.SCRATCH),
                    gate.Mount(target='/cold-risk-probe',source=str(HERE),kind='bind',readonly=True),
                    gate.Mount(target='/cold-risk-output',source=str(native),kind='bind')),
            labels=gate._labels(LABEL,'cold-public-risk-diagnostic-only'),
        )
        args = gate.create_args(spec,'SLOT_ASSIGNED_BY_UNCHANGED_GATE')
        if spec.user != '1000:1000' or spec.network or any(v in args for v in ('--privileged','--cap-add','--pid','--userns')):
            raise Infra('unexpected privilege or namespace alteration')
        save(out/'selection.json',{
            'head':EXPECTED_HEAD,'gate_sha256':GATE_SHA,'image_id':image,'image_tag':tag,
            'image_key':key,'base_digest':gate.BASE_DIGESTS['amd64'],
            'memory':gate.MEMORY_LIMIT,'slots':gate.SLOT_COUNT,'user':spec.user,
            'network':'none','command':command,'create_args':args,
            'official_snapshot_install':gate.INSTALL_COMMAND,
            'outer_run_environment':gate.TOOLS_ENVIRONMENT,
            'cold_child_environment':plan['cold_environment'],
            'cold_child_timeout_s':60,'outer_timeout_s':gate.PYTEST_TIMEOUT_S,
            'diagnostic_only':True,'acceptance_from_this_run':False,
        })
        print(json.dumps({'diagnostic_start':LABEL,'source':EXPECTED_HEAD,
                          'image':image,'output':str(out),'acceptance':False}),flush=True)
        outcome = gate.run_container(spec,out/'run.log',gate.PYTEST_TIMEOUT_S,echo=True)
        result.update({'container_name':outcome.name,'container_exit':outcome.exit_code,
                       'timed_out':outcome.timed_out,'inner_result':outcome.result,
                       'raw_sha256':digest(out/'run.log')})
        inner = outcome.result or {}
        steps = inner.get('steps',{})
        if outcome.timed_out or set(steps) != {'snapshot','install','run'} or any(
            steps.get(s,{}).get('exit') != 0 for s in ('snapshot','install')
        ):
            raise Infra('official snapshot/install/run evidence incomplete')
        witness_path = native/'native-witness.json'
        witness = json.loads(witness_path.read_text(encoding='utf-8'))
        if witness.get('diagnostic_only') is not True or witness.get('official_gate_accepted') is not False:
            raise Infra('diagnostic boundary missing')
        if witness.get('plan_sha256') != PLAN_SHA or witness.get('source_head') != EXPECTED_HEAD:
            raise Infra('native witness plan/source binding differs')
        if not witness.get('hook_trace_intact') or not witness.get('private_inventory_unchanged') or witness.get('cold_timeout'):
            raise Infra('observer or private source integrity incomplete')
        native_code = witness['original_cold_child_returncode']
        if native_code not in (0,1) or steps['run']['exit'] != native_code or outcome.exit_code != native_code:
            raise Infra('native command/outer run exit identity differs')
        result.update({'status':'DIAGNOSTIC_CAPTURED_NO_ACCEPTANCE',
                       'original_cold_child_returncode':native_code,
                       'native_witness_sha256':digest(witness_path),
                       'hook_trace_sha256':digest(native/'hook.jsonl'),
                       'private_before_sha256':digest(native/'private-before.json'),
                       'private_after_sha256':digest(native/'private-after.json')})
        code = native_code
    except Exception as error:
        result['exception_class'] = type(error).__name__
        result['infra'] = str(error) if isinstance(error,Infra) else 'launcher failure; preserve all raw evidence'
        code = 3
    finally:
        try:
            after = inventory()
            save(out/'source-after.json',after)
            unchanged = after == before == manifest['files']
            stable = all(digest(path) == bindings[name] for name,path in (
                ('plan',PLAN),('manifest',manifest_path),('zip',zip_path),
                ('observer',HERE/'observer.py'),('probe',HERE/'probe.py'),('host',Path(__file__))))
            result.update({'all1417_source_files_unchanged':unchanged,
                           'zip_plan_manifest_probe_host_unchanged':stable})
            if not unchanged or not stable:
                result['status']='INFRA_BINDING_OR_SOURCE_CHANGED'
                code = 3
        except Exception as error:
            result['inventory_exception_class']=type(error).__name__
            code=3
        result['host_exit']=code
        save(out/'result.json',result)
        print(json.dumps(result),flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
