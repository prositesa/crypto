"""Preserve both documentation histories and bind only the reviewed Clock union."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
H = 'f7ae6a14aa66a1e181df2c600be19550cde4edbf'
I = 'cc65b761f283a0f2f3a05a7db52199abe2ef1ab7'
DOCS = {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
GATE = 'scripts/linux_gate.py'
O = C / '.cache/integration/p6-phase-join-01a20b61/coherent-cc65-clock-join-v1'
ROW = '- **P6-CURRENT-GRAPH-CLOCK-PROFILE-ORDINARY-JOIN-20261124:** Root ordinarily joins reviewedcc65 ontoGraphf7ae; ONLY Gate source_clock node/exactmodule-doc fragment changes, actualunionGated52f82a70ded3fb8ec044900f429c1c28653d6f8ca2acf3b6839d099d8653182 and576otherGateAST held by canary0e9aa348 plus actualmergeproof. Helper72f/test/source17/financial/privateBrain source bytes unchanged, P7 helper2 not touched. Three documentation-addition conflicts archived verbatim then BOTH complete histories retained without losing either side. Actualcc65 profile source696970d8/Clock2/disposition/Graph input reviews reused, finalcohort review stillrequired. CurrenttoolV5 finiteconsumer314/dcd sourcebb71/tool869/C13 deliveryacff readysoleP7qualification; Rootno duplicateSSH/native. Source177012 actual32GREENa992 underfullreview; nativeDEFAULT control CACHE active. No fullknownbadqualification until currenthelper/Source17/H3/P5 actualresolution/coherentclosure; productionbudgetsNone/all11+17/PAPERrestart/finaltrain/release/deploy OPEN.'
p = argparse.ArgumentParser()
p.add_argument('--repo', type=Path, required=True)
p.add_argument('--head', required=True)
p.add_argument('--prepare', action='store_true')
a = p.parse_args()
def git(*args):
    return subprocess.check_output(['git', '-C', str(a.repo), *args])
assert a.head == H and git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == I
actual = git('show', ':' + GATE)
assert (a.repo / GATE).read_bytes() == actual
assert hashlib.sha256(actual).hexdigest() == 'd52f82a70ded3fb8ec044900f429c1c28653d6f8ca2acf3b6839d099d8653182'
proof_raw = (C / '.cache/integration/p6-gate-union-01a20b61/v1/UNION-PROOF-v2.json').read_bytes()
assert hashlib.sha256(proof_raw).hexdigest() == '0e9aa348fb9fdbcc689bbade94522fae7743a3ff0750fb0e66358029b78a4880'
before_ast = ast.parse(git('show', H + ':' + GATE))
after_ast = ast.parse(actual)
prior_clock = next(n for n in before_ast.body if isinstance(n, ast.FunctionDef) and n.name == 'source_clock')
new_clock = next(n for n in after_ast.body if isinstance(n, ast.FunctionDef) and n.name == 'source_clock')
incoming_clock = next(n for n in ast.parse(git('show', I + ':' + GATE)).body if isinstance(n, ast.FunctionDef) and n.name == 'source_clock')
assert ast.dump(new_clock, include_attributes=False) == ast.dump(incoming_clock, include_attributes=False)
assert len(before_ast.body) == len(after_ast.body)
held = 0
for left, right in zip(before_ast.body[1:], after_ast.body[1:], strict=True):
    if left is prior_clock:
        assert right is new_clock
    else:
        assert ast.dump(left, include_attributes=False) == ast.dump(right, include_attributes=False)
        held += 1
if a.prepare:
    assert not O.exists()
    O.mkdir(parents=True)
    unmerged = {line.split('\t', 1)[1] for line in git('ls-files', '-u').decode().splitlines()}
    assert unmerged == DOCS
    for name in sorted(DOCS):
        dest = a.repo / name
        raw = dest.read_bytes()
        (O / (Path(name).name + '.conflict-preserved')).write_bytes(raw)
        lines = raw.splitlines(keepends=True)
        starts = [n for n, line in enumerate(lines) if line.startswith(b'<<<<<<< ')]
        mids = [n for n, line in enumerate(lines) if line.rstrip() == b'=======']
        ends = [n for n, line in enumerate(lines) if line.startswith(b'>>>>>>> ')]
        assert len(starts) == len(mids) == len(ends) == 1 and starts[0] + 1 < mids[0] < ends[0] - 1
        assert lines[starts[0]].rstrip() == b'<<<<<<< HEAD' and lines[ends[0]].rstrip() == b'>>>>>>> ' + I.encode()
        preserved = b''.join(line for n, line in enumerate(lines) if n not in {starts[0], mids[0], ends[0]})
        assert raw[raw.index(lines[starts[0]]) + len(lines[starts[0]]):raw.index(lines[mids[0]])] in preserved
        dest.write_bytes(preserved)
    handoff = a.repo / 'docs/HANDOFF.md'
    t = handoff.read_text(encoding='utf-8')
    assert ROW not in t
    handoff.write_text(ROW + '\n\n' + t, encoding='utf-8', newline='')
    subprocess.run(['git', '-C', str(a.repo), 'add', '--', *sorted(DOCS)], check=True)
assert not git('ls-files', '-u')
changed = set(git('diff', '--cached', '--name-only', H).decode().splitlines())
assert changed == DOCS | {GATE}
assert not git('diff', '--name-only')
assert ROW in (a.repo / 'docs/HANDOFF.md').read_text(encoding='utf-8')
proof = {'status': 'EXACT_REVIEWED_CC65_CLOCK_ON_CURRENT_GRAPH_GATE', 'prior': H, 'incoming': I, 'Gate_sha256': hashlib.sha256(actual).hexdigest(), 'source_clock_AST_exact_cc65': True, 'other_Gate_nodes_held': held, 'all_other_source_tests_held': True, 'documentation_conflicts_both_complete_histories_preserved': True, 'P7_helper_custody_untouched': True, 'runtime_native_default_phase_accepted': False}
dest = O / 'SOURCE-PROOF.json'
raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
if dest.exists():
    assert json.loads(dest.read_bytes()) == proof
    raw = dest.read_bytes()
else:
    dest.write_bytes(raw)
print(json.dumps({'status': proof['status'], 'held_nodes': held, 'sha256': hashlib.sha256(raw).hexdigest()}))
