"""Explicit selected current checkpoint proof, run AFTER full checkpoint exists."""
from pathlib import Path
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
main = [
    'src/trader_domain/paper_config.py', 'src/trader_domain/risk_evaluate.py',
    'src/trader_domain/risk_verify.py', 'src/trader_domain/risk_replay.py',
    'src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py',
    'src/trader/risk/engine.py', 'src/trader/admin/ctl/virtual_account.py',
    'src/trader/admin/ctl/market_source.py', 'tests/unit/risk/test_paper_fee_model.py',
    'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/risk/test_owned_account_source.py',
    'tests/unit/ctl/test_stage_a_wiring.py', 'tests/unit/risk/test_r10_replay_context.py',
    'tests/unit/ctl/test_native_risk_config_source.py', 'docs/HANDOFF.md',
]
paths = [ROOT / p for p in main]
paths += [HERE / p for p in [
    'actual-adoption-v2.json', 'actual-statics-v2/receipt.json',
    'independent-source-review-01a15df5-v2.json',
    'focused-before.json', 'focused-root-red-audit-run0001.json',
    'independent-focused-review-01a15df5-run0001-RED.json',
    'fullgate-before.json', 'full-gate-root-audit-run0002.json',
    'independent-fullgate-review-01a15df5-run0002.json',
    'live-timing-observation-01a15df5.json',
    'full-green-checkpoint-next-claim-receipt.json',
]]
paths += [ROOT / '.cache/linux-gate/R11-STAGE-A-CONFIG' / run / p
          for run, names in [('run-0001', ['summary.json', 'pytest-B.log']),
                             ('run-0002', ['summary.json', 'tools.log', 'pytest-A.log',
                                           'pytest-B.log', 'failures.json', 'observed-ledger.json'])]
          for p in names]
paths += [BASE / 'minimum-feasibility-v1' / p for p in [
    'root-before-next-claim.json', 'source-freeze-v1.json',
    'independent-source-test-review-01a15df5-v1-v3.json',
    'ordinary-false-branch-normalization-v2.json',
    'test-candidates-v3/tests/unit/risk/test_engine_feasibility.py',
    'test-static-v3/test-candidate-review-01a15df5-v3.json',
]]
assert len(paths) == len(set(paths))
rows = []
for p in paths:
    assert p.is_file(), str(p)
    rel = p.relative_to(ROOT).as_posix()
    state = rel.startswith('.cache/')
    rows.append({'localPath': str(p), 'referenceKind': 'sync-state' if state else 'main',
                 'gitPath': 'cache/' + rel.removeprefix('.cache/') if state else rel})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md', 'project_ai-trader-desktop.md']:
    rows.append({'localPath': str(memory / name), 'referenceKind': 'sync-state',
                 'gitPath': 'claude-memory/' + name})
assert len(rows) <= 64
out = HERE / 'full-publication-input-v1.json'
assert not out.exists()
out.write_text(json.dumps(rows, indent=2) + '\n')
print(len(rows))
