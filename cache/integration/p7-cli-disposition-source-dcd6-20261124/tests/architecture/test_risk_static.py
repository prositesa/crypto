"""Static tripwires of the risk engine (Phase 4 plan, task R0; ARCHITECTURE AR-P-04).

The risk engine decides; it never reaches the network or another process, never reads the
environment or the host clock, never draws a random number or an id, and never looks at a
benchmark (RISK_PORTFOLIO RK-76, GLOSSARY INV-17). Its decision path gives the same bits on the
laptop's x86_64 and on the router's aarch64, so it does not use the C library functions whose
last bit may differ between platforms (math.exp, math.log*, math.pow) or the statistics helpers
that hide their own arithmetic (statistics.correlation, math.sumprod): its statistics are built
from + - * /, sqrt and fsum (Phase 4 plan D-21).

The rules cover ``src/trader/risk/**``, ``src/trader_domain/risk_*.py`` and the L0 modules of
``DOMAIN_RISK_EXTRA`` (the liquidation rows, and the one canonical encoder that writes the
engine's record hashes and its intent id since the merge of 2026-10-16). They are proven able
to fail first: one fixture break for every name the plan lists and one for every row of the
tables below, and a clean fixture that looks like real risk code proves that they do not fire on
what the engine may do. Only then are they applied to the tree, where the package holds its
docstring alone today (a vacuous pass, but over a file list that is itself checked). The money
words that Phase 4 adds to tests/architecture/rules/money.py are proven here as well.

Rules:
    RSK-1  an import of a network or HTTP library, of a process library (asyncio subprocess
           included), of random, secrets, uuid, numpy, scipy or pandas; a process start by
           name; a star import; an import whose name is not a literal
    RSK-2  the process environment (os.environ, os.environb, os.getenv, os.putenv, ...)
    RSK-3  statistics.correlation, math.sumprod, math.exp*, math.log* or math.pow
    RSK-4  a host-clock read (time.time, time.monotonic, datetime.now, datetime.utcnow and the
           other reads of tests/architecture/rules/clock.py)
    RSK-5  "bench", in any case, in a string, bytes, f-string or identifier (RK-76, INV-17)
    RSK-6  a URL or an exchange host in a string
    RSK-7  a uniqueness key of per-instrument facts made of the bare symbol: a ``_distinct`` call
           over ``x.symbol``, or over a tuple that holds ``x.symbol`` and none of ``x.venue``,
           ``x.segment`` or ``x.key`` (multi-venue plan task MV1, P4 AMENDMENT 5: two venues list
           ``BTCUSDT``, so the key is ``InstrumentKey`` or the segment with the symbol)
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.architecture.rules.clock import HOST_CLOCK_READS
from tests.architecture.rules.contracts import HTTP_LIBRARIES
from tests.architecture.rules.imports import collect_imports
from tests.architecture.rules.money import MONEY_TOKENS, scan_money_floats
from tests.architecture.rules.scope import NETWORK_MODULES, PROCESS_CALLS, PROCESS_MODULES
from tests.architecture.rules.sources import (
    Resolver,
    Violation,
    label_of,
    python_files,
    rules_of,
    scan_files,
    scan_text,
)
from tests.conftest import PROJECT_ROOT

RULES = ("RSK-1", "RSK-2", "RSK-3", "RSK-4", "RSK-5", "RSK-6", "RSK-7")
RISK_PACKAGE_ROOT = "src/trader/risk"
DOMAIN_ROOT = "src/trader_domain"
DOMAIN_RISK_PATTERN = "risk_*.py"
DOMAIN_RISK_EXTRA = ("canonical_json.py", "venue_liquidation.py", "settlement.py")
"""L0 modules of the risk engine whose name the plans fixed without the ``risk_`` prefix: the Bybit
and OKX rows of the liquidation estimate (P4 AMENDMENT 5; multi-venue plan 4.2 names the file),
and the one canonical encoder (GL 4.1 single definition, merge of 2026-10-16): the Phase 4 encoder
and Crockford id of ``risk_records`` and ``risk_intent`` moved into it, so the engine's record
hash and ``trade_intent_id`` keep the RSK bans (float math, bench, chance) where they now live."""

# RSK-1. Module prefixes: `asyncio.subprocess` bans `asyncio.subprocess` and below, not `asyncio`.
NETWORK_IMPORTS = NETWORK_MODULES | HTTP_LIBRARIES
PROCESS_IMPORTS = PROCESS_MODULES | {"asyncio.subprocess", "_posixsubprocess"}
CHANCE_AND_ARRAY_IMPORTS = frozenset(
    {"random", "_random", "secrets", "uuid", "numpy", "scipy", "pandas"}
)
FORBIDDEN_IMPORTS = NETWORK_IMPORTS | PROCESS_IMPORTS | CHANCE_AND_ARRAY_IMPORTS
# RSK-2 to RSK-4: dotted names, banned wherever they are used or imported (`os.environ.get` is
# a use of `os.environ`). PROCESS_CALLS (os.system, asyncio.create_subprocess_exec, ...) is RSK-1.
ENVIRONMENT = frozenset(
    {"os.environ", "os.environb", "os.getenv", "os.getenvb", "os.putenv", "os.unsetenv"}
)
FORBIDDEN_MATH = frozenset(
    {
        "statistics.correlation", "math.sumprod", "math.pow", "math.exp", "math.exp2",
        "math.expm1", "math.log", "math.log2", "math.log10", "math.log1p",
    }
)  # fmt: skip
# Every math function whose name starts like these (a later Python may add one).
MATH_FAMILIES = ("math.exp", "math.log")
REFERENCE_TABLES: tuple[tuple[str, frozenset[str]], ...] = (
    ("RSK-1", PROCESS_CALLS),
    ("RSK-2", ENVIRONMENT),
    ("RSK-3", FORBIDDEN_MATH),
    ("RSK-4", HOST_CLOCK_READS),
)
# RSK-5 and RSK-6.
BENCH = re.compile(r"(?i)bench")
URL = re.compile(r"(?i)\b(?:https?|wss?|ftp)://")
EXCHANGE_HOST = re.compile(
    r"(?i)\b(?:[a-z0-9-]+\.)*(?:binance|binancefuture|bnbstatic|bybit|okx|okex|kraken|coinbase"
    r"|bitget|kucoin|deribit|bitmex|huobi|htx|mexc|bitfinex)\.(?:com|vision|io|us|net|org|info)\b"
)
# RSK-7.
DISTINCT_CALLS = frozenset({"_distinct"})
SYMBOL_FIELD = "symbol"
SEGMENT_FIELDS = frozenset({"venue", "segment", "key"})
# AST node types that bind or use an identifier, and the fields that hold it (Global, Nonlocal
# and MatchClass hold lists and are handled apart).
_IDENTIFIER_FIELDS: tuple[tuple[type[ast.AST], tuple[str, ...]], ...] = (
    (ast.FunctionDef, ("name",)),
    (ast.AsyncFunctionDef, ("name",)),
    (ast.ClassDef, ("name",)),
    (ast.Name, ("id",)),
    (ast.Attribute, ("attr",)),
    (ast.arg, ("arg",)),
    (ast.keyword, ("arg",)),
    (ast.alias, ("name", "asname")),
    (ast.ImportFrom, ("module",)),
    (ast.ExceptHandler, ("name",)),
    (ast.MatchAs, ("name",)),
    (ast.MatchStar, ("name",)),
    (ast.MatchMapping, ("rest",)),
    (ast.TypeVar, ("name",)),
    (ast.ParamSpec, ("name",)),
    (ast.TypeVarTuple, ("name",)),
)


# --- the scanner ----------------------------------------------------------------------------


def _module_hit(module: str, banned: frozenset[str]) -> str | None:
    """The banned prefix of a dotted module name, if any."""
    parts = module.split(".")
    for end in range(1, len(parts) + 1):
        prefix = ".".join(parts[:end])
        if prefix in banned:
            return prefix
    return None


def _banned_name(name: str) -> tuple[str, str] | None:
    """The rule and the banned entry that a dotted name is, or lies under."""
    for rule, banned in REFERENCE_TABLES:
        hits = sorted(entry for entry in banned if name == entry or name.startswith(f"{entry}."))
        if hits:
            return rule, hits[0]
    if name.startswith(MATH_FAMILIES):
        return "RSK-3", name
    return None


def _import_findings(tree: ast.Module, label: str) -> list[Violation]:
    imports, unanalysable = collect_imports(tree)
    findings = [
        Violation(label, line, "RSK-1", "import name is not a literal") for line in unanalysable
    ]
    for ref in imports:
        hit = _module_hit(ref.module, FORBIDDEN_IMPORTS)
        if hit is not None:
            findings.append(Violation(label, ref.line, "RSK-1", f"imports {hit}"))
        named = _banned_name(ref.module)
        if named is not None:
            findings.append(Violation(label, ref.line, named[0], f"imports {named[1]}"))
    findings.extend(
        Violation(label, node.lineno, "RSK-1", f"star import from {node.module}")
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)
    )
    return findings


def _reference_findings(tree: ast.Module, resolver: Resolver, label: str) -> list[Violation]:
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name | ast.Attribute):
            name = resolver.qualified(node)
            hit = None if name is None else _banned_name(name)
            if hit is not None:
                findings.append(Violation(label, node.lineno, hit[0], f"uses {hit[1]}"))
    return findings


def _text(value: str | bytes) -> str:
    return value if isinstance(value, str) else value.decode("latin-1")


def _folded(node: ast.expr) -> str | None:
    """The value of a string or bytes constant, or of a ``+`` chain of them; else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
        return _text(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _folded(node.left), _folded(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _strings(tree: ast.Module) -> Iterator[tuple[int, str]]:
    """Every string of the module: constants (docstrings included), bytes, folded ``+`` chains,
    and f-strings with their replacement fields left out (``f'ben{x}ch'`` reads ``bench``)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant | ast.BinOp):
            value = _folded(node)
            if value is not None:
                yield node.lineno, value
        elif isinstance(node, ast.JoinedStr):
            pieces = (
                part.value
                for part in node.values
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
            )
            yield node.lineno, "".join(pieces)


def _identifiers(node: ast.AST) -> list[str]:
    """The identifiers that ``node`` binds or uses (see ``_IDENTIFIER_FIELDS``)."""
    found: list[str] = []
    for kind, fields in _IDENTIFIER_FIELDS:
        if isinstance(node, kind):
            values = (getattr(node, field) for field in fields)
            found.extend(value for value in values if isinstance(value, str))
    if isinstance(node, ast.Global | ast.Nonlocal):
        found.extend(node.names)
    if isinstance(node, ast.MatchClass):
        found.extend(node.kwd_attrs)
    return found


def _bench_findings(tree: ast.Module, label: str) -> list[Violation]:
    findings = [
        Violation(label, line, "RSK-5", f"string {text[:60]!r}")
        for line, text in _strings(tree)
        if BENCH.search(text)
    ]
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        findings.extend(
            Violation(label, line, "RSK-5", f"identifier {name}")
            for name in _identifiers(node)
            if BENCH.search(name)
        )
    return findings


def _host_findings(tree: ast.Module, label: str) -> list[Violation]:
    return [
        Violation(label, line, "RSK-6", f"string {text[:60]!r}")
        for line, text in _strings(tree)
        if URL.search(text) or EXCHANGE_HOST.search(text)
    ]


def _bare_symbol_key(node: ast.expr) -> bool:
    """True when ``node`` (the element of a comprehension) is ``x.symbol``, or a tuple that
    holds ``x.symbol`` and no ``x.venue``, ``x.segment`` or ``x.key``."""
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
    """Flag every RSK finding in one module of the risk engine."""
    resolver = Resolver(tree)
    findings = _import_findings(tree, label)
    findings += _reference_findings(tree, resolver, label)
    findings += _bench_findings(tree, label)
    findings += _host_findings(tree, label)
    findings += _symbol_key_findings(tree, label)
    return sorted(set(findings))


def risk_files(base: Path = PROJECT_ROOT) -> list[Path]:
    """The files the rules cover: the trader.risk package with everything nested in it, and the
    L0 risk modules ``risk_*.py`` and ``DOMAIN_RISK_EXTRA`` directly in trader_domain."""
    package = python_files(RISK_PACKAGE_ROOT, base=base)
    domain = sorted((base / DOMAIN_ROOT).glob(DOMAIN_RISK_PATTERN))
    extra = [base / DOMAIN_ROOT / name for name in DOMAIN_RISK_EXTRA]
    return sorted({*package, *domain, *(path for path in extra if path.is_file())})


# --- the fixtures: every rule can fail ------------------------------------------------------

# (id, source, the one rule it breaks). Each case names an item of the Phase 4 plan (task R0) or
# a way around one; each must be flagged by its rule and by no other.
VIOLATING: list[tuple[str, str, str]] = [
    # RSK-1: the network, HTTP libraries and the other ways out of the process
    ("socket", "import socket\n", "RSK-1"),
    ("ssl", "import ssl\n", "RSK-1"),
    ("http.client", "import http.client\n", "RSK-1"),
    ("http status", "from http import HTTPStatus\n", "RSK-1"),
    ("urllib.request", "from urllib.request import urlopen\n", "RSK-1"),
    ("httpx2", "import httpx2\n", "RSK-1"),
    ("httpx", "import httpx\n", "RSK-1"),
    ("requests", "import requests\n", "RSK-1"),
    ("aiohttp", "import aiohttp\n", "RSK-1"),
    ("websockets", "import websockets\n", "RSK-1"),
    ("asyncio subprocess module", "from asyncio import subprocess\n", "RSK-1"),
    ("asyncio subprocess path", "import asyncio.subprocess\n", "RSK-1"),
    (
        "asyncio subprocess call",
        "import asyncio\n\nasync def f() -> None:\n    await asyncio.create_subprocess_exec('x')\n",
        "RSK-1",
    ),
    ("asyncio subprocess imported", "from asyncio import create_subprocess_shell\n", "RSK-1"),
    ("subprocess", "import subprocess\n", "RSK-1"),
    ("os.system", "import os\n\nos.system('x')\n", "RSK-1"),
    ("random", "import random\n", "RSK-1"),
    ("random under an alias", "from random import random as draw\n", "RSK-1"),
    ("secrets", "import secrets\n", "RSK-1"),
    ("uuid", "import uuid\n", "RSK-1"),
    ("uuid4 imported", "from uuid import uuid4\n", "RSK-1"),
    ("numpy", "import numpy as np\n", "RSK-1"),
    ("numpy submodule", "from numpy.linalg import eigh\n", "RSK-1"),
    ("random by name", "import importlib\n\nm = importlib.import_module('random')\n", "RSK-1"),
    ("import by a variable", "import importlib\n\nm = importlib.import_module(name)\n", "RSK-1"),
    ("star import", "from math import *\n", "RSK-1"),
    # RSK-2: the process environment
    ("os.environ subscript", "import os\n\nx = os.environ['A']\n", "RSK-2"),
    ("os.environ.get", "import os\n\nx = os.environ.get('A')\n", "RSK-2"),
    ("environ imported", "from os import environ\n", "RSK-2"),
    ("os.getenv", "import os\n\nx = os.getenv('A')\n", "RSK-2"),
    ("os.environb", "import os\n\nx = os.environb\n", "RSK-2"),
    ("os.putenv", "import os\n\nos.putenv('A', 'b')\n", "RSK-2"),
    # RSK-3: arithmetic that is not the same bits on every platform, or that hides its own
    ("statistics.correlation", "import statistics\n\nr = statistics.correlation(a, b)\n", "RSK-3"),
    ("correlation imported", "from statistics import correlation\n", "RSK-3"),
    ("math.sumprod", "import math\n\ns = math.sumprod(a, b)\n", "RSK-3"),
    ("math.exp", "import math\n\ny = math.exp(x)\n", "RSK-3"),
    ("math.expm1", "import math\n\ny = math.expm1(x)\n", "RSK-3"),
    ("math.log", "import math\n\ny = math.log(x)\n", "RSK-3"),
    ("math.log1p", "import math\n\ny = math.log1p(x)\n", "RSK-3"),
    ("math.log2", "import math\n\ny = math.log2(x)\n", "RSK-3"),
    ("math.log10", "import math\n\ny = math.log10(x)\n", "RSK-3"),
    ("math.pow", "import math\n\ny = math.pow(x, 2)\n", "RSK-3"),
    ("math under an alias", "import math as m\n\ny = m.exp(x)\n", "RSK-3"),
    ("pow imported under an alias", "from math import pow as power\n", "RSK-3"),
    # RSK-4: the host clock
    ("time.time", "import time\n\nt = time.time()\n", "RSK-4"),
    ("time.time_ns", "import time\n\nt = time.time_ns()\n", "RSK-4"),
    ("time.monotonic", "import time\n\nt = time.monotonic()\n", "RSK-4"),
    ("time.monotonic_ns", "import time\n\nt = time.monotonic_ns()\n", "RSK-4"),
    ("monotonic imported", "from time import monotonic\n", "RSK-4"),
    ("datetime.now", "from datetime import datetime\n\nt = datetime.now(tz=None)\n", "RSK-4"),
    ("datetime.utcnow", "from datetime import datetime\n\nt = datetime.utcnow()\n", "RSK-4"),
    (
        "datetime module now",
        "import datetime\n\nt = datetime.datetime.now(datetime.UTC)\n",
        "RSK-4",
    ),
    # RSK-5: a benchmark, by any name or string
    ("bench key string", "KEY = 'bench.btc_hold'\n", "RSK-5"),
    ("benchmark in a docstring", '"""Measured against the benchmark."""\n', "RSK-5"),
    ("bench in upper case", "LABEL = 'BENCH'\n", "RSK-5"),
    ("bench bytes", "KEY = b'bench.x'\n", "RSK-5"),
    ("bench in an f-string", "key = f'bench.{name}'\n", "RSK-5"),
    ("bench folded from pieces", "key = 'ben' + 'ch.x'\n", "RSK-5"),
    ("bench glued around a field", "key = f'ben{sep}ch'\n", "RSK-5"),
    ("bench variable", "benchmark_return = x\n", "RSK-5"),
    ("bench attribute", "y = book.bench_weight\n", "RSK-5"),
    ("bench argument", "def f(bench: int) -> int:\n    return 0\n", "RSK-5"),
    ("bench keyword", "f(bench_id=1)\n", "RSK-5"),
    ("bench function", "def compare_to_bench() -> None: ...\n", "RSK-5"),
    ("bench class", "class BenchView: ...\n", "RSK-5"),
    ("bench module import", "import trader.learn.bench\n", "RSK-5"),
    ("bench name import", "from trader_domain import bench_series\n", "RSK-5"),
    # RSK-6: an exchange host or a URL
    ("futures host", "HOST = 'fapi.binance.com'\n", "RSK-6"),
    ("COIN-M host", "HOST = 'dapi.binance.com'\n", "RSK-6"),
    ("stream host", "HOST = 'fstream.binance.com'\n", "RSK-6"),
    ("data host", "HOST = 'data.binance.vision'\n", "RSK-6"),
    ("testnet host", "HOST = 'testnet.binancefuture.com'\n", "RSK-6"),
    ("another exchange", "HOST = 'api.bybit.com'\n", "RSK-6"),
    ("host in prose", "NOTE = 'see www.binance.com for the brackets'\n", "RSK-6"),
    ("https url", "URL = 'https://example.org/limits'\n", "RSK-6"),
    ("loopback url", "URL = 'http://127.0.0.1:8080/'\n", "RSK-6"),
    ("wss url", "URL = 'wss://example.org/ws'\n", "RSK-6"),
    ("url in an f-string", "url = f'https://{host}/fapi/v1/premiumIndex'\n", "RSK-6"),
    ("host folded from pieces", "host = 'fapi.' + 'binance' + '.com'\n", "RSK-6"),
    ("host in a docstring", '"""Brackets come from fapi.binance.com."""\n', "RSK-6"),
    # RSK-7: a uniqueness key by the bare symbol (multi-venue task MV1, mutation M1-1)
    ("distinct by symbol", "_distinct((spec.symbol for spec in specs), 'x')\n", "RSK-7"),
    ("distinct by symbol in a list", "_distinct([p.symbol for p in positions], 'x')\n", "RSK-7"),
    ("distinct by symbol in a set", "_distinct({p.symbol for p in positions}, 'x')\n", "RSK-7"),
    (
        "distinct by symbol and source",
        "_distinct(((t.symbol, t.source) for t in tables), 'x')\n",
        "RSK-7",
    ),
    ("distinct as a method", "self._distinct((f.symbol for f in facts), 'x')\n", "RSK-7"),
]


def _table_cases() -> list[tuple[str, str, str]]:
    """One generated break for every row of the tables (the plan's items are pinned above)."""
    cases = [
        (f"import {module}", f"import {module}\n", "RSK-1") for module in sorted(FORBIDDEN_IMPORTS)
    ]
    cases.extend(
        (f"uses {name}", f"import {name.split('.')[0]}\n\nvalue = {name}\n", rule)
        for rule, names in REFERENCE_TABLES
        for name in sorted(names)
    )
    return cases


# Code the engine may write: Decimal with an explicit context, fsum and sqrt, fmean, an aware
# datetime from a given instant, hashes, a lock, and the near misses of every rule (Benefits,
# environment, the word Binance in prose, the mark price, datetime.fromtimestamp).
CLEAN_RISK_MODULE = '''\
"""A risk module that does only what the engine may do (fixture of the static rules)."""

import asyncio
import hashlib
import json
import math
import statistics
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Context, Decimal
from fractions import Fraction

CONTEXT = Context(prec=34)
QUANTUM = Decimal("1E-12")
NOTE = "Binance futures: the mark price drives the liquidation estimate (DOC)"


@dataclass(frozen=True, slots=True)
class Book:
    """Benefits and costs of one book; the environment is the paper account."""

    environment: str
    entry_price: Decimal
    stop_price: Decimal


def sigma(returns: list[float]) -> float:
    mean = math.fsum(returns) / len(returns)
    return math.sqrt(math.fsum((value - mean) ** 2 for value in returns) / len(returns))


def average(values: list[float]) -> float:
    return statistics.fmean(values)


def day_start(now_ms: int) -> datetime:
    moment = datetime.fromtimestamp(now_ms // 1000, tz=UTC)
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def digest(record: dict[str, str]) -> str:
    text = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def quantity(notional: Decimal, price: Decimal, step: Decimal) -> Decimal:
    return CONTEXT.divide(notional, price).quantize(step, rounding=ROUND_DOWN)


def share(part: int, whole: int) -> Fraction:
    return Fraction(part, whole)


async def guarded(lock: asyncio.Lock, now_ms: int) -> int:
    async with lock:
        return now_ms


def unique(specs: list[Book], tables: list[Book]) -> None:
    _distinct((spec.key for spec in specs), "an instrument")
    _distinct(((spec.venue, spec.symbol) for spec in specs), "an instrument")
    _distinct(((table.key, table.source) for table in tables), "a table source")
    _distinct((pool.asset for pool in specs), "a pool asset")
    _distinct(names_of_symbols, "scope symbols")
'''

# The words Phase 4 adds to MONEY_TOKENS (Phase 4 plan task R0).
PHASE_4_MONEY_TOKENS = (
    "stop", "entry", "exit", "liq", "liquidation", "exposure", "loss", "losses", "profit", "mark",
    "bid", "ask", "upnl", "drawdown", "hwm", "risk",
)  # fmt: skip


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_a_planted_breach_is_flagged_by_its_rule_alone(source: str, rule: str) -> None:
    assert rules_of(scan_text(scan_risk_static, source)) == {rule}


@pytest.mark.parametrize(
    ("source", "rule"),
    [case[1:] for case in _table_cases()],
    ids=[case[0] for case in _table_cases()],
)
def test_every_row_of_the_tables_is_flagged(source: str, rule: str) -> None:
    assert rule in rules_of(scan_text(scan_risk_static, source))


def test_every_rule_has_a_fixture_break() -> None:
    assert {case[2] for case in VIOLATING} == set(RULES)


def test_the_clean_risk_fixture_is_not_flagged() -> None:
    assert scan_text(scan_risk_static, CLEAN_RISK_MODULE, "src/trader/risk/clean.py") == []


def test_an_empty_package_passes() -> None:
    source = '"""RiskEngine and Portfolio.\n\nFilled in: Phase 4 (AR-P-04).\n"""\n'
    assert scan_text(scan_risk_static, source, "src/trader/risk/__init__.py") == []


@pytest.mark.parametrize("token", PHASE_4_MONEY_TOKENS)
def test_a_phase_4_money_word_makes_a_float_a_finding(token: str) -> None:
    assert token in MONEY_TOKENS
    assert rules_of(scan_text(scan_money_floats, f"{token}_level: float\n")) == {"MON-1"}
    assert scan_text(scan_money_floats, f"{token}_fraction: float = 0.5\n") == []


def test_the_rules_cover_the_risk_package_and_the_l0_risk_modules(tmp_path: Path) -> None:
    for relative in (
        "src/trader/risk/__init__.py",
        "src/trader/risk/book/state.py",
        "src/trader/risk/__pycache__/stale.py",
        "src/trader_domain/risk_limits.py",
        "src/trader_domain/canonical_json.py",
        "src/trader_domain/venue_liquidation.py",
        "src/trader_domain/settlement.py",
        "src/trader_domain/venues.py",
        "src/trader_domain/clock.py",
        "src/trader_domain/market/risk_view.py",
        "src/trader/marketdata/hub.py",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('"""Fixture."""\n', encoding="utf-8")
    assert [label_of(path, tmp_path) for path in risk_files(tmp_path)] == [
        "src/trader/risk/__init__.py",
        "src/trader/risk/book/state.py",
        "src/trader_domain/canonical_json.py",
        "src/trader_domain/risk_limits.py",
        "src/trader_domain/settlement.py",
        "src/trader_domain/venue_liquidation.py",
    ]


# --- the real tree --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("module", "names"),
    [
        ("risk_records.py", {"canonical_bytes", "canonical_sha256"}),
        ("risk_intent.py", {"content_id"}),
    ],
)
def test_the_encoder_of_the_risk_hashes_and_ids_is_covered(module: str, names: set[str]) -> None:
    # The record hash and the intent id are risk code wherever they are written: the module the
    # risk modules import them from is scanned like a risk module.
    tree = ast.parse((PROJECT_ROOT / DOMAIN_ROOT / module).read_text(encoding="utf-8"))
    sources = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module is not None
        and names & {alias.name for alias in node.names}
    }
    assert sources == {"trader_domain.canonical_json"}
    assert PROJECT_ROOT / DOMAIN_ROOT / "canonical_json.py" in risk_files()


def test_the_rules_look_at_the_real_risk_package() -> None:
    files = risk_files()
    assert PROJECT_ROOT / RISK_PACKAGE_ROOT / "__init__.py" in files
    for name in DOMAIN_RISK_EXTRA:
        assert PROJECT_ROOT / DOMAIN_ROOT / name in files
    prefixes = (
        f"{RISK_PACKAGE_ROOT}/",
        f"{DOMAIN_ROOT}/risk_",
        *(f"{DOMAIN_ROOT}/{name}" for name in DOMAIN_RISK_EXTRA),
    )
    assert all(label_of(path).startswith(prefixes) for path in files)


def test_the_risk_code_has_no_network_chance_clock_environment_or_benchmark() -> None:
    findings = scan_files(scan_risk_static, risk_files())
    assert [finding.render() for finding in findings] == []


# KR1 SET-1 deliberately checks explicit unit contracts, rather than guessing currencies from
# names such as "balance". A unit is Annotated[Decimal, SettlementAsset.USD/USDT/USDC], directly
# or through a type alias. The same contract applies to function arguments and returns. Local
# assignment aliases and calls through local helpers propagate units. A mixed "+" or sum()
# before to_aggregate_unit is a finding. The converter's result is the common aggregate unit.
# If branches join both outcomes. For/while loops join the zero-iteration state and reach a
# fixed point of possible units, including values carried between iterations. Correlations
# between uncertain paths are not inferred: a possible mixed sum is conservatively refused.
# Try/TryStar handlers receive intermediate states; finally and match bodies are scanned.
# Tuple/list bindings, assignment expressions, fixed argument/return contracts, annotated
# globals and captured outer names propagate units into nested named helpers and methods.
# Untyped values remain unknown: this check cannot prove the units of arbitrary runtime data.
class _SettlementScan:
    def __init__(self, tree: ast.Module, label: str) -> None:
        self.resolver = Resolver(tree)
        self.label = label
        self.aliases: dict[str, ast.expr] = {}
        self.functions: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                self.functions.setdefault(node.name, []).append(node)
        self.findings: set[Violation] = set()
        for node in tree.body:
            if isinstance(node, ast.TypeAlias) and isinstance(node.name, ast.Name):
                self.aliases[node.name.id] = node.value
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.aliases[target.id] = node.value

    def annotation(self, node: ast.expr | None, seen: frozenset[str] = frozenset()) -> set[str]:
        if node is None:
            return set()
        name = self.resolver.qualified(node)
        if name is not None and name.rsplit(".", 1)[0].endswith("SettlementAsset"):
            asset = name.rsplit(".", 1)[-1]
            return {asset} if asset in {"USD", "USDT", "USDC"} else set()
        if isinstance(node, ast.Name) and node.id in self.aliases and node.id not in seen:
            return self.annotation(self.aliases[node.id], seen | {node.id})
        if isinstance(node, ast.Subscript):
            generic = self.resolver.qualified(node.value)
            if generic is not None and generic.rsplit(".", 1)[-1] in {"Annotated", "Literal"}:
                values = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
                return set().union(*(self.annotation(value, seen) for value in values))
        return set()

    def mixed(self, node: ast.expr, units: set[str]) -> None:
        if len(units) > 1:
            self.findings.add(
                Violation(
                    self.label, node.lineno, "SET-1", "mixed settlement assets before conversion"
                )
            )

    def expression(  # noqa: C901, PLR0911, PLR0912 - AST expression dispatch
        self,
        node: ast.expr | None,
        env: dict[str, set[str]],
        stack: frozenset[str],
    ) -> set[str]:
        if node is None:
            return set()
        if isinstance(node, ast.Name):
            return set(env.get(node.id, set()))
        if isinstance(node, ast.NamedExpr):
            units = self.expression(node.value, env, stack)
            env.update(self.bindings(node.target, node.value, units, env, stack))
            return units
        if isinstance(node, ast.Call):
            args = [self.expression(arg, env, stack) for arg in node.args]
            keywords = {
                key.arg: self.expression(key.value, env, stack)
                for key in node.keywords
                if key.arg is not None
            }
            name = self.resolver.qualified(node.func)
            if name == "trader_domain.settlement.to_aggregate_unit":
                return {"AGGREGATE"}
            if name == "sum":
                units = set().union(*args, *keywords.values())
                self.mixed(node, units)
                return units
            if name is not None and name in self.functions and name not in stack:
                returns: set[str] = set()
                for function in self.functions[name]:
                    params = [
                        *function.args.posonlyargs,
                        *function.args.args,
                        *function.args.kwonlyargs,
                    ]
                    local = self.join(env)
                    local.update(
                        {
                            param.arg: self.annotation(param.annotation)
                            | (args[index] if index < len(args) else keywords.get(param.arg, set()))
                            for index, param in enumerate(params)
                        }
                    )
                    returns |= self.body(function.body, local, stack | {name})
                    returns |= self.annotation(function.returns)
                return returns
            return set().union(*args, *keywords.values())
        if isinstance(node, ast.BinOp):
            units = self.expression(node.left, env, stack) | self.expression(node.right, env, stack)
            if isinstance(node.op, ast.Add):
                self.mixed(node, units)
            return units
        if isinstance(node, ast.List | ast.Tuple | ast.Set):
            return set().union(*(self.expression(value, env, stack) for value in node.elts))
        if isinstance(node, ast.GeneratorExp | ast.ListComp | ast.SetComp):
            local = dict(env)
            for generator in node.generators:
                units = self.expression(generator.iter, local, stack)
                if isinstance(generator.target, ast.Name):
                    local[generator.target.id] = units
            return self.expression(node.elt, local, stack)
        return set().union(
            *(
                self.expression(child, env, stack)
                for child in ast.iter_child_nodes(node)
                if isinstance(child, ast.expr)
            )
        )

    @staticmethod
    def join(*paths: dict[str, set[str]]) -> dict[str, set[str]]:
        names = set().union(*(path.keys() for path in paths))
        return {name: set().union(*(path.get(name, set()) for path in paths)) for name in names}

    def branches(
        self,
        node: ast.If,
        env: dict[str, set[str]],
        stack: frozenset[str],
        escapes: tuple[dict[str, set[str]], ...],
    ) -> set[str]:
        self.expression(node.test, env, stack)
        taken, other = self.join(env), self.join(env)
        returns = self.body(node.body, taken, stack, escapes=escapes) | self.body(
            node.orelse, other, stack, escapes=escapes
        )
        joined = self.join(taken, other)
        env.clear()
        env.update(joined)
        return returns

    def loop(
        self,
        node: ast.For | ast.AsyncFor | ast.While,
        env: dict[str, set[str]],
        stack: frozenset[str],
        escapes: tuple[dict[str, set[str]], ...],
    ) -> set[str]:
        state = self.join(env)
        returns: set[str] = set()
        while True:
            iteration = self.join(state)
            if isinstance(node, ast.For | ast.AsyncFor):
                units = self.expression(node.iter, state, stack)
                if isinstance(node.target, ast.Name):
                    iteration[node.target.id] = units
            else:
                self.expression(node.test, state, stack)
            returns |= self.body(node.body, iteration, stack, escapes=escapes)
            # Never discard the original/zero-iteration path. The finite asset sets grow
            # monotonically until loop-carried aliases no longer introduce another unit.
            joined = self.join(state, iteration)
            if joined == state:
                break
            state = joined
        other = self.join(state)
        returns |= self.body(node.orelse, other, stack, escapes=escapes)
        env.clear()
        env.update(self.join(state, other))
        return returns

    def exceptions(
        self,
        node: ast.Try | ast.TryStar,
        env: dict[str, set[str]],
        stack: frozenset[str],
        escapes: tuple[dict[str, set[str]], ...],
    ) -> set[str]:
        normal, interrupted = self.join(env), self.join(env)
        # A handler can observe any intermediate binding, including one nested in a branch.
        returns = self.body(node.body, normal, stack, escapes=(*escapes, interrupted))
        returns |= self.body(node.orelse, normal, stack, escapes=escapes)
        paths = [normal]
        for handler in node.handlers:
            caught = self.join(interrupted)
            if handler.name is not None:
                caught[handler.name] = set()
            returns |= self.body(handler.body, caught, stack, escapes=escapes)
            paths.append(caught)
            if isinstance(node, ast.TryStar):
                interrupted = self.join(interrupted, caught)
        continued = self.join(*paths)
        returns |= self.body(node.finalbody, continued, stack, escapes=escapes)
        # Unhandled exceptions execute finally too, but cannot continue afterward.
        returns |= self.body(node.finalbody, self.join(interrupted), stack, escapes=escapes)
        env.clear()
        env.update(continued)
        return returns

    def match_cases(
        self,
        node: ast.Match,
        env: dict[str, set[str]],
        stack: frozenset[str],
        escapes: tuple[dict[str, set[str]], ...],
    ) -> set[str]:
        units = self.expression(node.subject, env, stack)
        paths: list[dict[str, set[str]]] = []
        exhaustive = False
        returns: set[str] = set()
        for case in node.cases:
            local = self.join(env)
            for capture in ast.walk(case.pattern):
                if isinstance(capture, ast.MatchAs | ast.MatchStar) and capture.name is not None:
                    local[capture.name] = set(units)
            self.expression(case.guard, local, stack)
            returns |= self.body(case.body, local, stack, escapes=escapes)
            paths.append(local)
            exhaustive |= (
                isinstance(case.pattern, ast.MatchAs)
                and case.pattern.pattern is None
                and case.guard is None
            )
        if not exhaustive:
            paths.append(self.join(env))
        joined = self.join(*paths)
        env.clear()
        env.update(joined)
        return returns

    def bindings(
        self,
        target: ast.expr,
        value: ast.expr | None,
        units: set[str],
        env: dict[str, set[str]],
        stack: frozenset[str],
    ) -> dict[str, set[str]]:
        if isinstance(target, ast.Name):
            return {target.id: set(units)}
        if isinstance(target, ast.Tuple | ast.List):
            exact = isinstance(value, ast.Tuple | ast.List) and len(target.elts) == len(value.elts)
            result: dict[str, set[str]] = {}
            for index, item in enumerate(target.elts):
                child = (
                    value.elts[index] if exact and isinstance(value, ast.Tuple | ast.List) else None
                )
                known = units if child is None else self.expression(child, env, stack)
                result.update(self.bindings(item, child, known, env, stack))
            return result
        if isinstance(target, ast.Starred):
            return self.bindings(target.value, None, units, env, stack)
        return {}

    def assignment(
        self,
        node: ast.Assign | ast.AnnAssign | ast.AugAssign,
        env: dict[str, set[str]],
        stack: frozenset[str],
    ) -> None:
        units = self.expression(node.value, env, stack)
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if isinstance(node, ast.AnnAssign):
            units |= self.annotation(node.annotation)
        elif isinstance(node, ast.AugAssign):
            units |= self.expression(node.target, env, stack)
            if isinstance(node.op, ast.Add):
                self.mixed(node.value, units)
        bindings: dict[str, set[str]] = {}
        for target in targets:
            bindings.update(self.bindings(target, node.value, units, env, stack))
        env.update(bindings)

    def body(  # noqa: C901, PLR0912 - dispatch across the supported statement families
        self,
        statements: list[ast.stmt],
        env: dict[str, set[str]],
        stack: frozenset[str],
        *,
        escapes: tuple[dict[str, set[str]], ...] = (),
    ) -> set[str]:
        returns: set[str] = set()
        for node in statements:
            if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
                self.assignment(node, env, stack)
            elif isinstance(node, ast.Return):
                returns |= self.expression(node.value, env, stack)
            elif isinstance(node, ast.Expr):
                self.expression(node.value, env, stack)
            elif isinstance(node, ast.If):
                returns |= self.branches(node, env, stack, escapes)
            elif isinstance(node, ast.For | ast.AsyncFor | ast.While):
                returns |= self.loop(node, env, stack, escapes)
            elif isinstance(node, ast.Try | ast.TryStar):
                returns |= self.exceptions(node, env, stack, escapes)
            elif isinstance(node, ast.Match):
                returns |= self.match_cases(node, env, stack, escapes)
            elif isinstance(node, ast.With | ast.AsyncWith):
                for item in node.items:
                    self.expression(item.context_expr, env, stack)
                returns |= self.body(node.body, env, stack, escapes=escapes)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                local = self.join(env)
                arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
                local.update({arg.arg: self.annotation(arg.annotation) for arg in arguments})
                self.body(node.body, local, stack | {node.name})
            elif isinstance(node, ast.ClassDef):
                self.body(node.body, self.join(env), stack)
            else:
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, ast.expr):
                        self.expression(child, env, stack)
            for interrupted in escapes:
                interrupted.update(self.join(interrupted, env))
        return returns


def scan_settlement_static(tree: ast.Module, label: str) -> list[Violation]:
    scanner = _SettlementScan(tree, label)
    annotations = [
        node.annotation for node in ast.walk(tree) if isinstance(node, ast.arg | ast.AnnAssign)
    ]
    annotations += [
        function.returns for functions in scanner.functions.values() for function in functions
    ]
    if not any(scanner.annotation(node) for node in annotations):
        return []
    scanner.body(tree.body, {}, frozenset())
    return sorted(scanner.findings)


SETTLEMENT_SEED = """\
from decimal import Decimal
from typing import Annotated
from trader_domain.settlement import SettlementAsset as Asset, to_aggregate_unit as convert
type Dollars = Annotated[Decimal, Asset.USD]
type Tokens = Annotated[Decimal, Asset.USDT]
"""


@pytest.mark.parametrize(
    "body",
    [
        "def f(a: Dollars, b: Tokens):\n    return a + b\n",
        "def f(a: Dollars, b: Tokens):\n    return sum([a, b])\n",
        "def f(a: Dollars, b: Tokens):\n    c = a\n    c += b\n    return c\n",
        "def plus(a, b):\n    return a + b\ndef f(a: Dollars, b: Tokens):\n    return plus(a, b)\n",
        (
            "def echo(a):\n    return a\n"
            "def f(a: Dollars, b: Tokens):\n    return sum(echo(x) for x in [a, b])\n"
        ),
        "def dollars() -> Dollars: ...\ndef tokens() -> Tokens: ...\nx = dollars() + tokens()\n",
    ],
)
def test_set_1_catches_a_mixed_sum_including_through_a_helper(body: str) -> None:
    assert rules_of(scan_text(scan_settlement_static, SETTLEMENT_SEED + body)) == {"SET-1"}


@pytest.mark.parametrize(
    "body",
    [
        "def f(a: Dollars, b: Dollars):\n    return a + b\n",
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    return convert(a, Asset.USD) + convert(b, Asset.USDT)\n"
        ),
        "def f(a: Dollars):\n    return sum([a, a])\n",
        # Unknown units are not a claim of safety.
        "def f(a: Decimal, b: Decimal):\n    return a + b\n",
    ],
)
def test_set_1_allows_same_units_and_explicit_conversion(body: str) -> None:
    assert scan_text(scan_settlement_static, SETTLEMENT_SEED + body) == []


@pytest.mark.parametrize(
    "body",
    [
        (
            "def f(a: Dollars, b: Tokens, flag: bool):\n"
            "    x = a\n    if flag:\n        x = b\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag: bool):\n"
            "    if flag:\n        x = a\n    else:\n        x = b\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    x = a\n    for item in [a, b]:\n        x = item\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag: bool):\n"
            "    x = a\n    y = a\n    while flag:\n"
            "        x = y\n        y = b\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, items):\n"
            "    x = b\n    for item in items:\n        x = a\n    return x + a\n"
        ),
    ],
)
def test_set_1_joins_typed_aliases_across_branches_and_loops(body: str) -> None:
    assert rules_of(scan_text(scan_settlement_static, SETTLEMENT_SEED + body)) == {"SET-1"}


@pytest.mark.parametrize(
    "body",
    [
        (
            "def f(a: Dollars, c: Dollars, flag: bool):\n"
            "    x = a\n    if flag:\n        x = c\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag: bool):\n"
            "    x = a\n    if flag:\n        x = convert(a, Asset.USD)\n"
            "    else:\n        x = convert(b, Asset.USDT)\n    return x + convert(a, Asset.USD)\n"
        ),
        (
            "def f(a: Dollars, c: Dollars, items):\n"
            "    x = a\n    for item in items:\n        x = c\n    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, items):\n"
            "    x = convert(a, Asset.USD)\n    for item in items:\n"
            "        x = convert(b, Asset.USDT)\n    return x + convert(a, Asset.USD)\n"
        ),
    ],
)
def test_set_1_control_flow_keeps_same_unit_and_converted_positive_controls(body: str) -> None:
    assert scan_text(scan_settlement_static, SETTLEMENT_SEED + body) == []


@pytest.mark.parametrize(
    "body",
    [
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    try:\n"
            "        return a + b\n"
            "    except ValueError:\n"
            "        return a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    try:\n"
            "        call()\n"
            "    except ValueError:\n"
            "        return a + b\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    try:\n"
            "        call()\n"
            "    finally:\n"
            "        x = a + b\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    x = a\n"
            "    try:\n"
            "        x = b\n"
            "        call()\n"
            "        x = a\n"
            "    except ValueError:\n"
            "        pass\n"
            "    return x + a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    try:\n"
            "        call()\n"
            "    except* ValueError:\n"
            "        x = a + b\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag):\n"
            "    match flag:\n"
            "        case True:\n"
            "            return a + b\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag):\n"
            "    x = a\n"
            "    match flag:\n"
            "        case True:\n"
            "            x = b\n"
            "    return x + a\n"
        ),
        "def f(a: Dollars, b: Tokens):\n    return sum([b], start=a)\n",
        "def f(a: Dollars, b: Tokens):\n    left, right = (a, b)\n    return left + right\n",
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    def g(x: Dollars, y: Tokens):\n"
            "        return x + y\n"
            "    return g(a, b)\n"
        ),
        "def f(a: Dollars, b: Tokens):\n    def g():\n        return a + b\n    return g()\n",
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    def g(x, y):\n"
            "        return x + y\n"
            "    return g(a, b)\n"
        ),
        (
            "class Helpers:\n"
            "    @staticmethod\n"
            "    def f(a: Dollars, b: Tokens):\n"
            "        return a + b\n"
        ),
        "def f(a: Dollars, b: Tokens):\n    (alias := a)\n    return alias + b\n",
        "d: Dollars\nt: Tokens\ndef f():\n    return d + t\n",
    ],
)
def test_set_1_covers_exceptions_match_destructuring_keywords_and_nested_helpers(body: str) -> None:
    assert rules_of(scan_text(scan_settlement_static, SETTLEMENT_SEED + body)) == {"SET-1"}


@pytest.mark.parametrize(
    "body",
    [
        (
            "def f(a: Dollars, c: Dollars):\n"
            "    try:\n"
            "        return a + c\n"
            "    except ValueError:\n"
            "        return a\n"
        ),
        (
            "def f(a: Dollars, b: Tokens):\n"
            "    x = a\n"
            "    try:\n"
            "        x = convert(a, Asset.USD)\n"
            "    except ValueError:\n"
            "        x = convert(b, Asset.USDT)\n"
            "    return x + convert(a, Asset.USD)\n"
        ),
        (
            "def f(a: Dollars, b: Tokens, flag):\n"
            "    x = a\n"
            "    match flag:\n"
            "        case True:\n"
            "            x = convert(a, Asset.USD)\n"
            "        case _:\n"
            "            x = convert(b, Asset.USDT)\n"
            "    return x + convert(a, Asset.USD)\n"
        ),
        "def f(a: Dollars, b: Tokens):\n    left, right = (a, b)\n    return left + a\n",
        "def f(a: Dollars, c: Dollars):\n    return sum([c], start=a)\n",
        (
            "class Helpers:\n"
            "    @staticmethod\n"
            "    def f(a: Dollars, c: Dollars):\n"
            "        return a + c\n"
        ),
        "def f(a: Dollars, c: Dollars):\n    (alias := a)\n    return alias + c\n",
    ],
)
def test_set_1_extended_statement_positive_controls(body: str) -> None:
    assert scan_text(scan_settlement_static, SETTLEMENT_SEED + body) == []


def settlement_sum_files(base: Path = PROJECT_ROOT) -> list[Path]:
    domain = base / DOMAIN_ROOT
    return sorted(
        {
            path
            for pattern in ("risk_*.py", "venue*.py", "two_leg.py", "xv.py")
            for path in domain.glob(pattern)
        }
    )


def test_set_1_scope_covers_each_named_family_and_only_exempts_the_converter(
    tmp_path: Path,
) -> None:
    names = (
        "risk_book.py",
        "venues.py",
        "venue_liquidation.py",
        "two_leg.py",
        "xv.py",
        "settlement.py",
    )
    for name in names:
        path = tmp_path / DOMAIN_ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('"""Seed."""\n', encoding="utf-8")
    assert {path.name for path in settlement_sum_files(tmp_path)} == set(names) - {"settlement.py"}


def test_set_1_real_risk_and_venue_helpers_never_add_different_units() -> None:
    assert scan_files(scan_settlement_static, settlement_sum_files()) == []
