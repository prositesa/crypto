"""HYG rules flag import-time work, mutable global state and silenced code rules."""

import ast

import pytest

from tests.architecture.rules import hygiene as hygiene_rule
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.sources import rules_of, scan_text

VIOLATING: list[tuple[str, str, str]] = [
    ("call statement", "print('x')\n", "HYG-1"),
    ("registration call", "import atexit\natexit.register(f)\n", "HYG-1"),
    ("for loop", "for i in range(3):\n    pass\n", "HYG-1"),
    ("with block", "with open('f', 'rb') as h:\n    pass\n", "HYG-1"),
    ("augmented assignment", "x = 0\nx += 1\n", "HYG-1"),
    ("raise", "raise RuntimeError('x')\n", "HYG-1"),
    (
        "call inside a platform guard",
        "import sys\nif sys.platform == 'win32':\n    setup()\n",
        "HYG-1",
    ),
    ("call inside try", "try:\n    setup()\nexcept OSError:\n    pass\n", "HYG-1"),
    ("empty dict", "_CACHE = {}\n", "HYG-2"),
    ("empty list", "_items = []\n", "HYG-2"),
    ("dict()", "REGISTRY = dict()\n", "HYG-2"),
    ("set()", "SEEN = set()\n", "HYG-2"),
    ("defaultdict", "from collections import defaultdict\nD = defaultdict(list)\n", "HYG-2"),
    ("annotated empty", "from typing import Final\nC: Final[dict[str, int]] = {}\n", "HYG-2"),
    ("table that is mutated", "TABLE = {'a': 1}\n\n\ndef put(k):\n    TABLE[k] = 1\n", "HYG-2"),
    ("list that is appended to", "L = [1]\n\n\ndef f():\n    L.append(2)\n", "HYG-2"),
    ("dict.update", "T = {'a': 1}\n\n\ndef f():\n    T.update(b=2)\n", "HYG-2"),
    ("deleted item", "T = {'a': 1}\n\n\ndef f():\n    del T['a']\n", "HYG-2"),
    ("global statement", "def f():\n    global x\n    x = 1\n", "HYG-3"),
]

CLEAN: list[tuple[str, str]] = [
    (
        "definitions",
        '"""Doc."""\nimport os\nX = 1\n\n\ndef f():\n    return os.sep\n\n\nclass C: ...\n',
    ),
    ("attribute docstring", 'X = 1\n"""What X is."""\n'),
    ("ellipsis", "...\n"),
    ("__all__ list", "__all__ = ['a', 'b']\n"),
    ("constant table never mutated", "TABLE = {'a': 1}\n\n\ndef get(k):\n    return TABLE[k]\n"),
    (
        "same name as a local",
        "T = {'a': 1}\n\n\ndef f():\n    T = {}\n    T['b'] = 2\n    return T\n",
    ),
    (
        "parameter shadows",
        "T = [1]\n\n\ndef f(T):\n    T.append(1)\n",
    ),
    ("typing guard", "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import os\n"),
    ("import fallback", "try:\n    import tomllib\nexcept ImportError:\n    tomllib = None\n"),
    ("platform import", "import sys\nif sys.platform == 'win32':\n    import msvcrt\n"),
    ("main guard", "def main(): ...\n\n\nif __name__ == '__main__':\n    main()\n"),
    ("type variable", "from typing import TypeVar\nT = TypeVar('T')\n"),
    ("logger", "import logging\nlogger = logging.getLogger(__name__)\n"),
    ("tuple and frozenset", "A = (1, 2)\nB = frozenset({1})\n"),
    ("local mutable", "def f():\n    items = []\n    items.append(1)\n    return items\n"),
    ("instance state", "class C:\n    def __init__(self):\n        self.items = []\n"),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rules_of(scan_text(scan_import_time_state, source)) == {rule}


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_import_time_state, source) == []


SUPPRESSIONS: list[tuple[str, str, bool]] = [
    ("blanket", "x = 1  # noqa\n", True),
    ("magic number", "x = 1  # noqa: PLR2004\n", True),
    ("magic number with a reason", "x = 1  # noqa: PLR2004 - two characters\n", True),
    ("clock", "x = 1  # noqa: TID251\n", True),
    ("encoding in a list", "x = 1  # noqa: E501, PLW1514\n", True),
    ("naive datetime", "x = 1  # noqa: DTZ005\n", True),
    ("lower case code", "x = 1  # NOQA: plr2004\n", True),
    ("other rule", "x = 1  # noqa: E501\n", False),
    ("assert rule", "x = 1  # noqa: S101\n", False),
    ("inside a string", "x = '# noqa: PLR2004'\n", False),
    ("no comment", "x = 1\n", False),
]


@pytest.mark.parametrize(
    ("source", "flagged"),
    [case[1:] for case in SUPPRESSIONS],
    ids=[case[0] for case in SUPPRESSIONS],
)
def test_suppression_of_a_code_rule_is_flagged(source: str, flagged: bool) -> None:
    findings = scan_suppressions(source, "snippet.py")
    assert bool(findings) is flagged
    assert rules_of(findings) <= {"HYG-4"}


# Hostile MODEL source only: these tests neither import nor execute the represented code.
# This first subset proves native local definition effects. Original cross-source seal
# calls remain HYG-1 until their original reached bodies/effects have a separate proof.
_LOCAL_DEFINITION = "def build():\n    return 1\n"
_LOCAL_ROLE = "ROLE = (build, build.__code__, build.__globals__)\n"
_LOCAL_GUARD = "if build.__code__ is not ROLE[1]:\n    raise RuntimeError('definition changed')\n"


@pytest.mark.parametrize(
    "source",
    [
        _LOCAL_DEFINITION + "del build\n",
        _LOCAL_DEFINITION + _LOCAL_ROLE + _LOCAL_GUARD + "del build\n",
        "class Local: ...\ndel Local\n",
        _LOCAL_DEFINITION + "ROWS = (build,)\nROWS += (build.__code__,)\ndel build\n",
        _LOCAL_DEFINITION
        + "for operation in (build,):\n"
        + "    if type(operation) is not type(build):\n"
        + "        raise TypeError('definition changed')\n"
        + "del operation\ndel build\n",
        "def deferred():\n    print('runtime only')\ndel deferred\n",
    ],
    ids=[
        "own-function-cleanup",
        "own-code-retained-guard-cleanup",
        "own-plain-class-cleanup",
        "native-definition-tuple-extension",
        "finite-own-function-metadata-loop",
        "uninvoked-runtime-body-is-a-definition",
    ],
)
def test_proven_native_local_definition_effects_are_not_runtime_work(source: str) -> None:
    assert scan_text(scan_import_time_state, source) == []


@pytest.mark.parametrize(
    "addition",
    [
        "finish()\n" + _LOCAL_GUARD,
        "finish()\n" + _LOCAL_DEFINITION + "del build\n",
        "del build, build\n",
        "receipt = finish()\n" + _LOCAL_GUARD,
        "receipt: finish() = ROLE\n" + _LOCAL_GUARD,
        "import builtins\nbuiltins.RuntimeError = donor\n" + _LOCAL_GUARD,
        "build.__defaults__ = (donor(),)\n" + _LOCAL_GUARD,
        "watch = weakref.ref(build, donor)\n" + "del build\n",
        "def later(value: donor()): ...\n" + _LOCAL_GUARD,
        "@donor\ndef replaced(): ...\ndel replaced\n",
        "def replaced(value=donor()): ...\ndel replaced\n",
        "class Replaced(metaclass=donor): ...\ndel Replaced\n",
        "del build.__defaults__\n",
        "del ROLE[0]\n",
        (
            "for operation in foreign:\n    if operation is not build:\n"
            "        raise RuntimeError('changed')\n"
        ),
        "for operation in (build,):\n    print(operation)\n",
        "for operation in (build,):\n    GLOBAL[0] = operation\n",
        "for operation in (1, 2):\n    pass\n",
        "if build.__globals__ == ROLE[2]:\n    raise RuntimeError('changed')\n",
        "if build.__dict__ is not ROLE[0]:\n    raise RuntimeError('changed')\n",
        "if build.__code__ is not ROLE[1]:\n    raise DonorError('changed')\n",
        "if build.__code__ is not ROLE[1]:\n    raise RuntimeError(donor())\n",
        "if build.__code__ is not ROLE[1]:\n    raise RuntimeError('changed') from donor\n",
        "if build.__code__ is not ROLE[99]:\n    raise RuntimeError('changed')\n",
        "ROLE += foreign\n",
        "ROLE += (donor(),)\n",
        "ROLE = (build, build.__code__)\nROLE[0]()\n",
        ("type = donor\nif type(build) is not type(ROLE[0]):\n    raise RuntimeError('changed')\n"),
    ],
    ids=[
        "unknown-direct-callback",
        "unknown-prefix-cannot-regrant-fresh-name",
        "duplicate-cleanup-is-not-defined",
        "callback-cannot-hide-in-assignment",
        "callback-cannot-hide-in-module-annotation",
        "builtin-error-donation-prefix",
        "function-default-donation",
        "weak-finalizer-before-cleanup",
        "eager-annotation-invalidates-prior-facts",
        "decorator-is-not-original-function",
        "unknown-default-is-not-native-data",
        "custom-metaclass-is-not-own-native-kind",
        "attribute-delete-is-an-effect",
        "item-delete-is-an-effect",
        "foreign-iterator",
        "loop-callback",
        "loop-external-write",
        "arbitrary-scalar-loop",
        "opaque-equality-can-delegate",
        "arbitrary-function-dict-is-not-fixed-metadata",
        "foreign-error-constructor",
        "error-argument-callback",
        "error-cause-is-not-fixed-data",
        "unproven-item-access",
        "foreign-addition-can-delegate",
        "addition-callback",
        "full-shape-does-not-prove-call-purity",
        "shadowed-type-is-not-an-intrinsic",
    ],
)
def test_definition_proof_refuses_unseen_effects_and_matching_metadata(addition: str) -> None:
    source = _LOCAL_DEFINITION + _LOCAL_ROLE + addition
    tree = ast.parse(source)
    target = tree.body[-1]
    if isinstance(target, ast.If):
        target = target.body[0]
    assert any(
        finding.rule == "HYG-1" and finding.line == target.lineno
        for finding in scan_text(scan_import_time_state, source)
    )


def test_definition_cleanup_does_not_approve_operational_mutable_state() -> None:
    source = _LOCAL_DEFINITION + "STATE = {}\n" + "def write():\n    STATE[0] = 1\n"
    assert rules_of(scan_text(scan_import_time_state, source)) == {"HYG-2"}


# R2 hostile source MODEL: an earlier condition/try/handler can execute before the guard.
# Requiring the actual Raise line prevents an unrelated outer finding masking this fault.
_FLOW_GUARD = "if build.__code__ is not ROLE[1]:\n    raise RuntimeError('changed')\n"


@pytest.mark.parametrize(
    "context",
    [
        "if probe():\nGUARD",
        "if opaque == 1:\nGUARD",
        "if opaque[0]:\nGUARD",
        "if opaque:\nGUARD",
        "if probe():\n    pass\nelse:\nGUARD",
        "if True:\nGUARD",
        "try:\n    _ = probe()\nexcept Exception:\nGUARD",
        "try:\n    _ = probe()\nexcept BaseException as RuntimeError:\nGUARD",
        "try:\n    _ = probe()\nexcept choose_error():\nGUARD",
        "try:\n    _ = probe()\nexcept Exception:\n    pass\nelse:\nGUARD",
        "try:\n    _ = probe()\nfinally:\nGUARD",
        "try:\n    _ = probe()\nexcept Exception:\n    _ = probe()\nfinally:\nGUARD",
        "try:\n    _ = probe()\nexcept* BaseException as RuntimeError:\nGUARD",
        "try:\n    if probe():\n        _ = probe()\nfinally:\nGUARD",
    ],
    ids=[
        "condition-callback",
        "condition-equality-callback",
        "condition-item-callback",
        "condition-bool-callback",
        "condition-before-else",
        "unproved-conditional-context-is-conservative",
        "try-body-before-handler",
        "handler-string-binder",
        "handler-type-expression-callback",
        "try-body-before-else",
        "try-body-before-finally",
        "handler-before-finally",
        "exception-group-handler-before-guard",
        "nested-try-effect-before-finally",
    ],
)
def test_definition_proof_does_not_cross_unproved_eager_context(context: str) -> None:
    nested = "".join("    " + line + "\n" for line in _FLOW_GUARD.splitlines())
    source = _LOCAL_DEFINITION + _LOCAL_ROLE + context.replace("GUARD", nested)
    line = max(node.lineno for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Raise))
    assert any(
        finding.rule == "HYG-1" and finding.line == line
        for finding in scan_text(scan_import_time_state, source)
    )


@pytest.mark.parametrize(
    "binding",
    [
        "try:\n    _ = probe()\nexcept BaseException as CAPTURE:\n    pass\n",
        "try:\n    _ = probe()\nexcept* BaseException as CAPTURE:\n    pass\n",
        'match value:\n    case {"tag": CAPTURE}:\n        pass\n',
        "match value:\n    case [*CAPTURE]:\n        pass\n",
        "match value:\n    case {**CAPTURE}:\n        pass\n",
        "match value:\n    case (item as CAPTURE):\n        pass\n",
    ],
    ids=["except-name", "except-star-name", "match-as", "match-star", "match-rest", "match-alias"],
)
def test_module_string_binder_cannot_nominate_a_builtin_error_constructor(binding: str) -> None:
    # Explicit hostile DATA policy control: all-module builtin binding proof is conservative,
    # including a later/unreached binder. The earlier guard isolates binder enumeration from
    # the independent flow barrier (which is exercised above). No snippet is executed.
    prefix = _LOCAL_DEFINITION + _LOCAL_ROLE + _LOCAL_GUARD
    target = next(
        node.lineno for node in ast.walk(ast.parse(prefix)) if isinstance(node, ast.Raise)
    )
    hostile = prefix + binding.replace("CAPTURE", "RuntimeError")
    healthy = prefix + binding.replace("CAPTURE", "caught")
    assert any(
        finding.rule == "HYG-1" and finding.line == target
        for finding in scan_text(scan_import_time_state, hostile)
    )
    assert not any(
        finding.rule == "HYG-1" and finding.line == target
        for finding in scan_text(scan_import_time_state, healthy)
    )


# Explicit MODEL source graphs. These are not actual product-import or HYG82 passes.
SOURCE_EFFECT_PAIRS = (
    (
        "metadata read",
        "def inspect(fn):\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\ndel original\n",
        False,
    ),
    (
        "own nested function display sealing",
        (
            "def make(fn):\n    def check():\n        return fn.__code__\n"
            "    check.__name__ = 'check'\n    return check\n"
        ),
        "from dependency import make\ndef original(): pass\ncheck = make(original)\ncheck()\n",
        False,
    ),
    (
        "deferred runtime body",
        "def make(fn):\n    def later():\n        return open('runtime-only')\n    return later\n",
        "from dependency import make\ndef original(): pass\nlater = make(original)\n",
        False,
    ),
    (
        "eager body IO",
        "def inspect(fn):\n    open('forbidden')\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "IO hidden in reached assignment",
        "def inspect(fn):\n    value = open('forbidden')\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "runtime callback",
        "def inspect(fn):\n    return fn()\n",
        (
            "from dependency import inspect\ndef original():\n"
            "    return open('forbidden')\ninspect(original)\n"
        ),
        True,
    ),
    (
        "foreign metadata write",
        "def inspect(fn):\n    fn.__name__ = 'foreign'\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "operational map write",
        "def inspect(fn):\n    state = {}\n    state[fn] = fn\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager nested default",
        "def inspect(fn):\n    def later(value=open('forbidden')): pass\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager nested decorator",
        "def inspect(fn):\n    @open('forbidden')\n    def later(): pass\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager nested annotation",
        "def inspect(fn):\n    def later(value: open('forbidden')): pass\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager class base",
        "def inspect(fn):\n    class Local(open('forbidden')): pass\n    return fn.__code__\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager metaclass",
        (
            "def inspect(fn):\n    class Local(metaclass=open('forbidden')): pass\n"
            "    return fn.__code__\n"
        ),
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "eager condition callback",
        (
            "def inspect(fn):\n    if open('forbidden'):\n        return fn.__code__\n"
            "    return fn.__code__\n"
        ),
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "callee import missing from proof",
        "from missing import callback\ndef inspect(fn):\n    return callback(fn)\n",
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n",
        True,
    ),
    (
        "caller alias rebound",
        "def inspect(fn):\n    return fn.__code__\n",
        (
            "from dependency import inspect\ndef original(): pass\n"
            "inspect = unknown\ninspect(original)\n"
        ),
        True,
    ),
)


@pytest.mark.parametrize(
    ("_case", "dependency", "source", "violates"),
    SOURCE_EFFECT_PAIRS,
    ids=[row[0] for row in SOURCE_EFFECT_PAIRS],
)
def test_explicit_source_body_effects_are_proved_before_imported_call(
    _case: str, dependency: str, source: str, *, violates: bool
) -> None:
    sources = {
        "dependency.py": ast.parse(dependency),
        "subject.py": ast.parse(source),
    }
    actual = scan_import_time_state(sources["subject.py"], "subject.py", sources=sources)
    assert ("HYG-1" in rules_of(actual)) is violates


def test_reached_original_source_mutation_invalidates_proof_then_restores() -> None:
    source = "from dependency import inspect\ndef original(): pass\ninspect(original)\n"
    healthy = "def inspect(fn):\n    return fn.__code__\n"
    hostile = "def inspect(fn):\n    open('forbidden')\n    return fn.__code__\n"
    original = ast.parse(source)
    for dependency, violates in ((healthy, False), (hostile, True), (healthy, False)):
        sources = {"subject.py": original, "dependency.py": ast.parse(dependency)}
        actual = scan_import_time_state(original, "subject.py", sources=sources)
        assert ("HYG-1" in rules_of(actual)) is violates


def test_source_graph_cycle_and_stale_root_cannot_supply_original_callee() -> None:
    source = "from dependency import inspect\ndef original(): pass\ninspect(original)\n"
    actual = ast.parse(source)
    cyclic = {
        "subject.py": actual,
        "dependency.py": ast.parse(
            "from subject import original\ndef inspect(fn): return fn.__code__\n"
        ),
    }
    stale = {
        "subject.py": ast.parse("def original(): pass\n"),
        "dependency.py": ast.parse("def inspect(fn): return fn.__code__\n"),
    }
    for sources in (cyclic, stale):
        assert "HYG-1" in rules_of(scan_import_time_state(actual, "subject.py", sources=sources))


def test_source_effect_proof_does_not_waive_mutable_global_or_global_statement() -> None:
    source = (
        "from dependency import inspect\ndef original(): pass\ninspect(original)\n"
        "CACHE = {}\ndef mutate():\n    global CACHE\n    CACHE = {}\n"
    )
    actual = ast.parse(source)
    sources = {
        "subject.py": actual,
        "dependency.py": ast.parse("def inspect(fn): return fn.__code__\n"),
    }
    assert {"HYG-2", "HYG-3"} <= rules_of(
        scan_import_time_state(actual, "subject.py", sources=sources)
    )


# MODEL initializer integrity is not provider purity or actual HYG82 acceptance.
_INITIALIZER_FOOTPRINT_PAIRS = (
    ("own scalar table", "OPS = {}\nOPS['boot'] = 0\n", False),
    ("same-region alias", "OPS = {}\nALIAS = OPS\nALIAS['boot'] = 0\n", False),
    ("unknown RHS callback", "OPS = {}\nOPS['boot'] = probe()\n", True),
    ("unknown condition", "OPS = {}\nif probe():\n    OPS['boot'] = 0\n", True),
    ("unknown key", "OPS = {}\nOPS[probe()] = 0\n", True),
    ("foreign receiver", "from foreign import OPS\nOPS['boot'] = 0\n", True),
    ("unknown imported initializer", "from unavailable import OPS\n", True),
    ("possible value finalizer", "OPS = {}\nOPS['boot'] = opaque\n", True),
)


@pytest.mark.parametrize(
    ("_case", "prefix", "violates"),
    _INITIALIZER_FOOTPRINT_PAIRS,
    ids=[row[0] for row in _INITIALIZER_FOOTPRINT_PAIRS],
)
def test_import_write_footprint_does_not_certify_provider_purity(
    _case: str, prefix: str, *, violates: bool
) -> None:
    provider = ast.parse(prefix + "def exported(): return 1\n")
    subject = ast.parse("from dependency import exported\nexported()\n")
    sources = {
        "dependency.py": provider,
        "subject.py": subject,
        "foreign.py": ast.parse("OPS = {}\n"),
    }
    imported = scan_import_time_state(subject, "subject.py", sources=sources)
    assert ("HYG-1" in rules_of(imported)) is violates
    own = scan_import_time_state(provider, "dependency.py", sources=sources)
    if "OPS = {}" in prefix:
        assert "HYG-2" in rules_of(own)


@pytest.mark.parametrize("operation", ["exported", "mutate"])
def test_imported_call_inherits_declaration_mode_not_initializer_privileges(
    operation: str,
) -> None:
    provider = ast.parse(
        "OPS = {}\nOPS['boot'] = 0\n"
        "def exported(): return 1\n"
        "def mutate():\n    OPS['runtime'] = 1\n"
    )
    subject = ast.parse(f"from dependency import {operation}\n{operation}()\n")
    sources = {"dependency.py": provider, "subject.py": subject}
    imported = scan_import_time_state(subject, "subject.py", sources=sources)
    assert ("HYG-1" in rules_of(imported)) is (operation == "mutate")
    assert "HYG-2" in rules_of(scan_import_time_state(provider, "dependency.py", sources=sources))


@pytest.mark.parametrize("first_is_hostile", [False, True])
def test_two_factory_allocations_keep_distinct_live_closure_origins(
    *, first_is_hostile: bool
) -> None:
    provider = ast.parse(
        "def make(callback):\n    def exported(): return callback()\n    return exported\n"
    )
    first, second = ("hostile", "healthy") if first_is_hostile else ("healthy", "hostile")
    subject = ast.parse(
        "from dependency import make\n"
        "def healthy(): return 1\n"
        "def hostile(): return probe()\n"
        f"first = make({first})\nsecond = make({second})\nfirst()\n"
    )
    sources = {"dependency.py": provider, "subject.py": subject}
    findings = scan_import_time_state(subject, "subject.py", sources=sources)
    assert ("HYG-1" in rules_of(findings)) is first_is_hostile


@pytest.mark.parametrize("shadow", ["type", "RuntimeError"])
def test_local_parameter_cannot_nominate_native_primitive_or_error(shadow: str) -> None:
    if shadow == "type":
        healthy = "def inspect(unused, fn): return fn.__code__\n"
        hostile = "def inspect(type, fn): return type(fn)\n"
    else:
        healthy = (
            "def inspect(unused, fn):\n"
            "    if fn.__code__ is not None: raise RuntimeError('bad')\n"
            "    return fn.__code__\n"
        )
        hostile = healthy.replace("unused, fn", "RuntimeError, fn")
    subject = ast.parse(
        "from dependency import inspect\n"
        "def original(): pass\n"
        "def donor(value): return probe()\n"
        "inspect(donor, original)\n"
    )
    for provider, violates in ((healthy, False), (hostile, True), (healthy, False)):
        sources = {"dependency.py": ast.parse(provider), "subject.py": subject}
        findings = scan_import_time_state(subject, "subject.py", sources=sources)
        assert ("HYG-1" in rules_of(findings)) is violates


def test_later_import_cannot_mutate_previously_exported_function_metadata() -> None:
    subject = ast.parse("from dependency import exported\nfrom later import ready\nexported()\n")
    sources = {
        "subject.py": subject,
        "dependency.py": ast.parse("def exported(): return 1\n"),
        "later.py": ast.parse(
            "from dependency import exported\nexported.__name__ = 'changed'\nready = 1\n"
        ),
    }
    assert "HYG-1" in rules_of(scan_import_time_state(subject, "subject.py", sources=sources))


# These MODEL C paths isolate the effect verifier, not actual bootstrap/parent acceptance.
_C_CACHE_GETTER = """
static PyObject *get_modules_dict(PyThreadState *tstate, bool fatal) {
    PyObject *modules = MODULES(tstate->interp);
    if (modules == NULL) {
        if (fatal) { Py_FatalError("missing"); }
        _PyErr_SetString(tstate, PyExc_RuntimeError, "missing");
        return NULL;
    }
    return modules;
}
"""


@pytest.mark.parametrize(
    ("change", "accepted"),
    [
        ("original", True),
        ("reached callback", False),
        ("guard omitted", False),
        ("early return", False),
        ("operation reordered", False),
        ("consumed macro donated", False),
        ("unreached callback", True),
    ],
)
def test_cached_import_c_effects_require_ordered_reached_body_proof(
    change: str, *, accepted: bool
) -> None:
    source = _C_CACHE_GETTER
    if change == "reached callback":
        source = source.replace(
            "    if (modules == NULL)", "    callback();\n    if (modules == NULL)"
        )
    elif change == "guard omitted":
        source = """static PyObject *get_modules_dict(PyThreadState *tstate, bool fatal) {
            PyObject *modules = MODULES(tstate->interp); return modules;
        }"""
    elif change == "early return":
        source = source.replace(
            "    if (modules == NULL)", "    return modules;\n    if (modules == NULL)"
        )
    elif change == "operation reordered":
        source = source.replace(
            "    PyObject *modules = MODULES(tstate->interp);", "    return modules;"
        ).replace("    return modules;\n}", "    PyObject *modules = MODULES(tstate->interp);\n}")
    elif change == "consumed macro donated":
        source = "#define PyMapping_GetOptionalItem callback\n" + source
    elif change == "unreached callback":
        source = source.replace("        if (fatal)", "        callback();\n        if (fatal)")
    proof = hygiene_rule._CachedBootstrapImport(
        hygiene_rule._NativeBootstrapEvidence(
            "cpython", (3, 14, 8), {}, {"Python/import.c": source}
        )
    )
    operations = proof.operation_sequence(
        "PyObject *modules = MODULES(tstate->interp);", "return modules;"
    )
    assert (
        proof.body_path(
            "Python/import.c",
            "get_modules_dict",
            {"modules == NULL": False},
            operations,
            "return modules",
        )
        is accepted
    )


def test_bootstrap_metadata_alone_cannot_authorize_a_native_import_or_delete() -> None:
    evidence = hygiene_rule._NativeBootstrapEvidence("cpython", (3, 14, 8), {}, {})
    source = ast.parse("import sys\ndef original(): pass\ndel original\n")
    sources = {"subject.py": source}
    actual = scan_import_time_state(source, "subject.py", sources=sources, bootstrap=evidence)
    assert any(finding.rule == "HYG-1" and finding.line == 3 for finding in actual)
    assert hygiene_rule._CachedBootstrapImport(evidence).cached_path() is False


def test_native_import_source_name_without_vm_creation_link_remains_unknown() -> None:
    counterfeit = """
    static PyObject *_PySys_Create(void) {
        PyObject *sysmod = callback();
        if (_PyImport_FixupBuiltin(tstate, sysmod, "sys", modules) < 0) { return NULL; }
        return sysmod;
    }
    """
    evidence = hygiene_rule._NativeBootstrapEvidence(
        "cpython", (3, 14, 8), {}, {"Python/sysmodule.c": counterfeit}
    )
    assert hygiene_rule._CachedBootstrapImport(evidence).bootstrap_name() is None


@pytest.mark.parametrize("phase", ["root", "dependency"])
def test_source_effect_proof_reaches_original_parent_initializer(phase: str) -> None:
    # MODEL: same child function/body, genuine lexical package import order. A
    # callback hidden in the parent assignment invalidates the later local guard.
    label = "src/package/consumer.py" if phase == "root" else "src/consumer.py"
    consumer = "def original(): pass\ndel original\n"
    provider = "def inspect(fn):\n    return fn.__code__\n"
    if phase == "dependency":
        consumer = (
            "from package.dependency import inspect\n"
            "def original(): pass\ninspect(original)\ndel original\n"
        )
    for parent, hostile in (("", False), ("_ = probe()\n", True), ("", False)):
        sources = {
            "src/package/__init__.py": ast.parse(parent),
            "src/package/dependency.py": ast.parse(provider),
            label: ast.parse(consumer),
        }
        findings = scan_import_time_state(sources[label], label, sources=sources)
        target = next(node.lineno for node in sources[label].body if isinstance(node, ast.Delete))
        assert any(item.rule == "HYG-1" and item.line == target for item in findings) is hostile


def test_missing_parent_source_is_not_a_pure_namespace_package_grant() -> None:
    label = "src/package/consumer.py"
    tree = ast.parse("def original(): pass\ndel original\n")
    findings = scan_import_time_state(tree, label, sources={label: tree})
    assert any(item.rule == "HYG-1" and item.line == 2 for item in findings)


@pytest.mark.parametrize(
    ("change", "accepted"),
    [
        ("original field selectors", True),
        ("module callback", False),
        ("importer callback", False),
        ("wrong interpreter field", False),
        ("duplicate field definition", False),
    ],
)
def test_native_cached_import_closes_macro_field_selectors_before_directive_removal(
    change: str, *, accepted: bool
) -> None:
    # MODEL proof input only: even rehashed C DATA cannot approve an unseen macro call.
    source = (
        "#define MODULES(interp) (interp)->imports.modules\n"
        "#define IMPORT_FUNC(interp) (interp)->imports.import_func\n"
    )
    if change == "module callback":
        source = source.replace("(interp)->imports.modules", "callback(interp)")
    elif change == "importer callback":
        source = source.replace("(interp)->imports.import_func", "callback(interp)")
    elif change == "wrong interpreter field":
        source = source.replace("imports.modules", "imports.other")
    elif change == "duplicate field definition":
        source += "#define MODULES(interp) (interp)->imports.modules\n"
    proof = hygiene_rule._CachedBootstrapImport(
        hygiene_rule._NativeBootstrapEvidence(
            "cpython", (3, 14, 8), {}, {"Python/import.c": source}
        )
    )
    assert proof.cached_native_fields() is accepted


@pytest.mark.parametrize(
    "binding", ["__path__", "__package__", "__name__", "__file__", "__cached__"]
)
def test_source_effect_dependency_resolution_is_not_granted_after_package_metadata_rebinding(
    binding: str,
) -> None:
    # MODEL: native assignment alone is not authority to use the old lexical provider.
    label = "src/consumer.py"
    consumer = ast.parse(
        "from package.dependency import inspect\ndef original(): pass\ninspect(original)\n"
    )
    dependency = ast.parse("def inspect(fn):\n    return fn.__code__\n")
    for name, hostile in (("harmless", False), (binding, True), ("harmless", False)):
        sources = {
            label: consumer,
            "src/package/__init__.py": ast.parse(name + " = ('other',)\n"),
            "src/package/dependency.py": dependency,
        }
        findings = scan_import_time_state(consumer, label, sources=sources)
        assert any(item.rule == "HYG-1" and item.line == 3 for item in findings) is hostile


@pytest.mark.parametrize("supplier", ["type", "callback"])
def test_reached_source_definition_can_use_only_proven_retained_native_type(
    supplier: str,
) -> None:
    # MODEL isolates the real parent role's retained native_type(fn) operand.
    consumer = "from dependency import inspect\ndef original(): pass\ninspect(original)\n"
    provider = (
        "def inspect(fn):\n"
        f"    native_type = {supplier}\n"
        "    if native_type(fn) is not type(fn):\n"
        "        raise RuntimeError('bad')\n"
        "    return fn.__code__\n"
    )
    sources = {
        "src/consumer.py": ast.parse(consumer),
        "src/dependency.py": ast.parse(provider),
    }
    findings = scan_import_time_state(
        sources["src/consumer.py"], "src/consumer.py", sources=sources
    )
    assert any(item.rule == "HYG-1" and item.line == 3 for item in findings) is (supplier != "type")
