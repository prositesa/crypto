"""Root invocation of the unchanged original scanner on frozen public source6."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'public-market-original-rawscan-source6-preparation-v1'
F = E / 'input-tree'
T = R / '_wf/codex-01a187fc/scan_market_scope_original_linux_20261114.py'
IMAGE = 'sha256:d91606a560efe3c4bcbb520caf2a32bfbf815255ec4d563f9faab4e96cec201d'
NAME = 'p6-market-scope-static-20261114-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
inputs_raw = (E / 'INPUTS.json').read_bytes()
inputs = json.loads(inputs_raw)
pins, targets = inputs['source_pins'], inputs['target_sha256']
assert len(pins) == 28 and len(targets) == 6
assert inputs['source_head'] == '15908cd650f3f321e52c3a1cc55c79083a2fc9ed'
assert pins['tests/architecture/rules/scope.py'] == '23119c6a25726528ecd37e6d07f1d96af8ad9008930910e5fbb1acd8392b8527'
assert sha(T.read_bytes()) == inputs['inner_script_sha256'] == 'd8ded927385b7b486b45cef72a40ff47006bf7137ec8c54c98ff48256505d8ac'
assert {n: sha((F / n).read_bytes()) for n in pins} == pins
assert not (E / 'RESULT.json').exists()


def call(label, command):
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        p = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
        (E / (label + '.PROCESS.json')).write_text(json.dumps({'pid': p.pid, 'workflow_pid': os.getpid(), 'command': command}, indent=2) + '\n', encoding='utf-8')
        code = p.wait(timeout=120)
    return subprocess.CompletedProcess(command, code, (E / (label + '.stdout.log')).read_bytes(), (E / (label + '.stderr.log')).read_bytes())


image = call('image-identity', ['docker', 'image', 'inspect', '--format', '{{.Id}} {{.Architecture}} {{.Os}}', IMAGE])
assert image.returncode == 0 and image.stdout.decode().strip() == IMAGE + ' amd64 linux'
command = ['docker', 'run', '--name', NAME, '--label', 'trader.p6.scope-static=DIAG-P6-MARKET-RAW6', '--rm', '--init', '--pull=never', '--platform', 'linux/amd64', '--network', 'none', '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--memory', '512m', '--cpus', '1', '--workdir', '/tmp', '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m', '--mount', 'type=bind,source=' + str(F) + ',target=/src,readonly', '--mount', 'type=bind,source=' + str(E) + ',target=/input,readonly', '--mount', 'type=bind,source=' + str(T) + ',target=/task.py,readonly', IMAGE, '/opt/venv/bin/python', '-I', '-B', '-X', 'utf8', '-X', 'pycache_prefix=/tmp/scan-pycache', '/task.py']
run = call('actual-original-scope-scan', command)
after = {n: sha((F / n).read_bytes()) for n in pins}
result = {'utc': datetime.now(UTC).isoformat(), 'exit': run.returncode, 'source_inputs_before': pins, 'source_inputs_after': after, 'source_before_after_exact': pins == after, 'inner_script_before_after_exact': sha(T.read_bytes()) == inputs['inner_script_sha256'], 'inputs_before_after_exact': (E / 'INPUTS.json').read_bytes() == inputs_raw, 'source7_checkpoint_sha256': inputs['source7_checkpoint_sha256'], 'image': IMAGE, 'stdout_sha256': sha(run.stdout), 'stderr_sha256': sha(run.stderr), 'scope': 'ACTUAL_ORIGINAL_RAW_SCANNER_ONLY_NO_TEST_GRANT_OR_PRODUCT_IMPORT'}
if run.returncode == 0:
    actual = json.loads(run.stdout)
    assert actual['source_pins_before'] == actual['source_pins_after'] == pins and actual['targets'] == targets
    assert actual['uid'] == 1000 and actual['machine'] == 'x86_64' and actual['python'] == '3.14.8'
    result['actual_findings'], result['actual_finding_count'] = actual['findings'], actual['finding_count']
    (E / 'FINDINGS.json').write_bytes(run.stdout)
else:
    result['failure'] = 'Original scanner failed; no inferred findings; raw stderr retained'
(E / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result.get(key) for key in ['exit', 'actual_finding_count', 'actual_findings', 'source_before_after_exact']}))
print('RESULT_SHA256', sha((E / 'RESULT.json').read_bytes()))
assert pins == after and result['inner_script_before_after_exact'] and result['inputs_before_after_exact']
raise SystemExit(run.returncode)
