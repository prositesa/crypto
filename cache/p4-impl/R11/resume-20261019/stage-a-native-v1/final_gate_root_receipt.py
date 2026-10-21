"""Read-only acceptance of the completed gate, before any documentation mutation."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-STAGE-A/run-0001'
BASE = ROOT / '.cache/linux-gate/USER-RISK-DISSENT/run-0008'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()


freeze = read(HERE / 'whole-gate-BEFORE-launch-v1.json')
summary = read(RUN / 'summary.json')
observed = read(RUN / 'observed-ledger.json')
old_observed = read(BASE / 'observed-ledger.json')
assert summary['verdict'] == 'GREEN' and summary['findings'] == []
assert summary['head'] == freeze['head'] == git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main')
assert git('status', '--porcelain') == ''
assert sha(ROOT / 'scripts/linux_ledger.json') == summary['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
current = git('ls-files', '-z').split('\0')
current = {p for p in current if p}
assert current == set(freeze['pins']) and len(current) == 960
assert all(sha(ROOT / p) == digest for p, digest in freeze['pins'].items())
for key in ('pytest', 'mypy', 'skips'):
    assert observed[key] == old_observed[key], key
new_failures = read(RUN / 'failures.json')['failures']
old_failures = read(BASE / 'failures.json')['failures']
identity = lambda row: tuple(row[key] for key in ('id', 'kind', 'leg', 'fingerprint'))
assert sorted(map(identity, new_failures)) == sorted(map(identity, old_failures))
assert summary['counts']['pytest-A'] == summary['counts']['pytest-B']
counts = summary['counts']['pytest-A']
assert counts['passed'] > 23583 and counts['failed'] == 5 and counts['collect'] == 3 and counts['skipped'] == 115
raw_names = ('tools.log', 'pytest-A.log', 'pytest-B.log', 'summary.json', 'observed-ledger.json', 'failures.json')
scope = read(HERE / 'claimed-source-preimages.json')
receipt = {
    'schema': 'same-r11-stage-a-final-root-gate-receipt-v1',
    'utc': datetime.now(timezone.utc).isoformat(),
    'status': 'GREEN_WITH_EXACT_UNCHANGED_KNOWN_DEBT',
    'scope': 'Native Stage A acquisition, original coin map, per-instrument mapped derivation/capture; not entire R11 or ENTRY authority',
    'head': summary['head'], 'summary': summary,
    'rawSix': {name: sha(RUN / name) for name in raw_names},
    'beforeLaunchFreezeSha256': sha(HERE / 'whole-gate-BEFORE-launch-v1.json'),
    'all960TrackedFilesExactBeforeDocumentation': True,
    'source22Pins': {p: sha(ROOT / p) for p in scope},
    'ledgerUnchanged': True,
    'observedPytestMypySkipsExactAgainstPriorAcceptedGate': True,
    'failureIdentitiesAndFingerprintsExactAgainstPriorAcceptedGate': True,
    'knownDebtPerLeg': {'failed': 5, 'collect': 3, 'skipped': 115},
    'nativeFinal26': 'Final source is unchanged and included in both unfiltered full-suite legs; no native failure, collection error, or skip. Passed-node identities are inferred from that complete coverage, not invented individual raw events.',
    'snapshotBoundary': 'All 960 tracked files verified. Existing gate may copy ignored local settings; no claim or content inspection for that extra file.',
}
with (HERE / 'final-gate-root-receipt-v1.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(receipt, stream, indent=2)
    stream.write('\n')
print(json.dumps({'status': receipt['status'], 'countsPerLeg': counts, 'all960Exact': True, 'receiptSha256': sha(HERE / 'final-gate-root-receipt-v1.json')}))
