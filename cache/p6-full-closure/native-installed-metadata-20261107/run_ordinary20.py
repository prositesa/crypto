from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys

Q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-installed-metadata-20261107')
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-installed-registry-control')
F = Q / 'frozen-a1a57'
HELPER = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
LABEL = 'P6-INSTALLED-METADATA-ORDINARY20-A1A57-X86'
HEAD = 'a1a57aac8b35b8f7680c125bb738eadd0d527d5c'
READY = 'f189104aade80f9a2742a6301bf0dd05e984890d971d65696ab2858171f2a854'
FREEZE = '0bb0283f2ed2f57edfb6f518d19a7ff896424f8b98ae911106e6ef6bc9f051da'
IMAGE = 'trader-linux-test:c4c2f8cdce5c'
IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(*args):
    return subprocess.check_output(args, cwd=W, text=True, encoding='utf-8').strip()


def physical(root, names):
    result = {}
    for name in names:
        path = root / name
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        result[name] = [digest(path), info.st_dev, info.st_ino, info.st_mode, info.st_nlink]
    return result


def tree():
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=W).decode('utf-8').split('\0')[:-1]
    return {
        'head': command('git', 'rev-parse', 'HEAD'),
        'index': hashlib.sha256(subprocess.check_output(['git', 'ls-files', '--stage', '-z'], cwd=W)).hexdigest(),
        'status': command('git', 'status', '--porcelain'),
        'physical': physical(W, names),
    }


def image():
    return command('docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}')


def own_containers():
    return command('docker', 'ps', '-aq', '--filter', 'label=trader.linux-gate.label=' + LABEL)


assert digest(Q / 'SOURCE_READY.json') == READY
assert digest(Q / 'FREEZE.json') == FREEZE
freeze = json.loads((Q / 'FREEZE.json').read_text(encoding='utf-8'))
assert digest(F / 'manifest.json') == freeze['manifest_sha256']
manifest = json.loads((F / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == HEAD and manifest['all_git_blobs_match'] is True
assert digest(F / 'frozen.zip') == freeze['archive_sha256']
source_before = physical(F / 'source', manifest['files'])
assert {n: row[0] for n, row in source_before.items()} == manifest['files']
before = tree()
assert before['head'] == HEAD and before['status'] == ''
assert image() == IMAGE_ID and own_containers() == ''
helper_sha = digest(HELPER)
caller_sha = digest(Path(__file__))
selectors = (Q / 'ordinary-selectors.txt').read_text(encoding='utf-8').splitlines()
selection_sha = digest(Q / 'ordinary-selectors.txt')
out = Q / 'ordinary20-a1a57-v1'
out.mkdir()
record = {'state': 'RUNNING', 'head': HEAD, 'label': LABEL, 'expected_cases': 20,
          'helper_sha256': helper_sha, 'caller_sha256': caller_sha,
          'before': before, 'selection_sha256': selection_sha,
          'source_before': source_before, 'phase_accepted': False}
(out / 'GUARDS.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
errors = []
code = None
try:
    with (out / 'wrapper.log').open('x', encoding='utf-8') as stream:
        code = subprocess.run([sys.executable, '-I', '-B', str(HELPER), 'pytest', str(F), LABEL, 'A', *selectors],
                              cwd=W, stdout=stream, stderr=subprocess.STDOUT).returncode
finally:
    # Every independent afterguard is attempted, even if another guard raises.
    for name, operation in (
        ('tree', lambda: tree() == before),
        ('source', lambda: physical(F / 'source', manifest['files']) == source_before),
        ('archive', lambda: digest(F / 'frozen.zip') == freeze['archive_sha256']),
        ('manifest', lambda: digest(F / 'manifest.json') == freeze['manifest_sha256']),
        ('ready', lambda: digest(Q / 'SOURCE_READY.json') == READY and digest(Q / 'FREEZE.json') == FREEZE),
        ('caller', lambda: digest(Path(__file__)) == caller_sha and digest(HELPER) == helper_sha),
        ('selectors', lambda: digest(Q / 'ordinary-selectors.txt') == selection_sha),
        ('image', lambda: image() == IMAGE_ID),
        ('own_containers_removed', lambda: own_containers() == ''),
    ):
        try:
            if not operation():
                errors.append(name)
        except BaseException as error:
            errors.append(name + ':' + type(error).__name__)
    record.update(state='TERMINAL', exit=code, afterguard_errors=errors)
    (out / 'GUARDS.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
assert code == 0 and not errors, (code, errors)
raw = json.loads((F / (LABEL + '-result.json')).read_text(encoding='utf-8'))
report = raw['summary']['steps']['pytest-A']['report']
assert raw['qualified'] is True and report['outcomes'] == {'passed': 20}
assert report['deselected'] == 0 and report['skips'] == {} and report['failures'] == []
record.update(state='QUALIFIED_ORDINARY20_ONLY', inner_head=raw['summary'].get('head'),
              raw_sha256=digest(F / (LABEL + '.log')), raw_result_sha256=digest(F / (LABEL + '-result.json')))
(out / 'GUARDS.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in record.items() if k not in {'before', 'source_before'}}))
