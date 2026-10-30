"""Cache-only IR17 binding/export. Never imports tests or invokes Docker/Git."""

import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import re
import shutil
import stat
import subprocess
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace(tree, name, value):
    matches = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    ]
    assert len(matches) == 1, name
    matches[0].value = ast.parse(repr(value), mode="eval").body


def pure_export(original, destination, request):
    raw = (original / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == request["manifest_sha256"]
    manifest = json.loads(raw.decode("utf-8"))
    assert (
        manifest["head"] == request["head"]
        and manifest["archive_sha256"] == request["archive_sha256"]
    )
    assert manifest["all_git_blobs_match"] is True
    assert sha(original / "frozen.zip") == request["archive_sha256"]
    files = manifest["files"]
    assert type(files) is dict and 2022 <= len(files) == manifest["file_count"] <= 10000
    with zipfile.ZipFile(original / "frozen.zip") as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        assert len(members) == len({member.filename for member in members}) == len(files)
        assert {member.filename for member in members} == set(files)
        for member in archive.infolist():
            path = member.filename.rstrip("/")
            assert path and not path.startswith("/") and "\\" not in path
            assert all(part not in {"", ".", ".."} for part in path.split("/"))
            assert not stat.S_ISLNK(member.external_attr >> 16)
        for member in members:
            assert hashlib.sha256(archive.read(member)).hexdigest() == files[member.filename]
        destination.mkdir()
        source = destination / "source"
        source.mkdir()
        for member in members:
            target = source / member.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(archive.read(member))
    (destination / "manifest.json").write_bytes(raw)
    shutil.copyfile(original / "frozen.zip", destination / "frozen.zip")
    assert sha(destination / "frozen.zip") == request["archive_sha256"]
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding", type=Path, required=True)
    parser.add_argument("--expected-binding-sha256", required=True)
    parser.add_argument("--output-name")
    args = parser.parse_args()
    assert re.fullmatch("[0-9a-f]{64}", args.expected_binding_sha256)
    request_path = args.binding.resolve(strict=True)
    assert (
        request_path.is_relative_to(CACHE.resolve())
        and sha(request_path) == args.expected_binding_sha256
    )
    request = json.loads(request_path.read_text(encoding="utf-8"))
    assert set(request) == {
        "format",
        "frozen",
        "head",
        "archive_sha256",
        "manifest_sha256",
        "owner_test_sha256",
        "native_ast",
    }
    assert request["format"] == "p6.ir17.root-withdrawal-binding.v1"
    assert type(request["head"]) is str and re.fullmatch("[0-9a-f]{40}", request["head"])
    for name in ("archive_sha256", "manifest_sha256", "owner_test_sha256"):
        assert type(request[name]) is str and re.fullmatch("[0-9a-f]{64}", request[name])
    template_pins = json.loads((HERE / "template-pins.json").read_text(encoding="utf-8"))
    for relative, pin in template_pins.items():
        assert sha(HERE / relative) == pin
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    assert sha(Path(requirements["claim_path"])) == requirements["claim_sha256"]
    assert sha(Path(requirements["inspector_path"])) == requirements["inspector_sha256"]
    assert request["head"] not in requirements["old_heads_rejected"]
    original = Path(request["frozen"]).resolve(strict=True)
    assert original.is_relative_to(CACHE.resolve()) and not original.is_symlink()
    output_name = args.output_name or ("finalized-" + request["head"][:12])
    assert re.fullmatch(r"finalized-[0-9a-f]{12}(?:-v[1-9][0-9]*)?", output_name)
    assert output_name.startswith("finalized-" + request["head"][:12])
    destination = HERE / output_name
    destination.mkdir()
    pure = destination / "pure-frozen"
    pure_export(original, pure, request)
    spec = importlib.util.spec_from_file_location(
        "p6_withdrawal_pure_inputs", HERE / "frozen_inputs.py"
    )
    assert spec is not None and spec.loader is not None
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    manifest, critical, native_ast = common.validate(pure, request, requirements)
    bound = {
        **request,
        "format": "p6.ir17.root-withdrawal-bound.v1",
        "frozen": str(pure),
        "file_count": manifest["file_count"],
        "critical_pins": critical,
    }
    inner_tree = ast.parse((HERE / "container_driver.template.py").read_text(encoding="utf-8"))
    replace(inner_tree, "BINDING", bound)
    inner = ast.unparse(inner_tree) + "\n"
    compile(inner, "<owned-withdrawal-driver>", "exec", dont_inherit=True)
    runner_tree = ast.parse((HERE / "runner.template.py").read_text(encoding="utf-8"))
    replace(runner_tree, "BINDING", bound)
    replace(runner_tree, "CONTAINER_DRIVER", inner)
    runner = ast.unparse(runner_tree) + "\n"
    compile(runner, "<bound-withdrawal-runner>", "exec", dont_inherit=True)
    # Execute only this pure compression helper, never either driver/main.
    node = next(
        node
        for node in runner_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": inner}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<pure-envelope>", "exec"), namespace)
    bootstrap = namespace["envelope"]()
    assert len(subprocess.list2cmdline([bootstrap])) + 8000 < 30000
    (destination / "container_driver.py").write_text(inner, encoding="utf-8", newline="\n")
    (destination / "runner.py").write_text(runner, encoding="utf-8", newline="\n")
    for name in ("frozen_inputs.py", "requirements.json"):
        shutil.copyfile(HERE / name, destination / name)
    source_proof = {
        "format": "p6.ir17.root-withdrawal-module-proof.v1",
        "native_ast": native_ast,
        "critical_pins": critical,
        "coordinator_probe_policy_literal_chain_exact": True,
        "image_kernel_literal_exact": True,
        "image_empty_calls_noarg_absence_verifier": True,
        "all_2022_or_later_source_zip_manifest_members_exact": True,
        "committed_head_from_ROOT_frozen_manifest": request["head"],
        "Git_invoked": False,
        "original_source_logs_preserved": True,
    }
    (destination / "module-AST-proof.json").write_text(
        json.dumps(source_proof, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    proof = {
        "format": "p6.ir17.root-withdrawal-frozen-proof.v1",
        "binding": bound,
        "binding_request_sha256": args.expected_binding_sha256,
        "runner_sha256": sha(destination / "runner.py"),
        "inner_sha256": sha(destination / "container_driver.py"),
        "inputs_sha256": sha(destination / "frozen_inputs.py"),
        "requirements_sha256": sha(destination / "requirements.json"),
        "module_AST_proof_sha256": sha(destination / "module-AST-proof.json"),
    }
    (destination / "frozen-proof.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    label = "P6-IR17-ROOT-WITHDRAWAL-" + request["head"][:12]
    prepared = {
        "state": "PREPARED_BOUND_NATIVE_UNRUN",
        "qualified": False,
        "native_executed": False,
        "phase_ready": False,
        "old_Root2_replayed": False,
        "source": bound,
        "original_frozen": str(original),
        "source_export": "Pure new source directly from exact GitZIP; original mutable native logs untouched",
        "command": [
            "C:/Python314/python.exe",
            "-I",
            "-B",
            str(destination / "runner.py"),
            "--label",
            label,
        ],
        "runner_sha256": proof["runner_sha256"],
        "inner_sha256": proof["inner_sha256"],
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "expected_step": requirements["expected_step"],
        "controls": requirements["cases"],
        "frozen_proof_sha256": sha(destination / "frozen-proof.json"),
        "module_AST_proof_sha256": proof["module_AST_proof_sha256"],
        "envelope_command_margin": len(subprocess.list2cmdline([bootstrap])) + 8000,
        "scope": "New actualRoot12 closed projection/path DATA. No signature/provider/model/account/target/P0/phase acceptance. ROOT alone executes; same six slots/defaultcaps/4g/networknone/native300s/ownedIDcleanup.",
    }
    (destination / "PREPARED.json").write_text(
        json.dumps(prepared, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "prepared": str(destination / "PREPARED.json"),
                "sha256": sha(destination / "PREPARED.json"),
                "native_executed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
