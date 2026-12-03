"""R12: risk ctl has no credential capability and ctl never persists a ceiling.

Phase 4 PLAN R12 (1198) and AMENDMENT 8 R12 (1783): no vault, signed read or write verb
on risk; no ctl command writes a ceiling. Public market transports and an offline
CeilingView/--limits overlay are readers, not ceiling writers. Imports are inspected
without importing production modules, including imports inside functions and literal
 dynamic imports. The graph walks executable dependency imports (including package
 initializers), not TYPE_CHECKING or optional factory bodies. A fresh interpreter
 then checks what the exercised path actually loaded, including lazy factory imports.

The writer scan follows local aliases of protected keys/rows into persistence and
mutation calls. It deliberately permits construction/validation of immutable offline
copies. This is a static tripwire, not a claim to solve arbitrary Python data flow.
"""

import ast
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Final, cast

import pytest

from tests.architecture.rules.imports import collect_imports
from tests.architecture.rules.sources import SRC_ROOT, Resolver, Violation

CTL: Final = "trader.admin.ctl"
RISK_MODULES: Final = frozenset({f"{CTL}.risk", f"{CTL}.risk_render", f"{CTL}.risk_wiring"})
IMPORT_RULE: Final = "CTL-RISK-CREDENTIAL"
WRITE_RULE: Final = "CTL-CEILING-WRITE"
UNKNOWN_IMPORT_RULE: Final = "CTL-RISK-DYNAMIC-IMPORT"
_CREDENTIAL_PARTS: Final = frozenset({"vault", "signing", "signer", "read_adapter"})
_SIGNED_NAMES: Final = frozenset(
    {"RequestSigner", "SigningKey", "Ed25519SigningKey", "Base64SigningKey", "RawSigner"}
)
_PERSIST: Final = frozenset(
    {
        "set", "put", "write", "write_text", "write_bytes", "update", "insert", "upsert",
        "execute", "executemany",
        "set_value", "set_config", "set_setting", "set_ceiling", "write_ceiling",
        "update_ceiling", "set_limit", "save", "persist", "commit_config",
    }
)  # fmt: skip
_REFLECTIVE_WRITERS: Final = frozenset(
    {"setattr", "delattr", "object.__setattr__", "object.__delattr__"}
)


@dataclass(frozen=True)
class Source:
    """An unexecuted module, indexed by its import name."""

    label: str
    text: str
    package: bool = False


@cache
def _sources() -> dict[str, Source]:
    found: dict[str, Source] = {}
    for path in sorted(SRC_ROOT.rglob("*.py")):
        relative = path.relative_to(SRC_ROOT)
        if "__pycache__" in relative.parts:
            continue
        parts = list(relative.with_suffix("").parts)
        package = parts[-1] == "__init__"
        if package:
            parts.pop()
        found[".".join(parts)] = Source(
            f"src/{relative.as_posix()}", path.read_text(encoding="utf-8"), package
        )
    return found


def _forbidden(name: str) -> bool:
    parts = name.split(".")
    return (
        parts[0] in {"trader_safebox", "cryptography"}
        or bool(_CREDENTIAL_PARTS.intersection(parts))
        or bool(_SIGNED_NAMES.intersection(parts))
    )


class _ExecutableImports(ast.NodeTransformer):
    """Dependency imports executed while loading a module, not optional factory bodies."""

    def __init__(self, resolver: Resolver) -> None:
        self.resolver = resolver

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node.body = []
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        node.body = []
        return self.generic_visit(node)

    def visit_If(self, node: ast.If) -> ast.AST:
        if self.resolver.qualified(node.test) in {"typing.TYPE_CHECKING", "TYPE_CHECKING"}:
            node.body = []
        return self.generic_visit(node)


def _references(
    module: str, source: Source, *, deferred: bool
) -> tuple[list[tuple[str, int]], list[int]]:
    tree = ast.parse(source.text, filename=source.label)
    if not deferred:
        tree = cast("ast.Module", _ExecutableImports(Resolver(tree)).visit(tree))
    refs, unknown = collect_imports(tree)
    imports = [(ref.module, ref.line) for ref in refs]
    # Ruff independently forbids relative imports. Resolve them here too so a seeded
    # credential cannot evade this rule merely by spelling its import relatively.
    package = module if source.package else module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            parent = package.split(".")[: len(package.split(".")) - node.level + 1]
            base = ".".join([*parent, *([node.module] if node.module else [])])
            imports.append((base, node.lineno))
            imports.extend((f"{base}.{alias.name}", node.lineno) for alias in node.names)
        elif isinstance(node, ast.Attribute) and node.attr in _SIGNED_NAMES | {"read_adapter"}:
            imports.append((node.attr, node.lineno))
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "read_adapter"
        ):
            imports.append(("read_adapter", node.lineno))
    return imports, unknown


def credential_findings(
    sources: Mapping[str, Source], roots: Sequence[str], *, transitive: bool
) -> list[Violation]:
    """Credential imports/calls of roots, and optionally their project dependency closure."""
    pending = list(roots)
    seen: set[str] = set()
    findings: set[Violation] = set()
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        source = sources.get(module)
        if source is None:
            continue
        references, unknown = _references(module, source, deferred=module in roots)
        findings.update(
            Violation(source.label, line, UNKNOWN_IMPORT_RULE, "nonliteral import target")
            for line in unknown
        )
        for target, line in references:
            if _forbidden(target):
                findings.add(Violation(source.label, line, IMPORT_RULE, target))
            elif transitive and target in sources:
                pending.append(target)
            if transitive:
                # Python executes parent package initializers even for a submodule import.
                parts = target.split(".")
                pending.extend(
                    name
                    for index in range(1, len(parts))
                    if (name := ".".join(parts[:index])) in sources and sources[name].package
                )
    return sorted(findings)


def _protected(node: ast.AST, resolver: Resolver, aliases: set[str]) -> bool:
    # A lookup returns a numeric ceiling VALUE, not its key or a persistent row.
    # Printing that number must remain allowed.
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "values"
    ):
        return False
    if (isinstance(node, ast.Name) and node.id in aliases) or (
        isinstance(node, ast.Attribute) and node.attr in aliases
    ):
        return True
    if isinstance(node, ast.expr):
        name = resolver.qualified(node) or ""
        if (
            bool({"CeilingKey", "CeilingView"}.intersection(name.split(".")))
            or name.endswith("risk_limits.LIMIT_PREFIX")
            or name.rsplit(".", 1)[-1] == "ConfigRow"
        ):
            return True
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.startswith(("risk.limits.", "risk.guard.ceiling."))
    ):
        return True
    return any(_protected(child, resolver, aliases) for child in ast.iter_child_nodes(node))


def _ceiling_container(node: ast.AST) -> bool:
    return any(
        isinstance(item, ast.Attribute) and item.attr in {"values", "ceilings"}
        for item in ast.walk(node)
    )


def _local_aliases(tree: ast.Module, resolver: Resolver) -> tuple[set[str], set[str]]:
    """Protected data and bound writer aliases, with import aliases resolved independently."""
    aliases: set[str] = set()
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign | ast.AnnAssign)]
    writers: set[str] = set()
    while True:
        before = (set(aliases), set(writers))
        for assignment in assignments:
            value = assignment.value
            annotation = assignment.annotation if isinstance(assignment, ast.AnnAssign) else None
            protected = value is not None and _protected(value, resolver, aliases)
            protected |= annotation is not None and _protected(annotation, resolver, aliases)
            if protected:
                targets = (
                    assignment.targets
                    if isinstance(assignment, ast.Assign)
                    else [assignment.target]
                )
                aliases.update(target.id for target in targets if isinstance(target, ast.Name))
            if isinstance(value, ast.expr):
                origin = resolver.qualified(value) or ""
                if origin in writers or ("." in origin and origin.rsplit(".", 1)[-1] in _PERSIST):
                    targets = (
                        assignment.targets
                        if isinstance(assignment, ast.Assign)
                        else [assignment.target]
                    )
                    writers.update(target.id for target in targets if isinstance(target, ast.Name))
        if before == (aliases, writers):
            break
    return aliases, writers


def ceiling_write_findings(source: Source) -> list[Violation]:
    """Protected key/row aliases reaching a mutating or persistent operation in one ctl module."""
    tree = ast.parse(source.text, filename=source.label)
    resolver = Resolver(tree)
    aliases, writers = _local_aliases(tree, resolver)
    findings: set[Violation] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Delete):
            targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else [node.target]
            if any(
                isinstance(target, ast.Attribute | ast.Subscript)
                and _ceiling_container(target)
                and (
                    _protected(target.value, resolver, aliases)
                    or _protected(
                        target.slice if isinstance(target, ast.Subscript) else target,
                        resolver,
                        aliases,
                    )
                )
                for target in targets
            ):
                findings.add(Violation(source.label, node.lineno, WRITE_RULE, "protected mutation"))
        if not isinstance(node, ast.Call):
            continue
        name = resolver.qualified(node.func) or ""
        verb = name.rsplit(".", 1)[-1]
        mutates = (
            (verb in _PERSIST and name != "set") or name in _REFLECTIVE_WRITERS or name in writers
        )
        if name in {"sys.stdout.write", "sys.stderr.write"}:
            mutates = False
        if verb == "update" and not _ceiling_container(node.func):
            # Updating a local report/overlay dictionary is not persistence. A core
            # settings update still counts when its receiver names that capability.
            mutates = name.startswith(("core.", "store.", "config.", "settings."))
        if mutates and _protected(node, resolver, aliases):
            findings.add(Violation(source.label, node.lineno, WRITE_RULE, name))
    return sorted(findings)


def test_risk_ctl_has_no_direct_credential_import_or_signed_read() -> None:
    sources = _sources()
    roots = sorted(name for name in sources if name.startswith(f"{CTL}.risk"))
    assert set(roots) >= RISK_MODULES, "all three R12 modules must be covered"
    assert credential_findings(sources, roots, transitive=False) == []


def test_risk_ctl_dependency_closure_has_no_credential_capability() -> None:
    findings = credential_findings(_sources(), sorted(RISK_MODULES), transitive=True)
    assert findings == [], "\n".join(finding.render() for finding in findings)


def test_no_ctl_module_persists_or_mutates_a_human_risk_ceiling() -> None:
    findings = [
        finding
        for name, source in _sources().items()
        if name == CTL or name.startswith(f"{CTL}.")
        for finding in ceiling_write_findings(source)
    ]
    assert findings == [], "\n".join(finding.render() for finding in findings)


@pytest.mark.parametrize(
    "code",
    [
        "import trader.admin.vault.scrub as neutral",
        "from trader.adapters.base.transport import RequestSigner as Reader",
        "from trader.adapters.binance.read_adapter import BinanceReadAdapter",
        "from trader_safebox import wire",
        "def f(wiring):\n    return wiring.read_adapter('label')",
        "def f(wiring):\n    return getattr(wiring, 'read_adapter')('label')",
        "from importlib import import_module as load\nload('trader.admin.vault')",
        "def f():\n    from . import read_adapter",
    ],
)
def test_seeded_credential_doors_fail_without_importing_them(code: str) -> None:
    source = Source("src/trader/admin/ctl/risk.py", code)
    findings = credential_findings({f"{CTL}.risk": source}, [f"{CTL}.risk"], transitive=False)
    assert {finding.rule for finding in findings} == {IMPORT_RULE}


def test_a_nonliteral_dynamic_import_cannot_hide_a_credential_target() -> None:
    source = Source("src/trader/admin/ctl/risk.py", "__import__(name)")
    findings = credential_findings({f"{CTL}.risk": source}, [f"{CTL}.risk"], transitive=False)
    assert {finding.rule for finding in findings} == {UNKNOWN_IMPORT_RULE}


def test_a_seeded_credential_behind_a_neutral_helper_fails_the_closure() -> None:
    sources = {
        f"{CTL}.risk_wiring": Source("risk_wiring.py", "from trader.market import public"),
        "trader.market.public": Source("public.py", "import trader.admin.vault"),
    }
    assert credential_findings(sources, [f"{CTL}.risk_wiring"], transitive=False) == []
    findings = credential_findings(sources, [f"{CTL}.risk_wiring"], transitive=True)
    assert [(finding.path, finding.detail) for finding in findings] == [
        ("public.py", "trader.admin.vault")
    ]


def test_optional_signed_factories_and_type_only_imports_are_not_eager_dependencies() -> None:
    source = Source(
        "public.py",
        """
from typing import TYPE_CHECKING as typing_only
if typing_only:
    from trader.adapters.base.transport.signing import RequestSigner
def signed_factory():
    import trader.admin.vault
""",
    )
    sources = {
        f"{CTL}.risk_wiring": Source("risk_wiring.py", "import trader.market.public"),
        "trader.market.public": source,
    }
    assert credential_findings(sources, [f"{CTL}.risk_wiring"], transitive=True) == []
    # The exact same hidden imports remain forbidden inside risk ctl itself.
    findings = credential_findings({f"{CTL}.risk": source}, [f"{CTL}.risk"], transitive=False)
    assert {finding.detail for finding in findings} >= {
        "trader.adapters.base.transport.signing",
        "trader.admin.vault",
    }


@pytest.mark.parametrize(
    "code",
    [
        "core.set('risk.limits.max_leverage', 100)",
        "from trader_domain.guard_wire import CeilingKey as K\ncore.put(K.LEVERAGE, 100)",
        "key='risk.limits.max_leverage'\nother=key\ncore.set_config(other, 100)",
        "row=ConfigRow(key='risk.limits.max_leverage', actor='HUMAN')\nstore.insert(row)",
        "from trader_domain.guard_wire import CeilingKey\nview.values[CeilingKey.LEVERAGE]=100",
        (
            "from trader_domain.guard_wire import CeilingKey\n"
            "k=CeilingKey.LEVERAGE\nview.values.update({k:100})"
        ),
        "db.execute('UPDATE config SET value=? WHERE key=?', (100,'risk.limits.max_leverage'))",
        "from trader_domain.risk_limits import LIMIT_PREFIX as P\ncore.set(P+'max_leverage',100)",
        (
            "from trader_domain.guard_wire import CeilingKey\n"
            "k=CeilingKey.LEVERAGE\ndel view.values[k]"
        ),
        "row=ConfigRow(key=user_key, actor='HUMAN')\nstore.insert(row)",
        "write=core.set_config\nother=write\nother('risk.limits.max_leverage', 100)",
        "payload={'risk.limits.max_leverage':100}\npath.write_text(str(payload))",
        "from trader_domain.guard_wire import CeilingView\nview: CeilingView\nview.values[key]=100",
        (
            "from trader_domain.guard_wire import CeilingView\n"
            "view: CeilingView\nobject.__setattr__(view, 'values', incoming)"
        ),
    ],
)
def test_each_seeded_ceiling_writer_fails(code: str) -> None:
    findings = ceiling_write_findings(Source("src/trader/admin/ctl/seeded.py", code))
    assert {finding.rule for finding in findings} == {WRITE_RULE}


def test_readers_offline_overlays_and_unrelated_settings_are_not_ceiling_writes() -> None:
    source = Source(
        "src/trader/admin/ctl/risk.py",
        """
from trader_domain.guard_wire import CeilingKey, CeilingView
from trader_domain.risk_limits import RiskLimitSet
import sys
values = {CeilingKey.LEVERAGE: 50}
copy = CeilingView(values=values)
shown = copy.values[CeilingKey.LEVERAGE]
limits = RiskLimitSet.from_values({'risk.limits.max_leverage': '3'})
core.set('ui.theme', 'dark')
console.write(str(shown))
sys.stdout.write('risk.limits.max_leverage')
""",
    )
    assert ceiling_write_findings(source) == []


def test_unsigned_public_wiring_is_allowed_when_its_closure_is_credential_free() -> None:
    sources = {
        f"{CTL}.risk_wiring": Source(
            "risk_wiring.py", "from trader.market.public_runtime import create_public_runtime"
        ),
        "trader.market.public_runtime": Source(
            "public_runtime.py", "from trader.adapters.base.transport.model import HttpRequest"
        ),
        "trader.adapters.base.transport.model": Source("model.py", "class HttpRequest: pass"),
    }
    assert credential_findings(sources, [f"{CTL}.risk_wiring"], transitive=True) == []


def test_package_initializers_are_included_in_the_import_closure() -> None:
    sources = {
        f"{CTL}.risk_wiring": Source("risk_wiring.py", "import trader.public.client"),
        "trader.public.client": Source("client.py", ""),
        "trader.public": Source("__init__.py", "import trader.admin.vault", package=True),
    }
    findings = credential_findings(sources, [f"{CTL}.risk_wiring"], transitive=True)
    assert {finding.detail for finding in findings} == {"trader.admin.vault"}


def _runtime_probe(script: str) -> tuple[int, list[str]]:
    """Cold interpreter evidence; never clear, stub or remove credential sys.modules entries."""
    marker = "CTL_RISK_CLOSURE="
    code = (
        "import json, sys\n"
        f"sys.path[:0] = {[str(SRC_ROOT), str(SRC_ROOT.parent)]!r}\n"
        "result_code = 0\n"
        f"{script}\n"
        f"print({marker!r} + json.dumps([result_code, sorted(sys.modules)]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    reports = [
        line.removeprefix(marker) for line in result.stdout.splitlines() if line.startswith(marker)
    ]
    assert len(reports) == 1, result.stdout
    report = json.loads(reports[0])
    return report[0], report[1]


@pytest.mark.parametrize("invoke", [False, True])
def test_runtime_probe_sees_an_invoked_lazy_credential_but_not_an_unused_factory(
    tmp_path: Path, invoke: bool
) -> None:
    package = tmp_path / "seeded"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "vault.py").write_text("SYNTHETIC = True\n", encoding="utf-8")
    (package / "public.py").write_text(
        "def signed_factory():\n    from seeded import vault\n    return vault\n",
        encoding="utf-8",
    )
    script = f"sys.path.insert(0, {str(tmp_path)!r})\nfrom seeded import public\n"
    if invoke:
        script += "public.signed_factory()\n"
    code, loaded = _runtime_probe(script)
    assert code == 0
    assert {name for name in loaded if _forbidden(name)} == ({"seeded.vault"} if invoke else set())


def test_source_labels_are_relative_and_never_reach_generated_or_cache_copies() -> None:
    assert all(
        PurePosixPath(source.label).parts[0] == "src"
        and ".cache" not in PurePosixPath(source.label).parts
        for source in _sources().values()
    )


def test_actual_public_risk_check_loads_no_credentials_in_a_cold_interpreter() -> None:
    code, loaded = _runtime_probe(
        "from pathlib import Path\n"
        "from tempfile import TemporaryDirectory\n"
        "from tests.unit.ctl.risk_support import "
        "ScenarioRiskWiring,run_risk_check,scenario_intent\n"
        "# These actual modules were loaded by the original risk_support import above.\n"
        "source_type = sys.modules['trader.admin.ctl.market_source'].BinanceMarketSource\n"
        "unavailable_type = sys.modules['trader.risk.inputs'].NativeStageAUnavailable\n"
        "original_collect_stage_a = source_type.collect_stage_a\n"
        "stage_a_unavailable = []\n"
        "def observed_collect_stage_a(source, intent):\n"
        "    try:\n"
        "        return original_collect_stage_a(source, intent)\n"
        "    except unavailable_type as error:\n"
        "        stage_a_unavailable.append(error)\n"
        "        raise\n"
        "source_type.collect_stage_a = observed_collect_stage_a\n"
        "try:\n"
        "    with TemporaryDirectory() as directory:\n"
        "        path=Path(directory)/'intent.json'\n"
        "        path.write_text(scenario_intent().model_dump_json(),encoding='utf-8')\n"
        "        wiring=ScenarioRiskWiring()\n"
        "        result_code,out,err=run_risk_check(wiring,["
        "'check','--intent',str(path),'--wait-s','10','--equity','10000'])\n"
        "        assert result_code == 0, (\n"
        "            result_code,\n"
        "            [\n"
        "                (type(error).__name__, str(error).partition('\\n')[0])\n"
        "                for error in stage_a_unavailable\n"
        "            ],\n"
        "            [\n"
        "                [code.value for code in row.verdict.reason_codes]\n"
        "                for row in wiring.results\n"
        "            ],\n"
        "        )\n"
        "        assert wiring.runtime is not None and wiring.hub is not None\n"
        "        assert wiring.hub.live_tasks==0 and not wiring.hub.running\n"
        "        assert len(wiring.results)==1 and wiring.results[0].verdict.dry_run\n"
        "finally:\n"
        "    source_type.collect_stage_a = original_collect_stage_a\n"
    )
    assert code == 0
    assert {name for name in loaded if _forbidden(name)} == set()
