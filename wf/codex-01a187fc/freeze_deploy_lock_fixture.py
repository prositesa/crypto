"""Freeze only the measured PR170 same-PID fixture repair, not product behavior."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-test-deploy-manifest'
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
N.mkdir(exist_ok=True)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args], cwd=W, env=env)
def save(name, value):
    p = N / name
    assert not p.exists(), p
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    return hashlib.sha256(p.read_bytes()).hexdigest()
base = '00a4abfb1c3c7b30e33b4837926dfd71d75c10aa'
test = 'tests/unit/scaffold/test_sync_state.py'
product = 'scripts/sync_state.py'
assert git('show',base + ':' + product) == git('show','HEAD:' + product)
assert set(git('diff','--name-only',base).decode().splitlines()) == {'docs/HANDOFF.md','AGENTS.md',test}
old = git('show',base + ':' + test).decode('utf-8')
new = (W / test).read_text(encoding='utf-8')
name = 'test_selected_deploy_does_not_bypass_the_existing_lock'
def fragment(text):
    nodes = [n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name == name]
    assert len(nodes) == 1
    node = nodes[0]
    lines = text.splitlines(keepends=True)
    return ''.join(lines[:node.lineno-1]), ''.join(lines[node.lineno-1:node.end_lineno]), ''.join(lines[node.end_lineno:])
op, ob, osuf = fragment(old)
np, nb, nsuf = fragment(new)
assert op == np and osuf == nsuf
assert 'live_pid: int' in nb and 'sync.holder_alive(ctx, holder)' in nb
assert 'with sync.held_lock' not in nb
assert 'lock.read_bytes() == before' in nb
assert 'tool_calls("scp") == []' in nb and 'tool_calls("ssh") == []' in nb
save('PROOF.json', {'base':base,'product_blob_held':git('rev-parse','HEAD:' + product).decode().strip(),
    'only_test_function':name,'rest_of_test_normalized_utf8_exact':True,
    'source_proof':'other tracked inputs unchanged except existing AGENTS/HANDOFF',
    'fixture':'real different live child PID + actual liveness/start, unchanged refusal/lockbytes/no-network',
    'old_failure':'ROOT_ACTUAL_RESULT f2dd32c4499548aae1efc980acc387f57b1cff2090bc7ee05dc0ebca08c25ad0',
    'old1893':'preserved, no fresh whole cohort or whole acceptance claimed'})
save('STATIC_PREPARATION_R1.json', {'status':'PRESERVED_FAILED_PREPARATION_NO_RUNTIME',
    'wrong_canonical_cwd_lint':{'exit':1,'errors':468,'cause':'task path below .claude does not match configured tests per-file ignores'},
    'correct_cwd_first':{'ruff_exit':1,'format_exit':1,'cause':'one 104-character new dict line'},
    'repair':'fixed mapping formatting, original payload unchanged; authoritative configured retry below'})
commands = [
    [str(R/'.venv/Scripts/ruff.exe'),'check',test],
    [str(R/'.venv/Scripts/ruff.exe'),'format','--check',test],
    [str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy',product,test],
]
results=[]
for i, argv in enumerate(commands):
    done=subprocess.run(argv,cwd=W,env=env,capture_output=True)
    for suffix,data in [('stdout',done.stdout),('stderr',done.stderr)]:
        p=N/f'STATIC-{i}.{suffix}.log'
        assert not p.exists()
        p.write_bytes(data)
    results.append({'argv':argv,'cwd':str(W),'exit':done.returncode})
    print('STATIC',i,done.returncode,done.stdout.decode('utf-8',errors='replace')[:1800],flush=True)
    if done.returncode:
        save('STATIC_FAILED.json',results)
        raise SystemExit(done.returncode)
save('STATIC_GREEN.json',results)
print('SOURCE_PROOF_AND_STATIC3_GREEN_RUNTIME_UNRUN', flush=True)
