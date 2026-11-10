from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-checked-market-copy'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)
source_path = 'src/trader_domain/market_source.py'
test_path = 'tests/unit/domain/test_checked_market_copy.py'
source = (W / source_path).read_bytes()
old = ast.parse(git('show', 'dae78d57207b5393c4c399166fd5562acdd37f2d:' + source_path).decode('utf-8'))
new = ast.parse(source.decode('utf-8'))
old_nodes = {n.name: n for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_nodes = {n.name: n for n in new.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
added = set(new_nodes) - set(old_nodes)
assert added == {'_checked_market_function_role', '_checked_market_class_definition', '_require_checked_market_class', '_make_checked_market_copy'}
held = []
for name, node in old_nodes.items():
    actual = new_nodes[name]
    if name == '_clone':
        assert isinstance(actual, ast.FunctionDef) and isinstance(actual.body[1], ast.If)
        assert 'OwnedInstrument' in ast.unparse(actual.body[1].test) and 'OwnedSchedule' in ast.unparse(actual.body[1].test)
        actual.body.pop(1)
    assert ast.dump(actual, include_attributes=False) == ast.dump(node, include_attributes=False), name
    held.append(name)
baseline = json.loads((O / 'HOST_BASELINE.json').read_text(encoding='utf-8'))
remedy = json.loads((O / 'HOST_REMEDY.json').read_text(encoding='utf-8'))
new6 = json.loads((O / 'HOST_NEW6_AND_COLD_AST.json').read_text(encoding='utf-8'))
assert baseline['count'] == remedy['count'] == 7 and len(new6['new_six_actual_strict_refusal_and_restore']) == 6
test_bytes = (W / test_path).read_bytes()
tree = ast.parse(test_bytes.decode('utf-8'))
tests = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
assert len(tests) == 6
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
assert git('diff', '--name-only', '--', 'src').decode().splitlines() == [source_path]
agents = W / 'AGENTS.md'
agents_before = agents.read_bytes()
rule = '\nStrict copy accounting: read the actual class MRO and constructor/post-init validators before setting a copy-count oracle. A plain update dataclass is not a checked-value subclass. Measure original Code on the full captured payload first. For a checked constructor that already validates and detaches every nested field, do not preclone that same graph again; original defining constructor/slots/annotations/helper Code must be qualified before getters, and strict detachment/error/currentness/CAS tests remain binding.\n'
ledger = W / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
ls = ledger_before.decode('utf-8')
separator = '|---|---|---|---|---|---|---|\n'
assert separator in ls
rows = '| 2026-11-10 | Codex/Root | Generic Domain copier precloned OwnedInstrument/Schedule fields, then unchanged checked constructor copied the same graph again | Actual native kind windows Instrument7.907s/Schedule7.542s inclusive in sampled prefix; not sole TCP cause | Constructor/post-init reconstruction duplicated strict work | Defining-original guarded two-kind route delegates full validation/detachment once; original Code-count full147/61 controls and no-copy mutant guards | DIAG-INIT-CLOCK-D2118146-ARM-A; strict-copy-v1 HOST baseline/remedy |\n'
rows += '| 2026-11-10 | Codex/Root | Baseline expected four wrapped nested constructors without reading plain update-carrier bases | HOST preparation stopped before product edit; native not run | Assumed update carrier also ran checked post-init | Actual four-input original Code measurement showed two for terminal and wrapper; failed preparation preserved, oracle corrected before source | strict-copy-v1/HOST_BASELINE_PREPARATION_FAILURE.json |\n'
rows += '| 2026-11-10 | Codex/Root | Complex PowerShell inline replacement failed parsing, then a dependent workflow was attempted though absent; LF-only prep matcher also refused CRLF | Local preparation only; no tests/native or product write by failed commands | Shell quoting and unchecked dependent result; newline assumption | Multiline checked Python files via apply_patch; dependent tool exit checked; workflow resolve(strict=True)/is_file before Ruff; original bytes preserved before newline-normalized match | _wf/codex-01a187fc/checked_workflow.py; prepare_checked_copy_remedy_host.py |\n'
ls = ls.replace(separator, separator + rows, 1)
hf = W / 'docs/HANDOFF.md'
before_hf = hf.read_bytes()
s = before_hf.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/RECON/UID/E11/CLAUDE: RootTWO-kindleaffix sourcefrozennext: Domain_clone earlyEXACTOwnedInstrument/Schedule dispatch beforeisinstance/getter, originaldefiningoperation+Ctor/helperCode/globals/closure/defaults+MRO/slots/annotation/Fieldmetadata checked beforeborrowedread; originalCtor alone fullvalidates/detachesonce. All{len(held)}oldtopnodes including_clone inverseexact/originalctors/_typed/_checked_fields/genericotherkinds/source/math/events/CAS unchanged. Lazyclassannotations evaluatedatdefiningcompletion only/discarded, no schema/valuecache. Missingdeclaredfield oldValueError preserved. ActualHOSTbaseline7+7no-copy-mutantkills counted2 andpostremedy7+7counted1 on SAMEterminal/wrapper147/61DATA, no speed/nativeacceptance; postsource laterONLYmissing-fieldValueError mapping qualifiednew6strictcontrols+actualcoldbuilderarity0..32AST, notfreshwholeHOST7claim. NEWtestwhole31cases (4count+3detachment+18coldchild+6strict) nativeUNRUN; all6literalfunctions/noreservedrequest. ColdchildrenuseoriginalboundedLinuxsessionrunner/sharedfunctionalwait, no customPopen; originalcreatorclosurearity measured/generated without assumingzero. Source2 Ruff/format/MypyGREEN, firststyle/type/oracle/quoting/CRLFprep failures retained, checkedworkflow nowexplicitexistingfile+checkeddependentexit beforeeffects. NextindependentcurrentSourcebatchreview+officialaffectedstatic/firstwhole31Linux/native thenactualE2E; SourceMODE/clock/age/universe/sourceguard unchanged.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert agents.read_bytes() == agents_before and ledger.read_bytes() == ledger_before and hf.read_bytes() == before_hf
agents.write_bytes(agents_before + rule.encode('utf-8'))
ledger.write_bytes(ls.encode('utf-8'))
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', source_path, test_path, 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'], ['commit', '-m', 'Clone checked market originals once with defining constructor guards'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
packet = {'grade': 'FROZEN_SOURCE_ONLY_NATIVE31_UNRUN', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'worktree': str(W), 'base': 'dae78d57207b5393c4c399166fd5562acdd37f2d', 'source_sha256': hashlib.sha256(source).hexdigest(), 'test_sha256': hashlib.sha256(test_bytes).hexdigest(), 'old_top_nodes_inverse_exact': held, 'new_helpers': sorted(added), 'new_case_count': 31, 'literal_tests': tests, 'baseline_sha256': hashlib.sha256((O / 'HOST_BASELINE.json').read_bytes()).hexdigest(), 'remedy_sha256': hashlib.sha256((O / 'HOST_REMEDY.json').read_bytes()).hexdigest(), 'new6_sha256': hashlib.sha256((O / 'HOST_NEW6_AND_COLD_AST.json').read_bytes()).hexdigest(), 'source_guard': 'Two exact kinds; defining metadata only, no flags/caches/registry/model_construct/object.__new__/ctor skip/firstconsumer baseline; other generic path ASTexact', 'remaining': 'Whole31 including cold18 nativeUNRUN; current package/dependency architecture/hardening/source review and actual end-to-end/performance sufficiency notaccepted.'}
(O / 'FROZEN.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
(O / 'SOURCE.patch').write_bytes(git('diff', '1b957f1b9', head, '--', source_path, test_path))
print('CHECKED_COPY_SOURCE_FROZEN', head, hashlib.sha256((O / 'FROZEN.json').read_bytes()).hexdigest())
