from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
O = U / 'default-consumer-v1'
raw = (O / 'UNHEAD.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '864b7f7c43f9b27d179c6b2335d87ba7e9933f3758a69abc692f281579a3e1bd'
packet = json.loads(raw)
head = packet['head']
assert head == '1152f1128eb72c89386b805f06a1854b7f5bc1a5' and packet['native_case_count'] == 41
assert hashlib.sha256((O / packet['proof']).read_bytes()).hexdigest() == packet['proof_sha256']
assert hashlib.sha256((O / packet['all_tracked_manifest']).read_bytes()).hexdigest() == packet['all_tracked_manifest_sha256']
assert hashlib.sha256((U / 'RECON_SERVICE9_FIXED_REVIEW_CLOSED0.json').read_bytes()).hexdigest() == 'a889727905f13fc84b24e7983fb8b2b543944c5be98f41dbfaf204f7dcaeaab4'
tool = R / '_wf/claude-85437152/pregate.py'
tool_sha = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha
F = R / '.claude/worktrees/run-current-consumer-1152-pg'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
for row in packet['selectors']:
    path, name = row['selector'].split('::')
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
proof = {'head': head, 'worktree': str(F), 'tool_sha256': tool_sha, 'native_scope': packet['selectors'], 'count': 41, 'grade': 'SOURCE_COHERENT_CURRENT_DEFAULT_PREFLIGHT_NOT_NATIVE', 'supplier': 'Exact6b incoming12; allother product/cfg/funding/H3 exactdae78, documentedprefix/inverse/batchClosed0_SOURCE a889', 'remaining': 'No Fundingrawseal/Domaincopy consumed; originalold34passes/genuineG1RED retained; 36default+5newService UNRUN. Fullcurrentaffectedstatic first, then Root officialboundednew41 diagnostic; notfullacceptance.'}
(O / 'ROOT_CURRENT_PREFLIGHT_START.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Currentconsumerunion1152 actualordinarydae78+6b SourceCLEAN/pushed; all12incomingactualScopeheld—not7only—plusallotherproduct/cfg/H3/fundingexactdae, initialbroadproofSTOParchived. Existingnew36+Service5 literalAST/selectors/noreservedrequest qualified, allUNRUN. Samebatch6b SourceCLOSED0a889 reusesexactsource, noold34/genuineRED replay. START officialCURRENT3da9 DEFAULTfullaffectedpregate OWNDETACHEDclean run-current-consumer-1152-pg, no baseoverride/normalREADY/nativeclaim. Rootthenownsnew41actualdiagnosticunderoriginalstrictwrapper afterPGqual. SourceE11rawrecordremedycurrentleaseae815 disjoint, RootDomaincopyactualHOST7+7baseline count2/historicalwrongwrapped4saved, target1authoring; noH1move orSourceguardrelaxation. Full5/6finalcoherenttrain/wholex86+ARM/review/verifiedmerge/release/deploy OPEN. ClaudeonlyactualRouteB+Census peruserbalance, no extraRootassignment.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('CLAIMED ordinarydae78+6b supplier-only union; all36newdefault casesUNRUN, SourceFunding/Domaincopy separate; frozenproof next, no ownnative', '1152 ordinarydae+6b frozen/current41selectors qualified; RootofficialCURRENTdefaultfullaffectedPG RUNNING; new36+5UNRUN, funding/Domaincopy separate', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify current default consumer source before first native checks'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_CURRENT_DEFAULT_PG.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'ROOT_CURRENT_DEFAULT_PG.stderr.log').write_text(run.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F).decode().strip() == head
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
print((run.stdout + run.stderr)[-5500:])
raise SystemExit(run.returncode)
