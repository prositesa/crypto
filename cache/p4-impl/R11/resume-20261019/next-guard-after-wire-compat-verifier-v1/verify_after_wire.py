"""Compare actual upgraded wire modules with the preserved original bytes and IDs.

Run only after root approval and the focused runs finish. Collection never runs
pytest test functions. This writes only fresh cache evidence, never a baseline.
"""

import argparse
import importlib
import json
import sys
import traceback
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import get_args, get_type_hints


def digest(raw):
    return sha256(raw).hexdigest()


def exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def snapshot(root, files):
    result = {}
    for name in files:
        raw = (root / name).read_bytes()
        result[name] = {"bytes": len(raw), "sha256": digest(raw)}
    return result


def module_origins(root, files):
    result = {}
    for name, module in tuple(sys.modules.items()):
        if not name.startswith(("trader_domain.", "trader_safebox.", "tests.safebox.")):
            continue
        source = getattr(module, "__file__", None)
        if source is None:
            continue
        path = Path(source).resolve(strict=True)
        relative = path.relative_to(root).as_posix()
        assert digest(path.read_bytes()) == files[relative]["sha256"]
        result[name] = {"path": str(path), "sha256": digest(path.read_bytes())}
    return result


class Collection:
    def __init__(self, root, selectors):
        self.root, self.selectors = root, selectors
        self.nodeids, self.executed = [], []
        self.origins, self.context = {}, None

    def pytest_collection_finish(self, session):
        config = session.config
        self.context = {
            "collectonly": config.option.collectonly,
            "arguments": list(config.args),
            "root": str(config.rootpath.resolve()),
            "ini": str(config.inipath.resolve()),
            "importmode": config.getoption("importmode"),
        }
        self.nodeids = [item.nodeid for item in session.items]
        for item in session.items:
            source = Path(item.module.__file__).resolve(strict=True)
            self.origins[source.relative_to(self.root).as_posix()] = {
                "path": str(source),
                "sha256": digest(source.read_bytes()),
            }

    def pytest_runtest_logreport(self, report):
        self.executed.append({"nodeid": report.nodeid, "when": report.when})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--freeze", required=True)
    parser.add_argument("--freeze-sha256", required=True)
    args = parser.parse_args()
    inputs_path, freeze_path = Path(args.inputs).resolve(), Path(args.freeze).resolve()
    inputs_raw, freeze_raw = inputs_path.read_bytes(), freeze_path.read_bytes()
    assert digest(inputs_raw) == args.inputs_sha256
    assert digest(freeze_raw) == args.freeze_sha256
    inputs, freeze = json.loads(inputs_raw), json.loads(freeze_raw)
    root = Path(inputs["root"]).resolve(strict=True)
    assert root == Path.cwd().resolve()
    helper = Path(__file__).resolve(strict=True)
    assert helper == root / inputs["helper"]["path"]
    assert digest(helper.read_bytes()) == inputs["helper"]["sha256"]
    assert freeze["count"] == len(freeze["files"]) == 948
    for name in freeze["files"]:
        assert (root / name).resolve(strict=True).is_relative_to(root)
    baseline_paths = [inputs["baselineReceipt"], inputs["legacyIDs"], inputs["goldenIndex"]]
    baseline_paths.extend(inputs["goldens"])
    baseline_paths.extend(inputs["additionalPreservedBaselineFiles"])
    baseline_before = {}
    for row in baseline_paths:
        path = root / row["path"]
        assert path.resolve(strict=True).is_relative_to(root)
        raw = path.read_bytes()
        assert digest(raw) == row["sha256"]
        baseline_before[row["path"]] = raw
    baseline = json.loads(baseline_before[inputs["baselineReceipt"]["path"]])
    old_ids = json.loads(baseline_before[inputs["legacyIDs"]["path"]])
    golden_index = json.loads(baseline_before[inputs["goldenIndex"]["path"]])
    assert len(old_ids) == len(set(old_ids)) == baseline["collected"] == 200
    assert len(golden_index) == len(baseline["goldens"]) == len(inputs["goldens"]) == 28
    assert golden_index == baseline["goldens"]
    assert baseline["collectedIDs_sha256"] == inputs["legacyIDs"]["sha256"]
    assert baseline["goldenIndex_sha256"] == inputs["goldenIndex"]["sha256"]
    assert baseline["legacyRuleAbsent"] and baseline["actual945BeforeAfterExact"]
    assert not baseline["candidateModulesImported"] and not baseline["runtimeTestsRun"]
    for row, original in zip(inputs["goldens"], golden_index, strict=True):
        assert (root / row["path"]).resolve() == Path(original["path"]).resolve()
        assert row["sha256"] == original["sha256"]

    output_parent = root / inputs["outputParent"]
    assert output_parent.resolve().is_relative_to(root / ".cache")
    output_parent.mkdir(parents=True, exist_ok=True)
    output = output_parent / datetime.now(UTC).strftime("run-%Y%m%dT%H%M%S%fZ")
    output.mkdir()
    before = snapshot(root, freeze["files"])
    receipt = {
        "schema": "actual-after-wire-compatibility-v1",
        "wireCompatibilityAccepted": False,
        "wholeR11Accepted": False,
        "entryReady": False,
        "helperSha256": inputs["helper"]["sha256"],
        "inputsSha256": args.inputs_sha256,
        "freezeSha256": args.freeze_sha256,
        "freezeHead": freeze["head"],
        "sourceCount": 948,
        "legacyReceiptSha256": inputs["baselineReceipt"]["sha256"],
        "legacyIDsSha256": inputs["legacyIDs"]["sha256"],
        "collectionExit": None,
        "pytestRuntimeReports": [],
        "applicationRuntimeStarted": False,
        "candidateModulesImported": None,
        "actual948BeforeAfterExact": False,
        "originalBaselineFilesUnchanged": False,
        "inputsFreezeAndHelperUnchanged": False,
    }
    stdout, stderr = StringIO(), StringIO()
    collector = Collection(root, inputs["selectors"])
    failure = None
    try:
        assert before == freeze["files"]
        sys.dont_write_bytecode = True
        sys.path[:0] = [str(root), str(root / "src")]
        wire = importlib.import_module("trader_safebox.wire")
        mirror = importlib.import_module("trader_domain.guard_wire")
        samples = importlib.import_module("tests.safebox.samples")
        pytest = importlib.import_module("pytest")
        origins = module_origins(root, freeze["files"])
        for name in ("trader_safebox.wire", "trader_domain.guard_wire", "tests.safebox.samples"):
            assert origins[name]["path"] == str((root / inputs["requiredOrigins"][name]).resolve())
        legacy_samples = tuple(samples.every_sample())
        rows = []
        for index, golden in enumerate(inputs["goldens"]):
            sample = legacy_samples[index]
            assert type(sample).__name__ == golden["record"]
            original = baseline_before[golden["path"]]
            encoded = wire.encode(sample)
            assert encoded == original
            wire_copy = wire.decode(type(sample), original)
            kinds = [kind for kind in mirror.RECORD_TYPES if kind.__name__ == golden["record"]]
            assert len(kinds) == 1 and kinds[0] is not type(sample)
            mirror_copy = mirror.decode(kinds[0], original)
            assert type(wire_copy) is type(sample) and type(mirror_copy) is kinds[0]
            assert wire.encode(wire_copy) == mirror.encode(mirror_copy) == original
            if golden["record"] == "CeilingView":
                assert type(sample.band_tol_bps) is type(wire_copy.band_tol_bps) is Decimal
                assert type(mirror_copy.band_tol_bps) is Decimal
            rows.append(
                {
                    "index": index,
                    "record": golden["record"],
                    "sha256": digest(encoded),
                    "bytes": len(encoded),
                    "exact": True,
                }
            )
        assert type(samples.ceiling_view().band_tol_bps) is Decimal
        assert wire.BandToleranceRule is not mirror.BandToleranceRule
        for module in (wire, mirror):
            arms = get_args(get_type_hints(module.CeilingView)["band_tol_bps"])
            assert len(arms) == 2 and set(arms) == {Decimal, module.BandToleranceRule}
        rule = wire.BandToleranceRule(min_bps=Decimal(5), min_ticks=2)
        assert type(rule.min_bps) is Decimal and type(rule.min_ticks) is int
        standalone = wire.encode(rule)
        assert mirror.encode(mirror.decode(mirror.BandToleranceRule, standalone)) == standalone
        modern = wire.encode(replace(samples.ceiling_view(), band_tol_bps=rule))
        assert modern != baseline_before[inputs["goldens"][0]["path"]]
        modern_wire = wire.decode(wire.CeilingView, modern)
        modern_mirror = mirror.decode(mirror.CeilingView, modern)
        assert type(modern_wire.band_tol_bps) is wire.BandToleranceRule
        assert type(modern_mirror.band_tol_bps) is mirror.BandToleranceRule
        assert wire.encode(modern_wire) == mirror.encode(modern_mirror) == modern
        assert json.loads(modern)["band_tol_bps"] == {"min_bps": "5", "min_ticks": 2}
        exclusive(output / "new-rule-record.json", standalone)
        exclusive(output / "new-rule-ceiling.json", modern)
        receipt["legacyGoldens"] = rows
        receipt["newRule"] = {
            "distinctMirrorTypes": True,
            "legacyDecimalBranchPreserved": True,
            "recordSha256": digest(standalone),
            "ceilingSha256": digest(modern),
        }

        command = [
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "-c",
            str(root / "pyproject.toml"),
            "--rootdir=" + str(root),
            *inputs["selectors"],
        ]
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = int(pytest.main(list(command), plugins=[collector]))
        receipt["collectionExit"] = status
        receipt["collectionCommand"] = command
        assert status == 0 and collector.context["collectonly"] is True
        assert collector.context["arguments"] == inputs["selectors"]
        assert collector.context["root"] == str(root)
        assert collector.context["ini"] == str(root / "pyproject.toml")
        assert collector.context["importmode"] == "importlib" and not collector.executed
        ids = collector.nodeids
        assert ids and len(ids) == len(set(ids))
        old_set = set(old_ids)
        assert [node for node in ids if node in old_set] == old_ids
        origins = module_origins(root, freeze["files"])
        for name, relative in inputs["requiredOrigins"].items():
            assert origins[name]["path"] == str((root / relative).resolve())
            assert origins[name]["sha256"] == freeze["files"][relative]["sha256"]
        assert set(collector.origins) == set(inputs["selectors"])
        for relative, origin in collector.origins.items():
            assert origin["sha256"] == freeze["files"][relative]["sha256"]
        ids_raw = (json.dumps(ids, indent=2) + "\n").encode()
        exclusive(output / "collected-nodeids.json", ids_raw)
        receipt.update(
            {
                "collected": len(ids),
                "collectedIDsSha256": digest(ids_raw),
                "legacyIDsPreservedInOrder": 200,
                "allCollectedIDsUnique": True,
                "newIDs": [node for node in ids if node not in old_set],
                "candidateModulesImported": False,
                "productionModuleOrigins": origins,
                "testOrigins": collector.origins,
                "collectionContext": collector.context,
            }
        )
    except BaseException:
        failure = traceback.format_exc()
    finally:
        receipt["pytestRuntimeReports"] = collector.executed
        exclusive(output / "collection.stdout", stdout.getvalue().encode())
        exclusive(output / "collection.stderr", stderr.getvalue().encode())
        try:
            after = snapshot(root, freeze["files"])
            source_exact = before == after == freeze["files"]
            baseline_exact = all(
                (root / name).read_bytes() == raw for name, raw in baseline_before.items()
            )
            input_exact = (
                inputs_path.read_bytes() == inputs_raw and freeze_path.read_bytes() == freeze_raw
            )
            helper_exact = digest(helper.read_bytes()) == inputs["helper"]["sha256"]
            receipt.update(
                {
                    "actual948BeforeAfterExact": source_exact,
                    "originalBaselineFilesUnchanged": baseline_exact,
                    "inputsFreezeAndHelperUnchanged": input_exact and helper_exact,
                }
            )
            assert source_exact and baseline_exact and input_exact and helper_exact
        except BaseException:
            failure = (failure or "") + traceback.format_exc()
        receipt["status"] = "PASS" if failure is None else "RED"
        receipt["wireCompatibilityAccepted"] = failure is None
        if failure is not None:
            exclusive(output / "failure.txt", failure.encode())
        receipt_raw = (json.dumps(receipt, indent=2) + "\n").encode()
        exclusive(output / "receipt.json", receipt_raw)
        print(
            json.dumps(
                {
                    "status": receipt["status"],
                    "receipt": str(output / "receipt.json"),
                    "sha256": digest(receipt_raw),
                    "collectionOnly": True,
                }
            )
        )
    return 0 if failure is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
