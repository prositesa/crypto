"""Exact returned four-test cohort ordinary merge, with every product byte held."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
H = '59016bd750c82c31467cf7a4bf73207fda908a67'
I = '55079254adf2770f69f6fd17e9ca730fb053c998'
FILES = {'tests/hardening/h3/test_write_paths.py', 'tests/unit/binance_market/test_market_client.py', 'tests/unit/binance_read/test_scope_law.py', 'tests/unit/risk/test_paper_guard_source.py'}
DOCS = {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
ROW = '- **P6-COHERENT-FIXTURE4-ORDINARY-JOIN-20261124:** Root ordinarily joins returned clean55079254/source9bd9+f3b onto590; EXACTfour released test files, all other product/tests bytes held. Collection4 full officialB71PASS2.20s/A[] eeb17/CLEAN/ownedfreeze removed reused; fixture3 full B467PASS/1H3nonconstructor-referenceRED b873 reused without replay or upgrade. All112 H3 assertion ASTs/zeroegress/allverbs/market globals/negativecontrols/retained98riskassertions/38otherbodies held by actual owner guards. P5current19metadata/public Gitinputs remain identical; no source/schema/financial/Kernel/Gate changes. Source16 default watch OPEN3 active, Graphae09 and current e367/Clock profile not yet joined; wholepreGate/B/A/native/PAPER/restart/finaltrain/release/deploy remain OPEN. Oldhelper72f not current finiteconsumer; no knowinglybad fullqualification here.'

parser = argparse.ArgumentParser()
parser.add_argument('--repo', type=Path, required=True)
parser.add_argument('--head', required=True)
parser.add_argument('--prepare', action='store_true')
args = parser.parse_args()
def git(*values):
    return subprocess.check_output(['git', '-C', str(args.repo), *values])
assert args.head == H and git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == I
assert git('merge-base', H, I).decode().strip() == H
assert not git('ls-files', '-u')
changed = set(git('diff', '--cached', '--name-only', H).decode().splitlines())
assert changed == FILES | DOCS
assert set(git('diff', '--name-only').decode().splitlines()) <= DOCS
pins = {}
for name in FILES:
    raw = git('show', I + ':' + name)
    assert (args.repo / name).read_bytes() == git('show', ':' + name) == raw
    pins[name] = hashlib.sha256(raw).hexdigest()
assert not git('diff', '--cached', H, '--', 'src', 'scripts', 'deploy')
for relative, expected in [
    ('.cache/integration/p6-fixture3-reconciliation-01a20b61/collection4/SOURCE-DELIVERY.json', '77d7c6535cde7e706cb90f351279a3e75242c6706f31eb41dd7c5ddc98ef5c6f'),
    ('.cache/integration/p6-fixture3-reconciliation-01a20b61/collection4/SOURCE_GUARD.json', '6df0f79a18ed1fa07e9c4a006a6e1655ea6e68c8f8d71b83093f7c0968ac5bba'),
]:
    assert hashlib.sha256((C / relative).read_bytes()).hexdigest() == expected
p = args.repo / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
if args.prepare:
    assert ROW not in text
    split = text.index('\n') + 1
    p.write_text(text[:split] + '\n' + ROW + '\n' + text[split:], encoding='utf-8', newline='')
else:
    assert ROW in text
proof = {'status': 'EXACT_RETURNED_FIXTURE4_ORDINARY_MERGE_SOURCE_PROVEN', 'prior': H, 'incoming': I, 'files': pins, 'all_other_product_and_test_bytes_held': True, 'source_or_financial_edits': False, 'qualification_replayed': False, 'known_H3_RED_remains': True, 'whole_phase_native_release_deploy_accepted': False}
out = C / '.cache/integration/p6-phase-join-01a20b61/coherent-fixture4-join-v1'
out.mkdir(parents=True, exist_ok=True)
raw = (json.dumps(proof, indent=2) + '\n').encode()
dest = out / 'SOURCE-PROOF.json'
if dest.exists():
    # Preserve the first proof bytes; mapping iteration order is not a source input.
    assert json.loads(dest.read_bytes()) == proof
    raw = dest.read_bytes()
else:
    dest.write_bytes(raw)
print(json.dumps({'status': proof['status'], 'sha256': hashlib.sha256(raw).hexdigest()}))
