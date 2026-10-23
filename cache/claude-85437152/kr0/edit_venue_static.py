"""Scratch editor for KR0: tests/architecture/test_venue_static.py, the Kraken words."""

import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''    VEN-4  the text ``fapi`` or ``dapi`` (any case) or ``binance`` (lower case) in a string, an
           identifier or a comment of an L0 venue or risk module (``risk_*.py``, ``venue*.py``,
           ``coin_map.py``, ``two_leg.py``); docstrings are prose and are not scanned, and the
           guard's own name ``require_binance_segment`` is allowed.
''',
    '''    VEN-4  the text ``fapi`` or ``dapi`` (any case) or ``binance`` (lower case), and, from the
           Kraken task KR0 (.cache/kr-design/PLAN.md), ``kraken`` (lower case) or ``xbt`` or
           ``futures.kraken`` (any case), in a string, an identifier or a comment of an L0 venue
           or risk module (``risk_*.py``, ``venue*.py``, ``coin_map.py``, ``two_leg.py``,
           ``settlement.py``, ``xv.py``); docstrings are prose and are not scanned, the guard's
           own name ``require_binance_segment`` is allowed, and so are the five Kraken
           spot-margin kernel names of ``risk_cash.py`` (FV plan task FV2, written before the
           Kraken words joined; ``ALLOWED_KRAKEN_KERNELS``, pinned below).
''',
)

rep(
    '''# VEN-4.
L0_VENUE_GLOBS: Final = ("risk_*.py", "venue*.py", "coin_map.py", "two_leg.py")
FAPI_DAPI: Final = re.compile(r"(?i)fapi|dapi")
BINANCE_WORD: Final = re.compile(r"binance")
ALLOWED_IDENTIFIERS: Final = frozenset({GUARD})
''',
    '''# VEN-4 (the Kraken words, settlement.py and xv.py: Kraken task KR0).
L0_VENUE_GLOBS: Final = (
    "risk_*.py",
    "venue*.py",
    "coin_map.py",
    "two_leg.py",
    "settlement.py",
    "xv.py",
)
FAPI_DAPI: Final = re.compile(r"(?i)fapi|dapi")
BINANCE_WORD: Final = re.compile(r"binance")
# ``kraken`` in lower case (the venue's value KRAKEN and its name Kraken are words of the
# vocabulary, as BINANCE and Binance are); ``xbt`` (Kraken's name of BTC, as in PF_XBTUSD) and the
# host fragment ``futures.kraken`` in any case.
KRAKEN_WORDS: Final = re.compile(r"kraken|(?i:xbt|futures\\.kraken)")
ALLOWED_IDENTIFIERS: Final = frozenset({GUARD})
_RISK_CASH = "src/trader_domain/risk_cash.py"
# The Kraken spot-margin kernels of the FV plan (.cache/fv-design/PLAN.md sections 7.1 and 7.2,
# task FV2), named before task KR0 made ``kraken`` a VEN-4 word: identifiers only, in that file
# only, and each must still exist (a test below), so the row can never hide a new name.
ALLOWED_KRAKEN_KERNELS: Final = frozenset(
    {
        (_RISK_CASH, "kraken_hourly_rate"),
        (_RISK_CASH, "kraken_ml_long"),
        (_RISK_CASH, "kraken_ml_short"),
        (_RISK_CASH, "kraken_margin_level"),
        (_RISK_CASH, "_kraken_stop"),
    }
)
''',
)

rep(
    '''def _binance_text(text: str) -> bool:
    return bool(FAPI_DAPI.search(text) or BINANCE_WORD.search(text))
''',
    '''def _binance_text(text: str) -> bool:
    return bool(FAPI_DAPI.search(text) or BINANCE_WORD.search(text))


def _kraken_text(text: str) -> bool:
    return KRAKEN_WORDS.search(text) is not None


def _venue_text(text: str) -> bool:
    return _binance_text(text) or _kraken_text(text)


def _forbidden_name(label: str, name: str) -> bool:
    if name in ALLOWED_IDENTIFIERS:
        return False
    kraken = _kraken_text(name) and (label, name) not in ALLOWED_KRAKEN_KERNELS
    return _binance_text(name) or kraken
''',
)

rep(
    '''            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if _binance_text(text):
                findings.append(Violation(label, node.lineno, "VEN-4", f"text {text[:40]!r}"))
        findings.extend(
            Violation(label, getattr(node, "lineno", 0), "VEN-4", f"name {name}")
            for name in _identifier_names(node)
            if name not in ALLOWED_IDENTIFIERS and _binance_text(name)
        )
    findings.extend(
        Violation(label, token.start[0], "VEN-4", "comment")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and _binance_text(token.string)
    )''',
    '''            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if _venue_text(text):
                findings.append(Violation(label, node.lineno, "VEN-4", f"text {text[:40]!r}"))
        findings.extend(
            Violation(label, getattr(node, "lineno", 0), "VEN-4", f"name {name}")
            for name in _identifier_names(node)
            if _forbidden_name(label, name)
        )
    findings.extend(
        Violation(label, token.start[0], "VEN-4", "comment")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and _venue_text(token.string)
    )''',
)

rep(
    '''    (
        "a total mapping",
        "src/x.py",
        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4}\\n"
        ),
    ),''',
    '''    (
        "a total mapping",
        "src/x.py",
        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4, ContractVenue.KRAKEN_PF: 5}\\n"
        ),
    ),''',
)

rep(
    '''    (
        "a mapping keyed through an alias",
        "src/x.py",
        "S = ContractVenue\\nM = {S.USD_M: 1, S.COIN_M: 2}\\n",
        "VEN-3",
    ),
]''',
    '''    (
        "a mapping keyed through an alias",
        "src/x.py",
        "S = ContractVenue\\nM = {S.USD_M: 1, S.COIN_M: 2}\\n",
        "VEN-3",
    ),
    (
        "a mapping of the four segments before Kraken (task KR0: no longer total)",
        "src/x.py",
        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4}\\n"
        ),
        "VEN-3",
    ),
    (
        "a two-way branch that sends the Kraken segment to the USD-M arm (mutation K0-7)",
        _ENDPOINTS_LABEL,
        "def _host_of(venue):\\n    return 1 if venue != ContractVenue.COIN_M else 2\\n",
        "VEN-1",
    ),
]''',
)

rep(
    '''        ('X = 1\\n"""An attribute docstring that names fapi."""\\n', False),
    ],
)
def test_the_venue_text_rule_fires_on_code_and_not_on_prose(source: str, named: bool) -> None:
    found = scan_venue_text(ast.parse(source), "src/trader_domain/venues.py", source)
    assert bool(found) is named, found
''',
    '''        ('X = 1\\n"""An attribute docstring that names fapi."""\\n', False),
        # the Kraken words (task KR0)
        ("HOST = 'futures.kraken.com'\\n", True),
        ("HOST = 'FUTURES.KRAKEN.COM'\\n", True),
        ("PATH = '/derivatives/api/v3/tickers/kraken'\\n", True),
        ("SYMBOL = 'PF_XBTUSD'\\n", True),
        ("CURRENCY = 'xbt'\\n", True),
        ("def kraken_rows():\\n    return 1\\n", True),
        ("xbt_price = 1\\n", True),
        ("def f():\\n    return 1  # the kraken row\\n", True),
        ("def kraken_ml_long():\\n    return 1\\n", True),  # allowed in risk_cash.py only
        ('"""Docstrings are prose: kraken, XBT and futures.kraken.com."""\\n', False),
        ("VENUE = 'KRAKEN'\\nNAME = 'Kraken'\\nKRAKEN_PF = 1\\n", False),
        ('X = 1\\n"""An attribute docstring that names PF_XBTUSD on kraken."""\\n', False),
    ],
)
def test_the_venue_text_rule_fires_on_code_and_not_on_prose(source: str, named: bool) -> None:
    found = scan_venue_text(ast.parse(source), "src/trader_domain/venues.py", source)
    assert bool(found) is named, found


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ("def kraken_ml_long():\\n    return _kraken_stop()\\n", False),
        ("def kraken_rows():\\n    return 1\\n", True),  # a sixth name is a finding
        ("HOST = 'futures.kraken.com'\\n", True),
        ("x = 1  # the kraken_ml_long row\\n", True),  # a comment is never allowed
        ("NAME = 'kraken_hourly_rate'\\n", True),  # nor a string
    ],
)
def test_the_allowed_kraken_kernel_names_are_identifiers_of_one_file_only(
    source: str, named: bool
) -> None:
    found = scan_venue_text(ast.parse(source), _RISK_CASH, source)
    assert bool(found) is named, found
''',
)

rep(
    '''def test_no_l0_venue_or_risk_module_names_a_binance_host_path_or_package() -> None:
    assert _render(_scan_venue_files(_l0_venue_files())) == []
''',
    '''def test_no_l0_venue_or_risk_module_names_a_binance_host_path_or_package() -> None:
    assert _render(_scan_venue_files(_l0_venue_files())) == []


def test_every_allowed_kraken_kernel_name_still_exists_so_that_no_row_can_hide_a_new_one() -> None:
    """Kraken task KR0: the five FV2 kernel names are the only Kraken words of an L0 risk module."""
    assert {label for label, _ in ALLOWED_KRAKEN_KERNELS} == {_RISK_CASH}
    tree = ast.parse(PROJECT_ROOT.joinpath(_RISK_CASH).read_bytes())
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    assert {name for _, name in ALLOWED_KRAKEN_KERNELS} <= defined
    assert len(ALLOWED_KRAKEN_KERNELS) == 5
''',
)

path.write_text(s, encoding="utf-8", newline="\n")
print("ok")
