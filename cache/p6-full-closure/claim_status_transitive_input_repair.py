from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1'
MAP = BASE / 'transitive-three-inputs-v1/READONLY-DIAGNOSIS.json'
TARGET = BASE / 'transitive-existing-inputs-v1/repair-v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(MAP) == 'e3ffd12ff91eb8c5d059552e561c15dd4f0ba14373b046b5b1e884bf2553e5db'
diagnosis = json.loads(MAP.read_text(encoding='utf-8'))
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').strip()
TARGET.mkdir()
for name, preimage in diagnosis['source_preimages'].items():
    assert sha(WORK / name) == preimage['source_sha256'], name
    tree = ast.parse((WORK / name).read_text(encoding='utf-8'))
    definitions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    for function, pin in preimage['definitions'].items():
        assert hashlib.sha256(ast.dump(definitions[function], include_attributes=False).encode('utf-8')).hexdigest() == pin, function
    copy = TARGET / 'before' / name
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_bytes((WORK / name).read_bytes())
value = {
    'state': 'ROOT_TRANSITIVE_CURRENT_STATUS_INPUT_REPAIR_CLAIM_BEFORE_SOURCE_EDIT',
    'owner': 'ROOT01a187fc / p6_helper_runtime same currentSTATUS regression author / win-naji',
    'PR': 70, 'branch': 'codex/p6-status-intent',
    'base': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=WORK, encoding='utf-8').strip(),
    'actual_first_native': {'source': 'd03757cdfe79e6bff920be4d38e9bc0fdf00054a', 'tracked': 2029,
        'zip': 'fdbffbdff3573a334e0e3a79772fc911d881c470be91764a6b72cc8dd9cf850a',
        'result_sha256': '2027345ac6de865c764062c32f1cb99ae0f2ff42381c9e94d80bf5d9935bad0d',
        'raw_sha256': '1f12326bea0f656ae4da5ee58d21f888258f11c4ea9a9bb160c91b2872e1191c',
        'outcomes': '10PASS53FAIL, zeroother/skip/deselect, sourceZIPimageheld'},
    'causal_diagnosis': 'Actual retained future SIGNED_IN_CONTEXT_REQUIRED before any fake-channel Coreprobe frame; old activate_probe waits for a frame that current completedSTATUS admission correctly refuses. No provider inference/paid request occurred, no proven production defect. No timer/counter/guard relaxation.',
    'readonly_diagnosis_sha256': sha(MAP), 'write_scope': diagnosis['scope_proposal'],
    'preimages': diagnosis['source_preimages'],
    'task_ownership_boundary': 'Only Phase6 current CoreSTATUS changed-input validation fixtures on PR70. Main workboard Phase9 Claude assignment and paused PR31 remain unchanged; no Phase9 feature/algorithm/review branch takeover, source edits or resume. Existing three modules were explicit R12 transitive input debt e39b. Current owner has no concurrent editor; production/readers remain readonly.',
    'effective_scope': 'Existing Brain/SI/Linux Phase6 R12 contract511c/producer0c4b, unchanged plan hashes Brain854c7307/SIfef05b2e/Linux39918b4d. No new capability/UID/grant/charter/approval/protocol/budget or phase expansion.',
    'implementation': 'Genuine add/first activation only for originally active account cases, actual enable/LOGIN/VERIFYING/check5/report14/DONE/confirmedretirement via existing f658 owned_runtime. Journal0700 and context/settings siblings. Generated account IDs locally retarget real requests/results with fault kwargs overriding defaults. Never mutate globals/fabricate journal/private receipt/canary/Root cleanup. Actual old probe+response must produce the canary where originally required.',
    'canary_branch': 'One prior passed canary param now deliberately strengthened: genuine current completedSTATUS + active account/model/charter, NO actual canary probe. Preserve its original no-dispatch/no-fabricated-abstain assertions; this isolates canary absence instead of joint missing-current-receipt denial. All4 missing-capabilities params retain original payloads and assertions.',
    'held': 'All original assertions/decorators/params/timeouts/deadlines/thresholds exact. Existing f658 module olddefs/imports/default fixture AST exact; append provision_owned_status_files ONLY. activate_probe explicit keyword opt-in/default oldbehavior exact; no generic ambient/global/default switch. Rig/rig/reply scope as map, only hard-guards test account kw retarget; pool world ONLY, all8test bodies/mutators/snapshots/rebuilt/default defer/omit unchanged. No cycle/pool production algorithm edits. Any literal counter/assert contradiction report BEFORE editing it; no old assertion exception granted.',
    'author_checks': 'Ruff no-cache/format/lockedstrictmypy unique canonicalcache; AST/reservedrequest/whole oldassertion/default/imported-helper/delta/inputproof; immutable READY/sourcecopies/actualaffectedwholefunction selectors/literalcounts. Before-source maps archived; no native/Docker/Git/HANDOFF/newagents by author.',
    'native_next': 'Root meaningful affected wholefunction scope54 =53originalfail+1changedcanary overlap; source proof retains other9 only. Frozenhelper bracket allowlist/deselection rules unchanged; no fresh63/117/oldpassed10 claim. Preserve original202734 RED and all previous new10/prior26, repaired13/prior13/0abb, codec133 without replay. Same integrated batch review, SIZE actualsplit/classifier/SI925/coupledfactory/Runner/SBox/Root/Core1001/target/P0/fullgates/phase/merge/release/deployOPEN.'
}
(TARGET / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(TARGET / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'exactsharedcause under samehelper read-onlydiagnosis before anysourcewriteclaim, no counter/timeout/receipt/production relaxation.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Actualfuture SIGNED_IN_CONTEXT_REQUIRED confirmed inbootstrap beforeframe; readonlydiagnosise3ffd12f, no paidprovider request/productdefect. NEWrepair-v1 claim' + pin[:12] + ' BEFOREedit samehelperACTIVE exact4test/helperfiles: genuinecurrentaccount pipeline/new additiveprovision only; alloldasserts/params/timeouts/defaults/prodheld. Canary1priorpass gets validcurrentreceipt butdeliberatelynoCanary, so nextliteral54=53fail+1changedoverlap/other9inputbridge, notfresh63/117. Phase9pausedPR31/Claudeclaim unchanged; onlyPhase6validationinputs inPR70, no feature/algorithmtakeover. No counter/timeout/receipt/production relaxation.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'samehelper read-onlycausaldiagnosis beforewriteclaim, 10priorpasses preserved/fullphaseOPEN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'causalSIGNED_IN_CONTEXT_REQUIRED diagnosed e3ffd; sameauthor4filewriteclaim' + pin[:12] + ' BEFOREedit/ACTIVE. Next54 (53failed+1strengthenedcanaryoverlap), other9bridge. No Phase9resume/productionedit, wholephaseOPEN.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim genuine STATUS inputs for existing Core consumers'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'scope': diagnosis['scope_proposal']}))
