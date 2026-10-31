"""Pure ZIP/AST rebind of original strict V5 packages. No native execution."""

import ast
import base64
import copy
import hashlib
import importlib.util
import json
import shutil
import stat
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache")
FROZEN = CACHE / "p6-clock-ir24"
CLAIM_SHA = "4325ee933a19de064b489ccfc2eda9f467352d4841587e994965669699f79436"
HEAD = "bffb3c1875b0ec709a26c71ef544459ee857c2cf"
ARCHIVE = "ecae0d2f9b267fac6254b083cce50b2170dc7823eb53f1151be0462f55b074a7"
MANIFEST_SHA = "2b6ba2d36f307b72d425467099242899a91d22572ed7359ba96433485cbf5d97"
TEST = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
TEST_SHA = "be870f112c587e9b64cb1afe00c95add2b685e1534b9ab177acfc4cd9006408a"
OLD_FRAMEWORK = HERE.parent.parent / "IR23-cold-calls-mode-v1/root-wrapper-rebind-v1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


def assignment(tree, name):
    rows = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
    ]
    assert len(rows) == 1, name
    return rows[0]


def replace(tree, name, value):
    assignment(tree, name).value = ast.parse(repr(value), mode="eval").body


def export_zip(destination, raw, files):
    assert not destination.exists()
    destination.mkdir()
    source = destination / "source"
    source.mkdir()
    with zipfile.ZipFile(FROZEN / "frozen.zip") as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        assert len(members) == len({m.filename for m in members}) == len(files) == 2031
        assert {m.filename for m in members} == set(files)
        parents = {
            p.as_posix() + "/" for name in files for p in Path(name).parents if p.as_posix() != "."
        }
        for member in archive.infolist():
            name = member.filename.rstrip("/")
            assert name and not name.startswith("/") and "\\" not in name
            assert all(part not in {"", ".", ".."} for part in name.split("/"))
            assert not stat.S_ISLNK(member.external_attr >> 16)
            if member.is_dir():
                assert member.filename in parents
        for member in members:
            data = archive.read(member)
            assert hashlib.sha256(data).hexdigest() == files[member.filename]
            path = source / member.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            assert path.resolve().is_relative_to(source.resolve())
            with path.open("xb") as output:
                output.write(data)
    (destination / "manifest.json").write_bytes(raw)
    shutil.copyfile(FROZEN / "frozen.zip", destination / "frozen.zip")


def package(kind, suffix, raw, manifest, reviewed):
    oldroot = CACHE / ("clock-ir23-" + suffix)
    old = oldroot / "bound"
    destination = CACHE / ("clock-ir24-" + suffix)
    beforepins = {p.name: sha(p) for p in old.iterdir() if p.is_file()}
    expected = next(row["artifacts"] for row in reviewed["packages"] if row["kind"] == kind)
    assert beforepins == expected
    print(json.dumps({"state": "PREPARING_PURE_ZIP", "kind": kind, "native": False}), flush=True)
    export_zip(destination, raw, manifest["files"])
    source = destination / "source"
    files = manifest["files"]
    beforeproof = load(old / "frozen-proof.json")
    binding = copy.deepcopy(beforeproof["binding"])
    assert binding["control_kind"] == kind
    binding.update(
        frozen=str(destination), head=HEAD, archive_sha256=ARCHIVE, manifest_sha256=MANIFEST_SHA
    )
    currentpins = {name: files[name] for name in binding["critical_pins"]}
    assert {
        name for name in currentpins if currentpins[name] != binding["critical_pins"][name]
    } == {TEST}
    binding["critical_pins"] = currentpins
    assert files[TEST] == TEST_SHA
    requirements = load(old / "requirements.json")
    requirements.update(
        expected_head=HEAD, expected_archive_sha256=ARCHIVE, expected_critical_pins=currentpins
    )
    assert requirements["stage_hashes"] == binding["stage_hashes"]
    assert (
        sha(Path(requirements["inspector_path"]))
        == requirements["inspector_sha256"]
        == "71c73a4e42111520269089d9447c4031f442bb5fa1c241d6d6374607a7c9ebf6"
    )
    inner_old = ast.parse((old / "container_driver.py").read_text(encoding="utf-8"))
    outer_old = ast.parse((old / "runner.py").read_text(encoding="utf-8"))
    inner = copy.deepcopy(inner_old)
    outer = copy.deepcopy(outer_old)
    replace(inner, "BINDING", binding)
    replace(outer, "BINDING", binding)
    innertext = ast.unparse(ast.fix_missing_locations(inner)) + "\n"
    replace(outer, "CONTAINER_DRIVER", innertext)
    outertext = ast.unparse(ast.fix_missing_locations(outer)) + "\n"
    held = {}
    for label, before, current, globals_ in (
        ("inner", inner_old, inner, ("BINDING",)),
        ("outer", outer_old, outer, ("BINDING", "CONTAINER_DRIVER")),
    ):
        aa = [
            dump(n)
            for n in ast.walk(before)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        bb = [
            dump(n)
            for n in ast.walk(current)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        assert aa == bb
        normalized = copy.deepcopy(current)
        for name in globals_:
            assignment(normalized, name).value = copy.deepcopy(assignment(before, name).value)
        assert dump(normalized) == dump(before)
        held[label] = {
            n.name: hashlib.sha256(dump(n).encode("utf-8")).hexdigest()
            for n in before.body
            if isinstance(n, ast.FunctionDef)
        }
    commonold = ast.parse((old / "frozen_inputs.py").read_text(encoding="utf-8"))
    values = {
        "C:/Users/NSDAA/CRYPTO/.cache/clock-ir23-p": "C:/Users/NSDAA/CRYPTO/.cache/clock-ir24-p",
        "C:/Users/NSDAA/CRYPTO/.cache/clock-ir23-n": "C:/Users/NSDAA/CRYPTO/.cache/clock-ir24-n",
        beforeproof["binding"]["head"]: HEAD,
    }

    class BindingStrings(ast.NodeTransformer):
        def __init__(self, substitutions):
            self.substitutions = substitutions

        def visit_Constant(self, node):
            if type(node.value) is str and node.value in self.substitutions:
                return ast.copy_location(ast.Constant(self.substitutions[node.value]), node)
            return node

    common = BindingStrings(values).visit(copy.deepcopy(commonold))
    reverse = BindingStrings({v: k for k, v in values.items()}).visit(copy.deepcopy(common))
    assert dump(reverse) == dump(commonold)
    bound = destination / "bound"
    bound.mkdir()
    for name, text in (
        ("runner.py", outertext),
        ("container_driver.py", innertext),
        ("frozen_inputs.py", ast.unparse(ast.fix_missing_locations(common)) + "\n"),
    ):
        compile(text, name, "exec")
        (bound / name).write_bytes(text.encode("utf-8"))
    write_json(bound / "requirements.json", requirements)
    moduleproof = load(old / "module-AST-proof.json")
    moduleproof["critical_pins"] = currentpins
    write_json(bound / "module-AST-proof.json", moduleproof)
    request = HERE / ("binding-request-" + kind + ".json")
    write_json(request, binding)
    proof = {
        **beforeproof,
        "binding": binding,
        "binding_request_sha256": sha(request),
        "runner_sha256": sha(bound / "runner.py"),
        "inner_sha256": sha(bound / "container_driver.py"),
        "inputs_sha256": sha(bound / "frozen_inputs.py"),
        "requirements_sha256": sha(bound / "requirements.json"),
        "module_AST_proof_sha256": sha(bound / "module-AST-proof.json"),
    }
    write_json(bound / "frozen-proof.json", proof)
    spec = importlib.util.spec_from_file_location(
        "ir24_closed_frozen_inputs_" + suffix, bound / "frozen_inputs.py"
    )
    assert spec is not None and spec.loader is not None
    inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inputs)
    measured_manifest, pins, native_ast = inputs.validate(destination, binding, requirements)
    assert (
        measured_manifest == manifest
        and pins == currentpins
        and native_ast == binding["native_ast"]
    )
    controls = {}
    native_before = ast.parse((oldroot / "source" / TEST).read_text(encoding="utf-8"))
    native_current = ast.parse((source / TEST).read_text(encoding="utf-8"))
    for name in ("_native_clock_daemon_relay_control", "_native_worker_birth_gap_control"):
        aa = next(
            n for n in native_before.body if isinstance(n, ast.FunctionDef) and n.name == name
        )
        bb = next(
            n for n in native_current.body if isinstance(n, ast.FunctionDef) and n.name == name
        )
        assert dump(aa) == dump(bb)
        controls[name] = hashlib.sha256(dump(bb).encode("utf-8")).hexdigest()
    envelope = next(
        n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": innertext}
    exec(
        compile(ast.Module(body=[envelope], type_ignores=[]), "<pure V5 envelope>", "exec"),
        namespace,
    )
    margin = len(subprocess.list2cmdline([namespace["envelope"]()])) + 8000
    assert margin < 30000
    prepared = load(old / "PREPARED.json")
    prepared.update(
        source=binding,
        original_frozen=str(FROZEN),
        execute_argv=[
            "C:/Python314/python.exe",
            "-I",
            "-B",
            str(bound / "runner.py"),
            "--label",
            "P6-CLOCK-ROOT-IR24-" + kind,
        ],
        runner_sha256=sha(bound / "runner.py"),
        inner_sha256=sha(bound / "container_driver.py"),
        frozen_proof_sha256=sha(bound / "frozen-proof.json"),
        module_AST_proof_sha256=sha(bound / "module-AST-proof.json"),
        envelope_command_margin=margin,
    )
    write_json(bound / "PREPARED.json", prepared)
    assert beforepins == {p.name: sha(p) for p in old.iterdir() if p.is_file()}
    assert {p.name for p in bound.iterdir()} == set(beforepins)
    packageproof = {
        "kind": kind,
        "all_runner_driver_function_AST_exact": held,
        "whole_runner_driver_AST_exact_after_ONLY_top_binding_and_embeddeddriver_restore": True,
        "whole_frozen_inputs_AST_exact_after_ONLY_two_origins_and_head_restore": True,
        "source_pure2031_ZIP_and_native_AST_selectors_reserved_request_validated": True,
        "both_original_nativecontrol_ASTs_exact": controls,
        "all_production_and_stagehashes_held": True,
        "old_package_artifacts_held": beforepins,
        "current_package_artifacts": {p.name: sha(p) for p in bound.iterdir()},
        "envelope_margin": margin,
        "no_diagnostics_or_locals_metadata": True,
        "native_executed": False,
    }
    write_json(HERE / (kind + "-AST-source-proof.json"), packageproof)
    print(
        json.dumps(
            {
                "state": "PREPARED_NATIVE_UNRUN",
                "kind": kind,
                "PREPARED": str(bound / "PREPARED.json"),
                "sha256": sha(bound / "PREPARED.json"),
                "margin": margin,
            }
        ),
        flush=True,
    )
    return {
        "kind": kind,
        "PREPARED": str(bound / "PREPARED.json"),
        "PREPARED_sha256": sha(bound / "PREPARED.json"),
        "execute_argv": prepared["execute_argv"],
        "margin": margin,
        "artifacts": packageproof["current_package_artifacts"],
    }


def main():
    assert sys.dont_write_bytecode
    assert sha(HERE / "CLAIM.json") == CLAIM_SHA
    assert not (CACHE / "clock-ir24-p").exists() and not (CACHE / "clock-ir24-n").exists()
    assert (
        sha(OLD_FRAMEWORK / "READY.json")
        == "0163a9276be4dff1d446f533d61a9b7a73fd882956ce24e46c39feb418737c51"
    )
    reviewed = load(OLD_FRAMEWORK / "READY.json")
    raw = (FROZEN / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    before = {
        "manifest.json": sha(FROZEN / "manifest.json"),
        "frozen.zip": sha(FROZEN / "frozen.zip"),
    }
    assert before == {"manifest.json": MANIFEST_SHA, "frozen.zip": ARCHIVE}
    assert (
        manifest["head"] == HEAD
        and manifest["archive_sha256"] == ARCHIVE
        and manifest["file_count"] == 2031
        and manifest["all_git_blobs_match"] is True
    )
    assert manifest["files"][TEST] == TEST_SHA
    data = reviewed["typed_DATA_reuse"]
    assert (
        sha(Path(data["source"]))
        == data["sha256"]
        == "dcbd147beda35fdf1c5b549df8beece7fabbddffdaa62bbd0453779a945ef473"
    )
    shutil.copyfile(data["source"], HERE / "retained-DATA-proof.json")
    assert (
        sha(OLD_FRAMEWORK / "judges.py")
        == "fed9a00ab6fbb5decf31e3a31a45aa4554e22e579be1df2010e003ae8f3f2e5f"
    )
    shutil.copyfile(OLD_FRAMEWORK / "judges.py", HERE / "judges.py")
    results = [
        package("positive", "p", raw, manifest, reviewed),
        package("negative", "n", raw, manifest, reviewed),
    ]
    assert before == {name: sha(FROZEN / name) for name in before}
    write_json(
        HERE / "PREPARATION.json",
        {
            "state": "TWO_PACKAGES_PREPARED_STATIC_PENDING_NATIVE_UNRUN",
            "packages": results,
            "frozen_original_before_after": before,
            "typed_DATA4_89_reused_NOT_replayed": data,
            "no_native_Git_source_or_oldartifact_changes": True,
            "claim_sha256": CLAIM_SHA,
        },
    )


if __name__ == "__main__":
    main()
