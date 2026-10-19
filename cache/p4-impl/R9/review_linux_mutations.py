"""Review immutable Linux R9 mutation evidence; never execute tests or edit receipts.

The manual equivalence arguments were reviewed by root. This script verifies their
pinned identities and every execution prerequisite, not their mathematical proof.
Missing, changing or unexpected evidence always leaves the review INCOMPLETE.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / ".cache/p4-impl/R9"
CHECKPOINT = "0e51dc8c976cf2bd6ea911e446dd69eb8f831f0a"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {
    "mutation-equivalences.json": "2306ce1281b02941c02d514d647be4ba1d41f871d289d6a535c8963b9464908c",
    "guard-mutation-equivalences.json": "5922986e25e61b0a925aa7b3fd9ec65565453b146f9c67a68afc167dc0ed219a",
    "mutations/run-0002/catalogue.json": "6a2e9d17e4853f3f9bccf6dd9326e484ebb126b77014fa8a9c69cd786dd452eb",
    "mutations/run-0002/results.json": "0dbb6027fa3e1dbc91387a8647bffcdb5b3990b24bab4c48ffbb5ec85e081c5f",
    "mutations/run-0002/manifest.json": "de58dfbad501ccb62c4be3c56a61756ac2d6fef93f5399d33a2e9d398b631b7f",
    "mutations/run-0003/catalogue.json": "b3a366c1e1a3ece0c56543d14cd72d5ad853bc2887c411749f0225d7a63e98c5",
    "mutations/run-0003/manifest.json": "f632b57814f40df8cebc5699a8db021e713a83b76ebafff9cc77f6074154c557",
    "mutations/run-0003/results.json": "ec0ecf6af716b6c60a818ac56413515f2e804318a62b98c9b485f5dbe7baabc8",
    "mutation-catalogue-linux.json": "7dbb77d3c3e3dec2f131cf2a54e357b1fa90119fea6faa206a0719e3d39d7793",
}
EQUIVALENTS = {f"R9-M02-{n:03}" for n in (14, 20, 27, 42, 44, 63, 71, 72, 73, 74, 75, 76)}
M035_NODE = "tests/unit/risk/test_engine_execution_caps.py::test_fresh_measured_impact_can_only_lower_the_order_size"
M051_NODE = "tests/unit/risk/test_engine_boundaries.py::test_quantity_search_never_revisits_a_candidate_at_one_leverage"
OLD_M035_JUNIT_SHA256 = "2816b5a511eb6772c20225b83bb947f24c51db1c839aa6864052bb59c5508987"
IDENTITY = (
    "id",
    "path",
    "old",
    "new",
    "base_source_sha256",
    "mutant_source_sha256",
    "mutant_bundle_sha256",
    "old_matches",
)
ENV = {
    "HYPOTHESIS_PROFILE": "gate",
    "LANG": "C.UTF-8",
    "LC_ALL": "C",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONHASHSEED": "1",
    "PYTHONUTF8": "1",
    "TZ": "UTC",
}
PROFILE = {
    "name": "gate",
    "max_examples": 500,
    "derandomize": True,
    "database_is_none": True,
    "deadline_is_none": True,
}
PRIVATE_TREE = "/work/.cache/p4-impl/R9/mutations/linux-private/snapshot"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inventory_sha(items: list[tuple[str, str]]) -> str:
    return sha(json.dumps(sorted(items)).encode())


def junit(data: bytes) -> dict:
    root = ET.fromstring(data)
    cases, skipped, failures = [], [], []
    errors = 0
    for case in root.iter("testcase"):
        name = (case.get("classname", ""), case.get("name", ""))
        cases.append(name)
        if case.find("skipped") is not None:
            skipped.append(name)
        errors += len(case.findall("error"))
        for failure in case.findall("failure"):
            message, kind = failure.get("message", ""), failure.get("type", "")
            failures.append(
                {
                    "case": list(name),
                    "type": kind,
                    "message": message[:2000],
                    "assertion_failure": message.startswith(
                        ("assert ", "AssertionError", "Failed: DID NOT RAISE")
                    )
                    or "AssertionError" in kind,
                }
            )
    errors = max(errors, sum(int(s.get("errors", "0")) for s in root.iter("testsuite")))
    return {
        "tests": len(cases),
        "failures": len(failures),
        "errors": errors,
        "skipped": len(skipped),
        "case_inventory_sha256": inventory_sha(cases),
        "skipped_inventory_sha256": inventory_sha(skipped),
        "failure_details": failures,
    }


class Review:
    def __init__(self, run: Path):
        self.run = run
        self.checks: list[dict] = []
        self.read_hashes: dict[str, str] = {}

    def check(self, name: str, condition: object, detail: object = None) -> bool:
        passed = bool(condition)
        row = {"check": name, "passed": passed}
        if detail is not None:
            row["detail"] = detail
        self.checks.append(row)
        return passed

    def raw(self, path: Path) -> bytes | None:
        try:
            data = path.read_bytes()
        except (OSError, ValueError) as error:
            self.check("read evidence " + str(path), False, str(error))
            return None
        key = str(path.resolve())
        digest = sha(data)
        if key in self.read_hashes:
            self.check("evidence stable across reads " + key, self.read_hashes[key] == digest)
        self.read_hashes[key] = digest
        return data

    def read(self, path: Path) -> dict:
        data = self.raw(path)
        if data is None:
            return {}
        try:
            value = json.loads(data)
            if not isinstance(value, dict):
                raise ValueError("Expected JSON object")
            return value
        except (ValueError, UnicodeError) as error:
            self.check("parse evidence " + str(path), False, str(error))
            return {}

    def mapped(self, path: object) -> Path | None:
        if not isinstance(path, str):
            self.check("valid Linux evidence path", False, path)
            return None
        linux = PurePosixPath(path)
        if not linux.is_relative_to("/evidence") or ".." in linux.parts:
            self.check("path confined to Linux evidence mount", False, path)
            return None
        host = self.run.joinpath(*linux.relative_to("/evidence").parts).resolve()
        if not host.is_relative_to(self.run):
            self.check("translated host evidence path remains confined", False, path)
            return None
        return host

    def runtime(self, row: dict, label: str, source_paths: set[str]) -> dict:
        proof_path = self.mapped(row.get("import_proof"))
        proof = self.read(proof_path) if proof_path else {}
        self.check(
            "Linux Python3.14.8 child " + label,
            proof.get("platform") == "linux"
            and str(proof.get("python", "")).startswith("3.14.8 ")
            and proof.get("machine") == "x86_64"
            and proof.get("executable") == "/opt/venv/bin/python",
        )
        self.check(
            "seed honored and UTF8 child " + label,
            proof.get("ignore_environment") == 0
            and proof.get("utf8_mode") == 1
            and proof.get("filesystem_encoding", "").lower() == "utf-8",
        )
        self.check(
            "actual child gate environment " + label,
            all(
                proof.get("environment", {}).get(k) == v
                for k, v in ENV.items()
                if k != "PYTHONDONTWRITEBYTECODE"
            ),
        )
        self.check("actual child Hypothesis gate500 " + label, proof.get("hypothesis") == PROFILE)
        modules = proof.get("modules", {})
        self.check(
            "all seven imports private snapshot " + label,
            set(modules) == source_paths
            and all(v == PRIVATE_TREE + "/" + k for k, v in modules.items()),
        )
        path = self.mapped(row.get("junit"))
        raw = self.raw(path) if path else None
        try:
            parsed = junit(raw) if raw is not None else {}
        except (ET.ParseError, ValueError) as error:
            self.check("parse JUnit " + label, False, str(error))
            parsed = {}
        self.check(
            "JUnit agrees with receipt " + label,
            bool(parsed) and all(row.get(k) == v for k, v in parsed.items()),
        )
        gate_path = self.mapped(row.get("gate_report"))
        gate = self.read(gate_path) if gate_path else {}
        outcomes = gate.get("outcomes", {})
        expected_outcomes = {
            "passed": parsed.get("tests", 0) - parsed.get("failures", 0) - parsed.get("skipped", 0),
            "failed": parsed.get("failures", 0),
            "skipped": parsed.get("skipped", 0),
        }
        self.check(
            "gate reporter agrees with process and JUnit " + label,
            bool(gate)
            and gate.get("exit_status") == row.get("exit")
            and all(outcomes.get(k, 0) == v for k, v in expected_outcomes.items())
            and all(k in expected_outcomes or v == 0 for k, v in outcomes.items())
            and all(f.get("kind") == "failed" for f in gate.get("failures", []))
            and len(gate.get("failures", [])) == parsed.get("failures")
            and sum(gate.get("skips", {}).values()) == parsed.get("skipped"),
        )
        self.check(
            "execution log exists " + label,
            self.raw(self.mapped(row.get("log"))) is not None
            if isinstance(row.get("log"), str) and self.mapped(row.get("log"))
            else False,
        )
        return parsed


def run_review(review: Review) -> dict:
    r = review
    pinned = {}
    for name, digest in PINS.items():
        path = REVIEW / name
        data = r.raw(path)
        r.check("pinned manual-review input " + name, data is not None and sha(data) == digest)
        pinned[name] = r.read(path)
    native = pinned["mutations/run-0003/catalogue.json"]
    chosen = pinned["mutation-catalogue-linux.json"]
    oldcat = pinned["mutations/run-0002/catalogue.json"]
    expected = {m["id"]: m for m in chosen.get("mutants", [])}
    originals = {m["id"]: m for m in native.get("mutants", [])}
    older = {m["id"]: m for m in oldcat.get("mutants", [])}
    r.check(
        "142 unique fixed IDs",
        len(chosen.get("mutants", [])) == len(expected) == len(originals) == 142
        and expected.keys() == originals.keys(),
    )
    r.check(
        "same source manifest and top metadata",
        {k: v for k, v in chosen.items() if k != "mutants"}
        == {k: v for k, v in native.items() if k != "mutants"},
    )
    changes = []
    for ident, m in expected.items():
        original = originals.get(ident, {})
        r.check(
            "unchanged literal/source identity " + ident,
            all(m.get(k) == original.get(k) for k in IDENTITY),
        )
        if m.get("tests") != original.get("tests"):
            changes.append(ident)
    r.check(
        "only M035 selector changed",
        changes == ["R9-M02-035"] and expected.get("R9-M02-035", {}).get("tests") == [M035_NODE],
    )
    r.check(
        "M051 exclusive progress node", expected.get("R9-M02-051", {}).get("tests") == [M051_NODE]
    )
    r.check(
        "distinct source mutants",
        len({m.get("mutant_bundle_sha256") for m in expected.values()}) == 142,
    )
    manifest = pinned["mutations/run-0003/manifest.json"]
    hashes = manifest.get("copied_inputs_sha256", {})
    r.check(
        "792 pinned canonical inputs",
        len(hashes) == 792 and manifest.get("source_sha256") == chosen.get("source_sha256"),
    )
    current_paths = []
    for folder in ("src", "tests"):
        for path in (ROOT / folder).rglob("*"):
            r.check("canonical input is not linked " + str(path), not path.is_symlink())
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                current_paths.append(path.relative_to(ROOT).as_posix())
    current_paths.extend(("pyproject.toml", "config/settings/defaults.export.toml"))
    r.check(
        "canonical input inventory exact792 no extras",
        set(current_paths) == set(hashes) and len(current_paths) == 792,
    )
    actual = {}
    for name, digest in hashes.items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT):
            r.check("canonical path confined", False, name)
            continue
        data = r.raw(path)
        actual[name] = sha(data) if data is not None else None
    r.check("canonical inventory bytes match fixed792", actual == hashes)
    for ident, m in expected.items():
        source = r.raw(ROOT / m["path"])
        text = source.decode("utf-8").replace("\r\n", "\n") if source else ""
        changed = text.replace(m["old"], m["new"], 1).encode()
        bundle_hashes = {**chosen.get("source_sha256", {}), m["path"]: sha(changed)}
        r.check(
            "current anchor and mutant hash " + ident,
            text.count(m["old"]) == 1
            and sha(source or b"") == m["base_source_sha256"]
            and sha(changed) == m["mutant_source_sha256"]
            and sha(json.dumps(bundle_hashes, sort_keys=True, separators=(",", ":")).encode())
            == m["mutant_bundle_sha256"],
        )
    proofs = {}
    for name in ("mutation-equivalences.json", "guard-mutation-equivalences.json"):
        for entry in pinned[name].get("entries", []):
            ident = entry.get("id")
            r.check("unique manually reviewed proof " + str(ident), ident not in proofs)
            proofs[ident] = entry
            old, current = older.get(ident, {}), expected.get(ident, {})
            source_hash = entry.get("source_sha256", entry.get("base_source_sha256"))
            r.check(
                "old equivalence source and mutant pins " + str(ident),
                source_hash == old.get("base_source_sha256")
                and entry.get("mutant_source_sha256") == old.get("mutant_source_sha256")
                and entry.get("path") == old.get("path")
                and entry.get("credited_as_killed") is False,
            )
            r.check(
                "equivalence unchanged current literal anchors " + str(ident),
                old.get("old") == current.get("old")
                and old.get("new") == current.get("new")
                and bool(entry.get("argument"))
                and bool(entry.get("domain"))
                and bool(entry.get("precondition_references")),
            )
            later = entry.get("later_anchor_confirmation", {})
            if later:
                r.check(
                    "guard equivalence current hash and anchors " + str(ident),
                    later.get("canonical_source_sha256") == current.get("base_source_sha256")
                    and later.get("original_old_anchor_sha256") == sha(old["old"].encode())
                    and later.get("original_new_anchor_sha256") == sha(old["new"].encode())
                    and later.get("original_old_anchor_matches") == 1
                    and later.get("original_new_anchor_matches") == 0,
                )
            else:
                r.check(
                    "boundary equivalence current hash " + str(ident),
                    entry.get("validated_against_current_source_sha256")
                    == current.get("base_source_sha256")
                    and entry.get("affected_original_function_unchanged") is True,
                )
    r.check("exact12 reviewed equivalences no kill credit", set(proofs) == EQUIVALENTS)
    # Preserve the historical M035 receipt as evidence, never rewrite it into a kill on this source.
    old_results = pinned["mutations/run-0002/results.json"]
    old_m035 = next((x for x in old_results.get("results", []) if x.get("id") == "R9-M02-035"), {})
    old_xml = r.raw(REVIEW / "mutations/run-0002/evidence/R9-M02-035.xml")
    old_parsed = junit(old_xml) if old_xml is not None else {}
    r.check(
        "historical M035 assertion receipt preserved",
        old_xml is not None
        and sha(old_xml) == OLD_M035_JUNIT_SHA256
        and old_m035.get("status") == "killed"
        and old_m035.get("exit") == 1
        and old_parsed.get("errors") == 0
        and any(
            x["case"]
            == [
                "tests.unit.risk.test_engine_execution_caps",
                "test_fresh_measured_impact_can_only_lower_the_order_size",
            ]
            and x["assertion_failure"]
            for x in old_parsed.get("failure_details", [])
        ),
    )
    native_results = pinned["mutations/run-0003/results.json"]
    r.check(
        "native3 final129kill13survive preserved",
        native_results.get("summary") == {"killed": 129, "survived": 13}
        and {x["id"] for x in native_results.get("results", []) if x.get("status") == "survived"}
        == EQUIVALENTS | {"R9-M02-035"},
    )
    request = r.read(r.run / "request.json")
    bundle = Path(request.get("bundle", str(REVIEW / "missing-bundle"))).resolve()
    r.check(
        "bundle confined to immutable cache bundle area",
        bundle.is_relative_to(REVIEW / "linux-mutation-bundles"),
    )
    metadata = (
        r.read(bundle / "bundle.json")
        if bundle.is_relative_to(REVIEW / "linux-mutation-bundles")
        else {}
    )
    raw_bundle = r.raw(bundle / "bundle.json") if metadata else None
    r.check(
        "request pins actual bundle",
        raw_bundle is not None and sha(raw_bundle) == request.get("bundle_sha256"),
    )
    for name, digest in metadata.get("bundle_files_sha256", {}).items():
        data = r.raw(bundle / name)
        r.check("immutable bundle file " + name, data is not None and sha(data) == digest)
    r.check(
        "bundle native/final catalogue identities",
        metadata.get("original_catalogue_sha256") == PINS["mutations/run-0003/catalogue.json"]
        and metadata.get("original_manifest_sha256") == PINS["mutations/run-0003/manifest.json"]
        and metadata.get("final_catalogue_sha256") == PINS["mutation-catalogue-linux.json"]
        and metadata.get("selector_only_changes") == ["R9-M02-035"]
        and metadata.get("canonical_checkpoint") == CHECKPOINT
        and metadata.get("canonical_input_count") == 792
        and metadata.get("mutation_count") == 142,
    )
    executed_catalogue = r.raw(r.run / "catalogue.json")
    executed_manifest = r.read(r.run / "manifest.json")
    r.check(
        "actual executed catalogue is final selector catalogue",
        executed_catalogue is not None
        and sha(executed_catalogue) == PINS["mutation-catalogue-linux.json"],
    )
    r.check(
        "actual executed manifest same792 and source hashes",
        executed_manifest
        == {**manifest, "catalogue_sha256": PINS["mutation-catalogue-linux.json"]},
    )
    for name, pin in (
        ("original-catalogue.json", PINS["mutations/run-0003/catalogue.json"]),
        ("original-manifest.json", PINS["mutations/run-0003/manifest.json"]),
        ("catalogue.json", PINS["mutation-catalogue-linux.json"]),
    ):
        data = r.raw(bundle / name)
        r.check("bundled fixed receipt " + name, data is not None and sha(data) == pin)
    r.check(
        "image identity and no network",
        request.get("image_id") == IMAGE_ID
        and request.get("network") == "none"
        and metadata.get("image_tag_and_key", [None])[0] == request.get("image_tag"),
    )
    mounts = request.get("mounts", [])
    r.check(
        "source/harness readonly private scratch",
        f"type=bind,source={ROOT},target=/src,readonly" in mounts
        and f"type=bind,source={bundle},target=/harness,readonly" in mounts
        and f"type=bind,source={r.run},target=/evidence" in mounts
        and "type=volume,target=/scratch" in mounts
        and len(mounts) == 4
        and request.get("user") == "1000:1000",
    )
    r.check(
        "requested gate environment",
        request.get("environment") == ENV and request.get("canonical_write_operations") == 0,
    )
    prep = r.read(r.run / "runtime-preparation.json")
    r.check(
        "actual Linux runtime preparation",
        prep.get("platform") == "linux"
        and str(prep.get("python", "")).startswith("3.14.8 ")
        and prep.get("machine") == "x86_64"
        and prep.get("canonical_manifest_inputs_verified") == 792
        and all(prep.get("environment", {}).get(k) == v for k, v in ENV.items())
        and prep.get("snapshot", {}).get("skipped") == 0,
    )
    for name, digest in metadata.get("locks_sha256", {}).items():
        data = r.raw(ROOT / name)
        r.check(
            "image and source dependency lock " + name,
            data is not None
            and sha(data) == digest
            and prep.get("locks", {}).get(name)
            == {"canonical_sha256": digest, "image_sha256": digest},
        )
    r.check(
        "both dependency locks present",
        set(metadata.get("locks_sha256", {})) == {"requirements.lock", "requirements-dev.lock"},
    )
    for key in ("offline-install", "pip-check", "lock-verify", "installed-packages"):
        row = prep.get(key, {})
        log = r.raw(r.run / (key + ".log"))
        r.check("offline runtime preparation " + key, row.get("exit") == 0 and log is not None)
    for key, command in {
        "pip-check": ["/opt/venv/bin/python", "-m", "pip", "check"],
        "lock-verify": ["/opt/venv/bin/python", "-I", "scripts/lock.py", "verify"],
        "installed-packages": ["/opt/venv/bin/python", "-m", "pip", "list", "--format=json"],
    }.items():
        r.check("actual preparation command " + key, prep.get(key, {}).get("command") == command)
    command = prep.get("offline-install", {}).get("command", [])
    r.check(
        "actual install is offline/no-dependency gate install",
        command
        == [
            "/opt/venv/bin/python",
            "-m",
            "pip",
            "install",
            "--isolated",
            "--no-index",
            "--no-deps",
            "--no-build-isolation",
            "--disable-pip-version-check",
            "--quiet",
            "-e",
            "/work",
        ],
    )
    installed_raw = r.raw(r.run / "installed-packages.log")
    lock_raw = r.raw(ROOT / "requirements-dev.lock")
    project_raw = r.raw(ROOT / "pyproject.toml")
    lock_manifest = r.read(ROOT / "deps/lock-manifest.json")
    normalize = lambda name: re.sub(r"[-_.]+", "-", name).lower()
    lock_pins = dict(
        (normalize(name), version)
        for name, version in re.findall(
            r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)",
            (lock_raw or b"").decode("utf-8"),
            re.MULTILINE,
        )
    )
    try:
        installed_rows = json.loads(installed_raw) if installed_raw is not None else None
        if not isinstance(installed_rows, list) or not installed_rows:
            raise ValueError("Installed package evidence must be a nonempty JSON array")
        installed = {}
        for package in installed_rows:
            if (
                not isinstance(package, dict)
                or not isinstance(package.get("name"), str)
                or not isinstance(package.get("version"), str)
            ):
                raise ValueError("Invalid installed package row")
            name = normalize(package["name"])
            if name in installed:
                raise ValueError("Duplicate normalized installed package " + name)
            installed[name] = package
        project = tomllib.loads((project_raw or b"").decode("utf-8"))["project"]
        project_name = normalize(project["name"])
        pip_version = lock_manifest["targets"]["x86_64"]["pip"]
        r.check(
            "actual installed versions match every dev lock pin",
            bool(lock_pins)
            and all(
                installed.get(name, {}).get("version") == version
                for name, version in lock_pins.items()
            ),
        )
        r.check(
            "installed extras only pinned image pip and editable project",
            set(installed) == set(lock_pins) | {"pip", project_name}
            and installed.get("pip", {}).get("version") == pip_version
            and installed.get(project_name, {}).get("version") == project["version"]
            and installed.get(project_name, {}).get("editable_project_location") == "/work",
        )
    except (ValueError, KeyError, TypeError, UnicodeError) as error:
        r.check("parse and verify actual installed packages", False, str(error))
    gate_script = r.raw(ROOT / "scripts/linux_gate.py")
    r.check(
        "gate implementation pinned in runtime",
        gate_script is not None
        and sha(gate_script)
        == metadata.get("gate_script_sha256")
        == prep.get("gate_implementation_sha256"),
    )
    dockerfile = r.raw(ROOT / "scripts/linux-runner.Dockerfile")
    if dockerfile is not None:
        r.check("image Dockerfile pin", sha(dockerfile) == metadata.get("runner_dockerfile_sha256"))
    results = r.read(r.run / "results.json")
    executed = results.get("results", [])
    observed = {x.get("id"): x for x in executed}
    r.check(
        "all142 executed exactly once",
        len(executed) == len(observed) == 142 and observed.keys() == expected.keys(),
    )
    r.check(
        "execution finished for explicit review",
        results.get("status") == "needs_review"
        and results.get("mutation_acceptance_complete") is False,
    )
    for base_id, baseline in results.get("baselines", {}).items():
        parsed = r.runtime(baseline, "baseline-" + base_id, set(chosen.get("source_sha256", {})))
        r.check(
            "green Linux baseline " + base_id,
            baseline.get("status") == "passed"
            and baseline.get("exit") == 0
            and parsed.get("tests", 0) > 0
            and parsed.get("failures") == parsed.get("errors") == 0,
        )
        r.check(
            "baseline selector identity " + base_id,
            base_id == sha(json.dumps(baseline.get("test_targets", [])).encode())[:16],
        )
    for ident, row in observed.items():
        if ident not in expected:
            r.check("known mutant result", False, ident)
            continue
        m = expected[ident]
        parsed = r.runtime(row, ident, set(chosen.get("source_sha256", {})))
        baseline = results.get("baselines", {}).get(row.get("baseline"), {})
        r.check(
            "pinned selectors/hash/restoration " + ident,
            row.get("path") == m["path"]
            and row.get("mutant_source_sha256") == m["mutant_source_sha256"]
            and row.get("mutant_bundle_sha256") == m["mutant_bundle_sha256"]
            and row.get("old_matches") == 1
            and row.get("byte_exact_restored") is True
            and row.get("test_targets") == m["tests"] == baseline.get("test_targets")
            and row.get("baseline") == sha(json.dumps(m["tests"]).encode())[:16],
        )
        r.check(
            "baseline inventory and skips unchanged " + ident,
            all(
                row.get(k) == baseline.get(k)
                for k in ("tests", "case_inventory_sha256", "skipped_inventory_sha256", "skipped")
            ),
        )
        row_gate_path, base_gate_path = (
            r.mapped(row.get("gate_report")),
            r.mapped(baseline.get("gate_report")),
        )
        row_gate = r.read(row_gate_path) if row_gate_path else {}
        base_gate = r.read(base_gate_path) if base_gate_path else {}
        r.check(
            "skip reasons stable " + ident,
            bool(row_gate) and bool(base_gate) and row_gate.get("skips") == base_gate.get("skips"),
        )
        if ident in EQUIVALENTS:
            r.check(
                "reviewed equivalent survived no kill credit " + ident,
                row.get("status") == "survived"
                and row.get("exit") == 0
                and parsed.get("failures") == parsed.get("errors") == 0,
            )
        else:
            r.check(
                "genuine zero-error assertion kill " + ident,
                row.get("status") == "killed"
                and row.get("exit") == 1
                and parsed.get("errors") == 0
                and parsed.get("failures", 0) > 0
                and all(x["assertion_failure"] for x in parsed.get("failure_details", [])),
            )
    r.check(
        "M035 killed by exact current impact node",
        observed.get("R9-M02-035", {}).get("status") == "killed"
        and observed.get("R9-M02-035", {}).get("test_targets") == [M035_NODE],
    )
    r.check(
        "130 actual kills12 reviewed equivalents",
        Counter(x.get("status") for x in executed) == {"killed": 130, "survived": 12}
        and {x["id"] for x in executed if x.get("status") == "survived"} == EQUIVALENTS,
    )
    r.check(
        "runner source restoration and no writes",
        results.get("snapshot_sources_restored") is True
        and results.get("canonical_sources_unchanged_during_run") is True
        and results.get("canonical_matches_snapshot") is True
        and results.get("canonical_write_operations") == 0
        and results.get("canonical_source_sha256_before")
        == results.get("canonical_source_sha256_after")
        == chosen.get("source_sha256"),
    )
    snapshot = r.read(r.run / "snapshot-proof.json")
    r.check(
        "all792 source and private restoration proof",
        snapshot.get("canonical_inputs_unchanged") is True
        and snapshot.get("all_private_manifest_inputs_restored") is True
        and snapshot.get("canonical_write_operations") == 0
        and snapshot.get("original_snapshot_never_read") is True
        and snapshot.get("canonical_source_sha256_before")
        == snapshot.get("canonical_source_sha256_after")
        == hashes,
    )
    summary = r.read(r.run / "linux-summary.json")
    r.check(
        "final Linux summary complete",
        summary.get("all142_executed") is True
        and summary.get("canonical_unchanged") is True
        and summary.get("private_snapshot_restored") is True
        and summary.get("python") == "3.14.8"
        and summary.get("machine") == "x86_64"
        and summary.get("steps", {}).get("mutations", {}).get("exit") == 0
        and summary.get("summary") == {"killed": 130, "survived": 12},
    )
    host = r.read(r.run / "host-receipt.json")
    r.check(
        "host container finished successfully",
        host.get("exit") == 0
        and host.get("timed_out") is False
        and host.get("gate_container_result") == summary
        and bool(summary),
    )
    r.check(
        "all792 host restoration proof",
        host.get("canonical_inputs_unchanged") is True
        and host.get("canonical_write_operations") == 0
        and host.get("canonical_input_sha256_before")
        == host.get("canonical_input_sha256_after")
        == hashes,
    )
    r.check(
        "no genuine unreviewed planning gaps",
        all(
            x.get("status") == "superseded_by_amendment_8" and x.get("id") == "R9-M19"
            for x in chosen.get("planning_gaps", [])
        ),
    )
    for name, digest in list(r.read_hashes.items()):
        try:
            stable = sha(Path(name).read_bytes()) == digest
        except OSError:
            stable = False
        r.check("evidence remained unchanged during review " + name, stable)
    return {
        "schema": 1,
        "task": "P4-R9 Linux mutation review",
        "source_checkpoint": CHECKPOINT,
        "run_dir": str(r.run),
        "status": "ACCEPTED" if r.checks and all(c["passed"] for c in r.checks) else "INCOMPLETE",
        "mutation_summary": dict(Counter(x.get("status") for x in executed)),
        "executed_count": len(executed),
        "required_mutants": 142,
        "equivalent_ids": sorted(EQUIVALENTS),
        "equivalents_credited_as_kills": 0,
        "proof_review": "Root manually reviewed all12 arguments; this script verifies exact pinned old/current identities and execution evidence. It does not infer equivalence from survival.",
        "acceptance_scope": "Linux mutation evidence only. Full authoritative Docker gate and overall R9 acceptance are separate.",
        "pinned_files_sha256": PINS,
        "evidence_files_sha256": r.read_hashes,
        "checks": r.checks,
        "failed_checks": [c["check"] for c in r.checks if not c["passed"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=REVIEW / "linux-mutation-review.json")
    args = parser.parse_args()
    run, output = args.run_dir.resolve(), args.output.resolve()
    if not run.is_relative_to(REVIEW / "linux-mutations") or run == REVIEW / "linux-mutations":
        parser.error("--run-dir must name one explicit Linux mutation run")
    if output.parent != REVIEW or not re.fullmatch(
        r"linux-mutation-review(?:-[A-Za-z0-9_-]+)?\.json", output.name
    ):
        parser.error(
            "Output must be a linux-mutation-review[-name].json directly in the R9 cache area"
        )
    review = Review(run)
    try:
        report = run_review(review)
    except Exception as error:
        review.check(
            "review completed without malformed evidence", False, f"{type(error).__name__}: {error}"
        )
        report = {
            "schema": 1,
            "status": "INCOMPLETE",
            "run_dir": str(run),
            "checks": review.checks,
            "failed_checks": [c["check"] for c in review.checks if not c["passed"]],
            "evidence_files_sha256": review.read_hashes,
        }
    report["review_script_sha256"] = sha(Path(__file__).read_bytes())
    if str(output) in review.read_hashes:
        parser.error("Review output would overwrite input evidence")
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {k: report.get(k) for k in ("status", "run_dir", "executed_count", "mutation_summary")},
            indent=2,
        )
    )
    print(json.dumps({"output": str(output), "failed_checks": report["failed_checks"]}, indent=2))
    return 0 if report["status"] == "ACCEPTED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
