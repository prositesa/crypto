from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-initial-clock-writer-probe'
base = 'c703634508100bdc561b731f61eb8008d4e42030'
path = 'tests/unit/service/test_native_paper_initial_state.py'
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1/initial-clock-writer-v1'
def git(*args: str, cwd: Path = W) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)
source = (W / path).read_bytes()
assert hashlib.sha256(source).hexdigest() == '7cf6873edf68270872939b5ed4378060e158daa1e7401bd8b22638111c353938'
host_bytes = (O / 'HOST_RESULT.json').read_bytes()
host = json.loads(host_bytes)
assert host['count'] == 23 and host['source_held'] and host['tools_restored']
assert host['source_sha256'] == hashlib.sha256(source).hexdigest()
old = ast.parse(git('show', base + ':' + path).decode('utf-8'))
new = ast.parse(source.decode('utf-8'))
nodes = lambda module: {n.name: ast.dump(n, include_attributes=False) for n in module.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
old_nodes, new_nodes = nodes(old), nodes(new)
assert set(new_nodes) - set(old_nodes) == {'_clock_snapshot_facts', '_stored_cut_clock'}
held = [name for name in old_nodes if name != 'observe_original_setup_failure']
assert all(old_nodes[name] == new_nodes[name] for name in held)
assert not git('diff', base, '--', 'src', 'scripts', 'config')
primary = 'tests/unit/service/test_native_paper_order_records.py'
assert (W / primary).read_bytes() == git('show', base + ':' + primary)
assert b'for code in codes:\n            monitor.set_local_events(tool, code, 0)' in source.replace(b'\r\n', b'\n')
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))
selector = json.loads((P / 'FROZEN.json').read_text(encoding='utf-8'))['first_actual_selector']
select_path, name = selector.split('::')
select_tree = ast.parse((W / select_path).read_text(encoding='utf-8'))
assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in select_tree.body) == 1
for node in ast.walk(select_tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        assert 'request' not in {n.strip() for n in node.args[0].value.split(',')}
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
branch_hf = W / 'docs/HANDOFF.md'
before = branch_hf.read_bytes()
s = before.decode('utf-8')
entry = f'ANSWER {stamp} TO ROOT/CLAUDE/UID/E11/RECON: CLOCKWRITER TESTONLY source complete; originalsetupobserver nineCodes retained+exactOwnedClock.probe_once/invalidate2Codes, actualreturn same-owner+snapshotfingerprint and originalfailedvalidateframe policy/samples/invalidated delta. Max64writerrows/256events; onlyprimitives/hashes, no Root/argument/payload retain, no sourceoperationrecapture. Originalexception/rethrow/localmask/callback/toolretirement held. ActualHOST23 controls CLEAN with nativepureDomainClockDATA +standinCodetargets, actualsys.monitoring failure/overflow/retire exercised; NOTproduction/native/performance authority. Ruff/check/format/Mypy1GREEN fromsame7cfsource, first4lineformatpreparationfindings correctedbeforefreeze. All{len(held)}otheroldtopnodes+wholePRIMARYfile/oracles/product/config/tool/peer61/time/budgets exactc703. NextRootofficialONEchangeddiagnosticfirstPRIMARY onnative.3; no unchangedretry orP4/result/phaseclaim. ExistingR1/R2failures retained; actualR2physicalGENESIS FULL thenafter_fullClockSnapshotREFUSAL notrollback oracceptedG1.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1 and branch_hf.read_bytes() == before
branch_hf.write_bytes(s.replace(anchor, anchor + '\n' + entry, 1).encode('utf-8'))
for args in (['add', '--', path, 'docs/HANDOFF.md'], ['commit', '-m', 'Observe original clock writer and failed snapshot without changing funding guards'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
patch = git('diff', base, head, '--', path)
(O / 'SOURCE.patch').write_bytes(patch)
packet = {'grade': 'FROZEN_TEST_ONLY_ORIGINAL_CLOCK_WRITER_DIAGNOSTIC', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'base': base, 'test_sha256': hashlib.sha256(source).hexdigest(), 'host_sha256': hashlib.sha256(host_bytes).hexdigest(), 'host_controls': 23, 'patch_sha256': hashlib.sha256(patch).hexdigest(), 'unchanged_old_top_nodes': held, 'actual_selector': selector, 'source_product_tool_config_peer_oracles': 'EXACTc703; product timing/funding/Clock/H3 guards untouched', 'new_schema': 'snapshot hashes+counts+3booldelta; originalreturnedwriter sameowner bool/exactCode/elapsed/fingerprint, no fullsnapshot or raw owner identity output', 'statics': {'Ruff_check': 'PASS same source afterformat, tool18cf0d', 'Ruff_format': 'PASS corrected first four overlonglines beforeallchecks', 'Mypy': 'PASS onefile tool3b1c71/18096; sourceheldthroughHOST23'}, 'remaining': 'Originalclock writer/fielddelta stillUNMEASURED untilactualnative; no startup/P4/PRIMARY/result/default/phase acceptance.'}
(O / 'FROZEN.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
F = R / ('.claude/worktrees/run-initial-clock-writer-' + head[:8] + '-arm')
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not git('status', '--porcelain', cwd=F)
assert not (F / '.cache/sync-router/manifest.json').exists()
gate_tree = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants = {n.target.id: n.value for n in gate_tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
assert isinstance(constants['ROUTER_TEST_HOST'], ast.Constant) and constants['ROUTER_TEST_HOST'].value == 'root@172.31.0.3'
assert isinstance(constants['ROUTER_DEFAULT_PORT'], ast.Constant) and type(constants['ROUTER_DEFAULT_PORT'].value) is int and constants['ROUTER_DEFAULT_PORT'].value == 22
label = 'DIAG-INIT-CLOCK-' + head[:8].upper() + '-ARM-A'
command = ['router-pytest', '--leg', 'A', '--label', label, '--', '-x', selector]
hf = R / 'docs/HANDOFF.md'
before_main = hf.read_bytes()
main = before_main.decode('utf-8')
start = f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: STARTONLY {label} ownDETACHEDclean {F.name} source{head}/HOST23actual+Ruff/Mypy1GREEN; Sourcepacket initial-clock-writer-v1/FROZEN.json. Originalofficial --diagnostic/strictCLEAN root@172.31.0.3/int22; ONEchangedfailedcase tojoinactualClockwriter/failedsnapshot, no unchangedR2retry orsourceguardchange. Only1Rootnative/max2total, noRouteBexclusivewindowopened/no .4/.5task; beforekitreserveRootqueueexplicitly. Product/tool/config/peer61/wholePRIMARYoracles exactc703; no clock/performance/genuineP4/PRIMARY/phaseacceptance. UID actualAR-D-08-MD preflight correctlyREFUSED Rootproposedmarketdata→Store5/6 evenindirect; RootREADactualpyproject438–448+contracts326+originalmarketdata.__init__, prior ed860 proposal SUPERSEDED/HELD, NOsourceedit occurred. Recon lawfulsame-package existing __init__ twofixedmetadataorigincofactors typedproposal pending; noStoreimport/upwarddynamicdisguise/exemption/move. UIDotherconsumerWIPcontinues, E11strictfundingsealdisjoint. ClaudeRouteB15answers/cleanup3 corrections stillbinding, S2/S3reportedRED preserved/fixturefixowned. Full5/6OPEN.\n'
assert main.count(anchor) == 1 and hf.read_bytes() == before_main
hf.write_bytes(main.replace(anchor, anchor + '\n' + start, 1).encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run measured clock writer diagnostic and hold unlawful dependency proposal'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
(O / 'NATIVE_START.json').write_text(json.dumps({'head': head, 'worktree': str(F), 'label': label, 'command': command}, indent=2) + '\n', encoding='utf-8')
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
print(run.stdout[-5000:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
