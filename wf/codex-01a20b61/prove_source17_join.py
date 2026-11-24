"""Exact released Source17 ordinary merge; preserve both documentation histories."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib

C = Path('C:/Users/NSDAA/CRYPTO')
H = 'eb631ac100fa39d5406072b263fb801c60978d8c'
I = 'bfb50030cd9d9be839b297a290f0f688fdcbca4b'
DOCS = {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
REPORT = 'docs/evidence/phase-6/report.md'
O = C / '.cache/integration/p6-phase-join-01a20b61/coherent-source17-join-v1'
ROW = '- **P6-COHERENT-SOURCE17-ORDINARY-JOIN-20261124:** explicitownerRELEASE bfb50030/docsuccessor7012 adopted ordinarily ontocurrenteb631 Graph/Clock/fixture4 carrier. EXACT17 sourcebytes/sourceguard05b7, same actualjoinedSOURCE_CLOSED0 3649c497 and actualfrozen32PASS0.86s/no skips/a992 reused; everyother priorproduct/test sourceheld. ActualKernel6be4/IMAGE582c/relayONErow/Mode0555/builder4/MF342 coherent, original5297 cleanup/test5a exact; no stalewholefileoverwrite ofGraph/Gate/privateBrain/financial paths. Three docs-addition conflicts archivedverbatim andbothcompletehistoriespreserved; original failedCBA5RED20PASSd827/reviewOPEN3 retained as source-closed history, not relabelledGREEN. Author retains exclusive laterrepair/timing source responsibility on ownbranch; threeisolatedsemanticmutants active. NativeDEFAULTmechanism CACHEproposal retains separate originalinstalledimage/default obligation; productionbudgetsNone/HOLD. CurrentP7 dcd/sourcebb/tool869/C13 B+A active, helper2stillP7owned; do not qualifyRoothelper72f undernew314finiteconsumer. Whole current B/A/currentclosure/native/default/P5H3+PAPERrestart/all11+17/finaltrain/release/deploy OPEN.'
p = argparse.ArgumentParser()
p.add_argument('--repo', type=Path, required=True)
p.add_argument('--head', required=True)
p.add_argument('--prepare', action='store_true')
a = p.parse_args()
def git(*args):
    return subprocess.check_output(['git', '-C', str(a.repo), *args])
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
assert a.head == H and git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == I
review_raw = (C / '.cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1/independent-review.json').read_bytes()
assert sha(review_raw) == '3649c497f32614e210e0e31423023659e0a1684d19eb14a759860779ff7e1834'
review = json.loads(review_raw)
assert review['status'] == 'ACTUAL_JOINED_SOURCE17_CLOSED0_SCOPED' and review['open_findings'] == []
pins = review['source17_sha256']
assert len(pins) == 17
for path, pin in pins.items():
    raw = git('show', I + ':' + path)
    assert sha(raw) == pin and (a.repo / path).read_bytes() == git('show', ':' + path) == raw
assert not git('diff', '--name-only', review['head'], I, '--', 'src', 'deploy', 'scripts', 'tests')
def constant(path, name):
    for node in ast.parse((a.repo / path).read_bytes()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            return ast.literal_eval(node.value)
    raise AssertionError('Missing actual source pin')
kernel = pins['deploy/router/supervisor.py']
assert constant('deploy/router/supervisor_image.py', 'KERNEL_SHA') == kernel
assert constant('tests/unit/deploy/test_brain_clock_daemon_relay.py', '_KERNEL_SHA') == kernel
assert tomllib.loads((a.repo / 'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
if a.prepare:
    assert not O.exists()
    O.mkdir(parents=True)
    unmerged = {line.split('\t', 1)[1] for line in git('ls-files', '-u').decode().splitlines()}
    assert unmerged == DOCS
    for name in sorted(DOCS):
        dest = a.repo / name
        raw = dest.read_bytes()
        (O / (Path(name).name + '.conflict-preserved')).write_bytes(raw)
        state = 0
        count = 0
        kept = []
        for line in raw.splitlines(keepends=True):
            if line.startswith(b'<<<<<<< '):
                assert state == 0 and line.rstrip() == b'<<<<<<< HEAD'
                state = 1
            elif line.rstrip() == b'=======':
                assert state == 1
                state = 2
            elif line.startswith(b'>>>>>>> '):
                assert state == 2 and line.rstrip() == b'>>>>>>> ' + I.encode()
                state = 0
                count += 1
            else:
                kept.append(line)
        assert state == 0 and count > 0
        dest.write_bytes(b''.join(kept))
    handoff = a.repo / 'docs/HANDOFF.md'
    t = handoff.read_text(encoding='utf-8')
    assert ROW not in t
    handoff.write_text(ROW + '\n\n' + t, encoding='utf-8', newline='')
    subprocess.run(['git', '-C', str(a.repo), 'add', '--', *sorted(DOCS)], check=True)
assert not git('ls-files', '-u')
changed = set(git('diff', '--cached', '--name-only', H).decode().splitlines())
assert set(pins) <= changed <= set(pins) | DOCS | {REPORT}
assert set(git('diff', '--name-only').decode().splitlines()) <= {REPORT}
assert ROW in (a.repo / 'docs/HANDOFF.md').read_text(encoding='utf-8')
proof = {'status': 'EXACT_RELEASED_REVIEWED_SOURCE17_ON_CURRENT_GRAPH_CLOCK_FIXTURE_CARRIER', 'prior': H, 'incoming': I, 'source_review_sha256': sha(review_raw), 'files': pins, 'other_source_tests_held': True, 'actual_Kernel_IMAGE_relay_pins_coherent': True, 'P7_helper_and_financial_ownership_untouched': True, 'documentation_conflicts_both_histories_retained': True, 'runtime_replayed': False, 'whole_native_default_phase_release_deploy_accepted': False}
dest = O / 'SOURCE-PROOF.json'
raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
if dest.exists():
    assert json.loads(dest.read_bytes()) == proof
    raw = dest.read_bytes()
else:
    dest.write_bytes(raw)
print(json.dumps({'status': proof['status'], 'files': len(pins), 'sha256': sha(raw)}))
