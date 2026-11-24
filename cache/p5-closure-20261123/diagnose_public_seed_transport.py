"""Read-only Linux smoke of the exact prepared inventory/seed transport pair."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
SOURCE = Path(__file__).resolve().parents[2] / '.cache/market-data-recorder-20261124'
LABEL = 'DIAG-PUBLIC-SEED-TRANSPORT-db4'
HEAD = 'db4d48172adea5fafade6759c9444dd6ffac853c'
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
OUTPUT = CANON / '.cache/integration/diagnostics' / LABEL
AREA = CANON / '.cache/integration/public-market-20261124'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(CANON), *args], check=True,
                          capture_output=True, text=True, timeout=60).stdout.strip()


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, CANON / '_wf/claude-85437152' / (name + '.py'))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if FROZEN.exists() or OUTPUT.exists():
        raise RuntimeError('Fresh owned worktree and output directory required')
    assert subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], check=True,
                          capture_output=True, text=True).stdout.strip() == HEAD
    sys.path.insert(0, str(CANON / '_wf/claude-85437152'))
    receipt = load('run_with_receipt')
    qualify = load('qualify')
    OUTPUT.mkdir(parents=True)
    PARENT.mkdir(parents=True, exist_ok=True)
    git('worktree', 'add', '--detach', str(FROZEN), HEAD)
    before = receipt.ident(FROZEN)
    inputs = FROZEN / '.cache/seed-transport-inputs'
    inputs.mkdir(parents=True)
    pairs = [
        (AREA / 'pinned-market-symbols.json', inputs / 'inventory.json'),
        (AREA / 'DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json', inputs / 'plan.json'),
    ]
    digests = []
    for original, copied in pairs:
        shutil.copyfile(original, copied)
        assert sha(original) == sha(copied)
        digests.append({'source': str(original), 'copy': str(copied), 'sha256': sha(copied)})
    assert digests[0]['sha256'] == '2f1619213f68929562259cf6fda644d6844b9cea289bf75f596a72e30d219120'
    physical = sha(FROZEN / 'deploy/router/market-symbols.json')
    proof = {'head': HEAD, 'inputs': digests, 'fresh_frozen_inventory_sha256': physical,
             'grade': 'DIAGNOSTIC_NOT_QUALIFYING', 'provider_requests': 0, 'router_writes': False}
    receipt.write_json(OUTPUT / 'transport.json', proof)
    code, record = receipt.run_receipted(FROZEN, LABEL, [
        'run', '--label', LABEL, '--', 'python', '-I',
        '/work/scripts/public_market_history.py', 'check-plan',
        '--inventory', '/src/.cache/seed-transport-inputs/inventory.json',
        '--initial-plan', '/src/.cache/seed-transport-inputs/plan.json',
    ], diagnostic=True, expected=before)
    assert record['state'] == 'TERMINAL' and record['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    for item, (original, copied) in zip(digests, pairs, strict=True):
        assert sha(original) == sha(copied) == item['sha256']
    proof.update(exit=code, identity=record['identity'])
    receipt.write_json(OUTPUT / 'result.json', proof)
    archive, digest = qualify.archive_logs(OUTPUT, FROZEN, LABEL)
    qualify.cleanup(FROZEN, PARENT, SOURCE, before)
    proof.update(archive=str(archive), archive_sha256=digest, worktree_removed=True)
    receipt.write_json(OUTPUT / 'result.json', proof)
    print(json.dumps(proof), flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
