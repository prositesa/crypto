"""Prepare two cache-only sources and AST/raw preservation evidence, never import them."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
DURATION = HERE.parent
RULE = "tests/architecture/rules/scope.py"
TEST = "tests/unit/boundary/test_scope_rule.py"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


TESTS = '''

# --- Exact native-empty-list bypass: preserve the original generator consumer ------------

{reference}


def _before_native_empty_bypass() -> Callable[[ast.Module, str], list[Violation]]:
    # The literal body above is AST-exact to the preserved original function. Give it the
    # same live globals as the candidate, so alias/getter donations affect both equally.
    return cast(
        "Callable[[ast.Module, str], list[Violation]]",
        FunctionType(_stream_findings_before_native_empty_bypass.__code__, vars(scope_rule)),
    )


@pytest.mark.parametrize(
    "kind",
    ["empty", "nonempty", "empty-subclass", "yielding-subclass", "foreign-empty", "foreign"],
)
def test_native_empty_bypass_preserves_iterator_protocol_and_order(
    monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> tuple[list[Violation], list[object]]:
        events: list[object] = []
        values = [] if kind in {{"empty", "empty-subclass", "foreign-empty"}} else ["listen_key", "plain", "POST"]

        class Names(list[str]):
            def __bool__(self) -> bool:
                raise AssertionError("a list subclass must use its original iterator")

            def __iter__(self) -> Iterator[str]:
                events.append("iter")
                for value in values:
                    events.append(("yield", value))
                    yield value

        class Foreign:
            def __getattribute__(self, name: str) -> object:
                if name == "__class__":
                    raise AssertionError("the consumer must not query a foreign __class__")
                return cast("object", object.__getattribute__(self, name))

            def __bool__(self) -> bool:
                raise AssertionError("a foreign iterable must not be tested for truth")

            def __iter__(self) -> Iterator[str]:
                events.append("iter")
                for value in values:
                    events.append(("yield", value))
                    yield value

        def identifiers(node: ast.AST) -> object:
            events.append(("identifiers", node.lineno if hasattr(node, "lineno") else 0))
            if kind.endswith("subclass"):
                return Names()
            if kind.startswith("foreign"):
                return Foreign()
            return values.copy()

        tree = ast.parse("x = 1\\n")
        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", identifiers)
            found = scanner(tree, "same.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    assert current_events == old_events
    assert len([event for event in current_events if isinstance(event, tuple) and event[0] == "identifiers"]) == len(list(ast.walk(ast.parse("x = 1\\n"))))
    expected = [] if kind in {{"empty", "empty-subclass", "foreign-empty"}} else ["identifier listen_key", "identifier POST"]
    assert [finding.detail for finding in current] == expected * len(list(ast.walk(ast.parse("x = 1\\n"))))
    if "subclass" in kind or kind.startswith("foreign"):
        assert current_events.count("iter") == len(list(ast.walk(ast.parse("x = 1\\n"))))


def test_native_empty_bypass_keeps_custom_class_and_live_ast_alias_behavior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_name, original_attribute, original_function = ast.Name, ast.Attribute, ast.FunctionDef

    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> tuple[list[Violation], list[object]]:
        events: list[object] = []

        class AliasedName(original_name):
            reported: type[ast.AST]

            def __getattribute__(self, name: str) -> object:
                if name == "__class__":
                    events.append("reported-class")
                    return cast("object", object.__getattribute__(self, "reported"))
                return cast("object", object.__getattribute__(self, name))

        first = AliasedName(id="plain_a", ctx=ast.Load())
        first.reported = original_attribute
        first.attr = "listen_key"
        first.name = "plain_name_a"
        first.body = []
        first.lineno = 1
        second = AliasedName(id="plain_b", ctx=ast.Load())
        second.reported = original_function
        second.attr = "listen_key"
        second.name = "user_data_stream"
        second.body = []
        second.lineno = 2
        tree = ast.Module(body=[ast.Expr(value=first), ast.Expr(value=second)], type_ignores=[])
        with monkeypatch.context() as patch:
            patch.setattr(ast, "Name", AliasedName)
            found = scanner(tree, "aliases.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    assert current_events == old_events
    assert current_events.count("reported-class") > 0
    assert [(finding.line, finding.detail) for finding in current] == [
        (1, "identifier listen_key"), (2, "identifier user_data_stream"),
    ]


def test_native_empty_bypass_retains_getter_donation_before_predicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> tuple[list[Violation], list[object]]:
        events: list[object] = []

        class Search:
            def search(self, value: str) -> bool:
                events.append(("search", value))
                return value == "listen_key"

        class GetterName(ast.Name):
            def __getattribute__(self, name: str) -> object:
                if name == "id":
                    events.append("id-getter")
                    scope_rule._STREAM_IDENTIFIER = cast("re.Pattern[str]", Search())
                return cast("object", object.__getattribute__(self, name))

        name = GetterName(id="listen_key", ctx=ast.Load(), lineno=4)
        tree = ast.Module(body=[ast.Expr(value=name)], type_ignores=[])
        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_STREAM_IDENTIFIER", scope_rule._STREAM_IDENTIFIER)
            found = scanner(tree, "getter.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    assert current_events == old_events == ["id-getter", ("search", "listen_key")]
    assert [(finding.line, finding.detail) for finding in current] == [(4, "identifier listen_key")]


@pytest.mark.parametrize("stage", ["search", "truth", "membership"])
def test_native_empty_bypass_retains_generator_stopiteration_translation(
    monkeypatch: pytest.MonkeyPatch, stage: str,
) -> None:
    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> tuple[str, tuple[object, ...], list[object]]:
        events: list[object] = []

        class Truth:
            def __bool__(self) -> bool:
                events.append("truth")
                raise StopIteration("same-stop")

        class Search:
            def search(self, value: str) -> object:
                events.append(("search", value))
                if stage == "search":
                    raise StopIteration("same-stop")
                return Truth() if stage == "truth" else False

        class Members:
            def __contains__(self, value: str) -> bool:
                events.append(("membership", value))
                raise StopIteration("same-stop")

        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", lambda node: ["listen_key"])
            patch.setattr(scope_rule, "_STREAM_IDENTIFIER", Search())
            patch.setattr(scope_rule, "_STREAM_WRITE_VERBS", Members())
            with pytest.raises(RuntimeError, match="^generator raised StopIteration$") as caught:
                scanner(ast.parse(""), "stop.py")
        assert isinstance(caught.value.__cause__, StopIteration)
        assert caught.value.__cause__.args == ("same-stop",)
        return str(caught.value), caught.value.__cause__.args, events

    assert run(scope_rule._stream_findings) == run(_before_native_empty_bypass())


def test_native_empty_bypass_does_not_wrap_helper_stopiteration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def identifiers(node: ast.AST) -> list[str]:
        raise StopIteration("before-generator")

    with monkeypatch.context() as patch:
        patch.setattr(scope_rule, "_identifiers", identifiers)
        for scanner in (_before_native_empty_bypass(), scope_rule._stream_findings):
            with pytest.raises(StopIteration, match="^before-generator$") as caught:
                scanner(ast.parse(""), "helper-stop.py")
            assert caught.value.__cause__ is None


def test_native_empty_bypass_does_not_extend_fresh_name_lifetimes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> list[object]:
        events: list[object] = []

        class Name(str):
            index: int

            def __del__(self) -> None:
                events.append(("delete", self.index))

        def identifiers(node: ast.AST) -> list[str]:
            events.append("identifiers")
            names: list[str] = []
            for index, text in enumerate(("plain_a", "plain_b", "listen_key")):
                value = Name(text)
                value.index = index
                names.append(value)
            return names

        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", identifiers)
            found = scanner(ast.parse(""), "lifetime.py")
        assert [finding.detail for finding in found] == ["identifier listen_key"]
        assert sorted(event[1] for event in events if isinstance(event, tuple)) == [0, 1, 2]
        return events

    assert run(scope_rule._stream_findings) == run(_before_native_empty_bypass())
'''


def main() -> None:
    preimages = []
    raws = {}
    for logical in (RULE, TEST):
        raw = (ROOT / logical).read_bytes()
        private = DURATION / "runtime-source" / logical
        if raw != private.read_bytes():
            raise RuntimeError("current/private preimage mismatch")
        raws[logical] = raw
        for name, original in (("current", ROOT / logical), ("private-duration", private)):
            target = HERE / "preimages" / name / logical
            save(target, raw)
            preimages.append({"original": pin(original), "preserved": pin(target)})

    rule_raw = raws[RULE]
    text = rule_raw.decode()
    newline = "\r\n" if "\r\n" in text else "\n"
    tree = ast.parse(text)
    original = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings")
    lines = text.splitlines(keepends=True)
    old_function = "".join(lines[original.lineno - 1:original.end_lineno])
    old_tail = '''        findings.extend(
            Violation(label, line, "SCOPE-STREAM", f"identifier {{name}}")
            for name in _identifiers(node)
            if _STREAM_IDENTIFIER.search(name) or name in _STREAM_WRITE_VERBS
        )'''.replace("{{name}}", "{name}").replace("\n", newline)
    new_tail = '''        names = _identifiers(node)
        try:
            if native_type(names) is native_list_type and not names:
                continue
            identifier_findings = (
                Violation(label, line, "SCOPE-STREAM", f"identifier {{name}}")
                for name in names
                if _STREAM_IDENTIFIER.search(name) or name in _STREAM_WRITE_VERBS
            )
        finally:
            del names
        try:
            findings.extend(identifier_findings)
        finally:
            del identifier_findings'''.replace("{{name}}", "{name}").replace("\n", newline)
    prefix = "    findings: list[Violation] = []" + newline
    extra = "    native_list_type = findings.__class__" + newline + "    native_type = native_list_type.__class__" + newline
    if old_function.count(old_tail) != 1 or old_function.count(prefix) != 1:
        raise RuntimeError("bounded patch anchor mismatch")
    new_function = old_function.replace(prefix, prefix + extra).replace(old_tail, new_tail)
    new_text = text.replace(old_function, new_function)
    inverse_rule = new_text.replace(new_function, new_function.replace(prefix + extra, prefix).replace(new_tail, old_tail)).encode()
    if inverse_rule != rule_raw:
        raise RuntimeError("rule raw inverse mismatch")
    candidate_rule = HERE / "candidate" / RULE
    save(candidate_rule, new_text.encode())

    test_raw = raws[TEST]
    old_test = test_raw.decode()
    test_newline = "\r\n" if "\r\n" in old_test else "\n"
    import_before = "from pathlib import Path"
    import_after = "import ast\nimport re\nfrom collections.abc import Callable, Iterator\nfrom pathlib import Path\nfrom types import FunctionType\nfrom typing import cast".replace("\n", test_newline)
    module_import = "from tests.architecture.rules import scope as scope_rule" + test_newline
    original_import = "from tests.architecture.rules.scope import ("
    if old_test.count(import_before) != 1 or old_test.count(original_import) != 1:
        raise RuntimeError("test import anchor mismatch")
    reference = old_function.replace("def _stream_findings(", "def _stream_findings_before_native_empty_bypass(", 1).replace("\r\n", "\n").rstrip()
    appended = TESTS.format(reference=reference).replace("\n", test_newline)
    test_text = old_test.replace(import_before, import_after).replace(original_import, module_import + original_import) + appended
    inverse_test = test_text.removesuffix(appended).replace(import_after, import_before).replace(module_import + original_import, original_import).encode()
    if inverse_test != test_raw:
        raise RuntimeError("test raw inverse mismatch")
    candidate_test = HERE / "candidate" / TEST
    save(candidate_test, test_text.encode())

    candidate_tree = ast.parse(new_text)
    candidate_function = next(node for node in candidate_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings")
    before_others = [dump(node) for node in tree.body if node is not original]
    after_others = [dump(node) for node in candidate_tree.body if node is not candidate_function]
    if before_others != after_others:
        raise RuntimeError("other rule AST changed")
    test_tree = ast.parse(test_text)
    ref = next(node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_stream_findings_before_native_empty_bypass")
    ref.name = "_stream_findings"
    if dump(ref) != dump(original):
        raise RuntimeError("literal reference is not the frozen original AST")
    old_asserts = [dump(n) for n in ast.walk(ast.parse(old_test)) if isinstance(n, ast.Assert)]
    old_defs = {n.name: dump(n) for n in ast.parse(old_test).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
    new_defs = {n.name: dump(n) for n in test_tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
    if any(new_defs.get(name) != value for name, value in old_defs.items()):
        raise RuntimeError("existing test definition changed")
    proof = {
        "status": "SOURCE_ONLY_PREPARED_NOT_IMPORTED_OR_TESTED",
        "preimages": preimages,
        "candidate": [pin(candidate_rule), pin(candidate_test)],
        "rule_whole_raw_inverse_exact": True,
        "test_whole_raw_inverse_exact": True,
        "rule_only_changed_function": "_stream_findings",
        "all_other_rule_top_level_AST_exact": True,
        "literal_reference_whole_original_function_AST_exact_after_name_only": True,
        "all_existing_test_definitions_AST_exact": True,
        "existing_assert_count_preserved": len(old_asserts),
        "new_test_names": [name for name in new_defs if name.startswith("test_") and name not in old_defs],
        "source_only_forecast_new_cases": 13,
        "mechanism": {
            "guard": "Native list and type classes come only from the function's unexposed findings=[] object, whose builtin C type/metaclass are immutable. No global list/type or ast alias is trusted.",
            "exact_empty_only": "The native one-argument type operation does not access a foreign __class__. Truth testing is short-circuited unless the result's exact type is native list. All foreign iterables/list subclasses follow the original generator consumer.",
            "same_calls": "_identifiers executes exactly once at the same final per-node point; all 16 isinstance checks, class/field getters, three AST walks, folded_children and folding calls are unchanged.",
            "empty_branch": "Only native empty-list iterator/generator allocation and native list.extend(empty) are omitted; such a list has no application iteration/truth hooks or payload finalizers.",
            "nonempty_fallback": "The original generator body, ordered dynamic globals, short-circuit predicates, Violation construction and PEP479 translation remain. Transfer the identifiers list into the generator, then drop its extra local reference before consumption; finally delete the temporary generator, including exceptional paths.",
            "work_claim": "Structurally omits one generator construction and an empty native list.extend per exact-empty result. Adds native container guard operations; no wall-time/speedup or timeout-cause claim.",
            "boundary": "No AST provenance or no-callback assumption. This is ordinary interpreter-level behavior; arbitrary frame-local/code/interpreter rewriting and GC scheduling are not claimed to be invariant under a source edit.",
        },
        "source_only_controls": [
            "Exact empty and nonempty native lists: full ordered findings and callback trace equality.",
            "Empty/yielding list subclasses and empty/yielding foreign iterables: __bool__ must never run, foreign __class__ must never be queried, actual iterator/yields preserved.",
            "Original STOP alias countermodel: custom ast.Name subclass with per-instance __class__ plus live ast.Name donation; both reference and candidate retain original ordered findings and callbacks.",
            "AST id getter donates the later regex search object: getter-before-predicate order remains.",
            "Search/truth/membership StopIteration remains generator RuntimeError with matching cause; helper StopIteration outside the generator remains StopIteration.",
            "Fresh str-subclass payload destruction sequence agrees with unchanged reference, avoiding added identifier-list lifetime.",
        ],
        "not_executed": ["candidate imports", "test imports", "pytest/collection", "scanner", "Ruff/mypy/format", "benchmark", "Clock probes"],
    }
    proof_path = HERE / "source-proposal-and-inverse-proof-worker-v1.json"
    save(proof_path, (json.dumps(proof, indent=2) + "\n").encode())
    packet = {"status": proof["status"], "proposal_and_proof": pin(proof_path), "candidate": proof["candidate"], "author_helper": pin(Path(__file__).resolve()), "root_review_and_fresh_runtime_release_required": True, "actual_source_docs_memory_git_sync_router_modified": False}
    packet_path = HERE / "source-PREP-packet-worker-v1.json"
    save(packet_path, (json.dumps(packet, indent=2) + "\n").encode())
    print(json.dumps({"packet": pin(packet_path), "candidate": packet["candidate"]}))


if __name__ == "__main__":
    main()
