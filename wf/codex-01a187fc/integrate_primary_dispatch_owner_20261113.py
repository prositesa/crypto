from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/dispatch-owner-repair-faec-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
def sha(data):
    return hashlib.sha256(data).hexdigest()
base = git('rev-parse', 'HEAD').decode().strip()
assert base == 'faec6a0acd6ee5d44d6886da6493c353b6243a1e'
assert not git('diff', '--name-only', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
assert not git('diff', '--cached', '--name-only')
prep = json.loads((E / 'FORMATTED_PREPARATION.json').read_text(encoding='utf-8'))
review = E / 'INDEPENDENT_SOURCE_REVIEW.json'
assert sha(review.read_bytes()) == 'd3602197f33aff1d1ea04a43f2c85247bfbe987f817394e2c2a716644edb7baf'
assert json.loads(review.read_text(encoding='utf-8'))['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
patch = E / 'candidate-formatted.patch'
assert sha(patch.read_bytes()) == '72e027f145d1c8142883d9d9b7eef9727bced8a7d103703c33efcd018e608018'
for name, values in prep['paths'].items():
    assert sha((W / name).read_bytes()) == values['before'], name
git('apply', '--check', str(patch))
git('apply', str(patch))
for name, values in prep['paths'].items():
    assert sha((W / name).read_bytes()) == values['after'], name
paths = [W / 'docs/HANDOFF.md', W / 'AGENTS.md', W / 'docs/spec/mistakes-ledger.md']
raw = {p: p.read_bytes() for p in paths}
txt = {p: raw[p].decode('utf-8').replace('\r\n', '\n') for p in paths}
h, a, l = paths
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'ANSWER {stamp} TO ROOT: Actual H3 ownership source repair applied to SAME PRIMARYfaec: all economic/protection VenueWrites pass through original execution.dispatch._write, held byte/AST exact, with original task/token/request/deadline and protection declaration checks. Defining witness now closes three original functions before consumer import; two cold function/Code substitution cases added. Source patch72e027f1, independent reviewd3602197 CLOSED0_SOURCE_ONLY, static Ruff/format/Mypy4 PASS. Initial Source import-sort refusal retained and corrected without semantic change. Current runtime/H3 acceptance UNRUN; original H3/H5 failures retained, no grant/scanner or deadline relaxation. This is original P5 AMENDMENT5 ownership, not a new write capability.'
anchor = '## Now (current entries only)\n'
assert txt[h].count(anchor) == 1
txt[h] = txt[h].replace(anchor, anchor + '\n' + note + '\n', 1)
prefix = '| Phase 5 full closure |'
row = next(x for x in txt[h].splitlines() if x.startswith(prefix))
txt[h] = txt[h].replace(row, '| Phase 5 full closure | Root01a187fc / win-naji | OPEN. Reviewed retirement/S0b/history/import/dispatch ownership source integrated; static4 PASS, runtime of latest changes UNRUN. Original native5/39/20 reused. Original H3/H5 failures remain explicit. | Failed/new/affected source-coherent checks and actual R6 completion/QUERY/preS9/default/additions; full gates/review/merges/deploy/acceptance. |', 1)
marker = '## 5. Before you stop (or when a usage limit is near)'
assert txt[a].count(marker) == 1
rule = '- Preserve the effective phase owner of every real exchange/PAPER write: route VenueWrites through the original execution dispatcher, retaining the same issued token/request/task/deadline and producer custody. A new service path is not a reason to widen scope grants or suppress the scope scanner. When a captured dispatcher role is added, qualify replacement before consumer import as well as its genuine write path.'
assert rule not in txt[a]
txt[a] = txt[a].replace(marker, rule + '\n\n' + marker, 1)
sep = '|---|---|---|---|---|---|---|'
assert sep in txt[l]
record = '| 2026-11-12 | Root successor / original PRIMARY producer | Source directly invoked submit_order and set_leverage outside the P5 dispatch owner | Original H3 A/B scope failures on1b8 | Integration retained direct VenueWrites rather than the plan-owned original dispatcher | Route economic and protection writes through pinned original dispatcher, preserve all custody/deadlines; static4 and independent source review pass, runtime pending | dispatch-owner-repair-faec-v1 patch72e027f1/reviewd3602197 |'
txt[l] = txt[l].replace(sep, sep + '\n' + record, 1)
for p in paths:
    assert p.read_bytes() == raw[p]
    p.write_bytes(txt[p].encode('utf-8'))
names = list(prep['paths']) + ['docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md']
git('diff', '--check', '--', *names)
git('add', '--', *names)
assert set(git('diff', '--cached', '--name-only').decode().splitlines()) == set(names)
git('commit', '-m', 'Route native PAPER writes through original execution dispatcher')
head = git('rev-parse', 'HEAD').decode().strip()
git('push', 'origin', 'claude/p5-primary-receiver')
assert git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0] == head
proof = {'utc': stamp, 'base': base, 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'source': {n: sha((W/n).read_bytes()) for n in prep['paths']}, 'review': sha(review.read_bytes()), 'runtime': 'UNRUN', 'full_phase': 'OPEN'}
(E / 'ACTUAL_SOURCE_COMMIT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
