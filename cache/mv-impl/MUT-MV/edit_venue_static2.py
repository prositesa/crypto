"""Second edit of test_venue_static.py (MUT-MV-02): names bound to a member count as members."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
p = ROOT / "tests" / "architecture" / "test_venue_static.py"
s = p.read_text(encoding="utf-8")
start = s.index("def _refers_to_enum(")
end = s.index("def _compared(")
new = '''@dataclass(frozen=True, slots=True)
class EnumNames:
    """The names a module binds to the enum, and the names it binds to one member."""

    enum: frozenset[str]
    members: Mapping[str, str]


def _refers_to_enum(node: ast.AST | None, names: EnumNames) -> bool:
    """``ContractVenue``, a name bound to it, or an attribute that names it (``cf.ContractVenue``)."""
    if isinstance(node, ast.Name):
        return node.id in names.enum
    return isinstance(node, ast.Attribute) and node.attr == ENUM_NAME


def _assignments(tree: ast.Module) -> Iterator[tuple[list[ast.expr], ast.expr]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            yield list(node.targets), node.value
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr) and node.value is not None:
            yield [node.target], node.value


def enum_names(tree: ast.Module) -> EnumNames:
    """``ContractVenue`` and every name the module binds to it (``import ... as``, assignments and
    chains of them), and every name it binds to a member (``S = ContractVenue.USD_M``)."""
    enum = {ENUM_NAME}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            enum.update(a.asname for a in node.names if a.name == ENUM_NAME and a.asname)
    members: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        names = EnumNames(frozenset(enum), MappingProxyType(dict(members)))
        for targets, value in _assignments(tree):
            bound = [target.id for target in targets if isinstance(target, ast.Name)]
            member = _member(value, names)
            for name in bound:
                if _refers_to_enum(value, names) and name not in enum:
                    enum.add(name)
                    changed = True
                elif member is not None and members.get(name) != member:
                    members[name] = member
                    changed = True
    return EnumNames(frozenset(enum), MappingProxyType(members))


def _text_of(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return MEMBER_TEXTS.get(node.value)
    return None


def _member(node: ast.AST | None, names: EnumNames) -> str | None:
    """The member name ``node`` spells (see the module docstring), else None."""
    if isinstance(node, ast.Name):
        return names.members.get(node.id)
    if isinstance(node, ast.Attribute) and _refers_to_enum(node.value, names):
        return node.attr if node.attr in MEMBER_TEXTS else None
    if isinstance(node, ast.Subscript) and _refers_to_enum(node.value, names):
        return _text_of(node.slice)
    if isinstance(node, ast.Call) and node.args:
        if _refers_to_enum(node.func, names):
            return _text_of(node.args[0])
        getter = isinstance(node.func, ast.Name) and node.func.id == "getattr"
        if getter and len(node.args) > 1 and _refers_to_enum(node.args[0], names):
            return _text_of(node.args[1])
        return None
    return _text_of(node)


def _is_member(node: ast.AST | None, names: EnumNames) -> bool:
    return _member(node, names) is not None


def _members_of(node: ast.expr, names: EnumNames) -> list[str]:
    """The member names in ``node`` when it is a member or a collection of members."""
    single = _member(node, names)
    if single is not None:
        return [single]
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _COLLECTION_CALLS
        and len(node.args) == 1
    ):
        return _members_of(node.args[0], names)
    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [name for element in node.elts if (name := _member(element, names)) is not None]
    return []


'''
s = s[:start] + new + s[end:]
s = s.replace("    aliases = enum_aliases(tree)\n", "    names = enum_names(tree)\n")
s = s.replace("_members_of(operand, aliases)", "_members_of(operand, names)")
s = s.replace("_members_of(item, aliases)", "_members_of(item, names)")
s = s.replace("_is_member(node.value, aliases)", "_is_member(node.value, names)")
s = s.replace("if _refers_to_enum(item, aliases)", "if _refers_to_enum(item, names)")
s = s.replace("(name := _member(key, aliases))", "(name := _member(key, names))")
assert "aliases)" not in s and "aliases =" not in s
s = s.replace(
    "import ast\nimport importlib\nimport io\nimport re\nimport tokenize\nfrom collections.abc import Iterator, Mapping\nfrom itertools import pairwise\nfrom pathlib import Path\nfrom typing import Final\n",
    "import ast\nimport importlib\nimport io\nimport re\nimport tokenize\nfrom collections.abc import Iterator, Mapping\nfrom dataclasses import dataclass\nfrom itertools import pairwise\nfrom pathlib import Path\nfrom types import MappingProxyType\nfrom typing import Final\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
