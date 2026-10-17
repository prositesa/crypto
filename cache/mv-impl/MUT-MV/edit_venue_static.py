"""One-shot edit of tests/architecture/test_venue_static.py for finding MUT-MV-02 (scratch)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
p = ROOT / "tests" / "architecture" / "test_venue_static.py"
s = p.read_text(encoding="utf-8")


def swap(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)


swap(
    '''    VEN-3  a mapping literal keyed by ``ContractVenue`` members that is neither TOTAL (every
           member) nor Binance-scoped (exactly the members of ``BINANCE_SEGMENTS``, and named in
           ``BINANCE_SCOPED_MAPPINGS``); the named ones are checked again at run time.
''',
    '''    VEN-3  a mapping literal keyed by ``ContractVenue`` members that is neither TOTAL (every
           member) nor Binance-scoped (exactly the members of ``BINANCE_SEGMENTS``, and named in
           ``BINANCE_SCOPED_MAPPINGS``); the named ones are checked again at run time.

A MEMBER is any spelling of one (mutation review of MV0, finding MUT-MV-02: three planted two-way
branches, by a value string, through an alias of the enum and by a ``match`` on ``venue.value``,
passed every rule): ``ContractVenue.X``; the same through any name the module binds to the enum
(``import ... as``, ``segment = ContractVenue``, a chain of them) or through an attribute that names
it (``contract_family.ContractVenue.X``); ``ContractVenue("X")``, ``ContractVenue["X"]`` and
``getattr(ContractVenue, "X")``; and a string constant equal to a member's value or name (a
``StrEnum`` member equals its value: ``venue == "USD_M"``, ``case "USD_M":``, a mapping keyed by
``"USD_M"``). A compared ``x.value`` or ``x.name`` is the value ``x`` for the guard check. VEN-2
finds the enum through the same names.
''',
)

swap(
    '''def _is_member(node: ast.AST) -> bool:
    """``ContractVenue.X``."""
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == ENUM_NAME
    )


def _members_of(node: ast.expr) -> list[str]:
    """The member names in ``node`` when it is a member or a tuple, list or set of members."""
    if _is_member(node):
        return [node.attr] if isinstance(node, ast.Attribute) else []
    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [
            element.attr
            for element in node.elts
            if isinstance(element, ast.Attribute) and _is_member(element)
        ]
    return []
''',
    '''# Every spelling of a member as text: its value and its name (equal today; both are matched).
MEMBER_TEXTS: Final = {member.value: member.name for member in ContractVenue} | {
    member.name: member.name for member in ContractVenue
}
_COLLECTION_CALLS: Final = frozenset({"tuple", "list", "set", "frozenset"})


def _refers_to_enum(node: ast.AST | None, aliases: frozenset[str]) -> bool:
    """``ContractVenue``, a name bound to it, or an attribute that names it (``cf.ContractVenue``)."""
    if isinstance(node, ast.Name):
        return node.id in aliases
    return isinstance(node, ast.Attribute) and node.attr == ENUM_NAME


def enum_aliases(tree: ast.Module) -> frozenset[str]:
    """``ContractVenue`` and every name the module binds to it (``import ... as``, assignments)."""
    names = {ENUM_NAME}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(a.asname for a in node.names if a.name == ENUM_NAME and a.asname)
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            targets: list[ast.expr] = []
            value: ast.expr | None = None
            if isinstance(node, ast.Assign):
                targets, value = list(node.targets), node.value
            elif isinstance(node, ast.AnnAssign | ast.NamedExpr):
                targets, value = [node.target], node.value
            if not _refers_to_enum(value, frozenset(names)):
                continue
            for target in targets:
                if isinstance(target, ast.Name) and target.id not in names:
                    names.add(target.id)
                    changed = True
    return frozenset(names)


def _text_of(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return MEMBER_TEXTS.get(node.value)
    return None


def _member(node: ast.AST | None, aliases: frozenset[str]) -> str | None:
    """The member name ``node`` spells (see the module docstring), else None."""
    if isinstance(node, ast.Attribute) and _refers_to_enum(node.value, aliases):
        return node.attr if node.attr in MEMBER_TEXTS else None
    if isinstance(node, ast.Subscript) and _refers_to_enum(node.value, aliases):
        return _text_of(node.slice)
    if isinstance(node, ast.Call) and node.args:
        if _refers_to_enum(node.func, aliases):
            return _text_of(node.args[0])
        getter = isinstance(node.func, ast.Name) and node.func.id == "getattr"
        if getter and len(node.args) > 1 and _refers_to_enum(node.args[0], aliases):
            return _text_of(node.args[1])
        return None
    return _text_of(node)


def _is_member(node: ast.AST | None, aliases: frozenset[str]) -> bool:
    return _member(node, aliases) is not None


def _members_of(node: ast.expr, aliases: frozenset[str]) -> list[str]:
    """The member names in ``node`` when it is a member or a collection of members."""
    single = _member(node, aliases)
    if single is not None:
        return [single]
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _COLLECTION_CALLS
        and len(node.args) == 1
    ):
        return _members_of(node.args[0], aliases)
    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [name for element in node.elts if (name := _member(element, aliases)) is not None]
    return []


def _compared(node: ast.expr | None) -> ast.expr | None:
    """``x`` for ``x.value`` and ``x.name`` (the member's text), else the node itself."""
    if isinstance(node, ast.Attribute) and node.attr in {"value", "name"}:
        return node.value
    return node
''',
)

swap(
    '''    for scope, node in _scoped_nodes(tree):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            if any(_members_of(operand) for operand in operands):
                other = next((item for item in operands if not _members_of(item)), None)
                yield scope, node.lineno, other
        elif isinstance(node, ast.MatchValue) and _is_member(node.value):
            yield scope, node.lineno, None
''',
    '''    aliases = enum_aliases(tree)
    for scope, node in _scoped_nodes(tree):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            if any(_members_of(operand, aliases) for operand in operands):
                other = next((item for item in operands if not _members_of(item, aliases)), None)
                yield scope, node.lineno, _compared(other)
        elif isinstance(node, ast.MatchValue) and _is_member(node.value, aliases):
            yield scope, node.lineno, None
''',
)

swap(
    '''    if label in ITERATION_FILES:
        return []
    findings: list[Violation] = []
    for node in ast.walk(tree):
        iterated: list[ast.expr] = []
''',
    '''    if label in ITERATION_FILES:
        return []
    aliases = enum_aliases(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        iterated: list[ast.expr] = []
''',
)
swap(
    '''            for item in iterated
            if isinstance(item, ast.Name) and item.id == ENUM_NAME
        )''',
    '''            for item in iterated
            if _refers_to_enum(item, aliases)
        )''',
)

swap(
    '''    names = _mapping_names(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        keys = [key.attr for key in node.keys if isinstance(key, ast.Attribute) and _is_member(key)]
''',
    '''    names = _mapping_names(tree)
    aliases = enum_aliases(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        keys = [name for key in node.keys if (name := _member(key, aliases)) is not None]
''',
)

# --- the planted bypasses of the review, and the other spellings, must each be flagged ---------
swap(
    '''    (
        "a listed Binance mapping with a third member",
        _RESTMETER,
        "_HOSTS = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.OKX_SWAP: 3}\\n",
        "VEN-3",
    ),
]
''',
    '''    (
        "a listed Binance mapping with a third member",
        _RESTMETER,
        "_HOSTS = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.OKX_SWAP: 3}\\n",
        "VEN-3",
    ),
    # finding MUT-MV-02: the three planted bypasses of the review, verbatim (restmeter.py)
    (
        "review mutant P02: a branch by the value string",
        _RESTMETER,
        (
            "def _host_by_value(venue: ContractVenue) -> str:\\n"
            '    """Reviewer mutant P02."""\\n'
            '    return HOST_FAPI if venue == "USD_M" else HOST_DAPI\\n'
        ),
        "VEN-1",
    ),
    (
        "review mutant P03: a branch through an alias of the enum",
        _RESTMETER,
        (
            "def _host_by_alias(venue: ContractVenue) -> str:\\n"
            '    """Reviewer mutant P03."""\\n'
            "    segment = ContractVenue\\n"
            "    return HOST_FAPI if venue is segment.USD_M else HOST_DAPI\\n"
        ),
        "VEN-1",
    ),
    (
        "review mutant P04: a match on the member's value",
        _RESTMETER,
        (
            "def _host_by_match(venue: ContractVenue) -> str:\\n"
            '    """Reviewer mutant P04."""\\n'
            "    match venue.value:\\n"
            '        case "USD_M":\\n'
            "            return HOST_FAPI\\n"
            "        case _:\\n"
            "            return HOST_DAPI\\n"
        ),
        "VEN-1",
    ),
    (
        "a branch through an import alias",
        "src/x.py",
        "from trader_domain.contract_family import ContractVenue as CV\\ny = v is CV.COIN_M\\n",
        "VEN-1",
    ),
    (
        "a branch through a chain of aliases",
        "src/x.py",
        "A = ContractVenue\\nB: type = A\\ny = v is B.COIN_M\\n",
        "VEN-1",
    ),
    (
        "a branch through the module attribute",
        "src/x.py",
        "y = v is contract_family.ContractVenue.USD_M\\n",
        "VEN-1",
    ),
    ("a branch by the name string", "src/x.py", 'y = v.name == "COIN_M"\\n', "VEN-1"),
    ("a branch by the enum call", "src/x.py", 'y = v is ContractVenue("USD_M")\\n', "VEN-1"),
    ("a branch by the enum lookup", "src/x.py", 'y = v is ContractVenue["USD_M"]\\n', "VEN-1"),
    ("a branch by getattr", "src/x.py", 'y = v is getattr(ContractVenue, "USD_M")\\n', "VEN-1"),
    ("a membership in value strings", "src/x.py", 'y = v in ("USD_M", "COIN_M")\\n', "VEN-1"),
    (
        "a membership in a frozenset of members",
        "src/x.py",
        "y = v in frozenset({ContractVenue.USD_M})\\n",
        "VEN-1",
    ),
    (
        "a match on a value string with an or-pattern",
        "src/x.py",
        'match v:\\n    case "USD_M" | "COIN_M":\\n        pass\\n',
        "VEN-1",
    ),
    (
        "a listed site whose guard is on another value than the compared x.value",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue, other):\\n    require_binance_segment(other)\\n"
            '    return 1 if venue.value == "USD_M" else 2\\n'
        ),
        "VEN-1",
    ),
    (
        "a for loop over an alias of the enum",
        "src/x.py",
        "from trader_domain.contract_family import ContractVenue as CV\\nfor v in CV:\\n    pass\\n",
        "VEN-2",
    ),
    ("a list of the module attribute", "src/x.py", "x = list(cf.ContractVenue)\\n", "VEN-2"),
    (
        "a mapping keyed by the value strings, not listed",
        "src/x.py",
        'M = {"USD_M": 1, "COIN_M": 2}\\n',
        "VEN-3",
    ),
    (
        "a mapping keyed through an alias",
        "src/x.py",
        "S = ContractVenue\\nM = {S.USD_M: 1, S.COIN_M: 2}\\n",
        "VEN-3",
    ),
]
''',
)

swap(
    '''    (
        "a loop over the enum in the vocabulary",
        "src/trader_domain/venues.py",
        "x = list(ContractVenue)\\n",
    ),
]
''',
    '''    (
        "a loop over the enum in the vocabulary",
        "src/trader_domain/venues.py",
        "x = list(ContractVenue)\\n",
    ),
    (
        "a guarded listed site that compares the member's value",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue):\\n    require_binance_segment(venue)\\n"
            '    return 1 if venue.value == "USD_M" else 2\\n'
        ),
    ),
    (
        "a listed Binance-scoped mapping keyed by the value strings",
        _RESTMETER,
        '_HOSTS = {"USD_M": 1, "COIN_M": 2}\\n',
    ),
    ("another string", "src/x.py", 'y = v == "USD"\\nz = {"COIN": 1}\\n'),
    ("an alias that is a member, not the enum", "src/x.py", "S = ContractVenue.USD_M\\nx = [S]\\n"),
]
''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("edited")
