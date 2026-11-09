from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
BASE = '11d9b0da30a55054cbf2d856165ceccce3935bcf'
REL = 'tests/unit/service/test_native_paper_order_records.py'


def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert git('diff', '--name-only').decode().splitlines() == [REL]
before = ast.parse(git('show', f'{BASE}:{REL}').decode('utf-8'))
after = ast.parse((W / REL).read_text(encoding='utf-8'))
def helper(tree):
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_declared_native_streams')
old_helper, new_helper = helper(before), helper(after)
old_frames = next(n for n in old_helper.body if isinstance(n, ast.FunctionDef) and n.name == 'frames')
new_frames = next(n for n in new_helper.body if isinstance(n, ast.FunctionDef) and n.name == 'frames')
normal = copy.deepcopy(after)
scope = helper(normal)
scope.body = [copy.deepcopy(old_frames) if isinstance(n, ast.FunctionDef) and n.name == 'frames' else n for n in scope.body]
assert ast.dump(normal, include_attributes=False) == ast.dump(before, include_attributes=False)
assert not git('diff', BASE, '--', 'src')
host = json.loads((Q / 'HOST_PEER_DATA_PREFLIGHT_V2.json').read_text(encoding='utf-8'))
assert host['test_source_sha256'] == sha((W / REL).read_bytes())
assert host['wrapper_ast_sha256'] == sha(ast.dump(new_frames, include_attributes=False).encode())
proof = {
    'grade': 'FINITE_SYNTHETIC_PEER_SEQUENCE_SOURCE_CORRECTION_NO_NATIVE_RESULT',
    'base': BASE,
    'source_only_before': '11d9 sourcepreflight: new60 wire used localconnectioncounter but fakeREST used sharedmax; two connection counterdicts may differ. No native run or production defect asserted.',
    'exact_delta': 'ONLY _declared_native_streams.frames: snapshot original perconnection !bookTicker counter; after original emission advance one shared syntheticexchange sequence by actual emitted increment; new60 wire andREST consume SAMEsequence; original BTC/peer counter and allother code exact',
    'inverse': 'WHOLE module AST exact replacing ONLY nested frames body; allproduction unchanged7db, allother testcode unchanged11d9',
    'no_new': ['production', 'Clock read', 'cadence', 'schedule', 'model/authority/registry', 'budget', 'intent/order quantity', 'native receipt', 'BTC wire/body'],
    'host': {'path': str(Q / 'HOST_PEER_DATA_PREFLIGHT_V2.json'), 'sha256': sha((Q / 'HOST_PEER_DATA_PREFLIGHT_V2.json').read_bytes()),
             'result': 'all61symbols/tags/tickbounds/REST-wire/BTCpreservation PASS; exact nested DATAwrapper AST with original synthetic_frames two independentpeer counters emits sharednew60 versions1/2/3; mark-only/unknownnonemission doesnot advance; stdlibDATA/no productimports/permission'},
    'source_sha256': sha((W / REL).read_bytes()),
    'source_proof_before': {'path': str(Q / 'COMPLETE_PEER_SOURCE_PROOF.json'), 'sha256': sha((Q / 'COMPLETE_PEER_SOURCE_PROOF.json').read_bytes())},
    'focused': {'ruff_check': 'GREEN1 All checks passed!', 'ruff_format_check': 'GREEN1 file already formatted', 'mypy': 'GREEN1 Success: no issues found in 1 source file', 'MYPYPATH': str(W / 'src')},
    'current_pregate': {'11d9': 'ACTUAL RED122 newAUTOguard flags, onlyoriginmainrefdrift; NO qualification or native; not rerunning knownRED until Roottool/owner scope disposition',
                       'result': str(Q / 'PG_11D9_GUARD_RESULT.json'), 'sha256': sha((Q / 'PG_11D9_GUARD_RESULT.json').read_bytes())},
    'path': 'router older8d7start/P4 refused/noorder; currentunion order/durable result/restart/recovery OPEN; no operational/finaltrain readiness',
    'native': 'HOLD; originalfirst remains preP4RED, new74coherent scope never qualified; no authorlaunch',
}
(Q / 'PRE_COMMIT_SEQUENCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
t = p.read_text(encoding='utf-8')
old = next(line for line in t.splitlines() if line.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new = 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji. E2E routerfurthestolder8d7start/P4refused/noorder; currentunion order/result/restart/recovery OPEN. ActualF733 exactsamepass BREADTH61scored/60bad beforeP4 preserved. Fullsame61syntheticwire+4REST consistency authored11d9/HOSTDATA61+static1GREEN, product7dbUID502+finiteRole held/static5GREEN. BEFOREnative sourcepreflight found new60wire localpeer counter vsRESTsharedmax mismatch; correctedONLYnested frames to oneshared syntheticexchange sequence advanced ONLYbyoriginal actual !bookTicker emission. BTCperpeer counters/payloads, allmodels/production/cadence/clock/budgets/quantity unchanged; wholemoduleASTinverse exactotherthanthisnestedfn. HOSTV2 exactDATAwrapper twoconnection reset versions1/2/3 +nonemission/noadvance andall61 REST-wire/BTC/tickchecks PASS cd206440; notnative/authority. ACTUAL DETACHED11d9 defaultPG RED122 fromnewAUTOguards overcumulative496py (20lesson6/52lesson5/50lesson1), onlyoriginmainrefdrift, toolchangedbeforePG sincef733; allotherchecksnoissues. PreservePG_11D9_GUARD_RESULTd3a712; no guessedforeignclassification/tooloverride orknownREDreplay, Rootsharedscope disposition pending. SourcecounterfixfocusedRuff/format/mypy1GREEN; new74scopefirstpreP4RED/other73UNRUN. NEXT Roottool/ownerqualification+coherentSource review/currentDETACHEDPG thenONEoriginalgenuine/nativepath. Noauthornative/READY. Q pre-p4-quality-v1/PRE_COMMIT_SEQUENCE_PROOF.json.'
t = t.replace(old, new, 1)
old = next(line for line in t.splitlines() if line.startswith('| P5 native PAPER SYSTEM setting producer |'))
t = t.replace(old, '| P5 native PAPER SYSTEM setting producer | E11 full61peer/coherent502source; Roottool/path/review/native | Exactbreadthcause fixedinTESTDATA; source1+HOST61/multipeerPASS, originalproduct7dbheld. DETACHED11d9PG actualRED122 newAUTOguard scope; pendingRootdisposition, no override/native. Routeroneorder/result/restart stillOPEN. |', 1)
p.write_text(t, encoding='utf-8', newline='\n')
p = W / 'AGENTS.md'
p.write_text(p.read_text(encoding='utf-8') + '\nSeveral synthetic peer connections have independent transport counters. Use one\nexternal test-market sequence shared with its REST proofs for newly emitted\nrows; do not conflate a connection counter with the market version. Advance it\nonly when the original emitter actually produced the relevant business frame.\n', encoding='utf-8', newline='\n')
git('add', REL, 'docs/HANDOFF.md', 'AGENTS.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Keep synthetic peer wire and REST versions coherent across connections')
git('push', 'origin', 'codex/p5-native-paper-system-settings')
proof['head'] = git('rev-parse', 'HEAD').decode().strip()
proof['tree'] = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain')
raw = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
(Q / 'SEQUENCE_SOURCE_PROOF.json').write_bytes(raw)
print(json.dumps({'head': proof['head'], 'sha256': sha(raw), 'proof': str(Q / 'SEQUENCE_SOURCE_PROOF.json')}))
