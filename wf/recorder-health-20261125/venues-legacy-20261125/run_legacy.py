"""Supplemental original legacy venues suite in the existing pinned Linux harness."""
import argparse
import ast
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import zipfile

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/okx-funding-batch-20261125/legacy-evidence'
SOURCE = CANON / '.cache/integration/inputs/okx-funding-batch-20261125/deploy/router/venues.py'
EXPECTED = '956880684144cd7294a88d22c4cb163d503a843bbd702b3f637b7abdb6a8afc0'
LEGACY = CANON / '.cache/venues'
HARNESS = CANON / '.cache/sync-router/docker_unittest.py'
FILES = ('start-venues.sh', 'restart-venues.sh', 'venues.enabled', 'tests/__init__.py',
         'tests/fakes.py', 'tests/test_bybit.py', 'tests/test_core.py', 'tests/test_kraken.py',
         'tests/test_okx.py', 'tests/test_restart_venues.py', 'tests/test_start_venues.py')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--batch-expectation-variant', action='store_true')
args = parser.parse_args()
suffix = 'batch-expectation-variant' if args.batch_expectation_variant else 'original'
label = 'venues-legacy-956880684144-20261125-' + suffix
AREA.mkdir(parents=True, exist_ok=True)
stage_parent = AREA / 'stages'
stage_parent.mkdir(exist_ok=True)
stage = stage_parent / label
stage.mkdir()
run = AREA / label
run.mkdir()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def write_json(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')

def command(argv, timeout=30):
    return subprocess.run(argv, capture_output=True, timeout=timeout,
                          env={**os.environ, 'MSYS_NO_PATHCONV': '1'})

def checked(argv, timeout=30):
    result = command(argv, timeout)
    if result.returncode:
        raise RuntimeError({'argv': argv, 'code': result.returncode,
                            'stderr': result.stderr.decode('utf-8', 'replace')[-4000:]})
    return result

inputs = {}
for name in ('venues.py', *FILES):
    path = SOURCE if name == 'venues.py' else LEGACY / name
    raw = path.read_bytes()
    if name == 'venues.py' and sha(raw) != EXPECTED:
        raise ValueError('Root source differs from leased exact source SHA; no run')
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as stream:
        stream.write(raw)
    inputs[name] = {'source': str(path), 'source_sha256': sha(raw),
                    'staged_sha256': sha(raw), 'bytes': len(raw)}
variant = None
if args.batch_expectation_variant:
    path = stage / 'tests/test_okx.py'
    before = path.read_bytes()
    old = b'self.assertEqual([len(p["instFamilyList"].split(",")) for p in monthly], [10, 2])'
    new = b'self.assertEqual([len(p["instFamilyList"].split(",")) for p in monthly], [5, 5, 2])'
    assert before.count(old) == 1
    after = before.replace(old, new, 1)
    before_tree, after_tree = ast.parse(before), ast.parse(after)
    normalized = copy.deepcopy(after_tree)
    changed = 0
    for node in ast.walk(normalized):
        if isinstance(node, ast.FunctionDef) and node.name == 'test_funding_gap_is_patched_with_monthly_family_files_once':
            for call in ast.walk(node):
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                        and call.func.attr == 'assertEqual' and len(call.args) == 2
                        and isinstance(call.args[1], ast.List)
                        and [getattr(item, 'value', None) for item in call.args[1].elts] == [5, 5, 2]):
                    call.args[1] = ast.List(elts=[ast.Constant(10), ast.Constant(2)], ctx=ast.Load())
                    changed += 1
    assert changed == 1 and ast.dump(normalized) == ast.dump(before_tree)
    path.write_bytes(after)
    inputs['tests/test_okx.py']['staged_sha256'] = sha(after)
    variant = {'only_byte_replacement': {'old': old.decode(), 'new': new.decode()},
               'original_test_sha256': sha(before), 'variant_test_sha256': sha(after),
               'all_other_module_AST_and_bytes_held': True,
               'original_result_not_relabelled': True}

harness_raw = HARNESS.read_bytes()
tree = ast.parse(harness_raw)
image = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
             and any(isinstance(target, ast.Name) and target.id == 'IMAGE' for target in node.targets))
assert re.fullmatch(r'python:3\.14-slim-trixie@sha256:[0-9a-f]{64}', image)
image_data = json.loads(checked(['docker', 'image', 'inspect', image]).stdout)[0]
assert image_data['Os'] == 'linux' and image_data['Architecture'] == 'amd64'
provenance = {'scope': 'SUPPLEMENTAL LEGACY REGRESSION ONLY; not qualification or production',
              'label': label, 'producer_sha256': EXPECTED, 'inputs': inputs,
              'harness_path': str(HARNESS), 'harness_sha256': sha(harness_raw),
              'harness_image': image, 'image_id': image_data['Id'],
              'image_os': image_data['Os'], 'image_arch': image_data['Architecture'],
              'runner_sha256': sha(Path(__file__).read_bytes()), 'variant': variant}
write_json(run / 'staging.json', provenance)
cidfile = run / 'container.cid'
cid = None
child = None
created = before_inspect = after_inspect = None
code = None
timed_out = False
cleanup = {}
failure = None
started = time.monotonic()

def inspect_owned():
    actual = json.loads(checked(['docker', 'container', 'inspect', cid]).stdout)[0]
    if actual['Id'] != cid or actual['Config']['Labels'].get('codex.owner') != label:
        raise RuntimeError('Container ownership changed; no signal/removal authorized')
    if actual['Config']['Image'] != image or actual['HostConfig']['NetworkMode'] != 'none':
        raise RuntimeError('Pinned offline container contract changed')
    return actual

def public_inspect(value):
    return {'Id': value['Id'], 'Image': value['Image'], 'State': value['State'],
            'Config': {'Image': value['Config']['Image'], 'Labels': value['Config']['Labels']},
            'HostConfig': {'NetworkMode': value['HostConfig']['NetworkMode'],
                           'PidMode': value['HostConfig']['PidMode']}, 'Mounts': value['Mounts']}

try:
    argv = ['docker', 'create', '--platform', 'linux/amd64', '--cidfile', str(cidfile),
            '--label', 'codex.owner=' + label, '--network', 'none', '--pull=never',
            '--tmpfs', '/tmp', '-v', f'{stage}:/src:ro', image, 'sh', '-c',
            'cp -r /src /tmp/w && cd /tmp/w && unset START_SCRIPT_TEST && '
            'python -I -B -m unittest discover -s tests -t .']
    created = command(argv, 60)
    if cidfile.exists():
        cid = cidfile.read_text(encoding='ascii').strip()
    elif created.returncode == 0:
        cid = created.stdout.decode('ascii').strip()
    assert cid and re.fullmatch(r'[0-9a-f]{64}', cid)
    assert created.returncode == 0 and created.stdout.decode('ascii').strip() == cid
    before_inspect = inspect_owned()
    assert before_inspect['Image'] == image_data['Id'] and not before_inspect['State']['Running']
    assert before_inspect['HostConfig']['PidMode'] != 'host'
    mounts = [item for item in before_inspect['Mounts'] if item['Destination'] == '/src']
    assert len(mounts) == 1 and mounts[0]['RW'] is False
    write_json(run / 'container-before.json', public_inspect(before_inspect))
    with (run / 'stdout.txt').open('xb') as stdout, (run / 'stderr.txt').open('xb') as stderr:
        child = subprocess.Popen(['docker', 'start', '-a', cid], stdout=stdout, stderr=stderr,
                                 env={**os.environ, 'MSYS_NO_PATHCONV': '1'},
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            code = child.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            timed_out = True
    after_inspect = inspect_owned()
    if not timed_out:
        assert not after_inspect['State']['Running']
        assert code == after_inspect['State']['ExitCode']
    write_json(run / 'container-after.json', public_inspect(after_inspect))
except BaseException as exc:
    failure = {'type': type(exc).__name__, 'detail': str(exc)}
finally:
    # Custody starts at docker create; an incomplete create may still have emitted a cidfile.
    if cid is None and cidfile.exists():
        candidate = cidfile.read_text(encoding='ascii').strip()
        if re.fullmatch(r'[0-9a-f]{64}', candidate):
            cid = candidate
    if cid is not None:
        try:
            actual = inspect_owned()
            if actual['State']['Running']:
                stopped = command(['docker', 'stop', '--time', '10', cid], 30)
                cleanup['stop_exit'] = stopped.returncode
                actual = inspect_owned()
                if actual['State']['Running']:
                    killed = checked(['docker', 'kill', cid], 30)
                    cleanup['kill_exit'] = killed.returncode
                    actual = inspect_owned()
            if actual['State']['Running']:
                raise RuntimeError('Owned container retirement not observed; preserve all evidence')
            cleanup['terminal_state'] = actual['State']
            if child is not None and child.poll() is None:
                try:
                    child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=10)
            removed = checked(['docker', 'rm', cid], 30)
            cleanup['remove_exit'] = removed.returncode
            absent = command(['docker', 'container', 'inspect', cid], 30)
            cleanup['absence_exit'] = absent.returncode
            cleanup['absence_stderr'] = absent.stderr.decode('utf-8', 'replace')
            cleanup['actual_absence'] = absent.returncode != 0 and any(
                phrase in cleanup['absence_stderr'] for phrase in ('No such container', 'No such object'))
            if not cleanup['actual_absence']:
                raise RuntimeError('Container absence not verified')
        except BaseException as exc:
            cleanup['failure'] = {'type': type(exc).__name__, 'detail': str(exc)}

elapsed = time.monotonic() - started
stage_recheck = {name: sha((stage / name).read_bytes()) == item['staged_sha256']
                 for name, item in inputs.items()}
source_recheck = {name: sha(Path(item['source']).read_bytes()) == item['source_sha256']
                  for name, item in inputs.items()}
result = {'label': label, 'supplemental_not_qualifying': True, 'original_suite': not bool(variant),
          'producer_sha256': EXPECTED, 'container_id': cid, 'image_id': image_data['Id'],
          'exit': code, 'elapsed_seconds': elapsed, 'timed_out': timed_out, 'failure': failure,
          'cleanup': cleanup, 'stage_hash_recheck': stage_recheck,
          'original_inputs_recheck': source_recheck,
          'stdout_sha256': sha((run / 'stdout.txt').read_bytes()) if (run / 'stdout.txt').exists() else None,
          'stderr_sha256': sha((run / 'stderr.txt').read_bytes()) if (run / 'stderr.txt').exists() else None,
          'remote_or_production_execution': False, 'variant': variant}
write_json(run / 'result.json', result)
if failure or not cleanup.get('actual_absence') or not all(stage_recheck.values()):
    print(json.dumps({'result': str(run / 'result.json'), **result}))
    raise SystemExit(2)

# Archive every staged byte and runtime receipt before removing only our exact staged directory.
archive = AREA / (label + '.zip')
members = {}
for parent, prefix in ((stage, 'stage'), (run, 'receipts')):
    for path in sorted(parent.rglob('*')):
        if path.is_symlink() or path.is_junction():
            raise RuntimeError('Unexpected staged link; no archive/delete')
        if path.is_file():
            name = prefix + '/' + path.relative_to(parent).as_posix()
            members[name] = {'path': str(path), 'sha256': sha(path.read_bytes())}
members['workflow/run_legacy.py'] = {'path': str(Path(__file__)), 'sha256': sha(Path(__file__).read_bytes())}
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, item in members.items():
        zipped.writestr(name, Path(item['path']).read_bytes())
with zipfile.ZipFile(archive) as zipped:
    assert zipped.testzip() is None and set(zipped.namelist()) == set(members)
    for name, item in members.items():
        assert sha(zipped.read(name)) == item['sha256']
        assert sha(Path(item['path']).read_bytes()) == item['sha256']
resolved, allowed = stage.resolve(strict=True), (stage_parent / label).resolve(strict=True)
assert resolved == allowed and resolved.parent == stage_parent.resolve(strict=True)
assert not any(path.name == '.git' for path in resolved.rglob('*'))
actual_files = {path.relative_to(resolved).as_posix() for path in resolved.rglob('*') if path.is_file()}
assert actual_files == set(inputs)
assert all(sha((resolved / name).read_bytes()) == item['staged_sha256'] for name, item in inputs.items())
shutil.rmtree(resolved)
final = {'result': str(run / 'result.json'), 'archive': str(archive),
         'archive_sha256': sha(archive.read_bytes()), 'verified_members': members,
         'zip_crc_and_member_bytes_verified': True, 'source_rechecked_after_archive': True,
         'owned_container_removed': cleanup['actual_absence'],
         'resolved_stage': str(resolved), 'stage_removed': not stage.exists(),
         'exit': code, 'elapsed_seconds': elapsed, 'supplemental_not_qualifying': True,
         'original_suite': not bool(variant), 'original_input_recheck': source_recheck}
write_json(run / 'archive-cleanup.json', final)
print(json.dumps({key: value for key, value in final.items() if key != 'verified_members'}))
raise SystemExit(code if code is not None else 2)
