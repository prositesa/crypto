"""Only the three claimed R14 property-domain changes and their scoped static checks."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT/'.claude/worktrees/codex-r14-properties'
E = ROOT/'.cache/continuation-20261024/r14-property-domains'
PYTHON = ROOT/'.venv/Scripts/python.exe'
FILES = ['tests/unit/risk/test_engine_limit_properties.py', 'tests/unit/risk/test_engine_gate_properties.py']
NODES = [FILES[0]+'::test_tightening_a_downward_multiplier_never_enlarges_quantity',
         FILES[0]+'::test_p2_lowest_leverage_and_liquidation_buffer_have_fraction_oracles',
         FILES[1]+'::test_p3_real_aggregate_quality_and_forged_flags_obey_independent_gate']
job = sys.argv[1]
dest = E/job
dest.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
env['PYTHONPATH'] = str(WT/'src')+os.pathsep+str(WT)
env['PYTHONDONTWRITEBYTECODE'] = '1'
env['HYPOTHESIS_PROFILE'] = 'gate'
env['TEMP'] = str(dest)
env['TMP'] = str(dest)
if job.startswith('format'):
    cmd = [str(PYTHON), '-m', 'ruff', 'format', '--cache-dir', str(dest/'ruff-cache'),
           *(['--check'] if 'check' in job else []), *FILES]
elif job.startswith('ruff'):
    cmd = [str(PYTHON), '-m', 'ruff', 'check', '--cache-dir', str(dest/'ruff-cache'), *FILES]
elif job.startswith('mypy'):
    cmd = [str(PYTHON), '-m', 'mypy', '--cache-dir', str(dest/'mypy-cache'), *FILES]
elif job == 'gate3-windows':
    cmd = [str(PYTHON), '-m', 'pytest', '-q', '--hypothesis-profile=gate', '--hypothesis-show-statistics',
           '-o', 'cache_dir='+str(dest/'pytest-cache'), '--basetemp', str(dest/'tmp'),
           '--junitxml', str(dest/'junit.xml'), *NODES]
else:
    raise SystemExit('unknown bounded job')
def pins():
    return {p: hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in FILES}
def trees():
    return {p: ast.dump(ast.parse((WT/p).read_text(encoding='utf-8')), include_attributes=False) for p in FILES}
before, syntax = pins(), trees()
result = subprocess.run(cmd, cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding='utf-8', errors='replace', timeout=240)
(dest/'run.log').write_text(result.stdout, encoding='utf-8')
after = pins()
receipt = {'command':cmd,'cwd':str(WT),'returncode':result.returncode,'pins_before':before,'pins_after':after,
           'pins_unchanged':before==after,'syntax_unchanged':syntax==trees(),
           'scope':'Only3claimed property nodes or2owned static files, no other completed campaign'}
(dest/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(result.stdout.encode(sys.stdout.encoding,errors='backslashreplace').decode(sys.stdout.encoding))
print(json.dumps({'receipt':str(dest/'receipt.json'),'returncode':result.returncode,'pins_unchanged':before==after}))
raise SystemExit(result.returncode)
