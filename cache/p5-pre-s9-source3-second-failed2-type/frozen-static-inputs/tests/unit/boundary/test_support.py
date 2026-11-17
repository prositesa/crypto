"""The support code of the boundary test: name resolution, file discovery, linter plumbing."""

import ast
from pathlib import Path

import pytest

from tests.architecture.rules.contracts import (
    CONTRACTS,
    NOT_YET_ENFORCED,
    ROOT_PACKAGES,
    SATELLITES,
)
from tests.architecture.rules.linter import (
    BROKEN,
    KEPT,
    build_fixture_project,
    parse_output,
)
from tests.architecture.rules.sources import (
    SRC_ROOT,
    Resolver,
    Violation,
    argument,
    docstring_node,
    has_star_expansion,
    keyword_names,
    label_of,
    parse_source,
    python_files,
    scan_files,
)


def _expression(source: str) -> ast.expr:
    return ast.parse(source, mode="eval").body


def _call(source: str) -> ast.Call:
    node = _expression(source)
    assert isinstance(node, ast.Call)
    return node


@pytest.mark.parametrize(
    ("imports", "expression", "expected"),
    [
        ("import time", "time.time", "time.time"),
        ("import time as t", "t.time", "time.time"),
        ("from time import time", "time", "time.time"),
        ("from time import time as now", "now", "time.time"),
        ("from datetime import datetime", "datetime.now", "datetime.datetime.now"),
        ("import datetime", "datetime.datetime.now", "datetime.datetime.now"),
        ("import os.path", "os.path.join", "os.path.join"),
        ("import a.b as x", "x.c", "a.b.c"),
        ("", "open", "open"),
        ("", "obj.method", "obj.method"),
    ],
)
def test_resolver_follows_imports(imports: str, expression: str, expected: str) -> None:
    resolver = Resolver(ast.parse(imports))
    assert resolver.qualified(_expression(expression)) == expected


def test_resolver_returns_none_for_anything_that_is_not_a_name_chain() -> None:
    resolver = Resolver(ast.parse(""))
    assert resolver.qualified(_expression("f().x")) is None
    assert resolver.qualified(_expression("a[0]")) is None


def test_resolver_sees_function_local_imports() -> None:
    resolver = Resolver(ast.parse("def f():\n    import time\n"))
    assert resolver.qualified(_expression("time.time")) == "time.time"


def test_argument_finds_keyword_before_position() -> None:
    call = _call("f(1, 2, mode='x', encoding='y')")
    assert isinstance(argument(call, 0, "mode"), ast.Constant)
    keyword_value = argument(call, 0, "encoding")
    assert isinstance(keyword_value, ast.Constant)
    assert keyword_value.value == "y"
    assert argument(call, 5, "missing") is None
    assert argument(call, None, "missing") is None


def test_argument_does_not_guess_through_star_expansion() -> None:
    call = _call("f(*args)")
    assert argument(call, 0, "mode") is None
    assert has_star_expansion(call)
    assert has_star_expansion(_call("f(**kwargs)"))
    assert not has_star_expansion(_call("f(1, a=2)"))
    assert keyword_names(_call("f(a=1, **kw)")) == {"a"}


def test_docstring_node() -> None:
    assert docstring_node(ast.parse('"""Doc."""\nx = 1\n')) is not None
    assert docstring_node(ast.parse("x = 1\n")) is None
    assert docstring_node(ast.parse("1\n")) is None


def test_python_files_prunes_caches_and_other_trees(tmp_path: Path) -> None:
    for relative in (
        "src/pkg/a.py",
        "src/pkg/__pycache__/a.py",
        "src/pkg/.cache/b.py",
        "tests/t.py",
        "docs/d.py",
        "_wf/w.py",
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    found = [
        label_of(path, tmp_path) for path in python_files("src", "tests", "missing", base=tmp_path)
    ]
    assert found == ["src/pkg/a.py", "tests/t.py"]


def test_scan_files_honours_the_exemption_and_sorts(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("y = 2\n", encoding="utf-8")

    def scanner(tree: ast.Module, label: str) -> list[Violation]:
        return [Violation(label, 1, "T-1", "seen") for _ in tree.body]

    files = [tmp_path / "b.py", tmp_path / "a.py"]
    assert [v.path for v in scan_files(scanner, files, tmp_path)] == ["a.py", "b.py"]
    assert [v.path for v in scan_files(scanner, files, tmp_path, frozenset({"a.py"}))] == ["b.py"]


def test_parse_source_honours_a_declared_encoding() -> None:
    source = "# -*- coding: latin-1 -*-\nx = '\xe9'\n".encode("latin-1")
    assert isinstance(parse_source(source, "latin.py"), ast.Module)


def test_violation_renders_path_line_rule_and_detail() -> None:
    assert Violation("a/b.py", 3, "R-1", "why").render() == "a/b.py:3 [R-1] why"


# --- linter plumbing -----------------------------------------------------------------------


def test_parse_output_reads_verdicts_and_graph_size() -> None:
    text = (
        "Analyzed 64 files, 79 dependencies.\r\n"
        "----------------------------------\r\n"
        "\r\n"
        "AR-R-01: satellites never import the core KEPT\r\n"
        "AR-D-01: layers (L0) BROKEN\r\n"
        "\r\n"
        "Contracts: 1 kept, 1 broken.\r\n"
    )
    run = parse_output(text, 1)
    assert run.verdicts == {
        "AR-R-01: satellites never import the core": KEPT,
        "AR-D-01: layers (L0)": BROKEN,
    }
    assert (run.files, run.edges, run.returncode) == (64, 79, 1)
    assert run.broken() == {"AR-D-01: layers (L0)"}


def test_parse_output_of_garbage_has_no_verdicts() -> None:
    run = parse_output("Traceback (most recent call last):\nValueError: boom\n", 1)
    assert run.verdicts == {}
    assert run.files == 0


def test_the_fixture_project_mirrors_every_package_as_an_empty_file(tmp_path: Path) -> None:
    build_fixture_project(tmp_path, {"trader_shim/leak.py": "import trader\n"})
    mirrored = {
        path.relative_to(tmp_path / "src").as_posix(): path.read_text(encoding="utf-8")
        for path in (tmp_path / "src").rglob("*.py")
    }
    real = {init.relative_to(SRC_ROOT).as_posix() for init in SRC_ROOT.rglob("__init__.py")}
    assert set(mirrored) == real | {"trader_shim/leak.py"}
    assert {text for name, text in mirrored.items() if name.endswith("__init__.py")} == {""}
    assert mirrored["trader_shim/leak.py"] == "import trader\n"
    assert (tmp_path / "pyproject.toml").is_file()


# --- the contract table --------------------------------------------------------------------


def test_contract_ids_and_names_are_unique() -> None:
    assert len({spec.contract_id for spec in CONTRACTS}) == len(CONTRACTS)
    assert len({spec.name for spec in CONTRACTS}) == len(CONTRACTS)


def test_every_fixture_is_valid_python_under_a_known_package() -> None:
    for spec in CONTRACTS:
        for relative, text in spec.fixture.items():
            ast.parse(text)
            assert relative.endswith(".py")
            assert relative.split("/")[0] in ROOT_PACKAGES, spec.contract_id


def test_every_fixture_adds_a_statement_that_could_break_a_contract() -> None:
    for spec in CONTRACTS:
        imports = [
            node
            for text in spec.fixture.values()
            for node in ast.walk(ast.parse(text))
            if isinstance(node, ast.Import | ast.ImportFrom)
        ]
        assert imports, spec.contract_id


def test_the_satellite_set_is_the_five_satellite_processes() -> None:
    satellites = SATELLITES
    assert satellites == {
        "trader_harness",
        "trader_shim",
        "trader_ctl",
        "trader_dash",
        "trader_lab",
    }


def test_deferred_rules_are_unique() -> None:
    assert len({deferred.rule_id for deferred in NOT_YET_ENFORCED}) == len(NOT_YET_ENFORCED)
