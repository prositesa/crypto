"""Private proposal: refuse only a proven declared pytest entry mismatch.

This is not a pytest plugin or runtime/plugin certification. It imports no
product or test modules. Unknown extension/configuration semantics are allowed
as UNKNOWN, never treated as a failed product test. Candidate working-tree
bytes are inspected after checking the exact base HEAD; the old committed test
body is not a reason to refuse a repaired candidate before its commit.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shlex
import subprocess
import tomllib
from pathlib import Path


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def test_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
        raise ValueError("expected repository-relative test Python path")
    normalized = path.as_posix()
    if not normalized.startswith("tests/") or not normalized.endswith(".py"):
        raise ValueError("expected repository-relative test Python path")
    return normalized


def candidate_paths(repo: Path, explicit: list[str]) -> list[str]:
    if explicit:
        return sorted({test_path(value) for value in explicit})
    changed = git(repo, "diff", "--name-only", "-z", "HEAD", "--", "tests")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "tests")
    return sorted(
        {
            name
            for name in (changed + untracked).decode("utf-8", "strict").split("\0")
            if name.startswith("tests/") and name.endswith(".py")
        }
    )


def marker_name(node: ast.expr) -> str | None:
    function = node.func if isinstance(node, ast.Call) else node
    if (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Attribute)
        and isinstance(function.value.value, ast.Name)
        and function.value.value.id == "pytest"
        and function.value.attr == "mark"
    ):
        return function.attr
    return None


def configured_contract(config: dict) -> tuple[bool, set[str], list[str]]:
    unknown: list[str] = []
    pytest = config.get("tool", {}).get("pytest", {}).get("ini_options", {})
    if not isinstance(pytest, dict):
        return False, set(), ["unknown pytest configuration"]
    addopts = pytest.get("addopts", [])
    if isinstance(addopts, str):
        addopts = shlex.split(addopts)
    if not isinstance(addopts, list) or not all(isinstance(item, str) for item in addopts):
        return False, set(), ["dynamic pytest addopts"]
    if any(
        item in {"-p", "-c", "-o"} or item.startswith(("-p", "--override-ini", "--confcutdir"))
        for item in addopts
    ):
        unknown.append("explicit plugin/config override")
    if any(name.startswith(("asyncio_", "anyio_", "trio_")) for name in pytest):
        unknown.append("declared async plugin configuration")
    project = config.get("project", {})
    if project.get("entry-points", {}).get("pytest11"):
        unknown.append("declared custom pytest entry point")
    for group in project.get("optional-dependencies", {}).values():
        if isinstance(group, list) and any(
            isinstance(item, str)
            and item.lower().startswith("pytest-")
            and not item.lower().startswith("pytest-cov")
            for item in group
        ):
            unknown.append("declared custom pytest plugin dependency")
    markers = pytest.get("markers", [])
    if not isinstance(markers, list) or not all(isinstance(item, str) for item in markers):
        unknown.append("dynamic marker registration")
        markers = []
    names = {item.split(":", 1)[0].split("(", 1)[0].strip() for item in markers}
    strict = "--strict-markers" in addopts or pytest.get("strict_markers") is True
    return strict, names, unknown


def directory_marker_hook(node: ast.FunctionDef) -> bool:
    """Recognize harmless directory-marker effects, not a source fingerprint.

    Any unknown call or effect falls back to UNKNOWN. This accepts the current
    ordinary Path/relative-directory/add_marker hook without granting arbitrary
    collection hooks the semantics of that hook.
    """
    if node.decorator_list:
        return False
    directory_names = {
        assignment.targets[0].id
        for assignment in ast.walk(node)
        if isinstance(assignment, ast.Assign)
        and len(assignment.targets) == 1
        and isinstance(assignment.targets[0], ast.Name)
        and isinstance(assignment.value, ast.Subscript)
        and isinstance(assignment.value.value, ast.Attribute)
        and assignment.value.value.attr == "parts"
        and isinstance(assignment.value.slice, ast.Constant)
        and assignment.value.slice.value == 0
    }
    for child in ast.walk(node):
        if isinstance(child, (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom, ast.Await)):
            return False
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                if child.func.id not in {"Path", "str", "getattr"}:
                    return False
            elif isinstance(child.func, ast.Attribute):
                if child.func.attr not in {"resolve", "relative_to", "add_marker"}:
                    return False
                if child.func.attr == "add_marker":
                    if len(child.args) != 1 or child.keywords:
                        return False
                    mark = child.args[0]
                    if not (
                        isinstance(mark, ast.Call)
                        and isinstance(mark.func, ast.Name)
                        and mark.func.id == "getattr"
                        and len(mark.args) == 2
                        and ast.unparse(mark.args[0]) == "pytest.mark"
                        and isinstance(mark.args[1], ast.Name)
                        and mark.args[1].id in directory_names
                    ):
                        return False
            else:
                return False
        if isinstance(child, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = child.targets if isinstance(child, ast.Assign) else [child.target]
            if any(not isinstance(target, ast.Name) for target in targets):
                return False
        if isinstance(child, ast.Attribute) and child.attr in {
            "obj",
            "function",
            "_obj",
            "__code__",
            "__wrapped__",
        }:
            return False
    return True


def extension_reasons(source: str, *, conftest: bool) -> list[str]:
    tree = ast.parse(source)
    unknown: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(target, ast.Name) and target.id == "pytest_plugins" for target in targets
            ):
                try:
                    plugins = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    plugins = True
                if plugins:
                    unknown.append("custom pytest_plugins")
        if conftest and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("pytest_") and not (
                isinstance(node, ast.FunctionDef)
                and node.name == "pytest_collection_modifyitems"
                and directory_marker_hook(node)
            ):
                unknown.append("custom pytest hook")
            if any(
                isinstance(decorator, ast.Call)
                and any(keyword.arg == "autouse" for keyword in decorator.keywords)
                for decorator in node.decorator_list
            ):
                unknown.append("autouse fixture may extend entry semantics")
    return unknown


def inspect_candidate(
    path: str, source: str, strict: bool, markers: set[str], extensions: list[str]
) -> tuple[list[dict], list[dict]]:
    tree = ast.parse(source, filename=path)
    refusals: list[dict] = []
    unknown: list[dict] = []
    local_extensions = extensions + extension_reasons(source, conftest=False)
    module_markers: list[ast.expr] = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "pytestmark" for target in node.targets
        ):
            module_markers += (
                list(node.value.elts)
                if isinstance(node.value, (ast.List, ast.Tuple))
                else [node.value]
            )
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name.startswith("test_")
            for item in node.body
        ):
            unknown.append(
                {"path": path, "line": node.lineno, "reasons": ["class collection semantics"]}
            )
        if not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef)
        ) or not node.name.startswith("test_"):
            continue
        decorators = [*module_markers, *node.decorator_list]
        names = [marker_name(decorator) for decorator in decorators]
        reasons = list(local_extensions)
        if any(name is None for name in names):
            reasons.append("unknown decorator/wrapper")
        if any(name in {"skip", "skipif", "xfail"} for name in names):
            reasons.append("declared conditional/nonexecuting test")
        for decorator in decorators:
            if marker_name(decorator) == "parametrize" and (
                not isinstance(decorator, ast.Call)
                or len(decorator.args) < 2
                or not isinstance(decorator.args[1], (ast.List, ast.Tuple, ast.Set))
                or not decorator.args[1].elts
            ):
                reasons.append("parameter rows may be empty/nonexecuting")
        if reasons:
            unknown.append(
                {
                    "path": path,
                    "line": node.lineno,
                    "test": node.name,
                    "reasons": sorted(set(reasons)),
                }
            )
            continue
        if strict and "asyncio" in names and "asyncio" not in markers:
            refusals.append(
                {
                    "path": path,
                    "line": node.lineno,
                    "test": node.name,
                    "reason": "UNREGISTERED_ASYNCIO_MARKER",
                }
            )
        elif isinstance(node, ast.AsyncFunctionDef):
            refusals.append(
                {
                    "path": path,
                    "line": node.lineno,
                    "test": node.name,
                    "reason": "STOCK_PYTEST_ASYNC_ENTRY",
                }
            )
    return refusals, unknown


def self_test() -> None:
    config = {
        "tool": {
            "pytest": {
                "ini_options": {"addopts": ["--strict-markers"], "markers": ["unit: native tests"]}
            }
        }
    }
    strict, markers, extensions = configured_contract(config)
    cases = [
        ("async def test_plain():\n    pass\n", True, False),
        ("@pytest.mark.asyncio\nasync def test_marked():\n    pass\n", True, False),
        ("def test_sync():\n    asyncio.run(case())\n", False, False),
        ("@custom_wrapper\nasync def test_custom():\n    pass\n", False, True),
        ("@pytest.mark.skip\nasync def test_skip():\n    pass\n", False, True),
        ("@pytest.mark.parametrize('x', [])\nasync def test_empty(x):\n    pass\n", False, True),
        (
            "@pytest.mark.parametrize('x', [1, 2])\ndef test_wrapped(x, fixture):\n    run_case(case(x, fixture))\n",
            False,
            False,
        ),
    ]
    for source, refused, undecided in cases:
        failures, unknown = inspect_candidate(
            "tests/test_fixture.py", source, strict, markers, extensions
        )
        assert bool(failures) is refused and bool(unknown) is undecided
    bare = "async def test_plain():\n    pass\n"
    for conftest in (
        "pytest_plugins = ['unknown.valid.plugin']\n",
        "def pytest_pyfunc_call(item):\n    return custom_async(item)\n",
        "def pytest_collection_modifyitems(items):\n    custom_wrap(items)\n",
        "def pytest_collection_modifyitems(items):\n    for item in items:\n        item.add_marker(pytest.mark.anyio)\n",
        "def pytest_collection_modifyitems(items):\n    for item in items:\n        top = 'anyio'\n        item.add_marker(getattr(pytest.mark, top))\n",
    ):
        failures, unknown = inspect_candidate(
            "tests/test_fixture.py",
            bare,
            strict,
            markers,
            extension_reasons(conftest, conftest=True),
        )
        assert not failures and unknown
    async_config = {"tool": {"pytest": {"ini_options": {"asyncio_mode": "auto"}}}}
    s, m, ext = configured_contract(async_config)
    failures, unknown = inspect_candidate("tests/test_fixture.py", bare, s, m, ext)
    assert not failures and unknown
    # An old bad base body is not analyzed instead of repaired candidate bytes.
    bad_base = bare
    repaired_candidate = (
        "async def _case(x):\n    pass\ndef test_plain(x):\n    run_case(_case(x))\n"
    )
    assert inspect_candidate("tests/test_fixture.py", bad_base, strict, markers, [])[0]
    assert inspect_candidate("tests/test_fixture.py", repaired_candidate, strict, markers, []) == (
        [],
        [],
    )
    plugin_config = {"project": {"optional-dependencies": {"dev": ["pytest-custom-async==1"]}}}
    s, m, ext = configured_contract(plugin_config)
    assert inspect_candidate("tests/test_fixture.py", bare, s, m, ext)[1]
    directory_hook = (
        "def pytest_collection_modifyitems(config, items):\n"
        "    for item in items:\n"
        "        relative = Path(str(item.path)).resolve().relative_to(TESTS_ROOT)\n"
        "        top = relative.parts[0]\n"
        "        item.add_marker(getattr(pytest.mark, top))\n"
    )
    assert not extension_reasons(directory_hook, conftest=True)
    print(
        json.dumps(
            {"status": "PASS", "tool_only": True, "product_imports": False, "synthetic_cases": 17}
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--head")
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.repo is None or not args.head:
        parser.error("--repo and exact --head are required")
    repo = args.repo.resolve(strict=True)
    actual = git(repo, "rev-parse", "HEAD").decode("ascii").strip()
    if actual != args.head:
        print(json.dumps({"status": "REFUSED_HEAD", "reason": "base HEAD moved"}))
        return 2
    paths = candidate_paths(repo, args.path)
    unknown_config: list[str] = []
    for name in ("pytest.ini", ".pytest.ini", "tox.ini", "setup.cfg"):
        if (repo / name).exists():
            unknown_config.append("alternate pytest configuration")
    if any(os.environ.get(name) for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS")):
        unknown_config.append("environment pytest extension")
    try:
        config = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
        strict, markers, reasons = configured_contract(config)
        unknown_config += reasons
    except (OSError, ValueError, TypeError, AttributeError):
        strict, markers = False, set()
        unknown_config.append("pytest configuration unavailable")
    refusals: list[dict] = []
    unknown: list[dict] = []
    for name in paths:
        path = repo / name
        if not path.exists():
            continue  # A removed test is not a candidate test entry.
        if not path.resolve().is_relative_to(repo):
            unknown.append({"path": name, "reasons": ["external candidate source"]})
            continue
        reasons = list(unknown_config)
        ancestors = [repo]
        current = path.parent
        while current != repo:
            ancestors.append(current)
            current = current.parent
        for directory in ancestors:
            conftest = directory / "conftest.py"
            if conftest.exists():
                try:
                    reasons += extension_reasons(
                        conftest.read_text(encoding="utf-8"), conftest=True
                    )
                except (OSError, ValueError, SyntaxError):
                    reasons.append("unknown conftest")
        try:
            failed, undecided = inspect_candidate(
                name, path.read_text(encoding="utf-8"), strict, markers, reasons
            )
            refusals += failed
            unknown += undecided
        except (OSError, ValueError, SyntaxError):
            unknown.append({"path": name, "reasons": ["candidate AST unavailable"]})
    status = "REFUSED" if refusals else "UNKNOWN" if unknown else "PASS"
    print(
        json.dumps(
            {
                "status": status,
                "private_proposal": True,
                "head": actual,
                "candidate_paths": paths,
                "failures": refusals,
                "unknown_allowed": unknown,
                "product_imports": False,
            }
        )
    )
    return 1 if refusals else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(json.dumps({"status": "TOOL_ERROR", "error_type": type(error).__name__}))
        raise SystemExit(2) from error
