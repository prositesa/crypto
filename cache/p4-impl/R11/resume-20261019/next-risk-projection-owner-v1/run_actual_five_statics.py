"""Future root-invoked target statics only; never imports product or runs tests."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

TARGETS = (
    "src/trader_domain/paper_config.py",
    "src/trader/risk/paper_config.py",
    "src/trader/admin/ctl/virtual_account.py",
    "tests/unit/risk/test_paper_config_source.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
)
PLAN_SCHEMA = "same-r11-next-risk-projection-actual-five-static-plan-v1"
CACHE = ".cache/p4-impl/R11/resume-20261019"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_path(root: Path, name: str) -> Path:
    result = (root / name).resolve(strict=True)
    if not result.is_relative_to(root):
        raise ValueError("input must remain inside the canonical project")
    return result


def pinned_json(root: Path, row: dict[str, object]) -> dict[str, object]:
    path = row["path"]
    expected = row["sha256"]
    if type(path) is not str or type(expected) is not str or len(expected) != 64:
        raise ValueError("record path and explicit SHA are required")
    raw = local_path(root, path).read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"pinned record changed: {path}")
    result = json.loads(raw)
    if type(result) is not dict:
        raise TypeError("records must contain a JSON object")
    return result


def function_rows(data: bytes) -> dict[str, dict[str, str]]:
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    rows: dict[str, dict[str, str]] = {}

    def walk(node: ast.AST, prefix: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                    source = "".join(lines[start - 1 : child.end_lineno])
                    rows[name] = {
                        "ast": ast.dump(child, include_attributes=False),
                        "source": source,
                    }
                walk(child, name + ".")
            else:
                walk(child, prefix)

    walk(ast.parse(text))
    return rows


def preservation(before: bytes, after: bytes) -> dict[str, object]:
    old, new = function_rows(before), function_rows(after)
    shared = old.keys() & new.keys()
    return {
        "changed_ast": sorted(k for k in shared if old[k]["ast"] != new[k]["ast"]),
        "changed_source": sorted(k for k in shared if old[k]["source"] != new[k]["source"]),
        "removed": sorted(old.keys() - new.keys()),
        "added": sorted(new.keys() - old.keys()),
        "old_function_count": len(old),
        "old_unchanged_ast_count": sum(old[k]["ast"] == new[k]["ast"] for k in shared),
        "old_unchanged_source_count": sum(old[k]["source"] == new[k]["source"] for k in shared),
    }


def current_head(root: Path) -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, check=True)
    return result.stdout.decode("ascii").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve(strict=True)
    plan = pinned_json(root, {"path": args.plan, "sha256": args.plan_sha256})
    if plan.get("schema") != PLAN_SCHEMA or plan.get("ready_for_root_execution") is not True:
        raise ValueError("an explicit finalized root-adopted plan is required")
    adoption = pinned_json(root, plan["adoption"])
    pinned_json(root, plan["claim"])
    epoch = pinned_json(root, plan["epoch"])
    if (
        adoption.get("claimHead") != plan["claim_head"]
        or epoch.get("head") != plan["expected_head"]
        or current_head(root) != plan["expected_head"]
    ):
        raise ValueError("claim/adoption/current source epoch does not match the plan")
    targets = plan["targets"]
    if type(targets) is not list or tuple(row["path"] for row in targets) != TARGETS:
        raise ValueError("only the exact five claimed paths in canonical order may run")
    applied = adoption["apply"]
    if (
        type(applied) is not list
        or len(applied) != len(TARGETS)
        or {row["target"] for row in applied} != set(TARGETS)
    ):
        raise ValueError("root adoption must explicitly apply exactly these five paths")
    before_checks = []
    snapshots: dict[str, bytes] = {}
    for row in targets:
        canonical = row["path"]
        raw = local_path(root, canonical).read_bytes()
        before = local_path(root, row["before_file"]).read_bytes()
        if digest(before) != row["before_sha256"]:
            raise ValueError(f"preserved source preimage changed: {canonical}")
        if digest(raw) != row["sha256"] or len(raw) != row["bytes"]:
            raise ValueError(f"current target does not match adopted bytes: {canonical}")
        if epoch["files"][canonical] != {"bytes": len(raw), "sha256": digest(raw)}:
            raise ValueError(f"target is not part of the claimed source epoch: {canonical}")
        adopted = next(item for item in applied if item["target"] == canonical)
        if adopted["before"] != digest(before) or adopted["after"] != digest(raw):
            raise ValueError(f"root adoption before/after mismatch: {canonical}")
        found = preservation(before, raw)
        if found != row["preservation"]:
            raise ValueError(f"old function/source preservation mismatch: {canonical}")
        before_checks.append({"path": canonical, "sha256": digest(raw), "preservation": found})
        snapshots[canonical] = raw
    config = (root / "pyproject.toml").read_bytes()
    if epoch["files"]["pyproject.toml"]["sha256"] != digest(config):
        raise ValueError("tool configuration differs from the claimed source epoch")
    output = (root / args.output).resolve()
    if not output.is_relative_to((root / CACHE).resolve()) or output.exists():
        raise ValueError("output must be a new exclusive evidence directory inside shared cache")
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    python = str(root / ".venv/Scripts/python.exe")
    for index, canonical in enumerate(TARGETS):
        for name, options in (
            ("ruff-check", ["check", "--output-format", "json"]),
            ("ruff-format", ["format", "--check"]),
        ):
            command = [
                python,
                "-I",
                "-m",
                "ruff",
                *options,
                "--config",
                str(root / "pyproject.toml"),
                "--stdin-filename",
                str(root / canonical),
                "-",
            ]
            result = subprocess.run(
                command, input=snapshots[canonical], capture_output=True, cwd=root
            )
            prefix = f"{index}-{name}"
            (output / f"{prefix}.stdout").write_bytes(result.stdout)
            (output / f"{prefix}.stderr").write_bytes(result.stderr)
            checks.append(
                {
                    "name": prefix,
                    "command": command,
                    "exit": result.returncode,
                    "stdout_sha256": digest(result.stdout),
                    "stderr_sha256": digest(result.stderr),
                }
            )
    command = [
        python,
        "-I",
        "-m",
        "mypy",
        "--strict",
        "--follow-imports=silent",
        "--config-file",
        str(root / "pyproject.toml"),
        "--cache-dir",
        str(output / "mypy-cache"),
        *TARGETS,
    ]
    result = subprocess.run(command, capture_output=True, cwd=root)
    (output / "strict-target-mypy.stdout").write_bytes(result.stdout)
    (output / "strict-target-mypy.stderr").write_bytes(result.stderr)
    checks.append(
        {
            "name": "strict-target-mypy",
            "command": command,
            "exit": result.returncode,
            "stdout_sha256": digest(result.stdout),
            "stderr_sha256": digest(result.stderr),
        }
    )
    unchanged = all(local_path(root, key).read_bytes() == value for key, value in snapshots.items())
    pinned_json(root, {"path": args.plan, "sha256": args.plan_sha256})
    records_unchanged = all(
        pinned_json(root, plan[key]) is not None for key in ("adoption", "claim", "epoch")
    )
    passed = (
        unchanged
        and records_unchanged
        and current_head(root) == plan["expected_head"]
        and (root / "pyproject.toml").read_bytes() == config
        and all(row["exit"] == 0 for row in checks)
    )
    receipt = {
        "schema": "same-r11-next-risk-projection-actual-five-static-result-v1",
        "plan_sha256": args.plan_sha256,
        "head": plan["expected_head"],
        "claim_head": plan["claim_head"],
        "before_checks": before_checks,
        "checks": checks,
        "actual_five_unchanged": unchanged,
        "pass": passed,
        "scope": "Exact five target statics only. Imported-only errors are not a full gate verdict.",
        "functional_tests_executed": False,
        "full_gate_or_feature_acceptance": False,
    }
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pass": passed, "receipt": str(output / "receipt.json")}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
