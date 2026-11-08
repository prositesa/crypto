from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p8-cli-bundle'
EVIDENCE = ROOT / '.cache/phase8-kimi-assignment-20261106/cli-bundle/installed-tree'
NAMES = ['test_bundle_is_reproducible_and_binds_the_qualified_snapshot',
         'test_bundle_has_a_separate_original_image_installation_candidate',
         'test_installation_candidate_refuses_a_layout_not_produced_by_qualify']
PATH = 'tests/unit/deploy/test_build_cli_bundle.py'
tree = ast.parse((WT / PATH).read_text(encoding='utf-8'))
assert all(sum(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body) == 1 for name in NAMES)
def identity():
    return {p: hashlib.sha256((WT / p).read_bytes()).hexdigest() for p in
            [PATH, 'scripts/deploy/build_cli_bundle.py', 'scripts/qualify_agy_artifact.py']}

before = identity()
scratch = EVIDENCE / 'host-delta-pytest'
assert not scratch.exists()
code = ('import sys;sys.path.insert(0,' + repr(str(WT)) + ');'
        'import scripts.deploy.build_cli_bundle as b;'
        'assert b.__file__==' + repr(str(WT / 'scripts/deploy/build_cli_bundle.py')) + ';'
        'import pytest;raise SystemExit(pytest.main(sys.argv[1:]))')
command = [str(ROOT / '.venv/Scripts/python.exe'), '-c', code, '-q', '-o',
           'cache_dir=' + str(EVIDENCE / 'pytest-cache'), '--basetemp', str(scratch)]
command += [PATH + '::' + name for name in NAMES]
env = dict(os.environ)
env['PYTHONPATH'] = str(WT / 'src') + os.pathsep + str(WT)
env['PYTHONUTF8'] = '1'
run = subprocess.run(command, cwd=WT, env=env, capture_output=True)
output = run.stdout + run.stderr
(EVIDENCE / 'HOST-DELTA-FIRST.log').write_bytes(output)
after = identity()
record = {'status': 'HOST_ONLY_NOT_LINUX_OR_ARM_ACCEPTANCE', 'exit': run.returncode,
          'selectors': NAMES, 'reason': 'new installed-tree metadata and affected original reproducibility path',
          'before': before, 'after': after, 'unchanged': before == after,
          'raw_sha256': hashlib.sha256(output).hexdigest(),
          'native': 'UNRUN; resources reserved to actual other owners'}
(EVIDENCE / 'HOST-DELTA-FIRST.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print(output.decode('utf-8', errors='replace'))
if before != after:
    raise SystemExit(3)
raise SystemExit(run.returncode)
