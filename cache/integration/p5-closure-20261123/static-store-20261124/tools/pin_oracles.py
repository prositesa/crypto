import ast
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123/static-15c31b7528/oracle-findings.json")
# Independent wire values and the documented shared funding quota; never evaluated from subject code.
EXPECTED = {
    "trader_domain.exec_ids.DispatchPurpose.PROTECT_STOP": ("PROTECT_STOP", True),
    "trader_domain.risk_codes.RiskCode.CALC_FAILURE": ("RISK.CALC_FAILURE", True),
    "trader_domain.risk_codes.RiskCode.CLOCK_SKEW": ("NTC.CLOCK_SKEW", True),
    "trader_domain.risk_codes.RiskCode.RECONCILIATION_PENDING": ("NTC.RECONCILIATION_PENDING", True),
    "trader.adapters.binance.funding_budget.FUNDING_REQUESTS_PER_WINDOW": (500, False),
    "trader.adapters.binance.funding_budget.FUNDING_REQUEST_WINDOW_NS": (300_000_000_000, False),
    "trader.adapters.binance.budget.RefusalReason.WEIGHT_CAP": ("weight_cap", True),
    "trader_domain.risk_intent.IntentAction.CLOSE": ("CLOSE", True),
    "trader_domain.risk_intent.IntentAction.REDUCE": ("REDUCE", True),
    "trader_domain.risk_intent.IntentAction.CANCEL_ENTRY": ("CANCEL_ENTRY", True),
    "trader_domain.risk_intent.IntentAction.MOVE_PROTECTION": ("MOVE_PROTECTION", True),
    "trader_domain.risk_money.LiquidationStatus.PRICE": ("PRICE", True),
    "trader_domain.risk_money.LiquidationStatus.NONE": ("NONE", True),
    "trader_domain.risk_money.LiquidationStatus.IMMEDIATE": ("IMMEDIATE", True),
    "trader_domain.risk_money.LiquidationStatus.CALC_FAILURE": ("CALC_FAILURE", True),
    "trader_domain.risk_intent.RiskBook.PAPER": ("PAPER", True),
    "trader_domain.risk_intent.RiskBook.LIVE": ("LIVE", True),
    "trader_domain.venue_write_binding.WriteOperation.LEVERAGE": ("LEVERAGE", True),
    "trader.store.repos.paper_risk.PAPER_RISK_EVENT_KIND": ("PAPER_RISK_PUBLICATION_V2", False),
    "trader.store.repos.paper_financial.FINANCIAL_EVENT_KIND": ("PAPER_FINANCIAL_V1", False),
    "trader_domain.risk_reservations.ReservationEventKind.TERMINAL": ("TERMINAL", True),
    "trader_domain.risk_reservations.ReservationEventKind.UNKNOWN": ("UNKNOWN", True),
}
EXCLUDED = {"tests/unit/service/test_native_paper_order_records.py", "tests/unit/service/test_native_paper_service.py"}
by_path = defaultdict(set)
for row in json.loads(REPORT.read_text(encoding="utf-8"))["findings"]:
    match = re.fullmatch(r"(.+):\d+: unpinned subject constant (.+) in fixture/row/oracle", row)
    assert match, row
    path, ref = match.groups()
    if path not in EXCLUDED:
        by_path[path].add(ref)
results = []
for path, refs in sorted(by_path.items()):
    target = ROOT / path
    source = target.read_text(encoding="utf-8")
    tree = ast.parse(source)
    aliases = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and not node.level:
            for item in node.names:
                aliases[item.asname or item.name] = f"{node.module}.{item.name}"
        elif isinstance(node, ast.Import):
            for item in node.names:
                aliases[item.asname or item.name.split(".")[0]] = item.name if item.asname else item.name.split(".")[0]
    def reference(node):
        if isinstance(node, ast.Name):
            return aliases.get(node.id)
        if isinstance(node, ast.Attribute):
            parent = reference(node.value)
            return parent + "." + node.attr if parent else None
        return None
    expressions = {}
    imports = set()
    for ref in refs:
        matches = [ast.unparse(node) for node in ast.walk(tree) if reference(node) == ref]
        if matches:
            expressions[ref] = matches[0]
        else:
            _, enum = EXPECTED[ref]
            module, name = ref.rsplit(".", 2)[:2] if enum else ref.rsplit(".", 1)
            if enum:
                expressions[ref] = name + "." + ref.rsplit(".", 1)[1]
            else:
                expressions[ref] = name
            imports.add(f"from {module} import {name}\n")
    if imports:
        first = next(n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) and not (isinstance(n, ast.ImportFrom) and n.module == "__future__"))
        lines = source.splitlines(keepends=True)
        lines[first.lineno - 1:first.lineno - 1] = sorted(imports)
        source = "".join(lines)
    assertions = []
    for ref in sorted(refs):
        expected, enum = EXPECTED[ref]
        expr = expressions[ref] + (".value" if enum else "")
        assertions.append(f"    assert {expr} == {expected!r}")
    if path.endswith("catalogue.py"):
        before = "    candidates = (\n"
        assert source.count(before) == 1
        if "\n".join(assertions) not in source:
            source = source.replace(before, "\n".join(assertions) + "\n" + before)
    else:
        source = source.rstrip() + '\n\n\ndef test_financial_wire_literals_are_independently_pinned() -> None:\n    """Keep financial fixture and verdict oracles independent of subject constants."""\n' + "\n".join(assertions) + "\n"
    ast.parse(source)
    target.write_text(source, encoding="utf-8", newline="\n")
    results.append({"path": path, "independent_assertions": assertions})
(ROOT / ".cache/static-closure-store/independent-oracle-pins.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(results), "unique_file_pins": sum(len(v) for v in by_path.values()), "skipped_other_owners": sorted(EXCLUDED)}, indent=2))
