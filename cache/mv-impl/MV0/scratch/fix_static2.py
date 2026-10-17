"""Scratch patch: lint fixes of tests/architecture/test_venue_static.py."""

from pathlib import Path

PATH = Path("tests/architecture/test_venue_static.py")
text = PATH.read_text(encoding="utf-8")

SUBS = [
    (
        "            for before, after in zip(body, body[1:], strict=False):\n",
        "            for before, after in pairwise(body):\n",
    ),
    (
        "import tokenize\nfrom collections.abc import Iterator, Mapping\n",
        "import tokenize\nfrom collections.abc import Iterator, Mapping\nfrom itertools import pairwise\n",
    ),
    (
        '''def _identifier_names(node: ast.AST) -> list[str]:
    names = [
        value
        for field in ("name", "id", "attr", "arg", "asname", "module")
        if isinstance(value := getattr(node, field, None), str)
    ]
    return names
''',
        '''def _identifier_names(node: ast.AST) -> list[str]:
    return [
        value
        for field in ("name", "id", "attr", "arg", "asname", "module")
        if isinstance(value := getattr(node, field, None), str)
    ]
''',
    ),
    (
        '''        for name in _identifier_names(node):
            if name not in ALLOWED_IDENTIFIERS and _binance_text(name):
                findings.append(
                    Violation(label, getattr(node, "lineno", 0), "VEN-4", f"name {name}")
                )
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and _binance_text(token.string):
            findings.append(Violation(label, token.start[0], "VEN-4", "comment"))
    return findings
''',
        '''        findings.extend(
            Violation(label, getattr(node, "lineno", 0), "VEN-4", f"name {name}")
            for name in _identifier_names(node)
            if name not in ALLOWED_IDENTIFIERS and _binance_text(name)
        )
    findings.extend(
        Violation(label, token.start[0], "VEN-4", "comment")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and _binance_text(token.string)
    )
    return findings
''',
    ),
    (
        '''        "def _host_of(venue):\\n    x = 1 if venue is ContractVenue.USD_M else 2\\n"
        "    require_binance_segment(venue)\\n    return x\\n",
''',
        '''        (
            "def _host_of(venue):\\n    x = 1 if venue is ContractVenue.USD_M else 2\\n"
            "    require_binance_segment(venue)\\n    return x\\n"
        ),
''',
    ),
    (
        '''        "def _host_of(venue, other):\\n    require_binance_segment(other)\\n"
        "    return 1 if venue is ContractVenue.USD_M else 2\\n",
''',
        '''        (
            "def _host_of(venue, other):\\n    require_binance_segment(other)\\n"
            "    return 1 if venue is ContractVenue.USD_M else 2\\n"
        ),
''',
    ),
    (
        '''        "def _host_of(venue):\\n    require_binance_segment(venue)\\n"
        "    return 1 if venue is ContractVenue.USD_M else 2\\n",
''',
        '''        (
            "def _host_of(venue):\\n    require_binance_segment(venue)\\n"
            "    return 1 if venue is ContractVenue.USD_M else 2\\n"
        ),
''',
    ),
    (
        '''        "class MarketFacts:\\n    def listing_of(self, venue):\\n"
        "        require_binance_segment(venue)\\n"
        "        return self.a if venue is ContractVenue.USD_M else self.b\\n",
''',
        '''        (
            "class MarketFacts:\\n    def listing_of(self, venue):\\n"
            "        require_binance_segment(venue)\\n"
            "        return self.a if venue is ContractVenue.USD_M else self.b\\n"
        ),
''',
    ),
    (
        '''        "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
        " ContractVenue.OKX_SWAP: 4}\\n",
''',
        '''        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4}\\n"
        ),
''',
    ),
]
for old, new in SUBS:
    assert text.count(old) == 1, old[:60]
    text = text.replace(old, new)
PATH.write_text(text, encoding="utf-8", newline="\n")
print("patched")
