"""Write the R1 mutation table and check that every old text occurs exactly once."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KEYS = "src/trader/config/keys.py"
REG = "src/trader/config/registry.py"
SET = "src/trader/config/settings.py"
CON = "src/trader/config/consistency.py"
T = "tests/unit/config/test_risk_keys.py"
ROW = (
    '        "risk.limits.",\n        KeyClass.H,\n        AiReach.NEVER,\n        "RISK_PORTFOLIO",\n'
)
M = [
    ("R1-M1", "the risk.limits row back to class A, AI WRITE with set_risk_limits/get_risk_limits (plan R1)", REG,
     ROW,
     '        "risk.limits.",\n        KeyClass.A,\n        AiReach.WRITE,\n        "RISK_PORTFOLIO",\n'
     '        write_tool="set_risk_limits",\n        write_roles=_RISK_GOVERNOR,\n'
     '        read_tools=frozenset({"get_risk_limits"}),\n',
     [T, "tests/unit/config/test_documented_names.py"]),
    ("R1-M1b", "the risk.limits row stays class H but AI READ through get_risk_limits (own)", REG,
     ROW,
     '        "risk.limits.",\n        KeyClass.H,\n        AiReach.READ,\n        "RISK_PORTFOLIO",\n'
     '        read_tools=frozenset({"get_risk_limits"}),\n',
     [T]),
    ("R1-M2", "le removed from one key: kelly_fraction without its 0.5 bound (plan R1)", KEYS,
     "    gt=_ZERO,\n    le=KELLY_FRACTION_MAX,\n)\n",
     "    gt=_ZERO,\n)\n",
     [T]),
    ("R1-M2b", "le removed from every share key (the (0, 1] helper) (own)", KEYS,
     "name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, le=_ONE, cls=cls",
     "name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, cls=cls",
     [T]),
    ("R1-M2c", "decimal_key drops its le bound (own)", KEYS,
     "Field(strict=True, ge=ge, gt=gt, le=le, allow_inf_nan=False)",
     "Field(strict=True, ge=ge, gt=gt, allow_inf_nan=False)",
     [T, "tests/unit/config/test_properties.py"]),
    ("R1-M2d", "a share key takes 0 (gt becomes ge) (own)", KEYS,
     "name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, le=_ONE, cls=cls",
     "name, default=Decimal(default), source=_labelled(reason), ge=_ZERO, le=_ONE, cls=cls",
     [T]),
    ("R1-M3", "one consistency rule removed: rule 10 (depth snapshot age <= verdict age) (plan R1)", CON,
     "    LimitOrdering(\n        10, keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS.name, keys.EXEC_RISK_MAX_VERDICT_AGE_MS.name\n    ),\n",
     "",
     [T]),
    ("R1-M3b", "rule 8 (gross <= leverage x margin) removed (own)", CON,
     "    issues += _margin_rule(values)\n",
     "",
     [T]),
    ("R1-M3c", "the orderings refuse equality (> becomes >=) (own)", CON,
     "if smaller is not None and larger is not None and smaller > larger:",
     "if smaller is not None and larger is not None and smaller >= larger:",
     [T]),
    ("R1-M3d", "one family ordering of rule 4 dropped (only the first four families) (own)", CON,
     "    *(LimitOrdering(4, _PER_TRADE, key.name) for key in keys.FAMILY_MAX_RISK_KEYS),\n",
     "    *(LimitOrdering(4, _PER_TRADE, key.name) for key in keys.FAMILY_MAX_RISK_KEYS[:4]),\n",
     [T]),
    ("R1-M4", "a SYSTEM row of a hard limit accepted (plan R1)", SET,
     "elif key.name.startswith(HUMAN_ONLY_PREFIXES) and row.actor.kind is not ActorKind.HUMAN:",
     "elif key.name.startswith(HUMAN_ONLY_PREFIXES) and row.actor.kind is ActorKind.AI:",
     [T]),
    ("R1-M4b", "the HUMAN-only prefix misspelt (own)", SET,
     'HUMAN_ONLY_PREFIXES: Final[tuple[str, ...]] = ("risk.limits.",)',
     'HUMAN_ONLY_PREFIXES: Final[tuple[str, ...]] = ("risk.limit.",)',
     [T]),
    ("R1-M5", "a default without the label: kelly_fraction's source loses it (plan R1)", KEYS,
     '    source=_labelled(\n        "Quarter Kelly',
     '    source=(\n        "Quarter Kelly',
     [T]),
    ("R1-M6", "a list key accepts UNKNOWN (the member check widened) (own)", KEYS,
     '        if not set(value) <= allowed:\n            return "an entry is not one of the members',
     '        if not set(value) <= allowed | {"UNKNOWN"}:\n            return "an entry is not one of the members',
     [T]),
    ("R1-M7", "a default changed: the crypto perpetual spread 15 to 50 bps (own)", KEYS,
     '        ContractFamily.CRYPTO_PERPETUAL: "15",\n',
     '        ContractFamily.CRYPTO_PERPETUAL: "50",\n',
     [T, "tests/unit/config/test_export_and_scan.py"]),
    ("R1-M8", "a moved key changes its default on the way: exec.intent.ttl_s 60 to 30 (own)", KEYS,
     '    "exec.intent.ttl_s",\n    default=60,\n',
     '    "exec.intent.ttl_s",\n    default=30,\n',
     [T, "tests/unit/config/test_deferred_keys.py"]),
]
table = []
for ident, edit, path, old, new, tests in M:
    text = (ROOT / path).read_text(encoding="utf-8")
    count = text.count(old)
    assert count == 1, (ident, count)
    table.append({"id": ident, "edit": edit, "path": path, "old": old, "new": new, "tests": tests})
(Path(__file__).parent / "mutations.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
print(len(table), "mutations written")
