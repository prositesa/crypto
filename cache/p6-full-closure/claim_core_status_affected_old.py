from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1'
NEW = BASE / 'affected-old-inputs-v1'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert git('rev-parse', 'HEAD') == '7d1f53c986d148bb6b47067b39cbe15a26df06b6'
assert not git('status', '--porcelain')
scope = json.loads((BASE / 'author-ready-v1/affected-existing-selectors.json').read_text(encoding='utf-8'))
owned = sorted({row['selector'].split('::')[0] for row in scope['scope']})
NEW.mkdir(exist_ok=True)
assert not (NEW / 'CLAIM.json').exists()
for name in owned:
    rows = [row for row in scope['scope'] if row['selector'].split('::')[0] == name]
    assert {row['source_sha256'] for row in rows} == {sha(WORK / name)}
    tree = ast.parse((WORK / name).read_text(encoding='utf-8'))
    for row in rows:
        function = row['selector'].split('::')[1]
        node = next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function)
        assert hashlib.sha256(ast.dump(node, include_attributes=False).encode('utf-8')).hexdigest() == row['AST_sha256']
    target = NEW / 'before' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == (WORK / name).read_bytes()
    else:
        target.write_bytes((WORK / name).read_bytes())
pins = {name: sha(WORK / name) for name in (
    'src/trader/agent/brain/runtime.py', 'src/trader/sys/service/server.py',
    'src/trader_domain/brain_wire.py', 'src/trader/sys/service/brain_account_context.py',
    'src/trader/sys/service/brain.py',
    'tests/unit/service/test_brain_account_status_transport.py',
)}
value = {
    'state': 'ROOT_CLAIMS_CONCRETE_CHANGED_INPUT17_BEFORE_TEST_ONLY_REPAIR',
    'owner': 'ROOT01a187fc / p6_helper_runtime same author / win-naji',
    'PR': 70, 'base': git('rev-parse', 'HEAD'),
    'write_scope': owned + ['tests/unit/service/brain_status_fixture.py (NEW helper if needed)'],
    'selectors': scope['scope'], 'readonly_pins': pins,
    'effective_scope': 'Existing R12 Core STATUS contract511c/producerclosure0c4b/current source75344; no new capability/MATRIX/UID/grant/authority. Input preflight e39b reused because actual Core admission now requires owned completed STATUS. User phase6 then7then8. Scope is actual regression fixture qualification, not a new feature.',
    'source_goal': 'Meaningful shared genuine add/start/VERIFYING/protected file publish/strict account.check/current14report/DONE_OK/confirmed retirement setup for 17 concretely affected old selectors, preserving all their original behavioral assertions. Prefer a new opt-in helper/defaultunchanged to avoid broad transitive setup changes. Existing negative absent-owner/manual-clock/DONE-withoutreport cases may need no source change; leave unchanged and classify exact input. Trusted listener/installation/identity DATA remains labelled, never native Core1001 or actual CLI/Root receipt.',
    'prohibitions': 'No production/newtransporttest/wire/context/grant/package edits, no fake Receipt/StatusIntent/nonce/current binding/journal row/canary/activation/model/clocktime/protectedfile signature or fabricated Root cleanup. No bypass_*/legacy fallback, lower thresholds/removed assertions/skips/xfail/reducedparametrization. Never activate added gen0 target merely to pass or invent TERMS_ACCEPT. If real prerequisite unsupported, record exact blocker, do not weaken.',
    'old_boundary_change': 'The single test_duplicate_verifying_keeps_original_intent_without_control_frame asserts the previous intent-only boundary. Approved R12 contract supersedes it with exactly one strict5 account.check after realpublish, duplicate must still not remint/duplicate/control count2. Preserve intent identity/journal/file/nonce assertions; explicit stronger exactly-one boundary retarget allowed, do not delete the behavioral contract. Other original assertions unchanged unless ROOT receives concrete contradiction before edit.',
    'shared_input_rules': 'Keep all other test function AST/params/asserts exact. If shared helper changes, prove opt-in/defaultunchanged or list every concrete transitive caller and stop before accepting it. No tests/cycle/cycle_repair/pool_runtime edits within this claim. No imported-test collection as spelling check; AST/reservedrequest first.',
    'author_checks': 'Ruff --no-cache, formatcheck, locked strictmypy with canonical unique cache (old managedcache ACL issue retained); literalAST/selectors/reservedrequest/delta/assertion proof; immutable READY/sourcecopies/effective exact changed/uncollected/affectednative selectors. No native/Docker/router/Git/HANDOFF/new agents. Original36 RED and focused10 PASS+prior26bridge8a4f preserved, do not replay old26/codec133.',
    'remaining': 'ROOT laterfrozen actualnative meaningfulchanged17 scope, sameintegratedbatch/source review and testweakeningclassification/SI925 if flagged. SIZE actualsplit/fullgates/mutations/coupledFactory/Runner/SBox/Rootstatus cleanup/Core1001/target/P0/phase/merge/release/deployOPEN.'
}
(NEW / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(NEW / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT concrete17changed-inputfixture claim and sameintegratedreview; actualcoupledproducer implementation remains required, no routinepermission.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'NEWaffected-old-inputs-v1 claim' + pin[:12] + ' BEFOREedit: samehelperauthor ACTIVE fouroldtestfiles+optionalNEWhelper for17exactselectors e39b, genuinecurrentpipeline/opt-in setup only. Allproduction/newtransporttest pins readonly, oldassertions/params held except explicitlystronger no-control->exactlyone strictcheck boundary; no fakecurrentreceipt/canary/activation/cleanup. Transitivecycle/pool files readonly. NEXT frozenREADY/Rootnative affectedscope/sameintegratedreview; actualcoupledproducer remainsrequired/no routinepermission.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'Saved17oldaffectedfixturesreadonly/unqualified;'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Saved17oldaffectedfixtures nowclaimed' + pin[:12] + ' sameauthorACTIVE/genuineoptin-inputs; unqualifieduntilstaticREADY/frozenNative/review;')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim genuine STATUS fixtures for affected regression inputs'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'head': git('rev-parse', 'HEAD'), 'owned_files': owned}))
