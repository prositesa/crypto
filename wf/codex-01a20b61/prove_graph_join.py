"""Exact returned Graph input merge; no runtime/native/default acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
H = '279af27d55e70782c3ba79927fa24767ea47dc42'
I = '35f2ff18e7b78df7947fff97a983fa93a56c2ca4'
DOCS = {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-6/report.md'}
ROW = '- **P6-COHERENT-GRAPH8-ORDINARY-JOIN-20261124:** Root ordinarymerge returned35f2/sourceae09 onto279 fixture4carrier; exact8 Graph inputs from actual bounded source reviewbe0, every other source/test byte held, source_clock still priorRoot590 unchanged. Preserve all prior reviews/13+6+6 Linux and genuine helper-load mutant evidence without replay or wholecase upgrade. Builder intentionally refuses missing Source17 helper before effects until actual finalcohort; no native/currentclosure/profile/default acceptance. Source17 watch7012 static14/32Linux and same integrated review active, currentcc65 Clockprofile pending contextualunion; P7 hostreader repair ownshelper2 with newsourceC0/tool/qual/freshcensus/ACK required. Oldhelper72f stale for currentfiniteconsumer; no fullknownbadqualification. All11phaseexits/17obligations/P5PAPER/restart/finaltrain/release/deploy OPEN.'
parser = argparse.ArgumentParser()
parser.add_argument('--repo', type=Path, required=True)
parser.add_argument('--head', required=True)
parser.add_argument('--prepare', action='store_true')
a = parser.parse_args()
def git(*args):
    return subprocess.check_output(['git', '-C', str(a.repo), *args])
assert a.head == H and git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == I
assert not git('ls-files', '-u')
review_raw = (C / '.cache/integration/p6-trade-portal-native-01a20b61/v1/independent-review-ae09.json').read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == 'be0dfb5d04508afccf28007cd7ba218582840d64935622b94055ac06e1800520'
review = json.loads(review_raw)
assert review['status'] == 'BOUNDED_SOURCE_DELTA_CLOSED0_NOT_FINAL_CASE' and review['open_findings'] == []
pins = review['actual_cohort_source_sha256']
assert len(pins) == 8
changed = set(git('diff', '--cached', '--name-only', H).decode().splitlines())
assert set(pins) <= changed <= set(pins) | DOCS
assert set(git('diff', '--name-only').decode().splitlines()) <= DOCS
for path, pin in pins.items():
    raw = git('show', I + ':' + path)
    assert hashlib.sha256(raw).hexdigest() == pin
    assert (a.repo / path).read_bytes() == git('show', ':' + path) == raw
assert not git('diff', '--cached', H, '--', 'src', 'deploy')
handoff = a.repo / 'docs/HANDOFF.md'
t = handoff.read_text(encoding='utf-8')
if a.prepare:
    assert ROW not in t
    split = t.index('\n') + 1
    handoff.write_text(t[:split] + '\n' + ROW + '\n' + t[split:], encoding='utf-8', newline='')
else:
    assert ROW in t
proof = {'status': 'EXACT_RETURNED_GRAPH8_INPUT_ORDINARY_MERGE', 'prior': H, 'incoming': I, 'files': pins, 'other_source_tests_held': True, 'source_clock_current_Root_unchanged': True, 'bounded_review_only': True, 'cohort_closure_native_default_phase_accepted': False, 'runtime_replayed': False}
out = C / '.cache/integration/p6-phase-join-01a20b61/coherent-graph8-join-v1'
out.mkdir(parents=True, exist_ok=True)
p = out / 'SOURCE-PROOF.json'
raw = (json.dumps(proof, indent=2, sort_keys=True) + '\n').encode()
if p.exists():
    assert json.loads(p.read_bytes()) == proof
    raw = p.read_bytes()
else:
    p.write_bytes(raw)
print(json.dumps({'status': proof['status'], 'sha256': hashlib.sha256(raw).hexdigest()}))
