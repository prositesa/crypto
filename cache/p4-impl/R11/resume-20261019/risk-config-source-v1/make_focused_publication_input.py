"""Explicit checkpoint paths only; no traversal or credentials."""
from pathlib import Path
import json
r=Path('C:/Users/NSDAA/CRYPTO');h=Path(__file__).resolve().parent;b=h.parent
codes=['src/trader_domain/paper_config.py','src/trader_domain/risk_evaluate.py','src/trader_domain/risk_verify.py','src/trader_domain/risk_replay.py','src/trader/risk/paper_config.py','src/trader/risk/memory_store.py','src/trader/admin/ctl/virtual_account.py','tests/unit/risk/test_paper_fee_model.py','tests/unit/ctl/test_paper_fee_wiring.py','tests/unit/risk/test_owned_account_source.py','tests/unit/ctl/test_stage_a_wiring.py','tests/unit/risk/test_r10_replay_context.py','tests/unit/ctl/test_native_risk_config_source.py','docs/HANDOFF.md']
paths=[r/p for p in codes]
paths.extend(h/p for p in ['actual-adoption-v3.json','actual-statics-v3/receipt.json','actual-statics-v3/ruff.stdout','actual-statics-v3/ruff.stderr','actual-statics-v3/format.stdout','actual-statics-v3/format.stderr','actual-statics-v3/mypy.stdout','actual-statics-v3/mypy.stderr','focused-before.json','focused-root-audit-run0005.json','independent-focused-review-01a15df5-run0005.json','independent-source-review-01a15df5-v3.json','focused-checkpoint-receipt.json'])
paths.extend(b/'fee-model-v1'/p for p in ['full-gate-root-red-audit-run0004.json','independent-fullgate-review-01a15df5-run0004-RED.json','fullgate-before.json'])
paths.extend(r/'.cache/linux-gate/R11-MODEL-FEES/run-0004'/p for p in ['summary.json','tools.log','pytest-A.log','pytest-B.log','failures.json','observed-ledger.json'])
paths.extend(r/'.cache/linux-gate/R11-MODEL-FEES/run-0005'/p for p in ['summary.json','pytest-B.log'])
rows=[]
for p in paths:
    assert p.is_file(),str(p)
    rel=p.relative_to(r).as_posix();kind='sync-state' if rel.startswith('.cache/') else 'main'
    rows.append({'localPath':str(p),'referenceKind':kind,'gitPath':'cache/'+rel.removeprefix('.cache/') if kind=='sync-state' else rel})
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md','project_ai-trader-desktop.md']:
    rows.append({'localPath':str(m/name),'referenceKind':'sync-state','gitPath':'claude-memory/'+name})
p=h/'focused-publication-input-v1.json'; assert not p.exists();p.write_text(json.dumps(rows,indent=2)+'\n');print(len(rows))
