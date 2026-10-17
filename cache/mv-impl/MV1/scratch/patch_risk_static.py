"""MV1 scratch: add the rule RSK-7 (no uniqueness key by bare symbol) to test_risk_static."""

from pathlib import Path

p = Path("tests/architecture/test_risk_static.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        """    RSK-5  "bench", in any case, in a string, bytes, f-string or identifier (RK-76, INV-17)
    RSK-6  a URL or an exchange host in a string
\"\"\"""",
        """    RSK-5  "bench", in any case, in a string, bytes, f-string or identifier (RK-76, INV-17)
    RSK-6  a URL or an exchange host in a string
    RSK-7  a uniqueness key of per-instrument facts made of the bare symbol: a ``_distinct`` call
           over ``x.symbol``, or over a tuple that holds ``x.symbol`` and none of ``x.venue``,
           ``x.segment`` or ``x.key`` (multi-venue plan task MV1, P4 AMENDMENT 5: two venues list
           ``BTCUSDT``, so the key is ``InstrumentKey`` or the segment with the symbol)
\"\"\"""",
    ),
    (
        """RULES = ("RSK-1", "RSK-2", "RSK-3", "RSK-4", "RSK-5", "RSK-6")""",
        """RULES = ("RSK-1", "RSK-2", "RSK-3", "RSK-4", "RSK-5", "RSK-6", "RSK-7")""",
    ),
    (
        """# AST node types that bind or use an identifier, and the fields that hold it (Global, Nonlocal""",
        """# RSK-7.
DISTINCT_CALLS = frozenset({"_distinct"})
SYMBOL_FIELD = "symbol"
SEGMENT_FIELDS = frozenset({"venue", "segment", "key"})
# AST node types that bind or use an identifier, and the fields that hold it (Global, Nonlocal""",
    ),
    (
        """def scan_risk_static(tree: ast.Module, label: str) -> list[Violation]:
    \"\"\"Flag every RSK finding in one module of the risk engine.\"\"\"
    resolver = Resolver(tree)
    findings = _import_findings(tree, label)
    findings += _reference_findings(tree, resolver, label)
    findings += _bench_findings(tree, label)
    findings += _host_findings(tree, label)
    return sorted(set(findings))""",
        """def _bare_symbol_key(node: ast.expr) -> bool:
    \"\"\"True when ``node`` (the element of a comprehension) is ``x.symbol``, or a tuple that
    holds ``x.symbol`` and no ``x.venue``, ``x.segment`` or ``x.key``.\"\"\"
    if isinstance(node, ast.Attribute):
        return node.attr == SYMBOL_FIELD
    if isinstance(node, ast.Tuple):
        fields = {item.attr for item in node.elts if isinstance(item, ast.Attribute)}
        return SYMBOL_FIELD in fields and not fields & SEGMENT_FIELDS
    return False


def _symbol_key_findings(tree: ast.Module, label: str) -> list[Violation]:
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        first = node.args[0]
        if (
            called in DISTINCT_CALLS
            and isinstance(first, ast.GeneratorExp | ast.ListComp | ast.SetComp)
            and _bare_symbol_key(first.elt)
        ):
            findings.append(Violation(label, node.lineno, "RSK-7", "a key by the bare symbol"))
    return findings


def scan_risk_static(tree: ast.Module, label: str) -> list[Violation]:
    \"\"\"Flag every RSK finding in one module of the risk engine.\"\"\"
    resolver = Resolver(tree)
    findings = _import_findings(tree, label)
    findings += _reference_findings(tree, resolver, label)
    findings += _bench_findings(tree, label)
    findings += _host_findings(tree, label)
    findings += _symbol_key_findings(tree, label)
    return sorted(set(findings))""",
    ),
    (
        """    ("host in a docstring", '\"\"\"Brackets come from fapi.binance.com.\"\"\"\\n', "RSK-6"),
]""",
        """    ("host in a docstring", '\"\"\"Brackets come from fapi.binance.com.\"\"\"\\n', "RSK-6"),
    # RSK-7: a uniqueness key by the bare symbol (multi-venue task MV1, mutation M1-1)
    ("distinct by symbol", "_distinct((spec.symbol for spec in specs), 'x')\\n", "RSK-7"),
    ("distinct by symbol in a list", "_distinct([p.symbol for p in positions], 'x')\\n", "RSK-7"),
    ("distinct by symbol in a set", "_distinct({p.symbol for p in positions}, 'x')\\n", "RSK-7"),
    (
        "distinct by symbol and source",
        "_distinct(((t.symbol, t.source) for t in tables), 'x')\\n",
        "RSK-7",
    ),
    ("distinct as a method", "self._distinct((f.symbol for f in facts), 'x')\\n", "RSK-7"),
]""",
    ),
    (
        """async def guarded(lock: asyncio.Lock, now_ms: int) -> int:
    async with lock:
        return now_ms
'''""",
        """async def guarded(lock: asyncio.Lock, now_ms: int) -> int:
    async with lock:
        return now_ms


def unique(specs: list[Book], tables: list[Book]) -> None:
    _distinct((spec.key for spec in specs), "an instrument")
    _distinct(((spec.venue, spec.symbol) for spec in specs), "an instrument")
    _distinct(((table.key, table.source) for table in tables), "a table source")
    _distinct((pool.asset for pool in specs), "a pool asset")
    _distinct(names_of_symbols, "scope symbols")
'''""",
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")
