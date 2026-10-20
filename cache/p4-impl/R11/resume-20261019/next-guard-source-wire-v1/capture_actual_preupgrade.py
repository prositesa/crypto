"""Actual pre-upgrade bytes/origins and collection only; never run test functions."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from io import StringIO
import importlib
import json
from pathlib import Path
import sys
from typing import get_type_hints
from decimal import Decimal

HERE = Path(__file__).resolve().parent
settings_raw = (HERE / "baseline-inputs.json").read_bytes()
settings = json.loads(settings_raw)
ROOT = Path(settings["root"])
sha = lambda raw: sha256(raw).hexdigest()
freeze_raw = Path(settings["claimFreeze"]).read_bytes()
assert sha(freeze_raw) == settings["claimFreeze_sha256"]
freeze = json.loads(freeze_raw)
expected = {name: value if isinstance(value, str) else value["sha256"] for name, value in freeze["files"].items()}
assert len(expected) == 945
actual_before = {name: (ROOT / name).read_bytes() for name in expected}
assert {name: sha(raw) for name, raw in actual_before.items()} == expected
for name, digest in settings["sourcePins"].items():
    assert sha(actual_before[name]) == digest
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from trader_safebox import wire
from trader_domain import guard_wire
from tests.safebox import samples
import pytest
assert get_type_hints(wire.CeilingView)["band_tol_bps"] is Decimal
assert get_type_hints(guard_wire.CeilingView)["band_tol_bps"] is Decimal
assert not hasattr(wire, "BandToleranceRule")
assert not hasattr(guard_wire, "BandToleranceRule")
golden_dir = HERE / "legacy-goldens"
golden_dir.mkdir()
goldens = []
for index, sample in enumerate(samples.every_sample()):
    raw = wire.encode(sample)
    mirror_type = next(kind for kind in guard_wire.RECORD_TYPES if kind.__name__ == type(sample).__name__)
    mirrored = guard_wire.decode(mirror_type, raw)
    assert guard_wire.encode(mirrored) == raw
    filename = f"{index:03d}-{type(sample).__name__}.json"
    (golden_dir / filename).write_bytes(raw)
    goldens.append({"index": index, "record": type(sample).__name__, "path": str(golden_dir / filename), "bytes": len(raw), "sha256": sha(raw)})
assert type(samples.ceiling_view().band_tol_bps) is Decimal
class Collection:
    def __init__(self):
        self.nodeids = []
        self.collection_only = False
        self.test_origins = {}
        self.executed_reports = []
    def pytest_collection_finish(self, session):
        self.collection_only = session.config.option.collectonly
        self.nodeids = [item.nodeid for item in session.items]
        for item in session.items:
            source = Path(item.module.__file__).resolve(strict=True)
            rel = source.relative_to(ROOT).as_posix()
            self.test_origins[rel] = {"path": str(source), "sha256": sha(source.read_bytes())}
    def pytest_runtest_logreport(self, report):
        self.executed_reports.append({"nodeid": report.nodeid, "when": report.when})
collector = Collection()
command = ["--collect-only", "-q", "-p", "no:cacheprovider", "-c", str(ROOT / "pyproject.toml"), "--rootdir=" + str(ROOT), *settings["selectors"]]
stdout, stderr = StringIO(), StringIO()
with redirect_stdout(stdout), redirect_stderr(stderr):
    status = pytest.main(command, plugins=[collector])
(HERE / "legacy-collection.stdout").write_text(stdout.getvalue(), encoding="utf-8", newline="\n")
(HERE / "legacy-collection.stderr").write_text(stderr.getvalue(), encoding="utf-8", newline="\n")
assert int(status) == 0
assert collector.collection_only is True and collector.nodeids
assert not collector.executed_reports
origins = {}
for name, module in tuple(sys.modules.items()):
    if not name.startswith(("trader_domain.", "trader_safebox.", "tests.safebox.")) or not getattr(module, "__file__", None):
        continue
    path = Path(module.__file__).resolve(strict=True)
    relative = path.relative_to(ROOT).as_posix()
    digest = sha(path.read_bytes())
    assert digest == expected[relative]
    origins[name] = {"path": str(path), "sha256": digest}
assert all((ROOT / name).read_bytes() == raw for name, raw in actual_before.items())
assert Path(settings["claimFreeze"]).read_bytes() == freeze_raw
ids_raw = (json.dumps(collector.nodeids, indent=2) + "\n").encode()
(HERE / "legacy-collected-nodeids.json").write_bytes(ids_raw)
golden_raw = (json.dumps(goldens, indent=2) + "\n").encode()
(HERE / "legacy-goldens.json").write_bytes(golden_raw)
receipt = {"schema": "actual-preupgrade-wire-goldens-and-collection-v1", "head": freeze["head"], "claimFreeze_sha256": sha(freeze_raw), "input_sha256": sha(settings_raw), "interpreter": sys.executable, "productionModuleOrigins": origins, "testOrigins": collector.test_origins, "legacyBandType": "exact original Decimal", "legacyRuleAbsent": True, "goldens": goldens, "goldenIndex_sha256": sha(golden_raw), "collected": len(collector.nodeids), "collectedIDs_sha256": sha(ids_raw), "collectionCommand": command, "collectionExit": int(status), "executedTestReports": [], "actual945BeforeAfterExact": True, "candidateModulesImported": False, "runtimeTestsRun": False}
receipt_raw = (json.dumps(receipt, indent=2) + "\n").encode()
(HERE / "actual-preupgrade-receipt.json").write_bytes(receipt_raw)
print(json.dumps({"receipt": str(HERE / "actual-preupgrade-receipt.json"), "sha256": sha(receipt_raw), "goldens": len(goldens), "collected": len(collector.nodeids), "testFunctionsExecuted": False, "actual945BeforeAfterExact": True}))
