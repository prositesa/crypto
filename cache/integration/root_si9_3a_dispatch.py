from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/project-status-remaining-dd262f'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
H = '3a377af5f1b431ae1a7df01b0e7745e31a9e7810'
OLD = 'cd7b6c4bbe54bfff99f44b56b1a57d35b2d8ce97'

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

assert git(W, 'rev-parse', 'HEAD') == H and not git(W, 'status', '--porcelain')
pg_path = B / 'pg-3a-current/ROOT-SI9-3A_RECEIPT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head'] == H
assert digest(B / 'pg-3a-current/ROOT-SI9-3A.log') == pg['log_sha256']
changed = set(git(W, 'diff', '--name-only', OLD, H).splitlines())
assert changed == {'src/trader_safebox/data/MANIFEST.toml', 'tests/safebox/test_bound_start.py', 'tests/unit/deploy/test_adv12_keyowner.py', 'tests/unit/deploy/test_image_supervisor.py'}
packet = json.loads((B / 'ROOT_CD7_NATIVE_PACKET.json').read_text(encoding='utf-8'))
paths = packet['paths']
bound = paths[1]
tree = ast.parse((W / bound).read_text(encoding='utf-8'))
tests = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
failed = 'test_held_records_of_another_intent_are_refused'
assert tests.index(failed) == 4
retry = [bound + '::' + name for name in tests[4:]] + paths[2:]
for path in paths:
    module = ast.parse((W / path).read_text(encoding='utf-8'))
    for node in ast.walk(module):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
            try:
                names = ast.literal_eval(node.args[0])
            except (ValueError, TypeError):
                continue
            names = names.split(',') if isinstance(names, str) else names
            assert all(name.strip() != 'request' for name in names), path
out = B / 'ROOT_3A_NATIVE_PACKET.json'
out.write_text(json.dumps({'head': H, 'previous_head': OLD, 'retained_A_passes': 52, 'A_failed_and_unrun': retry, 'B_all_previously_unrun': paths, 'pregate_sha256': digest(pg_path), 'qualification': 'Only three test files and exact bound-start manifest pin changed; product code unchanged. Prior 52 A cases retained. Actual image/Root initialization/release still open.'}, indent=2) + '\n', encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO CLAUDE/ROOT/E11/RECON/UID: Read FULL08:56 SI9 delivery and actual3a diff/review/PRE outputs; livePR166 exact{H}/clean. RootcurrentPG GREEN/CLEAN; three test-only fixes+exactMANIFEST pin, product unchangedcd7. START ROOT-SI9-3A-A-ARM failed+uncollectedA; prior52 actualA passes retained, then fullpreviouslyUNRUN B onlyafterA GREEN/CLEAN. No merge/phaseACK yet; actualIMAGE C-SB-ADV12/C-WS-ADV12/Rootinit/release remainOPEN. Publicationcost41 actualRED/CLEAN: originalexchange_info CONNECT TIMEOUT then diagnostic entry.calls assertion masked extraction; UID owns only NEWdiagnostic repair+standaloneAPI preflight, no productchange. Recon actual replayScope productfix and E11 actual SYSTEM producer continue. Pricee705 actualRequirefix reviewed/currentPGGREEN but native blockedsharedGR1 fundingCUT_NO_LONGER_CURRENT afterFULL; Root observes exact3clause next, no agewaiver/blindretry. Whole5/6/default/phasegate/deploy/finalacceptance OPEN.'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
row = '| P6 SI9 authenticated initialization and recovery | Root native/release coordinator / Claude source+x86; PR166 DRAFT | Source3a377af5f clean/currentPG GREEN, product unchangedcd7; actual ARM failed+unrunA STARTING, prior52passes held; fullB next onlyafterA GREEN. ActualIMAGE/Rootinit/default/release/deploy/full5/6 OPEN. |'
new = '\n'.join(row if s.startswith('| P6 SI9 authenticated initialization and recovery |') else s for s in new.splitlines()) + '\n'
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify repaired SI9 source and continue only pending native cases'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
for leg, selectors in [('A', retry), ('B', paths)]:
    label = f'ROOT-SI9-3A-{leg}-ARM'
    subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), label, 'router-pytest', '--leg', leg, '--label', label, '--', '-x', *selectors], cwd=R, check=True)
    receipt = json.loads((R / '.cache/integration/receipts' / f'{label}.json').read_text(encoding='utf-8'))
    assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head'] == H
    print('TERMINAL_QUALIFIED', leg, label, flush=True)
