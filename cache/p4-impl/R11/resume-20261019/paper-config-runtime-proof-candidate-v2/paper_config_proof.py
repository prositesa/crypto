"""Supplementary finite proof only; loaded by root's real pytest commands."""

import base64
from collections import Counter
import hashlib
import importlib
import json
from pathlib import Path
import platform
import sys
import xml.etree.ElementTree as ET

import pytest

MARKER = "PAPER-CONFIG-PROOF "
STATE = {}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _inventory(root, expected):
    result = {}
    for name in sorted(expected):
        relative = Path(name)
        if relative.is_absolute() or any(part in {".", ".."} for part in relative.parts):
            raise ValueError("canonical names must be relative nontraversing paths")
        path = root / relative
        if not path.is_file() or path.is_symlink() or path.is_junction():
            raise ValueError("missing or nonregular canonical file: " + name)
        if path.resolve(strict=True) != path.absolute():
            raise ValueError("aliased canonical file: " + name)
        result[name] = _sha(path.read_bytes())
    if result != expected:
        raise ValueError("complete canonical945 bytes differ")
    return result


def _origin(module, relative, runtime, expected):
    origin = Path(module.__file__).resolve(strict=True)
    if origin != runtime / relative:
        raise ValueError("unexpected imported origin: " + module.__name__)
    digest = _sha(origin.read_bytes())
    if digest != expected[relative]:
        raise ValueError("unexpected imported bytes: " + module.__name__)
    return {"path": str(origin), "sha256": digest}


def pytest_addoption(parser):
    parser.addoption("--paper-config-proof-inputs", required=False)
    parser.addoption("--paper-config-proof-inputs-sha", required=False)


def pytest_configure(config):
    name = config.getoption("paper_config_proof_inputs")
    digest = config.getoption("paper_config_proof_inputs_sha")
    if not name or not digest:
        raise pytest.UsageError("explicit pinned paper configuration proof inputs required")
    input_path = Path(name).resolve(strict=True)
    raw = input_path.read_bytes()
    if _sha(raw) != digest:
        raise pytest.UsageError("paper configuration proof inputs SHA differs")
    inputs = json.loads(raw)
    expected = inputs["canonical"]
    if len(expected) != 945 or not all(
        type(name) is str
        and type(value) is str
        and len(value) == 64
        and all(letter in "0123456789abcdef" for letter in value)
        for name, value in expected.items()
    ):
        raise pytest.UsageError("complete canonical945 map required")
    if _sha(Path(__file__).read_bytes()) != inputs["plugin_sha256"]:
        raise pytest.UsageError("proof plugin SHA differs")
    canonical_path = Path(inputs["canonical_path"]).resolve(strict=True)
    canonical_bytes = canonical_path.read_bytes()
    if (
        _sha(canonical_bytes) != inputs["canonical_sha256"]
        or json.loads(canonical_bytes) != expected
    ):
        raise pytest.UsageError("canonical freeze bytes or identity map differs")
    runtime = Path.cwd().resolve(strict=True)
    source = Path(inputs["source_root"]).resolve(strict=True)
    if config.rootpath.resolve(strict=True) != runtime:
        raise pytest.UsageError("pytest rootdir differs from runtime snapshot")
    if config.inipath is None or config.inipath.resolve(strict=True) != runtime / "pyproject.toml":
        raise pytest.UsageError("pytest config differs from runtime pyproject.toml")
    if str(runtime) != inputs["runtime_root"]:
        raise pytest.UsageError("unexpected pytest runtime root")
    if sys.platform != inputs["platform"]:
        raise pytest.UsageError("unexpected pytest platform")
    if list(config.args) != inputs["selectors"]:
        raise pytest.UsageError("actual positional pytest selectors differ from frozen plan")
    modules = {node.split("::", 1)[0] for node in inputs["selectors"]}
    if modules != set(inputs["test_modules"]):
        raise pytest.UsageError("selected module map differs")
    STATE.update(
        inputs=inputs,
        input_path=input_path,
        input_bytes=raw,
        runtime=runtime,
        source=source,
        canonical_path=canonical_path,
        canonical_bytes=canonical_bytes,
        source_before=_inventory(source, expected),
        runtime_before=_inventory(runtime, expected),
        proof={
            "schema": "r11-paper-config-runtime-supplement-v1",
            "leg": inputs["leg"],
            "inputs_sha256": digest,
            "plugin_sha256": inputs["plugin_sha256"],
            "canonical_sha256": inputs["canonical_sha256"],
            "python": sys.version,
            "executable": sys.executable,
            "platform": sys.platform,
            "machine": platform.machine(),
            "runtime_root": str(runtime),
            "pytest_rootpath": str(config.rootpath.resolve(strict=True)),
            "pytest_inipath": str(config.inipath.resolve(strict=True)),
            "source_root": str(source),
            "pytest_arguments": list(config.invocation_params.args),
            "selected_arguments": list(config.args),
            "production": {},
            "auxiliary": {},
            "test_modules": {},
            "collected": [],
            "deselected": [],
            "phases": [],
            "collection_reports": [],
        },
    )
    proof = STATE["proof"]
    for name, relative in inputs["production"].items():
        proof["production"][name] = _origin(
            importlib.import_module(name), relative, runtime, expected
        )


def pytest_deselected(items):
    STATE["proof"]["deselected"].extend(item.nodeid for item in items)


def pytest_collectreport(report):
    if report.failed or report.skipped:
        STATE["proof"]["collection_reports"].append(
            {"nodeid": report.nodeid, "outcome": report.outcome}
        )


def pytest_collection_finish(session):
    inputs, proof = STATE["inputs"], STATE["proof"]
    runtime, expected = STATE["runtime"], inputs["canonical"]
    for item in session.items:
        nodeid = item.nodeid
        if not any(
            nodeid == selector
            or nodeid.startswith(selector + "::")
            or nodeid.startswith(selector + "[")
            for selector in inputs["selectors"]
        ):
            raise ValueError("unexpected collected identity: " + nodeid)
        relative = nodeid.split("::", 1)[0]
        proof["test_modules"][relative] = _origin(item.module, relative, runtime, expected)
        proof["collected"].append(nodeid)
    if set(proof["test_modules"]) != set(inputs["test_modules"]):
        raise ValueError("selected test module identities incomplete")
    if proof["deselected"] != inputs["expected_deselection"]:
        raise ValueError("unexpected deselected identities")
    if not proof["collected"] or len(set(proof["collected"])) != len(proof["collected"]):
        raise ValueError("empty or duplicate collection")
    for name, relative in inputs["auxiliary"].items():
        module = sys.modules.get(name)
        if module is None:
            raise ValueError("promised auxiliary not actually imported: " + name)
        proof["auxiliary"][name] = _origin(module, relative, runtime, expected)
    from hypothesis import settings

    active = settings()
    proof["hypothesis"] = {
        "max_examples": active.max_examples,
        "derandomize": active.derandomize,
        "database_none": active.database is None,
        "deadline_none": active.deadline is None,
    }


def pytest_runtest_logreport(report):
    STATE["proof"]["phases"].append(
        {
            "nodeid": report.nodeid,
            "when": report.when,
            "outcome": report.outcome,
            "wasxfail": bool(getattr(report, "wasxfail", False)),
        }
    )


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    if "proof" not in STATE:
        return
    inputs, proof = STATE["inputs"], STATE["proof"]
    proof["pytest_exit"] = int(exitstatus)
    try:
        proof["source_after"] = _inventory(STATE["source"], inputs["canonical"])
        proof["runtime_after"] = _inventory(STATE["runtime"], inputs["canonical"])
        proof["inputs_unchanged"] = STATE["input_path"].read_bytes() == STATE["input_bytes"]
        proof["canonical_unchanged"] = (
            STATE["canonical_path"].read_bytes() == STATE["canonical_bytes"]
        )
        proof["plugin_unchanged"] = _sha(Path(__file__).read_bytes()) == inputs["plugin_sha256"]
        xml_path = Path(session.config.option.xmlpath)
        xml_raw = xml_path.read_bytes()
        xml_tree = ET.fromstring(xml_raw)
        cases = list(xml_tree.iter("testcase"))
        xml_ids = [
            case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
            for case in cases
        ]
        proof["xml_sha256"] = _sha(xml_raw)
        proof["xml_base64"] = base64.b64encode(xml_raw).decode("ascii")
        proof["xml_nodeids"] = xml_ids
        phases = Counter((row["nodeid"], row["when"]) for row in proof["phases"])
        proof["complete"] = (
            int(exitstatus) == 0
            and proof["inputs_unchanged"]
            and proof["canonical_unchanged"]
            and proof["plugin_unchanged"]
            and not proof["collection_reports"]
            and sorted(xml_ids) == sorted(proof["collected"])
            and len(set(xml_ids)) == len(xml_ids) > 0
            and set(proof["test_modules"]) == set(inputs["test_modules"])
            and proof["deselected"] == inputs["expected_deselection"]
            and all(
                not any(child.tag in {"failure", "error", "skipped"} for child in case)
                for case in cases
            )
            and phases
            == Counter(
                (nodeid, phase)
                for nodeid in proof["collected"]
                for phase in ("setup", "call", "teardown")
            )
            and all(row["outcome"] == "passed" and not row["wasxfail"] for row in proof["phases"])
        )
    except Exception as exc:
        proof["complete"] = False
        proof["proof_error"] = {"type": type(exc).__name__, "message": str(exc)}
    capture = session.config.pluginmanager.getplugin("capturemanager")
    line = "\n" + MARKER + json.dumps(proof, ensure_ascii=True, separators=(",", ":"))
    if capture is None:
        print(line, flush=True)
    else:
        with capture.global_and_fixture_disabled():
            print(line, flush=True)
