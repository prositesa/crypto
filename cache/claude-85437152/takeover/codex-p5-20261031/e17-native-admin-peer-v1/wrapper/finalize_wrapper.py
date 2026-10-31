"""ROOT-only pure binding after adopting the exact witness; never runs native."""

from pathlib import Path
import argparse
import ast
import hashlib
import importlib.util
import json
import re
import shutil
import sys

assert sys.flags.isolated == 1 and sys.dont_write_bytecode
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def constants(text, values):
    for n in reversed(ast.parse(text).body):
        if (
            isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in values
        ):
            lines = text.splitlines(keepends=True)
            text = (
                "".join(lines[: n.lineno - 1])
                + n.targets[0].id
                + " = "
                + repr(values[n.targets[0].id])
                + "\n"
                + "".join(lines[n.end_lineno :])
            )
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-head", required=True)
    parser.add_argument("--expect-count", required=True, type=int)
    parser.add_argument("--expect-zip", required=True)
    args = parser.parse_args()
    frozen = args.frozen.resolve(strict=True)
    output = args.output.resolve()
    assert output.parent == HERE and not output.exists()
    assert not frozen.is_symlink() and not frozen.is_junction()
    manifest_path = frozen / "manifest.json"
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    assert manifest["all_git_blobs_match"] is True
    assert manifest["head"] == args.expect_head
    assert type(manifest["file_count"]) is int and manifest["file_count"] == args.expect_count
    assert manifest["archive_sha256"] == args.expect_zip
    assert re.fullmatch("[0-9a-f]{64}", args.expect_zip)
    assert re.fullmatch("[0-9a-f]{40}", manifest["head"])
    assert manifest["archive_sha256"] == sha(frozen / "frozen.zip")
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    control, function = next(iter(requirements["native_functions"].items()))
    assert (frozen / "source" / control).read_bytes() == (
        HERE / "test_admin_native.py"
    ).read_bytes()
    tree = ast.parse((frozen / "source" / control).read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
    native_ast = {
        control + "::" + function: hashlib.sha256(
            ast.dump(node, include_attributes=False).encode()
        ).hexdigest()
    }
    binding = {
        "format": "p5.admin-native.bound.v1",
        "frozen": str(frozen),
        "head": manifest["head"],
        "archive_sha256": manifest["archive_sha256"],
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "file_count": manifest["file_count"],
        "native_ast": native_ast,
        "critical_pins": requirements["expected_critical_pins"],
        "control_kind": "native-Core-admin-peer",
    }
    requirements.update(
        expected_head=binding["head"],
        expected_file_count=binding["file_count"],
        expected_archive_sha256=binding["archive_sha256"],
        inspector_path=str(output / "owned_context_resource.py"),
    )
    spec = importlib.util.spec_from_file_location("admin_pure_inputs", HERE / "frozen_inputs.py")
    assert spec and spec.loader
    inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inputs)
    inputs.validate(frozen, binding, requirements)
    driver = constants(
        (HERE / "container_driver.py").read_text(encoding="utf-8"), {"BINDING": binding}
    )
    runner = constants(
        (HERE / "runner.py").read_text(encoding="utf-8"),
        {"BINDING": binding, "CONTAINER_DRIVER": driver},
    )
    output.mkdir()
    for name in ("frozen_inputs.py", "owned_context_resource.py", "judge_admin.py"):
        shutil.copyfile(HERE / name, output / name)
    for name, data in (
        ("container_driver.py", driver),
        ("runner.py", runner),
        ("requirements.json", json.dumps(requirements, indent=2) + "\n"),
    ):
        (output / name).write_bytes(data.encode("utf-8"))
    ast_proof = json.loads((HERE / "module-AST-proof.json").read_text(encoding="utf-8"))
    (output / "module-AST-proof.json").write_bytes(
        (json.dumps(ast_proof, indent=2) + "\n").encode()
    )
    proof = {
        "binding": binding,
        "runner_sha256": sha(output / "runner.py"),
        "inner_sha256": sha(output / "container_driver.py"),
        "inputs_sha256": sha(output / "frozen_inputs.py"),
        "requirements_sha256": sha(output / "requirements.json"),
        "module_AST_proof_sha256": sha(output / "module-AST-proof.json"),
    }
    (output / "frozen-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    prepared = {
        "state": "PREPARED_UNRUN",
        "native_executed": False,
        "phase_ready": False,
        "binding": binding,
        "artifacts": {p.name: sha(p) for p in output.iterdir() if p.is_file()},
        "command": [
            "C:/Python314/python.exe",
            "-I",
            "-B",
            str(output / "runner.py"),
            "--label",
            "P5-ADMIN-ROOT-FIRST",
        ],
        "scope": "Actual Core1001/AdminServerFactory/Store peer roundtrips; unused market/health DATA, no full-service/vault/ARM/phase acceptance",
    }
    (output / "PREPARED.json").write_bytes((json.dumps(prepared, indent=2) + "\n").encode())
    print(json.dumps(prepared, indent=2))


if __name__ == "__main__":
    main()
