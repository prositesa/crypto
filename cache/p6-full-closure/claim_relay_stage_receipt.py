from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1'
NEXT = BASE / 'stage-receipt-v2'
SOURCE = 'tests/unit/deploy/test_brain_clock_daemon_relay.py'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert git('rev-parse', 'HEAD') == 'c4ddcbb3d39cd296c5b1e1ff9a8233c3d38647ee'
assert not git('status', '--porcelain')
assert sha(WORK / SOURCE) == 'e09139c8e14e3f57bbeba525f30e08179d3ba13a1b1507e3091b2e9fade2a7f8'
NEXT.mkdir()
(NEXT / 'before-source.py').write_bytes((WORK / SOURCE).read_bytes())
value = {
    'state': 'CLAIMED_BEFORE_NEW_TEST_STAGE_RECEIPT_REFINEMENT_NATIVE_UNRUN',
    'owner': 'ROOT01a187fc / p6_core_invocation same author / win-naji',
    'PR': 48, 'base': git('rev-parse', 'HEAD'), 'source': SOURCE,
    'before_sha256': sha(WORK / SOURCE),
    'concrete_blocker': 'Original frozen e091 fixture owns and removes /usr/local/lib/trader-vps and /run/brain before returning. Its complete=true cleanup marker omits actual held-FD/fullstamp/hash/postunlink/removal facts required by strict V5. Prestage forbidden; no race sampling or acceptance from boolean cleanup.',
    'write_scope': 'ONLY this NEW test module: minimal _Fixture stage custody __init__/_directory/_file/start runtime-policy registration/_remove_owned/close plus small closed native stamp/hash/custody helper/types. Refine staging receipts and owned FD cleanup; preserve all production and oldtest pins, original two control AST/trace/advisory PID/native identity/product observations/central reaper/clock engine semantics.',
    'receipt': 'Bounded exact labelled OWNED_FIXTURE_STAGE_AUDIT with six actual protected regular files (five fixed IMAGE source bytes plus actual RuntimePolicy DATA), native paths/sha256/UID/GID/mode/nlink/full9stamp/heldFDpath comparison before unlink; independently read held FD after actual unlink/fullstamp/postunlinksha256/nlink0/removed/fdclosed. Staged mode remains original file mode (coordinator0644, other fixedIMAGE0555, runtimepolicy originalmode), no blanket0644 change. Actual created dir custody and removal/fixedpaths absence required. Never synthesize actualfacts from intended inputs/complete=True; source expectedhash may only be comparator, not observation.',
    'safety': 'Keep exact5s operation/45 worker/300wrapper/defaultCaps/netnone/SRCRO. Heldfds CLOEXEC and closed on success/failure without altering product reaper/authority; actual partialstage refusal remains nonPASS and preserves unknownpaths. No recursive delete/UIDsweep, no existingpath overwrite. Product result emitted BEFORE fixture outer cleanup/receipt; cleanup cannot convert productRED. No syscall/nativePID/getuid/prctl/trace positive replacements, no signedapproval/rootstamp simulation.',
    'checks': 'Source AST delta and original two controls/oldpins unchanged; UTF8LF/Ruff format+rules/strictmypy scoped statics. Immutable READY with sourcecopy/hashes in this stage-receipt-v2; update only unbound cache wrapper to consume exact real ABI. Same integrated source review required before ROOT native. No ordinarypytest skips/new collectedcases, no native/Docker/Git/HANDOFF by author.',
    'scope': 'Retained effective claim c8c32999/BrainAMENDMENT6/SI4.7/LinuxnativeCLOCK source preflight unchanged, test evidence refinement only. Full factory/actual release/Rootroles/target/P0/wholephase/SIZE split/classifier/SI925/gates/merge/release/deploy OPEN.'
}
(NEXT / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(NEXT / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(indexes) == 1
line = lines[indexes[0]]
old = 'Productsamplemustprecedeoutercleanup; prePDEATHgapstillcandidateuntilactualcausalRED.'
assert old in line
line = line.replace(old, 'Wrapperpreflight actualstage-receiptgap: originale091 complete=true omitsheldFD/hash/fullstamp/postunlink/removal facts andfixtureowns/deletesprotectedpaths; nativeUNRUN/unqualified, no prestage/race/booleaninference. NEWnarrowstage-receipt-v2 claim' + pin[:12] + ' BEFOREedit authorownsONLYminimalnewtestFixturecustody/receipt+smallhelpers, allproduction/oldtests/twooriginalcontrols/trace/productreaperASTheld. Actualsixfiles+dircustody/heldFDhashbeforeafterunlink/nativecleanup receipts required, exactmodes/limits unchanged; statics/READY/sameintegratedreview thenROOTnative. Productsamplemustprecedeoutercleanup; prePDEATHgapstillcandidateuntilactualcausalRED.')
lines[indexes[0]] = line
prefix = '| P6 CLOCK ephemeral observer lifetime |'
indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(indexes) == 1
lines[indexes[0]] += ' Strictwrapper blockedon originale091 missingnative stagecustodyreceipt; narrownewteststage-receipt-v2 claim' + pin[:12] + ' BEFOREedit, authorACTIVE; originalcontrols/prodheld/nativeUNRUN. |' if not lines[indexes[0]].endswith(' |') else ''
if lines[indexes[0]].endswith(' |'):
    lines[indexes[0]] = lines[indexes[0]][:-2] + ' Strictwrapper blockedon originale091 missingnative stagecustodyreceipt; narrownewteststage-receipt-v2 claim' + pin[:12] + ' BEFOREedit, authorACTIVE; originalcontrols/prodheld/nativeUNRUN. |'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim native relay staging custody receipt refinement'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'head': git('rev-parse', 'HEAD')}))
