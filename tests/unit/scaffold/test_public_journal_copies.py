"""The archival workers keep their own copies of the recorder helpers they use.

LIVE-DESIGN 11, step L0: public_liquidation_recorder.py and public_deribit_recorder.py no
longer load the recorder file at run time, so a recorder deploy cannot change them without
their own release and restart. Each copy stays AST-identical to the recorder's definition.
"""

from __future__ import annotations

import ast
import copy
import functools
import urllib.parse
from pathlib import Path

import pytest
from scripts import public_deribit_recorder, public_liquidation_recorder, public_market_recorder

RECORDER = "public_market_recorder.py"
RECORDER_MODULE = "public_market_recorder"
LIQUIDATION = "public_liquidation_recorder.py"
DERIBIT = "public_deribit_recorder.py"
# Real imports, not paths: the pre-gate selects affected tests by import statements, so a
# change to the recorder or to either copy always runs this pin in its focused legs.
MODULES = {
    RECORDER: public_market_recorder,
    LIQUIDATION: public_liquidation_recorder,
    DERIBIT: public_deribit_recorder,
}
JOURNAL = (
    "NAME",
    "FLOOR_EXTRA_BYTES",
    "now_ms",
    "monotonic_s",
    "canonical",
    "fsync_directory",
    "durable_directory",
    "publish_bytes",
    "Journal",
)
COPIES = {
    LIQUIDATION: (*JOURNAL, "PublicHTTP._get", "PublicRefusalError"),
    DERIBIT: JOURNAL,
}
# The liquidation worker already names its own subscription refusal PublicRefusalError.
RENAMED = {LIQUIDATION: {"PublicRefusalError": "PublicAPIRefusalError"}}
# HOSTS differs on purpose: each worker keeps only the hosts it reads (checked below).
OWN_VALUE = frozenset({"HOSTS"})
LOADERS = frozenset(
    {"spec_from_file_location", "module_from_spec", "exec_module", "import_module", "__import__"}
)
FORMER_LOAD = """
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "public_liquidation_journal", Path(__file__).with_name("public_market_recorder.py")
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
"""


@functools.cache
def _tree(name: str) -> ast.Module:
    module_file = MODULES[name].__file__
    assert module_file is not None
    path = Path(module_file)
    assert path.name == name
    return ast.parse(path.read_text(encoding="utf-8"), name)


def _bound(node: ast.stmt) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        return node.targets[0].id
    return None


def _definition(tree: ast.Module, dotted: str) -> ast.stmt:
    body: list[ast.stmt] = tree.body
    *owners, name = dotted.split(".")
    for owner in owners:
        holders = [node for node in body if isinstance(node, ast.ClassDef) and node.name == owner]
        assert len(holders) == 1, dotted
        body = holders[0].body
    found = [node for node in body if _bound(node) == name]
    assert len(found) == 1, dotted
    return found[0]


def _renamed(node: ast.stmt, names: dict[str, str]) -> ast.stmt:
    renamed = copy.deepcopy(node)
    for item in ast.walk(renamed):
        if isinstance(item, ast.Name):
            item.id = names.get(item.id, item.id)
        elif isinstance(item, ast.ClassDef):
            item.name = names.get(item.name, item.name)
    return renamed


def _expected(worker: str, dotted: str) -> str:
    names = RENAMED.get(worker, {})
    node = _renamed(_definition(_tree(RECORDER), dotted), names)
    return ast.dump(node, include_attributes=False)


def _copied(worker: str, dotted: str) -> ast.stmt:
    owner, _, rest = dotted.partition(".")
    owner = RENAMED.get(worker, {}).get(owner, owner)
    return _definition(_tree(worker), f"{owner}.{rest}" if rest else owner)


def _loads(tree: ast.Module) -> list[str]:
    """Every way a module could still import or load the recorder file at run time."""
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(
                f"import {alias.name}"
                for alias in node.names
                if alias.name.split(".")[0] == "importlib" or RECORDER_MODULE in alias.name
            )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = ", ".join(alias.name for alias in node.names)
            if module.split(".")[0] == "importlib" or RECORDER_MODULE in f"{module} {names}":
                found.append(f"from {module} import {names}")
        elif isinstance(node, ast.Attribute) and node.attr in LOADERS:
            found.append(f"attribute {node.attr}")
        elif isinstance(node, ast.Name) and node.id in LOADERS:
            found.append(f"name {node.id}")
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and RECORDER_MODULE in node.value
        ):
            found.append(f"literal {node.value!r}")
    return found


@pytest.mark.parametrize(
    ("worker", "dotted"), [(worker, dotted) for worker, names in COPIES.items() for dotted in names]
)
def test_each_copy_is_ast_identical_to_the_recorder(worker: str, dotted: str) -> None:
    copied = ast.dump(_copied(worker, dotted), include_attributes=False)
    assert copied == _expected(worker, dotted)


@pytest.mark.parametrize("worker", sorted(COPIES))
def test_every_recorder_name_a_copy_uses_is_copied_too(worker: str) -> None:
    recorder_names = {name for node in _tree(RECORDER).body if (name := _bound(node)) is not None}
    used = {
        item.id
        for dotted in COPIES[worker]
        for item in ast.walk(_definition(_tree(RECORDER), dotted))
        if isinstance(item, ast.Name)
    }
    copied = {dotted.split(".")[0] for dotted in COPIES[worker]}
    assert (used & recorder_names) - copied <= OWN_VALUE


def test_liquidation_hosts_keep_only_the_recorders_bybit_host() -> None:
    hosts = _definition(_tree(LIQUIDATION), "HOSTS")
    recorder_hosts = _definition(_tree(RECORDER), "HOSTS")
    catalogue = _definition(_tree(LIQUIDATION), "BYBIT_HTTP")
    assert isinstance(hosts, ast.Assign)
    assert isinstance(recorder_hosts, ast.Assign)
    assert isinstance(catalogue, ast.Assign)
    own = ast.literal_eval(hosts.value)
    assert own == {"bybit": ast.literal_eval(recorder_hosts.value)["bybit"]}
    split = urllib.parse.urlsplit(ast.literal_eval(catalogue.value))
    assert (split.scheme, split.netloc) == ("https", urllib.parse.urlsplit(own["bybit"]).netloc)


@pytest.mark.parametrize("worker", sorted(COPIES))
def test_the_worker_no_longer_imports_or_loads_the_recorder(worker: str) -> None:
    assert _loads(_tree(worker)) == []


def test_the_load_check_flags_the_former_run_time_load_and_imports() -> None:
    assert sorted(_loads(ast.parse(FORMER_LOAD))) == [
        "attribute exec_module",
        "attribute module_from_spec",
        "attribute spec_from_file_location",
        "import importlib.util",
        "literal 'public_market_recorder.py'",
    ]
    imports = (
        "from scripts import public_market_recorder as shared\n"
        "import scripts.public_market_recorder\n"
    )
    assert _loads(ast.parse(imports)) == [
        "from scripts import public_market_recorder",
        "import scripts.public_market_recorder",
    ]


def test_a_changed_copy_no_longer_matches_the_recorder() -> None:
    copied = _copied(DERIBIT, "Journal")
    changed = copy.deepcopy(copied)
    hits = 0
    for item in ast.walk(changed):
        if isinstance(item, ast.Constant) and item.value == "invalid journal area":
            item.value = "changed journal area"
            hits += 1
    assert hits == 1
    assert ast.dump(copied, include_attributes=False) == _expected(DERIBIT, "Journal")
    assert ast.dump(changed, include_attributes=False) != _expected(DERIBIT, "Journal")
