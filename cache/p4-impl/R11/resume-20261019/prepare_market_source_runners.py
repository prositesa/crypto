"""Prepare unexecuted focused runners from the previously reviewed harnesses."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
claim = json.loads((HERE / "market-source-claim-scope.json").read_bytes())
plan = json.loads((HERE / "market-source-test-migration-plan.json").read_bytes())
source = claim["source_paths"] + [
    "src/trader/admin/ctl/clock_service.py", "src/trader_domain/clock_service.py",
    "src/trader/risk/clock_source.py", "src/trader_domain/clock.py",
    "src/trader_domain/quality_publication.py", "src/trader_domain/market_models.py",
    "src/trader_domain/market_quality.py", "src/trader_domain/order_book.py",
    "src/trader_domain/candles.py",
]
production = {path.removeprefix("src/").removesuffix(".py").replace("/", "."): path for path in source}
auxiliary = {path.removesuffix(".py").replace("/", "."): path for path in (
    "tests/unit/marketdata/support.py", "tests/unit/marketdata/hubkit.py",
    "tests/unit/marketdata/hubrig.py", "tests/unit/ctl/market_source_support.py",
)}
scope = plan["proposed_focused_run_not_authorized"]
linux = [path for path in scope["existing_modules"] if path != "tests/unit/ctl/test_market_entry.py"]
linux += scope["new_modules"] + scope["linux_architecture_selectors"]
windows = [row["path"] for row in plan["proposed_tracked_test_ownership"]["existing"] if Path(row["path"]).name.startswith("test_")]
windows += scope["new_modules"] + [
    "tests/unit/risk/test_cash_memory.py", "tests/unit/risk/test_memory_publication_capture.py",
    "tests/unit/risk/test_memory_store.py", "tests/unit/risk/test_owned_clock_source.py",
    "tests/unit/marketdata/test_quality_publication.py", "tests/unit/marketdata/test_hub_api.py",
    "tests/unit/ctl/test_clock_service.py", "tests/unit/ctl/test_clock_hooks.py",
    "tests/unit/marketdata/test_book_sync_generations.py",
    "tests/unit/marketdata/test_candle_store_captured.py",
    "tests/unit/marketdata/test_supervisor_core.py", "tests/unit/marketdata/test_supervisor_lifecycle.py",
]
windows = list(dict.fromkeys(windows))
result = {"status": "PREPARED_NOT_REVIEWED_NOT_AUTHORIZED_TO_RUN_UNTIL_SOURCE_TEST_FREEZE",
          "new_files": claim["new_paths"], "linux": linux, "windows": windows,
          "linux_entry_module_debt": "Existing test_market_entry imports pywintypes on Linux; no new credit, remains explicit debt.",
          "windows_scope": "Changed constructor tests plus actual new native component proofs, financial/clock carries and actual book/candle/supervisor hooks; known unrelated SystemCA/TLS modules not rerun.",
          "wrappers": {}}


def literal(tree, name):
    node = next(item for item in tree.body if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in item.targets))
    return ast.literal_eval(node.value)


class Rewrite(ast.NodeTransformer):
    def __init__(self, replacements, old_production, new_production, embedded):
        self.replacements = replacements
        self.old_production = old_production
        self.new_production = new_production
        self.embedded = embedded

    def visit_Assign(self, node):
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in self.replacements:
                node.value = ast.parse(self.replacements[name], mode="eval").body
                return node
            if name == "child":
                value = ast.literal_eval(node.value)
                old = repr(list(self.old_production.items()))
                if self.embedded:
                    assert value.count(old) == 1
                    value = value.replace(old, repr(list(self.new_production.items())), 1)
                node.value = ast.Constant(value)
                return node
        return self.generic_visit(node)


for operating_system, tests, origin in (
    ("linux", linux, "check_runtime_clock_hooks_import_linux.py"),
    ("windows", windows, "check_runtime_clock_hooks_windows.py"),
):
    raw = (HERE / origin).read_text(encoding="utf-8")
    original = ast.parse(raw)
    prod = dict(production)
    if operating_system == "windows":
        del prod["trader.admin.ctl.market_real_wiring"]
    aux = dict(auxiliary)
    if operating_system == "linux":
        aux["tests.integration.marketdata.replay"] = "tests/integration/marketdata/replay.py"
    modules = tuple(dict.fromkeys(path.split("::")[0] for path in tests))
    pinned = tuple(dict.fromkeys((*prod.values(), *aux.values(), *modules)))
    replacements = {"PRODUCTION": repr(prod), "AUXILIARY": repr(aux), "TESTS": repr(tuple(tests))}
    if operating_system == "linux":
        replacements.update({"TEST_MODULES": repr(modules), "NEW_FILES": "frozenset(" + repr(claim["new_paths"]) + ")", "PINNED_FILES": repr(pinned)})
    else:
        replacements["FILES"] = repr(pinned)
    tree = Rewrite(replacements, literal(original, "PRODUCTION"), prod, operating_system == "linux").visit(original)
    output = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    output = output.replace("runtime-clock-hooks", "market-source-values").replace("runtime-clock", "market-source")
    output = output.replace("clock-import-recheck", "market-source-values")
    output = output.replace("!= 924", "!= 926").replace("!= 926:\n        raise RuntimeError('expected926canonical", "!= 933:\n        raise RuntimeError('expected933canonical")
    output = output.replace("expected924 canonical tracked base", "expected926 canonical tracked base")
    output = output.replace("926inputs", "933inputs")
    output = output.replace("ONE original fresh-process no-ctl import node; fixed runtime plus readonly real source-path installation;933inputs; prior RED retained, no phase acceptance", "Native market value/control focused component; actual producer and financial/clock races, affected constructor consumers and five architecture controls;933inputs; no fullR11 or ENTRY acceptance")
    output = output.replace("Actual clock-hook affected modules; native production origins and pinned test modules, no full source-owner/ENTRY acceptance", "Native market value/control focused component; changed constructors and actual new source proofs plus financial/clock/book/candle/supervisor regressions; no fullR11 or ENTRY acceptance")
    # Keep the already-proven readonly project source-path installation asset.
    output = output.replace("market-source-values-project-source.pth", "runtime-clock-hooks-project-source.pth")
    output = output.replace("market-source-values-project.pth", "r11-market-source-project.pth")
    # The Windows harness takes production through argv; only Linux embeds it.
    ast.parse(output)
    target = HERE / ("check_market_source_" + operating_system + ".py")
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(output)
    result["wrappers"][operating_system] = {"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "production": prod, "auxiliary": aux, "tests": tests, "test_modules": modules, "pinned_files": pinned}
with (HERE / "market-source-runner-scope.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({name: {"tests": len(row["tests"]), "modules": len(row["test_modules"]), "pins": len(row["pinned_files"])} for name, row in result["wrappers"].items()}))
