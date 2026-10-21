"""Read-only comparison to the actual claim commit; output is cache evidence."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/p4-impl/R11/resume-20261019/native-stage-a-mapped-kernel-v1"
sys.path.insert(0, str(ROOT))
revision = "75d065e4"
source_path = "src/trader_domain/risk_evaluate.py"
old_source = subprocess.run(
    ["git", "show", f"{revision}:{source_path}"], cwd=ROOT, check=True, capture_output=True
).stdout
old_path = OUT / "risk_evaluate.before.py"
old_path.write_bytes(old_source)
name = "trader_domain._stage_a_claim_previous"
spec = importlib.util.spec_from_file_location(name, old_path)
old = importlib.util.module_from_spec(spec)
sys.modules[name] = old
spec.loader.exec_module(old)

from tests.unit.risk.test_derive_mapped import _bars, references
from tests.unit.risk.test_stage_a import original
from tests.unit.risk.support import make_method
from tests.unit.risk.stats_support import CLOCK
from trader_domain.candles import Timeframe
from trader_domain import risk_evaluate as current
from trader_domain.risk_replay import _Derived

items = references.__wrapped__()
arguments = dict(
    decision_bars={item.key: _bars(item.key) for item in items},
    timeframe=Timeframe.H1,
    clock=CLOCK,
    method=make_method(),
)
before = old.derive_inputs(items, **arguments)
before_bytes = _Derived.of(before).model_dump_json().encode("ascii")
checks = []
for label, options in (
    ("keyword_absent", {}),
    ("explicit_none", {"instrument_references": None}),
    ("explicit_empty", {"instrument_references": {}}),
    ("identity_map", {"instrument_references": {item.key: item.key for item in items}}),
):
    after = current.derive_inputs(items, **arguments, **options)
    encoded = _Derived.of(after).model_dump_json().encode("ascii")
    checks.append(dict(label=label, completeStoredGraphExact=encoded == before_bytes,
                       derivedHashExact=after.derived_hash == before.derived_hash,
                       graphSha256=hashlib.sha256(encoded).hexdigest()))

fixture = original.__wrapped__()
fixture_old = old.derive_inputs(
    fixture.series, decision_bars=fixture.decision_bars, timeframe=Timeframe.H1,
    clock=fixture.bar_clock, method=fixture.case[5].method,
)
fixture_before = _Derived.of(fixture_old).model_dump_json().encode("ascii")
fixture_after = _Derived.of(fixture.case[4]).model_dump_json().encode("ascii")
checks.append(dict(label="original_approved_context_statistics",
                   completeStoredGraphExact=fixture_before == fixture_after,
                   derivedHashExact=fixture_old.derived_hash == fixture.case[4].derived_hash,
                   graphSha256=hashlib.sha256(fixture_after).hexdigest(),
                   contextHash=fixture.context.context_hash))
paths = (
    source_path, "src/trader/risk/stage_a.py",
    "tests/unit/risk/test_derive_mapped.py", "tests/unit/risk/test_stage_a.py",
)
result = dict(schema="native-stage-a-old-default-comparison-v1", claim=revision,
              actualOldSourceSha256=hashlib.sha256(old_source).hexdigest(),
              checks=checks,
              sourcePins={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths})
assert all(row["completeStoredGraphExact"] and row["derivedHashExact"] for row in checks)
result["allExact"] = True
(OUT / "old-default-comparison.json").write_text(
    json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
)
print(json.dumps(dict(allExact=True, checks=len(checks), sourcePins=result["sourcePins"])))
