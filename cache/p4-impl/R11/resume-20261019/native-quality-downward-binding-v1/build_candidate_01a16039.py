"""Prepare the six root-granted files without importing project runtime."""

from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
repo = here.parents[4]
grant_raw = (here / "root-cache-scope.json").read_bytes()
assert hashlib.sha256(grant_raw).hexdigest() == "97dd6e0581ad70d6503620c274135c18a780a0fef528cdcc780fd1a3a2c42c51"
grant = json.loads(grant_raw)
candidate = here / "candidate6"
preimages = here / "preimages"
texts = {}
for relative, expected in grant["preimage_pins"].items():
    raw = (repo / relative).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    saved = preimages / relative
    saved.parent.mkdir(parents=True, exist_ok=True)
    assert not saved.exists()
    saved.write_bytes(raw)
    texts[relative] = raw.decode("utf-8")
assert not (repo / grant["paths6"][-1]).exists()

domain = "src/trader_domain/market_source.py"
text = texts[domain]
text = text.replace("from dataclasses import", "from _thread import LockType\nfrom collections.abc import Callable\nfrom dataclasses import", 1)
text = text.replace("from types import UnionType", "from threading import Lock\nfrom types import FunctionType, UnionType", 1)
text = text.replace("    TYPE_CHECKING,\n", "    Any,\n", 1)
text = text.replace("    NativeQualityPassPublication,\n", "    NativeQualityPassPublication,\n    NativeQualityUnavailableError,\n", 1)
text = text.replace("if TYPE_CHECKING:\n    from collections.abc import Callable\n\n\n", "", 1)
text += '''

# Native metadata only: the existing eight-position operation lease is unchanged.
type _NativeOperationLease = tuple[
    Callable[[], bool],
    Callable[[], bool],
    Callable[[], None],
    Callable[[], None],
    Callable[[], None],
    Callable[[], None],
    dict[str, Any],
    LockType,
]
type _NativeQualityRun = Callable[[object, object], NativeQualityPassPublication | None]
type _NativeQualityValidate = Callable[[object, _ProducerInvocation, _NativeQualityUpdate], bool]
type _NativeQualityLease = Callable[
    [object, _ProducerInvocation, _ProducerCompletion | None, object], _NativeOperationLease | None
]
type _NativeQualityOperations = tuple[
    type[object], _NativeQualityRun, _NativeQualityValidate, _NativeQualityLease
]
_NATIVE_QUALITY_LEASE_DISCARD: Final = 4
"""The existing native lease's off-lock discard action, not a new policy limit."""


def _make_native_quality_operation_binding() -> tuple[
    Callable[[type[object], _NativeQualityRun, _NativeQualityValidate, _NativeQualityLease], None],
    Callable[[], _NativeQualityOperations],
]:
    """Retain original runtime function metadata, never source data or authority.

    Import creates only this empty private cell. Original admin binding installs
    the same identities before source callbacks. Conflicting preseed refuses
    native construction without ever invoking supplied functions.
    """
    binding_lock = Lock()
    operations: _NativeQualityOperations | None = None

    def bind(
        kind: type[object],
        run: _NativeQualityRun,
        validate: _NativeQualityValidate,
        lease: _NativeQualityLease,
    ) -> None:
        nonlocal operations
        with binding_lock:
            if operations is not None:
                if (
                    operations[0] is kind
                    and operations[1] is run
                    and operations[2] is validate
                    and operations[3] is lease
                ):
                    return
                raise TypeError("original native quality operation metadata is already installed")
            if (
                type(kind) is not type
                or type(run) is not FunctionType
                or type(validate) is not FunctionType
                or type(lease) is not FunctionType
            ):
                raise TypeError("native quality operation metadata needs original class and functions")
            operations = kind, run, validate, lease

    def read() -> _NativeQualityOperations:
        with binding_lock:
            if operations is None:
                raise NativeQualityUnavailableError("native quality operation metadata is not installed")
            return operations

    return bind, read


_BIND_NATIVE_QUALITY_OPERATIONS, _READ_NATIVE_QUALITY_OPERATIONS = (
    _make_native_quality_operation_binding()
)
'''
texts[domain] = text

admin = "src/trader/admin/ctl/market_source.py"
text = texts[admin]
text = text.replace("    MarketControlKind,\n", "    MarketControlKind,\n    _BIND_NATIVE_QUALITY_OPERATIONS,\n    _NativeOperationLease,\n    _NativeQualityRun,\n    _NativeQualityValidate,\n    _NativeQualityLease,\n", 1)
first = '        """Bind the exact native world once, before exposure or source I/O."""\n'
assert text.count(first) == 1
text = text.replace(first, first + '''        _BIND_NATIVE_QUALITY_OPERATIONS(
            BinanceMarketSource,
            cast("_NativeQualityRun", _NQ_RUN),
            cast("_NativeQualityValidate", _NQ_VALIDATE),
            cast("_NativeQualityLease", _NQ_LEASE),
        )
''', 1)
start = text.index("type _NativeOperationLease = tuple[")
end = text.index("_NQ_ROOT_FIELD_COUNT:", start)
text = text[:start] + text[end:]
texts[admin] = text

publisher = "src/trader/marketdata/publisher.py"
text = texts[publisher]
text = text.replace("from typing import TYPE_CHECKING, Final, Protocol, cast", "from typing import Final, Protocol, cast", 1)
text = text.replace("    _ProducerInvocation,\n", "    _ProducerInvocation,\n    _READ_NATIVE_QUALITY_OPERATIONS,\n", 1)
text = text.replace('if TYPE_CHECKING:\n    from trader.admin.ctl.market_source import BinanceMarketSource\n\n', '', 1)
start = text.index("    def _produce_native_quality(")
end = text.index("    def run_pass(", start)
text = text[:start] + '''    def _produce_native_quality(
        self, bridge: object
    ) -> NativeQualityPassPublication | None:
        kind, run, validate, _lease = _READ_NATIVE_QUALITY_OPERATIONS()
        if (
            type(bridge) is not kind
            or vars(kind).get("_run_native_quality") is not run
            or vars(kind).get("_validate_native_quality_update") is not validate
        ):
            raise NativeQualityUnavailableError("original native bridge required")
        return run(bridge, self)

''' + text[end:]
docs = {
    "__init__": "Rebuild detached mathematical windows from the frozen raw graph.",
    "admission": "Evaluate captured listing admission at the supplied monotonic sample.",
    "links": "Return the captured top, mark and depth links for one symbol.",
    "tracked_since_mono_ns": "Return captured tracking start without consulting a live source.",
    "activity_rate": "Evaluate the copied activity accumulator at the supplied time.",
    "proofs": "Return the captured REST proof rows for one symbol.",
    "link_of": "Return the captured depth link if one exists.",
    "facts": "Project captured book facts at the supplied monotonic time.",
    "repaired": "Judge captured links, proofs and books against the repair boundary.",
    "resume_pending": "Update only the detached resume tracker at the supplied time.",
    "pending_proof": "Check the captured proof-wait request at the supplied time.",
}
tree = ast.parse(text)
ports = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_NativeFrozenPorts")
lines = text.splitlines(keepends=True)
insertions = []
for method in ports.body:
    if isinstance(method, ast.FunctionDef):
        assert method.name in docs and ast.get_docstring(method) is None
        insertions.append((method.body[0].lineno - 1, '        """' + docs[method.name] + '"""\n'))
assert len(insertions) == 11
for index, doc in reversed(insertions):
    lines.insert(index, doc)
texts[publisher] = "".join(lines)

risk = "src/trader/risk/market_source.py"
text = texts[risk]
text = text.replace("    _NativeQualityUpdate,\n", "    _NativeQualityUpdate,\n    _NativeOperationLease,\n    _NativeQualityOperations,\n    _NATIVE_QUALITY_LEASE_DISCARD,\n    _READ_NATIVE_QUALITY_OPERATIONS,\n", 1)
text = text.replace("    from trader.admin.ctl.market_source import _NativeOperationLease\n", "", 1)
text = text.replace("        native_lease = _native_completion_lease(owner, invocation, completed, updates)",
                    "        native_metadata = _READ_NATIVE_QUALITY_OPERATIONS()\n        native_lease = _native_completion_lease(owner, invocation, completed, updates, native_metadata)", 1)
text = text.replace('        from trader.admin.ctl.market_source import _NQ_VALIDATE, BinanceMarketSource  # noqa: PLC0415 - cyclic native bridge validator\n',
                    '        native_kind, _native_run, native_validate, _native_lease = native_metadata\n', 1)
text = text.replace("            or type(owner) is not BinanceMarketSource\n            or vars(BinanceMarketSource).get(\"_validate_native_quality_update\") is not _NQ_VALIDATE\n            or not _NQ_VALIDATE(owner, invocation, native_update)",
                    "            or type(owner) is not native_kind\n            or vars(native_kind).get(\"_validate_native_quality_update\") is not native_validate\n            or not native_validate(owner, invocation, native_update)", 1)
text = text.replace("        native_ready = _NQ_VALIDATE(owner, invocation, native_update)", "        native_ready = native_validate(owner, invocation, native_update)", 1)
text = text.replace("        native_final = _native_completion_lease(owner, invocation, completed, updates)",
                    "        native_final = _native_completion_lease(owner, invocation, completed, updates, native_metadata)", 1)
start = text.index("def _native_completion_lease(")
end = text.index("_NQ_NATIVE_PUBLISH:", start)
text = text[:start] + '''def _native_completion_lease(
    owner: object,
    invocation: _ProducerInvocation,
    completed: _ProducerCompletion,
    updates: object,
    metadata: _NativeQualityOperations,
) -> "_NativeOperationLease | None":
    kind, run, validate, lease = metadata
    if (
        type(owner) is not kind
        or vars(kind).get("_run_native_quality") is not run
        or vars(kind).get("_validate_native_quality_update") is not validate
    ):
        return None
    return lease(owner, invocation, completed, updates)


def _discard_native_attempt(lease: "_NativeOperationLease") -> None:
    lease[_NATIVE_QUALITY_LEASE_DISCARD]()


''' + text[end:]
assert "trader.admin" not in text
texts[risk] = text

test = "tests/unit/ctl/test_native_quality_producer.py"
text = texts[test]
text = text.replace("from typing import Any, cast", "from collections.abc import Callable\nfrom typing import Any, cast", 1)
before = '        patch.setattr(bridge, "_NQ_DISCARD" if stage == "discard" else "_NQ_END", fail)'
assert text.count(before) == 1
text = text.replace(before, '''        if stage == "discard":
            def action(slot: Any, completed: Any) -> Callable[[], None]:
                def discard() -> None:
                    fail((slot, completed))
                return discard
            patch.setattr(bridge, "_nq_discard_action", action)
        else:
            patch.setattr(bridge, "_NQ_END", fail)''', 1)
texts[test] = text

for relative, text in texts.items():
    ast.parse(text)
    target = candidate / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists()
    target.write_bytes(text.encode("utf-8"))
(here / "docstring-additions.json").write_bytes((json.dumps(docs, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"prepared_original_paths": len(texts), "new_test_still_required": grant["paths6"][-1],
                  "candidate_pins": {p: hashlib.sha256((candidate / p).read_bytes()).hexdigest() for p in texts}}, sort_keys=True))
