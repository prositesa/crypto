"""Build .cache/p4-impl/R0/mutations.json from the exact text of the tree (R0 scratch)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "mutations.json"

STATIC = "tests/architecture/test_risk_static.py"
CONTRACTS_TEST = "tests/architecture/test_import_contracts.py"
TRIPWIRES = "tests/architecture/test_tripwires.py"
RISK_INIT = "src/trader/risk/__init__.py"
INIT_END = 'Step 1b adds nothing here unless the phase above names Phase 1.\n"""\n'


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def block(path: str, start: str, end: str) -> str:
    whole = text(path)
    first = whole.index(start)
    last = whole.index(end, first)
    return whole[first:last]


pyproject_contract = block(
    "pyproject.toml", "\n# --- the risk engine: ARCHITECTURE.md AR-P-04", "# END IMPORT-LINTER"
)
spec_block = block(
    "tests/architecture/rules/contracts.py",
    '    ContractSpec(\n        contract_id="AR-P-04-RISK",',
    ")\n\n\n@dataclass(frozen=True, slots=True)\nclass Deferred:",
)

MUTATIONS = [
    {
        "id": "M1",
        "edit": 'drop "stop" from MONEY_TOKENS (plan R0)',
        "path": "tests/architecture/rules/money.py",
        "old": '"stop", "entry", "exit",',
        "new": '"entry", "exit",',
        "tests": [STATIC, "tests/architecture/test_tripwires.py::test_no_float_in_a_money_field"],
    },
    {
        "id": "M2",
        "edit": "delete the contract AR-P-04-RISK from pyproject.toml (plan R0)",
        "path": "pyproject.toml",
        "old": pyproject_contract,
        "new": "\n",
        "tests": [CONTRACTS_TEST],
    },
    {
        "id": "M2b",
        "edit": "delete the ContractSpec AR-P-04-RISK from contracts.py (plan R0, other half)",
        "path": "tests/architecture/rules/contracts.py",
        "old": spec_block,
        "new": "",
        "tests": [CONTRACTS_TEST],
    },
    {
        "id": "M3",
        "edit": "add `import trader.config` to src/trader/risk/__init__.py (plan R0)",
        "path": RISK_INIT,
        "old": INIT_END,
        "new": INIT_END + "\nimport trader.config\n",
        "tests": [CONTRACTS_TEST, TRIPWIRES, STATIC],
    },
    {
        "id": "M4",
        "edit": "add `import random` in the clean risk fixture of test_risk_static.py (plan R0)",
        "path": STATIC,
        "old": "import math\nimport statistics\n",
        "new": "import math\nimport random\nimport statistics\n",
        "tests": [STATIC],
    },
    {
        "id": "M4b",
        "edit": "add `import random` to src/trader/risk/__init__.py (plan R0, real tree)",
        "path": RISK_INIT,
        "old": INIT_END,
        "new": INIT_END + "\nimport random\n",
        "tests": [STATIC, TRIPWIRES],
    },
    {
        "id": "M5",
        "edit": "add a SCOPE-TRADE row to PHASE_4_GRANTS (plan R0)",
        "path": "tests/architecture/rules/scope.py",
        "old": "PHASE_4_GRANTS: tuple[Grant, ...] = ()\n",
        "new": (
            "PHASE_4_GRANTS: tuple[Grant, ...] = (\n"
            '    Grant(\n        "src/trader/risk/__init__.py", "SCOPE-TRADE", "defines place_order",\n'
            '        "ARCHITECTURE AR-P-04", "mutation",\n    ),\n)\n'
        ),
        "tests": [TRIPWIRES],
    },
    {
        "id": "M6",
        "edit": "AR-P-04-RISK allow_indirect_imports = true (own)",
        "path": "pyproject.toml",
        "old": "a third module either.\nallow_indirect_imports = false\n",
        "new": "a third module either.\nallow_indirect_imports = true\n",
        "tests": [CONTRACTS_TEST],
    },
    {
        "id": "M7",
        "edit": "drop trader.store from the AR-P-04-RISK forbidden list in pyproject.toml (own)",
        "path": "pyproject.toml",
        "old": '    "trader.config", "trader.store", "trader.bus", "trader.sys", "trader.marketdata",\n'
        '    "trader.intel", "trader.execution",',
        "new": '    "trader.config", "trader.bus", "trader.sys", "trader.marketdata",\n'
        '    "trader.intel", "trader.execution",',
        "tests": [CONTRACTS_TEST],
    },
    {
        "id": "M8",
        "edit": "CODE_PACKAGES without PHASE_4_PACKAGES (own)",
        "path": TRIPWIRES,
        "old": "CODE_PACKAGES |= PHASE_4_PACKAGES\n",
        "new": "",
        "tests": [TRIPWIRES],
    },
    {
        "id": "M9",
        "edit": "the bench pattern is case-sensitive (own)",
        "path": STATIC,
        "old": 'BENCH = re.compile(r"(?i)bench")',
        "new": 'BENCH = re.compile(r"bench")',
        "tests": [STATIC],
    },
    {
        "id": "M10",
        "edit": "the reference scan (environment, math, clock, process calls) is dropped (own)",
        "path": STATIC,
        "old": "    findings += _reference_findings(tree, resolver, label)\n",
        "new": "",
        "tests": [STATIC],
    },
    {
        "id": "M11",
        "edit": "the L0 glob takes every trader_domain module (own)",
        "path": STATIC,
        "old": 'DOMAIN_RISK_PATTERN = "risk_*.py"',
        "new": 'DOMAIN_RISK_PATTERN = "*.py"',
        "tests": [STATIC],
    },
    {
        "id": "M12",
        "edit": "asyncio.subprocess dropped from the process imports (own)",
        "path": STATIC,
        "old": 'PROCESS_MODULES | {"asyncio.subprocess", "_posixsubprocess"}',
        "new": 'PROCESS_MODULES | {"_posixsubprocess"}',
        "tests": [STATIC],
    },
    {
        "id": "M13",
        "edit": "f-strings are not glued for the string rules (own)",
        "path": STATIC,
        "old": '            yield node.lineno, "".join(pieces)\n',
        "new": '            yield node.lineno, ""\n',
        "tests": [STATIC],
    },
    {
        "id": "M14",
        "edit": "a Phase 2 SCOPE-NET row reused in PHASE_4_GRANTS (own; identity check blind)",
        "path": "tests/architecture/rules/scope.py",
        "old": "PHASE_4_GRANTS: tuple[Grant, ...] = ()\n",
        "new": "PHASE_4_GRANTS: tuple[Grant, ...] = (PHASE_2_GRANTS[0],)\n",
        "tests": [TRIPWIRES],
    },
    {
        "id": "M15",
        "edit": "the docstring of trader.risk no longer names Phase 4 (own)",
        "path": RISK_INIT,
        "old": "Filled in: Phase 4 (AR-P-04).\n",
        "new": "Filled in: later (AR-P-04).\n",
        "tests": [TRIPWIRES],
    },
]

for mutation in MUTATIONS:
    whole = (ROOT / mutation["path"]).read_text(encoding="utf-8")
    count = whole.count(mutation["old"])
    assert count == 1, (mutation["id"], count)
OUT.write_text(json.dumps(MUTATIONS, indent=1), encoding="utf-8")
print(f"{len(MUTATIONS)} mutations written to {OUT}")
