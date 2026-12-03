"""Rule family ENC: every text file open and every text decode names its encoding.

Code rule (Step 1b): "Every open() passes encoding="utf-8" explicitly (the Windows default is
cp1256 and PYTHONUTF8 is unset: code and tests must work either way)". ruff enforces the builtin
``open`` and ``Path.read_text``/``write_text`` through ``PLW1514``; this scan also covers the other
text-opening APIs that take the locale encoding by default, and a ``# noqa`` cannot silence it.

Rules:
    ENC-1  a text-mode open without ``encoding``, or with ``encoding=None``
    ENC-2  a text-mode open whose mode is not a literal and that names no ``encoding``
    ENC-3  ``encoding`` is a literal other than UTF-8 or explicit strict ASCII
    ENC-4  a subprocess in text mode without ``encoding`` (the child's output would be decoded
           with cp1256)
"""

import ast
import re
from dataclasses import dataclass

from tests.architecture.rules.sources import (
    Resolver,
    Violation,
    argument,
    has_star_expansion,
    keyword_names,
)

ALLOWED_ENCODINGS = frozenset({"utf-8", "utf8", "utf-8-sig"})
STRICT_ASCII_ENCODINGS = frozenset({"ascii", "us-ascii"})
_TEXT_FLAG_KEYWORDS = ("text", "universal_newlines")
SUBPROCESS_FUNCTIONS = frozenset(
    {
        "subprocess.run",
        "subprocess.Popen",
        "subprocess.check_output",
        "subprocess.check_call",
        "subprocess.call",
    }
)
# These always decode with the locale encoding and offer no way to say otherwise.
SUBPROCESS_LOCALE_ONLY = frozenset({"subprocess.getoutput", "subprocess.getstatusoutput"})


@dataclass(frozen=True, slots=True)
class OpenApi:
    """How one text-opening API takes its mode and its encoding.

    ``mode_position`` is None when the API has no mode (it is always text). ``binary_default``
    is True where omitting the mode means binary (the gzip family, temporary files).
    ``text_needs_t`` is True where a mode is text only if it contains ``t`` (``gzip.open(f, "r")``
    is binary), False where any mode without ``b`` is text (``NamedTemporaryFile("w")``).
    """

    mode_position: int | None
    encoding_position: int | None
    binary_default: bool = False
    text_needs_t: bool = False
    errors_position: int | None = None


_OPEN = OpenApi(mode_position=1, encoding_position=3, errors_position=4)
_COMPRESSED = OpenApi(
    mode_position=1, encoding_position=3, binary_default=True, text_needs_t=True, errors_position=4
)
_TEMPORARY = OpenApi(mode_position=0, encoding_position=2, binary_default=True)
_FILE_HANDLER = OpenApi(mode_position=None, encoding_position=2, errors_position=4)
_ROTATING_HANDLER = OpenApi(mode_position=None, encoding_position=4, errors_position=6)

OPEN_APIS: dict[str, OpenApi] = {
    "open": _OPEN,
    "io.open": _OPEN,
    "builtins.open": _OPEN,
    "os.fdopen": _OPEN,
    "codecs.open": OpenApi(mode_position=1, encoding_position=2, errors_position=3),
    "gzip.open": _COMPRESSED,
    "bz2.open": _COMPRESSED,
    "lzma.open": OpenApi(
        mode_position=1, encoding_position=None, binary_default=True, text_needs_t=True
    ),
    "tempfile.NamedTemporaryFile": _TEMPORARY,
    "tempfile.TemporaryFile": _TEMPORARY,
    "tempfile.SpooledTemporaryFile": OpenApi(
        mode_position=1, encoding_position=3, binary_default=True
    ),
    "io.TextIOWrapper": OpenApi(mode_position=None, encoding_position=1, errors_position=2),
    "logging.FileHandler": _FILE_HANDLER,
    "logging.handlers.WatchedFileHandler": _FILE_HANDLER,
    "logging.handlers.RotatingFileHandler": _ROTATING_HANDLER,
    "logging.handlers.TimedRotatingFileHandler": _ROTATING_HANDLER,
}
# Attribute calls on an object of unknown type, matched by method name (pathlib.Path).
# `.read_text` and `.write_text` are pathlib-only names. `.open` is also the name of ordinary
# constructors (`Connection.open(settings)`), so it counts as a file open only if the receiver is
# visibly a path (`Path(...)`, `base / "x"`) or the first argument is a literal file mode.
METHOD_APIS: dict[str, OpenApi] = {
    "open": OpenApi(mode_position=0, encoding_position=2, errors_position=3),
    "read_text": OpenApi(mode_position=None, encoding_position=0, errors_position=1),
    "write_text": OpenApi(mode_position=None, encoding_position=1, errors_position=2),
}
# `.open` on these modules is not a file open with a text mode (descriptors, browsers, archives).
NOT_FILE_OPEN_PREFIXES = ("os.", "webbrowser.", "tarfile.", "shelve.", "dbm.", "zipfile.")
PATH_CLASSES = frozenset(
    {"Path", "PurePath", "PosixPath", "WindowsPath", "PurePosixPath", "PureWindowsPath"}
)
_MODE_LITERAL = re.compile(r"^[rwxabt+U]{1,4}$")


def _literal_string(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_none(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _enclosing_function(
    call: ast.Call, parents: dict[ast.AST, ast.AST], name: str
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    node: ast.AST = call
    lineage: set[ast.AST] = {call}
    while node in parents:
        child, node = node, parents[node]
        lineage.add(node)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return node if child in node.body else None
        if isinstance(node, ast.ClassDef | ast.Lambda):
            return None
        if (
            isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp)
            and node.generators[0].iter not in lineage
            and any(
                isinstance(target, ast.Name) and target.id == name
                for generator in node.generators
                for target in ast.walk(generator.target)
            )
        ):
            return None
    return None


def _annotation_modes(annotation: ast.expr | None, resolver: Resolver) -> tuple[str, ...] | None:
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            return None
    if not isinstance(annotation, ast.Subscript) or resolver.qualified(annotation.value) not in {
        "typing.Literal",
        "typing_extensions.Literal",
    }:
        return None
    values = (
        annotation.slice.elts if isinstance(annotation.slice, ast.Tuple) else [annotation.slice]
    )
    modes = tuple(_literal_string(value) for value in values)
    if not modes or any(value is None or not _MODE_LITERAL.fullmatch(value) for value in modes):
        return None
    return tuple(value for value in modes if value is not None)


def _literal_parameter_modes(
    call: ast.Call, api: OpenApi, parents: dict[ast.AST, ast.AST], resolver: Resolver
) -> tuple[str, ...] | None:
    """Read one unchanged local parameter's finite Literal string contract."""
    mode = argument(call, api.mode_position, "mode")
    if not isinstance(mode, ast.Name) or has_star_expansion(call):
        return None
    function = _enclosing_function(call, parents, mode.id)
    if function is None or _parameter_rebound(function, mode.id):
        return None
    parameters = (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs)
    parameter = next((arg for arg in parameters if arg.arg == mode.id), None)
    return _annotation_modes(None if parameter is None else parameter.annotation, resolver)


def _parameter_rebound(function: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
    """Keep unknown/reassigned modes conservative without reading nested local scopes."""
    pending: list[ast.AST] = list(function.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if node.name == name or any(
                isinstance(child, ast.Nonlocal) and name in child.names for child in ast.walk(node)
            ):
                return True
            pending.extend(node.decorator_list)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                pending.extend(node.args.defaults)
                pending.extend(value for value in node.args.kw_defaults if value is not None)
            else:
                pending.extend(node.bases)
                pending.extend(keyword.value for keyword in node.keywords)
            continue
        if isinstance(node, ast.Lambda):
            pending.extend(node.args.defaults)
            pending.extend(value for value in node.args.kw_defaults if value is not None)
            continue
        if isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
            pending.extend(
                (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
            )
            pending.extend(generator.iter for generator in node.generators)
            pending.extend(value for generator in node.generators for value in generator.ifs)
            continue
        stored = (
            isinstance(node, ast.Name)
            and node.id == name
            and isinstance(node.ctx, ast.Store | ast.Del)
        )
        handled = isinstance(node, ast.ExceptHandler) and node.name == name
        imported = isinstance(node, ast.Import | ast.ImportFrom) and any(
            (alias.asname or alias.name.split(".")[0]) == name for alias in node.names
        )
        external = isinstance(node, ast.Global | ast.Nonlocal) and name in node.names
        dynamic = (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"exec", "eval"}
        )
        matched = (isinstance(node, ast.MatchAs | ast.MatchStar) and node.name == name) or (
            isinstance(node, ast.MatchMapping) and node.rest == name
        )
        if stored or handled or imported or external or dynamic or matched:
            return True
        pending.extend(ast.iter_child_nodes(node))
    return False


def _mode_is_text(
    call: ast.Call, api: OpenApi, modes: tuple[str, ...] | None = None
) -> bool | None:
    """True for text mode, False for binary mode, None if the mode is not a literal."""
    if api.mode_position is None:
        return True
    mode_node = argument(call, api.mode_position, "mode")
    if mode_node is None:
        return not api.binary_default
    mode = _literal_string(mode_node)
    if mode is not None:
        modes = (mode,)
    if modes is None:
        return None
    text_modes = {
        "t" in value and "b" not in value if api.text_needs_t else "b" not in value
        for value in modes
    }
    return next(iter(text_modes)) if len(text_modes) == 1 else None


def _check_open(
    call: ast.Call, api: OpenApi, name: str, label: str, modes: tuple[str, ...] | None = None
) -> list[Violation]:
    text = _mode_is_text(call, api, modes)
    if text is False:
        return []
    encoding = argument(call, api.encoding_position, "encoding")
    if encoding is None or _is_none(encoding):
        if text is None and not _is_none(encoding):
            rule, why = "ENC-2", "mode is not a literal and no encoding is given"
        else:
            rule, why = "ENC-1", "text mode without an explicit encoding"
        return [Violation(label, call.lineno, rule, f"{name}(): {why}")]
    literal = _literal_string(encoding)
    if literal is not None and literal.lower() in STRICT_ASCII_ENCODINGS:
        errors = argument(call, api.errors_position, "errors")
        if not has_star_expansion(call) and (
            errors is None or _is_none(errors) or _literal_string(errors) == "strict"
        ):
            return []
        return [Violation(label, call.lineno, "ENC-3", f"{name}(): ASCII requires strict errors")]
    if literal is not None and literal.lower() not in ALLOWED_ENCODINGS:
        return [Violation(label, call.lineno, "ENC-3", f"{name}(): encoding {literal!r}")]
    return []


def _check_subprocess(call: ast.Call, name: str, label: str) -> list[Violation]:
    if name in SUBPROCESS_LOCALE_ONLY:
        return [Violation(label, call.lineno, "ENC-4", f"{name}() decodes with the locale")]
    if name not in SUBPROCESS_FUNCTIONS or has_star_expansion(call):
        return []
    text_mode = any(
        isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in call.keywords
        if keyword.arg in _TEXT_FLAG_KEYWORDS
    )
    if text_mode and "encoding" not in keyword_names(call):
        return [Violation(label, call.lineno, "ENC-4", f"{name}(text=True) without encoding")]
    return []


def _is_path_expression(node: ast.expr, resolver: Resolver) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return True
    if isinstance(node, ast.Call):
        callee = resolver.qualified(node.func)
        return callee is not None and callee.rsplit(".", 1)[-1] in PATH_CLASSES
    return False


def _first_argument_is_file_mode(call: ast.Call) -> bool:
    mode = _literal_string(argument(call, 0, "mode"))
    return mode is not None and bool(_MODE_LITERAL.match(mode))


def _method_api(call: ast.Call, func: ast.Attribute, resolver: Resolver) -> OpenApi | None:
    api = METHOD_APIS.get(func.attr)
    if api is None:
        return None
    if func.attr != "open":
        return api
    qualified = resolver.qualified(func)
    if qualified is not None and qualified.startswith(NOT_FILE_OPEN_PREFIXES):
        return None
    if _is_path_expression(func.value, resolver) or _first_argument_is_file_mode(call):
        return api
    return None


def _api_for(call: ast.Call, resolver: Resolver) -> tuple[str, OpenApi] | None:
    name = resolver.qualified(call.func)
    if name in OPEN_APIS:
        return name, OPEN_APIS[name]
    if isinstance(call.func, ast.Attribute):
        api = _method_api(call, call.func, resolver)
        if api is not None:
            return f".{call.func.attr}", api
    return None


def open_call_count(tree: ast.Module) -> int:
    """How many calls in ``tree`` are text-opening calls this rule family recognises."""
    resolver = Resolver(tree)
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _api_for(node, resolver) is not None
    )


def scan_encodings(tree: ast.Module, label: str) -> list[Violation]:
    """Flag text opens and subprocess decodes without UTF-8 or strict ASCII."""
    resolver = Resolver(tree)
    findings: list[Violation] = []
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = resolver.qualified(node.func)
        if name is not None:
            findings.extend(_check_subprocess(node, name, label))
        found = _api_for(node, resolver)
        if found is not None:
            modes = _literal_parameter_modes(node, found[1], parents, resolver)
            findings.extend(_check_open(node, found[1], found[0], label, modes))
    return sorted(findings)
