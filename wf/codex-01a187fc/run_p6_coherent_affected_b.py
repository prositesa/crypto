from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24'
F = R / '.claude/worktrees/run-p6-coherent-6a24-x86b'
HEAD = '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
LABEL = 'PRE-P6-COHERENT-6A24-X86-B'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda data: hashlib.sha256(data).hexdigest()
pg_raw = (Q / 'RESULT.json').read_bytes()
assert sha(pg_raw) == '1ff4040da0f8d7a3689b8f138db6f3cb1957792523dbcc42c26f8e155c6b1727'
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and pg['source_all2512_RAW_before_after_exact']
TREE = pg['tree']
T = R / '_wf/claude-85437152/pregate.py'
TSHA = pg['tool_sha256']
scope = pg['actual_affected_paths']
assert len(scope) == 63 and scope[0] == 'tests/architecture'
assert sha(W.read_bytes()) == WSHA and sha(T.read_bytes()) == TSHA
N = Q / 'affected-B'
assert not F.exists() and not N.exists()
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)
tree = ast.parse((R / '_wf/codex-01a187fc/run_p6_coherent_6a24_pregate.py').read_text(encoding='utf-8'))
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-qualified-physical-capture>', 'exec'), namespace)
capture = namespace['capture']
before = capture()
assert before == json.loads((Q / 'AFTER.json').read_bytes())
prior_ast = json.loads((Q / 'affected-A/START.json').read_bytes())
assert prior_ast['literal_AST_no_reserved_request'] and prior_ast['actual_affected_paths'] == scope and prior_ast['head'] == HEAD
for selector in scope:
    assert (F / selector).exists(), selector
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
A_summary = R / '.claude/worktrees/run-p6-coherent-6a24-pg/.cache/linux-gate/PRE-P6-COHERENT-6A24-X86-A/run-0001/summary.json'
if A_summary.exists():
    current_a = json.loads(A_summary.read_bytes())
    assert current_a.get('verdict') == 'GREEN', 'Known completed A RED stops new B dispatch; preserve source and report instead'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: RootRELEASES independentnormalfocusedlegB {LABEL}, OWNcleanDETACHEDrun-p6-coherent-6a24-x86b actualall2512RAWbefore byteexactPG1ff4040d/e899/current6a24/63sameToolpaths inclarchitecture/H1H5/frozen; AST/reservedselectorqualification reusedfromAonlyafterexactallsourceproof. A isseparatefirstrequiredleg, no repeat: twoindependentx86Dockerlegs mayoverlap/currentnootherowners/2of6slots, notserialONEfinalwholetrain. If AalreadyterminalRED beforedispatchSTOPnewB; nofailfastfallthrough intoimagebuild. Samecanonical845normalwrapper/no diagnostic/base/scopeoverride. Currentimagebuilderpreparedonlyec076b44/noexecute, bothcurrentaffectedresults+architecture/inputacceptance thenbuild/R8/census/table/KIT/nativeRootroles/wholefinaltrain/review/verifiedmerges/deploy/full5/6owed. NoClaudeinboxpoll/useract/productionjob.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P6 SI9 authenticated initialization and recovery |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / win-naji | Current6a24/defaultPG0/CLEAN/all2512RAWheld1ff4040d. Normalcurrent63toolaffectedA running; independentFIRSTB RELEASED ownrun-p6-coherent-6a24-x86b/allRAWexact, bothinclarchitecture/H1H5/frozen. KnownAterminalREDstopsnewBdispatch. No componentpass/wholepromotion. Imagebuilderpreparedonlyec076b44; actualresults/newimage/R8/KIT/nativeRootroles/lifecycle/release/full6OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run independent second leg of the coherent SI9 affected scope'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
command = ['pytest', '--leg', 'B', '--label', LABEL, '--', *scope]
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'label': LABEL, 'command': command, 'worktree': str(F), 'wrapper_sha256': WSHA, 'actual_affected_paths': scope, 'status': 'STARTING_FIRST_INDEPENDENT_NORMAL_LEG_B', 'source_before_sha256': sha((N / 'BEFORE.json').read_bytes())}, indent=2) + '\n', encoding='utf-8')
assert not (F / '.cache/linux-gate' / LABEL).exists()
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), LABEL, *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid, 'label': LABEL}, indent=2) + '\n', encoding='utf-8')
    print('P6_CURRENT_63_AFFECTED_B_RUNNING', child.pid, LABEL, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = before == after and sha(W.read_bytes()) == WSHA
result = {'head': HEAD, 'label': LABEL, 'exit': code, 'all2512_RAW_before_after_exact': exact, 'status': 'TERMINAL_OUTER; verify actual receipt and summary before interpreting', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes())}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('P6_CURRENT_63_AFFECTED_B_TERMINAL', json.dumps(result), flush=True)
assert exact
raise SystemExit(code)
