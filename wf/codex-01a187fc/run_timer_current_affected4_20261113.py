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
P = E / 'timers-signin-oracle-pregate'
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
HEAD, TREE, expected_count = pg['head'], pg['tree'], pg['git_metadata_count']
assert HEAD == 'c9908b53cea08396bf32df270b0de806faaf7c25'

focused_path = E / 'DIAG-P6-TIMERS-SIGNIN-ORACLE1-A/ROOT_ACTUAL_RESULT.json'
focused = json.loads(focused_path.read_bytes())
assert focused['head'] == HEAD and focused['outcomes'] == {'passed': 1} and focused['exit'] == 0
assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']
assert focused['deselected'] == 0
assert hashlib.sha256(focused_path.read_bytes()).hexdigest() == '727845ff96f04ef0db7b1585653724ac40b351aae270eb2ff9f20f54872d3ed0'
repair_proof = E / 'author-v1/timers-implementation-v1/signin-oracle-repair-v1/SOURCE_PROOF.json'
assert hashlib.sha256(repair_proof.read_bytes()).hexdigest() == '713d5cc43ce6d0d6399703f919f3a8fba7cc6af3b7b4ecf671df3b84034e7864'
retained_path = E / 'DIAG-P6-TIMERS-REMAINING78-A/ROOT_ACTUAL_RESULT.json'
retained = json.loads(retained_path.read_bytes())
assert hashlib.sha256(retained_path.read_bytes()).hexdigest() == '42c94ae617af6b8f6f6228d20a92c507942843bc0b052e10f3fa2ed4dd437e2e'
assert retained['outcomes'] == {'failed': 1, 'passed': 77} and retained['verdict'] == 'RED'
assert retained['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and len(retained['failures']) == 1
assert retained['failures'][0]['id'] == 'tests/unit/service/test_brain_canary_backoff.py::test_fresh_genuine_signin_preserves_admitted_automatic_delay_and_original_account'
focused_results = [{'label': focused['label'], 'sha256': hashlib.sha256(focused_path.read_bytes()).hexdigest()},
                   {'retained_RED_no_relabel': hashlib.sha256(retained_path.read_bytes()).hexdigest()},
                   {'one_test_only_inverse_proof': hashlib.sha256(repair_proof.read_bytes()).hexdigest()}]
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
F = Path(pg['worktree'])
LABEL = 'PRE-P6-TIMERS-A'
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
assert scope == ['tests/architecture', 'tests/integration/brain/test_core_runner_loopback.py', 'tests/unit/brain', 'tests/unit/service']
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
