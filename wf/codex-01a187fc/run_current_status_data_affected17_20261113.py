"""Current complete affected scope through the original formal receipt wrapper."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113'
P = E / 'current-status-data-pregate'
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
HEAD, TREE, expected_count = pg['head'], pg['tree'], pg['git_metadata_count']
assert HEAD == '4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7'
focused_results = []
for focused_label, expected_pass in [('DIAG-P6-CURRENT-STATUS-HEALTHY4-A', 4), ('DIAG-P6-CURRENT-STATUS-REMAINING128-A', 128)]:
    focused_path = E / focused_label / 'ROOT_ACTUAL_RESULT.json'
    focused = json.loads(focused_path.read_bytes())
    assert focused['head'] == HEAD and focused['outcomes'] == {'passed': expected_pass} and focused['exit'] == 0
    assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']
    assert focused['deselected'] == 0
    focused_results.append({'label': focused_label, 'sha256': hashlib.sha256(focused_path.read_bytes()).hexdigest()})
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
F = Path(pg['worktree'])
LABEL = 'PRE-P6-CURRENT-STATUS-DATA-A'
N = E / LABEL
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
C = R / '_wf/codex-01a187fc/run_p6_actual_source_counts_2501_2504_20261113.py'
CSHA = 'fa4bedf83c7a5c725d9b11eb0281dd3f1246fee3eeb26ca72c4c1bb3a321d979'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(C.read_bytes()) == CSHA and sha(W.read_bytes()) == WSHA
definitions = [node for node in ast.parse(C.read_text(encoding='utf-8')).body
               if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(definitions) == 2
exec(compile(ast.Module(body=definitions, type_ignores=[]), '<original-public-capture>', 'exec'))
before = capture()
assert before == json.loads((P / 'AFTER.json').read_bytes())
scope = pg['actual_affected_paths']
assert scope == ['tests/architecture', 'tests/integration/brain/test_core_runner_loopback.py', 'tests/safebox/attestd/test_account_status_operation.py', 'tests/safebox/attestd/test_account_status_protocol.py', 'tests/safebox/attestd/test_current_account_status_protocol.py', 'tests/safebox/attestd/test_helper_client.py', 'tests/safebox/attestd/test_live_watch.py', 'tests/safebox/attestd/test_status_core_rpc.py', 'tests/safebox/attestd/test_status_current_release.py', 'tests/safebox/attestd/test_status_current_wire.py', 'tests/safebox/attestd/test_status_identity_match.py', 'tests/safebox/attestd/test_status_identity_rpc.py', 'tests/safebox/attestd/test_status_slot_ownership.py', 'tests/safebox/frozen', 'tests/unit/brain', 'tests/unit/deploy/test_brain_account_operation_policy.py', 'tests/unit/service']
for name in scope:
    files = [name] if name.endswith('.py') else [s for s in before['files'] if s.startswith(name + '/') and s.endswith('.py')]
    assert files
    for filename in files:
        assert filename != PROTECTED
        for node in ast.walk(ast.parse((F / filename).read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
                try: names = ast.literal_eval(node.args[0])
                except (ValueError, TypeError): continue
                names = names.split(',') if isinstance(names, str) else names
                assert all(n.strip() != 'request' for n in names)
assert not N.exists() and not (F / '.cache/linux-gate' / LABEL).exists()
N.mkdir()
command = ['pytest', '--leg', 'A', '--label', LABEL, '--', *scope]
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head':HEAD, 'tree':TREE, 'worktree':str(F), 'label':LABEL,
    'command':command, 'actual_affected_paths':scope, 'scope':'CURRENT_FULL_AFFECTED_NO_DIAGNOSTIC_OR_BASE_OVERRIDE',
    'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True, 'protected_physical':before['protected_physical'], 'focused_results':focused_results},indent=2)+'\n',encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(W),str(F),LABEL,*command],cwd=R,env=env,stdout=out,stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid':os.getpid(),'wrapper_pid':child.pid}),encoding='utf-8')
    print('CURRENT_FULL_AFFECTED_RUNNING', LABEL, child.pid, flush=True)
    code = child.wait()
after = capture()
exact = before == after and sha(C.read_bytes()) == CSHA and sha(W.read_bytes()) == WSHA
(N / 'AFTER.json').write_text(json.dumps(after,indent=2)+'\n',encoding='utf-8')
result = {'head':HEAD,'label':LABEL,'exit':code,'included_RAW_and_all_metadata_before_after_exact':exact,
          'scope':'CURRENT_FULL_AFFECTED_NO_DIAGNOSTIC_OR_BASE_OVERRIDE',
          'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes())}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:],flush=True)
assert exact
raise SystemExit(code)
