"""Rule family MON: money and quantities are Decimal, never float (GLOSSARY.md 0.5, Step 1b).

GLOSSARY 0.5 "Numbers": "Prices, quantities, balances and PnL in currency are decimal strings in
JSON and Decimal in code. Ratios, probabilities and scores are floats." So the rule is about the
NAME of a field, argument or variable: a name that says money (price, quantity, balance, ...)
must not be annotated or initialised as a float, unless the name also says it is a ratio.

Rules:
    MON-1  a money-named field, argument, return or variable annotated with a float type
    MON-2  a money-named target or keyword given a float literal
    MON-3  ``float(...)`` applied to a money-named value
    MON-4  ``Decimal(...)`` built from a float literal or from ``float(...)``
"""

import ast
import re

from tests.architecture.rules.sources import Resolver, Violation

MONEY_TOKENS = frozenset(
    {
        "price", "prices", "qty", "quantity", "quantities", "amount", "amounts", "balance",
        "balances", "equity", "notional", "fee", "fees", "commission", "commissions", "pnl",
        "margin", "cost", "costs", "capital", "collateral", "proceeds", "funds", "wallet",
        # Phase 4 (AR-P-04, risk engine; Phase 4 plan task R0): the words of a stop, an entry, a
        # liquidation, an exposure, a loss limit and the book's marks are money too, so that
        # `stop: float` or `drawdown: float` is found before the first risk line is written. The
        # whole src/ tree had no finding with these words after Linux port chunk A (re-measured
        # for R0), so no token had to be left out.
        "stop", "entry", "exit", "liq", "liquidation", "exposure", "loss", "losses", "profit",
        "mark", "bid", "ask", "upnl", "drawdown", "hwm", "risk",
    }
)  # fmt: skip
# A name that also carries one of these tokens is a ratio, a probability or a score, and
# GLOSSARY 0.5 allows floats for those (`equity_fraction`, `fee_rate`, `pnl_r`, `margin_ratio`).
RATIO_TOKENS = frozenset(
    {
        "ratio", "fraction", "frac", "pct", "percent", "percentage", "bps", "score", "prob",
        "probability", "confidence", "weight", "rate", "factor", "multiple", "r", "sharpe",
        "beta", "z", "zscore",
    }
)  # fmt: skip
FLOAT_TYPE_NAMES = frozenset(
    {
        "float", "confloat", "PositiveFloat", "NegativeFloat", "NonNegativeFloat",
        "NonPositiveFloat", "FiniteFloat", "float32", "float64",
    }
)  # fmt: skip

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def name_tokens(name: str) -> frozenset[str]:
    """Lower-case word tokens of a snake_case or CamelCase identifier."""
    spaced = _CAMEL_BOUNDARY.sub("_", name)
    return frozenset(token for token in spaced.lower().split("_") if token)


def is_money_name(name: str) -> bool:
    """True if ``name`` says money and does not say ratio."""
    tokens = name_tokens(name)
    return bool(tokens & MONEY_TOKENS) and not tokens & RATIO_TOKENS


def _mentions_float(annotation: ast.expr) -> bool:
    for node in ast.walk(annotation):
        if isinstance(node, ast.Name) and node.id in FLOAT_TYPE_NAMES:
            return True
        if isinstance(node, ast.Attribute) and node.attr in FLOAT_TYPE_NAMES:
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            try:
                inner = ast.parse(node.value, mode="eval").body
            except SyntaxError:
                continue
            if _mentions_float(inner):
                return True
    return False


def _target_name(target: ast.expr) -> str | None:
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _is_float_literal(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, float)


def _value_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Subscript):
        return _value_name(node.value)
    return _target_name(node)


def _argument_findings(
    function: ast.FunctionDef | ast.AsyncFunctionDef, label: str
) -> list[Violation]:
    findings: list[Violation] = []
    args = function.args
    every_arg = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
    findings.extend(
        Violation(label, arg.lineno, "MON-1", f"argument {arg.arg}: float")
        for arg in every_arg
        if arg is not None
        and arg.annotation is not None
        and is_money_name(arg.arg)
        and _mentions_float(arg.annotation)
    )
    returns = function.returns
    if returns is not None and is_money_name(function.name) and _mentions_float(returns):
        findings.append(
            Violation(label, function.lineno, "MON-1", f"{function.name}() returns a float")
        )
    return findings


def _call_findings(call: ast.Call, resolver: Resolver, label: str) -> list[Violation]:
    findings: list[Violation] = []
    callee = resolver.qualified(call.func)
    first = call.args[0] if call.args else None
    if callee == "float" and first is not None:
        name = _value_name(first)
        if name is not None and is_money_name(name):
            findings.append(Violation(label, call.lineno, "MON-3", f"float({name})"))
    if callee in {"Decimal", "decimal.Decimal"} and first is not None:
        from_float = _is_float_literal(first) or (
            isinstance(first, ast.Call) and resolver.qualified(first.func) == "float"
        )
        if from_float:
            findings.append(Violation(label, call.lineno, "MON-4", "Decimal built from a float"))
    findings.extend(
        Violation(label, keyword.value.lineno, "MON-2", f"{keyword.arg}= float literal")
        for keyword in call.keywords
        if keyword.arg and is_money_name(keyword.arg) and _is_float_literal(keyword.value)
    )
    return findings


def scan_money_floats(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every float used where GLOSSARY 0.5 requires Decimal, judged by the field name."""
    resolver = Resolver(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            findings.extend(_argument_findings(node, label))
        elif isinstance(node, ast.AnnAssign):
            name = _target_name(node.target)
            if name is not None and is_money_name(name):
                if _mentions_float(node.annotation):
                    findings.append(Violation(label, node.lineno, "MON-1", f"{name}: float"))
                if _is_float_literal(node.value):
                    findings.append(Violation(label, node.lineno, "MON-2", f"{name} = float"))
        elif isinstance(node, ast.Assign) and _is_float_literal(node.value):
            findings.extend(
                Violation(label, node.lineno, "MON-2", f"{name} = float literal")
                for target in node.targets
                if (name := _target_name(target)) is not None and is_money_name(name)
            )
        elif isinstance(node, ast.Call):
            findings.extend(_call_findings(node, resolver, label))
    return sorted(findings)
