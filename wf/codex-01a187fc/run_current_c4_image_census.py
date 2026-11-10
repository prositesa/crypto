"""Bound DATA-only successor of the corrected S1 static reader; no image execution."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
P = B / 'current-coherent-6a24/postserve-repair/r2/current-pregate'
N = B / 'current-coherent-6a24/postserve-repair/r2/image-build'
record_path = N / 'IMAGE_BUILD_RECORD.json'
record_raw = record_path.read_bytes()
record = json.loads(record_raw)
outer = json.loads((N / 'ROOT_BUILD_OUTER_RESULT.json').read_bytes())
assert outer['exit'] == 0 and outer['all2512_RAW_before_after_exact']
assert record['result'] == 'BUILT (static only; no acceptance)' and record['w_unchanged']
HEAD = record['head']
assert HEAD == 'c4cfe1240b2c5b312c74fb33971c76d1290e5776'
pg = json.loads((P / 'RESULT.json').read_bytes())
TREE = pg['tree']
expected_count = 2512
F = R / '.claude/worktrees/run-si9b-image-c4cfe124'
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda data: hashlib.sha256(data).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
export = record['steps']['7_export']
assert export['tar'] == str(R / '.cache/router/trader-vps-0.2.1-si9b-c4cfe124-arm64.tar')
assert record['steps']['6_build']['layers'][4] == 'sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63'
old = B / 'si9b_image_census_s1.py'
old_raw = old.read_bytes()
assert sha(old_raw) == '0b9e89620cdd1bbfe81e949ae1f164ee8c8c4935e4dd370c03ac7409de86b385'
text = old_raw.decode('utf-8')
replacements = [
 ('HEAD = "8e96edfe40701ad4d4504073d46d5d563a830023"', f'HEAD = "{HEAD}"'),
 ('TREE = "348a3c40b7dbecfc4414b638536aff17c461129b"', f'TREE = "{TREE}"'),
 ('W = CANON / ".claude" / "worktrees" / "run-si9b-image-8e96edfe"', 'W = CANON / ".claude" / "worktrees" / "run-si9b-image-c4cfe124"'),
 ('RECORD = ROUTE_B / "IMAGE_BUILD_RECORD.json"', 'RECORD = ROUTE_B / "current-coherent-6a24" / "postserve-repair" / "r2" / "image-build" / "IMAGE_BUILD_RECORD.json"'),
 ('RECORD_SHA256 = "5ea58fd7f1aec8bc1bd3200b852727639d53c6425220dbb515e1e54fb4ffa720"', f'RECORD_SHA256 = "{sha(record_raw)}"'),
 ('TAR = CANON / ".cache" / "router" / "trader-vps-0.2.1-si9b-8e96edfe-arm64.tar"', 'TAR = CANON / ".cache" / "router" / "trader-vps-0.2.1-si9b-c4cfe124-arm64.tar"'),
 ('TAR_SHA256 = "52a281349ff27fb80caa898f0ed18d1ca39f741785a111951dfa341e3ddea2e6"', f'TAR_SHA256 = "{export["sha256"]}"'),
 ('TAR_BYTES = 168735744', f'TAR_BYTES = {export["bytes"]}'),
 ('UPLOAD = CANON / ".cache" / "router" / "si9b-upload" / "trader-vps-si9b-arm64.tar"', 'UPLOAD = CANON / ".cache" / "router" / "si9b-upload-c4cfe124" / "trader-vps-si9b-arm64.tar"'),
 ('CONTEXT = CANON / ".cache" / "claude-85437152" / "si9b-image-8e96edfe" / "context"', 'CONTEXT = CANON / ".cache" / "claude-85437152" / "si9b-image-c4cfe124" / "context"'),
 ('"tag": "trader-vps:0.2.1-si9b-8e96edfe",', '"tag": "trader-vps:0.2.1-si9b-c4cfe124",'),
 ('"""SI9 route B: STATIC census of the built product IMAGE trader-vps:0.2.1-si9b-8e96edfe (arm64).', '"""SI9 route B: STATIC census of the built product IMAGE trader-vps:0.2.1-si9b-c4cfe124 (arm64).'),
 ('# Dockerfile literals (deploy/router/Dockerfile at 8e96edfe4 == context/Dockerfile, sha256 bbe6a7b0...).', '# Dockerfile literals (deploy/router/Dockerfile at c4cfe1240 == context/Dockerfile, sha256 bbe6a7b0...).'),
]
for before, after in replacements:
    assert text.count(before) == 1
    text = text.replace(before, after, 1)
inverse = text
for before, after in reversed(replacements):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse == old_raw.decode('utf-8')
old_functions = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(old_raw).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_ast = ast.parse(text)
for node in ast.walk(new_ast):
    if isinstance(node, ast.Constant) and node.value == 'trader-vps:0.2.1-si9b-c4cfe124':
        node.value = 'trader-vps:0.2.1-si9b-8e96edfe'
new_functions = {node.name: ast.dump(node, include_attributes=False) for node in new_ast.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert new_functions == old_functions
driver = N / 'si9b_image_census_s1.py'
assert not driver.exists() and not (N / 'IMAGE_STATIC_CENSUS.json').exists()
driver.write_text(text, encoding='utf-8', newline='\n')
(N / 'CENSUS_SUCCESSOR_PROOF.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'old_corrected_S1_sha256': sha(old_raw), 'new_corrected_S1_sha256': sha(driver.read_bytes()), 'whole_text_inverse_exact': True, 'all_functions_classes_AST_exact_except_literal_output_tag': True, 'only_changes': [before.split(' = ')[0] for before, after in replacements], 'record_sha256': sha(record_raw), 'tar_sha256_from_actual_build': export['sha256'], 'tar_bytes_from_actual_build': export['bytes'], 'scope': 'STATIC_ONLY_NO_IMAGE_CODE_IMPORT_OR_EXECUTION'}, indent=2) + '\n', encoding='utf-8')
source = ast.parse((R / '_wf/codex-01a187fc/run_current_source_pregate.py').read_text(encoding='utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
before = capture()
assert before == json.loads((N / 'AFTER.json').read_bytes())
(N / 'CENSUS_BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
DSHA = sha(driver.read_bytes())
with (N / 'CENSUS.stdout.log').open('xb') as out, (N / 'CENSUS.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(driver)], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'CENSUS_PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'census_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_C4_IMAGE_STATIC_CENSUS_RUNNING', child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'CENSUS_AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = before == after and sha(driver.read_bytes()) == DSHA and record_path.read_bytes() == record_raw
result = {'head': HEAD, 'exit': code, 'all2512_RAW_before_after_exact': exact, 'producer_sha256': DSHA, 'stdout_sha256': sha((N / 'CENSUS.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'CENSUS.stderr.log').read_bytes()), 'scope': 'STATIC_IMAGE_CENSUS_ONLY_NOT_RUNTIME_OR_PHASE_ACCEPTANCE'}
(N / 'ROOT_CENSUS_OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_C4_IMAGE_STATIC_CENSUS_TERMINAL', json.dumps(result))
print((N / 'CENSUS.stdout.log').read_text(encoding='utf-8')[-5000:])
print((N / 'CENSUS.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
