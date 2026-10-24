"""Cache-only literal metadata/port proposals; stdlib AST/text, no test imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-proposal"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, value: object) -> str:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return sha(path.read_bytes())


event_path = "src/trader_domain/user_events.py"
raw_scan_path = OUT / "raw-scope-scan.json"
raw = json.loads(raw_scan_path.read_text(encoding="utf-8"))
details = sorted({row["detail"] for row in raw["raw_findings"]})
metadata = {
    "status": "ACTUAL_RAW_SCAN_BOUND_TYPE_ONLY_METADATA_PROPOSAL_NOT_IMPLEMENTED",
    "raw_evidence": {"path": str(raw_scan_path), "sha256": sha(raw_scan_path.read_bytes())},
    "source_pin": sha((WT / event_path).read_bytes()),
    "actual_occurrences": raw["raw_findings"],
    "exact_three_grants": [
        {"path": event_path, "rule": "SCOPE-STREAM", "detail": detail,
         "document": "ARCHITECTURE AR-P-05; E1/E3 UserEvent vocabulary; PLAN 1061,1127-1131,L-G; AMEND4/5",
         "reason": "Pure expiry-notification discriminator/export/type-union context only; guarded exact AST, no credential/listen-key value, private IO or runtime write capability."}
        for detail in details
    ],
    "context_guard": {
        "input": "Parse current user_events.py without importing it; keep raw generic scope scanner unchanged.",
        "notification_class": "Exactly one top-level ListenKeyExpired(_EventRecord), optionally one class docstring, then exactly kind: Literal['listenKeyExpired'] and stamp: EventStamp; neither default nor other field/method/decorator/base/keyword/executable statement.",
        "literal_occurrences": "Exactly one string ListenKeyExpired, directly the __all__ literal tuple member; exactly one string listenKeyExpired, solely the kind Literal annotation in that class. Any call argument, mapping, raw frame or extra field is rejected even though its exact grant text would otherwise match.",
        "identifier_occurrences": "Exactly two occurrences: ClassDef.name ListenKeyExpired, and one ast.Name Load in the top-level UserEvent type-alias union. No import alias, Store/Del binding, named attribute, constructor call, secondary definition, default or other identifier context.",
        "union": "Pin exact Annotated eight-variant union (existing seven plus real ListenKeyExpired) and Field(discriminator='kind'); no Any, forward placeholder, callback, decoder or arbitrary expression.",
        "base_and_stamp": "Pin _EventRecord frozen/strict/extra-forbid/revalidate-always config and canonical BaseModel binding; pin EventStamp required existing VenueScope + native nonnegative receiver ns and required nullable native E/T. No host clock or implicit context.",
        "existing_protections": "Keep five existing Protocol-definition grants/pins and guard, Phase2 READ table/assertions, identity-copy negatives, stale-grant check and raw scanner exact. New total Phase5 restricted pins are exact8, not a rule/directory exemption.",
    },
    "needed_metadata_assertion_delta": [
        "PHASE_5_GRANTS adds exactly these3; PINNED_PHASE_5_RESTRICTED independent literal sorted8 includes existing5 exact unchanged.",
        "Current Phase5 count/rules assertion changes exact5/{SCOPE-TRADE} to exact8/{SCOPE-TRADE,SCOPE-STREAM}; existing five write-name-only set assertion remains exact.",
        "Raw private-side tripwire already includes only exact Phase5 SCOPE-STREAM grants; preserve it and its actual==expected completeness check, with truthful type-only doc wording.",
        "Add the expiry-context AST guard and seeded negatives; don't bypass actual raw findings or omit source from scan.",
    ],
    "seeded_controls_proposed_not_run": [
        "Positive actual notification/export/union plus formatting-only variants.",
        "Negative move/add the kind literal as a call argument or credential/frame dictionary; same raw detail must not earn context permission.",
        "Negative add a constructor call, extra same-name class/function, import/Store binding, method or financial/credential field.",
        "Negative change kind default, stamp optional/default, inherited base or Union to Any; retained exact class/base/stamp/union guards must fail.",
        "Negative separate-file same name or new private string remains an ordinary ungranted raw finding.",
    ],
    "source_edits": 0, "new_tests_or_native": 0,
    "root_next": "ROOT extend existing metadata claim to these exact3 notification projections, commit/sync before tracked edits; retain raw scan as baseline evidence.",
}
metadata_pin = write(OUT / "stream-grants-proposal.json", metadata)

ports_path = "src/trader_domain/venue_ports.py"
tests_path = "tests/unit/execution/test_venue_ports.py"
current = {p: (WT / p).read_bytes() for p in (ports_path, tests_path)}
ports = current[ports_path].decode("utf-8")
tests = current[tests_path].decode("utf-8")
ports = ports.replace(
    "VenueEvents.events is deliberately not declared yet: E3 owns the actual UserEvent\nunion. An empty protocol or an Any event would conceal that acceptance dependency.",
    "VenueEvents exposes the concrete partial UserEvent union. It is an injected async\niterator contract, not a private-stream transport or reconciliation implementation.",
    1,
)
ports = ports.replace("from dataclasses import dataclass\n", "from collections.abc import AsyncIterator\nfrom dataclasses import dataclass\n", 1)
ports = ports.replace("from trader_domain.risk_inputs import BracketTable\n", "from trader_domain.risk_inputs import BracketTable\nfrom trader_domain.user_events import UserEvent\n", 1)
ports = ports.replace('"VenueCapabilities", "VenueReads", "VenueWrites"', '"VenueCapabilities", "VenueEvents", "VenueReads", "VenueWrites"', 1)
ports += '''\n\nclass VenueEvents(Protocol):
    """Scoped partial observations; the provider owns its actual private-stream lifecycle."""

    @property
    def scope(self) -> VenueScope: ...

    def events(self) -> AsyncIterator[UserEvent]: ...
'''
tests = tests.replace("from dataclasses import FrozenInstanceError\n", "from collections.abc import AsyncIterator\nfrom dataclasses import FrozenInstanceError\n", 1)
tests = tests.replace("from typing import get_type_hints\n", "from typing import get_origin, get_type_hints\n", 1)
tests = tests.replace("from trader_domain import venue_models as vm\n", "from trader_domain import user_events\nfrom trader_domain import venue_models as vm\n", 1)
before_test = ast.parse(tests)
old_name = "test_future_e3_events_are_an_explicit_dependency_instead_of_an_empty_or_any_port"
old_node = next(n for n in before_test.body if isinstance(n, ast.FunctionDef) and n.name == old_name)
new_name = "test_events_port_is_a_real_scoped_async_iterator_not_a_coroutine_or_placeholder"
replacement = '''def test_events_port_is_a_real_scoped_async_iterator_not_a_coroutine_or_placeholder() -> None:
    method = ports.VenueEvents.events
    assert not inspect.iscoroutinefunction(method)
    assert tuple(inspect.signature(method).parameters) == ("self",)
    returned = get_type_hints(method)["return"]
    assert returned == AsyncIterator[user_events.UserEvent]
    assert get_origin(returned) is AsyncIterator
    descriptor = vars(ports.VenueEvents)["scope"]
    assert isinstance(descriptor, property)
    assert descriptor.fget is not None
    assert get_type_hints(descriptor.fget)["return"] is vm.VenueScope
    assert ports.UserEvent is user_events.UserEvent
    assert "VenueEvents" in ports.__all__
    with pytest.raises(TypeError, match="Protocols cannot be instantiated"):
        ports.VenueEvents()  # type: ignore[misc]
    source = Path(ports.__file__).read_text(encoding="utf-8")
    declared = [
        node for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and node.name == "VenueEvents"
    ]
    assert len(declared) == 1
    actual = declared[0]
    if ast.get_docstring(actual) is not None:
        actual.body = actual.body[1:]
    expected = ast.parse(
        "class VenueEvents(Protocol):\\n"
        "    @property\\n"
        "    def scope(self) -> VenueScope: ...\\n"
        "    def events(self) -> AsyncIterator[UserEvent]: ...\\n"
    ).body[0]
    assert ast.dump(actual) == ast.dump(expected)
'''
lines = tests.splitlines(keepends=True)
tests = "".join(lines[:old_node.lineno - 1]) + replacement + "".join(lines[old_node.end_lineno:])
candidate = {ports_path: ports.encode(), tests_path: tests.encode()}
preserved = {}
for path in (ports_path, tests_path):
    before = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(current[path].decode()).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    after = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(candidate[path].decode()).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    kept = set(before) - ({old_name} if path == tests_path else set())
    preserved[path] = {"all_preexisting_other_named_AST_equal": all(before[n] == after[n] for n in kept),
                       "preserved_names": sorted(kept), "new_names": sorted(set(after) - set(before))}
    destination = OUT / "port-candidate" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(candidate[path])
patch = "".join("".join(difflib.unified_diff(current[p].decode().splitlines(keepends=True), candidate[p].decode().splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p in candidate)
(OUT / "venue-events-proposed.patch").write_text(patch, encoding="utf-8")
plan = {
    "status": "CACHE_ONLY_OWNER_DELTA_PROPOSAL_NOT_IMPLEMENTED_NOT_STATIC_CHECKED_NOT_EXECUTED",
    "current_pins": {p: sha(data) for p, data in current.items()},
    "candidate_pins": {p: sha(data) for p, data in candidate.items()},
    "new_user_event_source_pin": sha((WT / event_path).read_bytes()),
    "source_patch": {"path": str(OUT / "venue-events-proposed.patch"), "sha256": sha((OUT / "venue-events-proposed.patch").read_bytes())},
    "API": "class VenueEvents(Protocol): @property def scope(self)->VenueScope: ...; def events(self)->AsyncIterator[UserEvent]: ...",
    "return_contract": "An ordinary def returning an async iterator supports async-for/async-generator implementations. An ellipsis-only async def would instead declare a coroutine that must first be awaited and is intentionally rejected.",
    "exact_import_delta": ["from collections.abc import AsyncIterator", "from trader_domain.user_events import UserEvent"],
    "exports": "Add only VenueEvents to existing __all__; imported UserEvent is the original concrete union, not a second definition or wildcard-export list.",
    "test_delta": {"replace_only": old_name, "with": new_name, "proof": preserved,
                   "unchanged_existing_Read18_Write7_token_deadline_capability_assertions": True},
    "native_affected_plan_after_claim_apply_static_checkpoint": {
        "planned_new_selector_not_yet_present": tests_path + "::" + new_name,
        "existing_direct_dependency_selector": tests_path + "::test_new_l0_files_import_no_adapter_core_safebox_or_side_effect_library",
        "metadata_checks_after_exact3_grants": [
            "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
            "tests/architecture/test_tripwires.py::test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach",
            "tests/architecture/test_tripwires.py::test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it",
            "tests/architecture/test_tripwires.py::test_phase_5_grants_are_pinned_by_identity_and_name_their_owner",
        ],
        "new_context_guard_negatives": "ROOT's actual implemented selector names must be recorded after source freeze; no invented ready selector here.",
        "new_user_events_module": "Already frozen133 expected first-time cases remain a separate not-yet-run obligation; combine once if ROOT chooses coherent archive.",
        "no_unqualified_replays": "Unchanged Read18/Write7/classes/assertions can reuse prior exact-pinned proof; don't rerun models132/IDs94/old Phase4 properties without a concrete new concern.",
    },
    "no_source_edits_or_executions": True,
    "formal_debt": "Actual backend/private lifecycle/reconciliation/normalizer remain E3/E9. Adding an iterator protocol confers no runtime IO, authentication or dispatch authority.",
}
port_pin = write(OUT / "venue-events-port-proposal.json", plan)
receipt = {"stream_proposal_sha256": metadata_pin, "port_proposal_sha256": port_pin,
           "tracked_ports_unchanged": {p: sha((WT / p).read_bytes()) == sha(data) for p, data in current.items()},
           "user_event_source_unchanged": sha((WT / event_path).read_bytes()) == raw["source"]["sha256_before"],
           "AST_preservation": preserved, "tests_or_native_executed": 0, "production_imports": 0}
receipt_pin = write(OUT / "proposals-receipt.json", receipt)
print(json.dumps({"metadata_sha256": metadata_pin, "port_proposal_sha256": port_pin,
                  "receipt_sha256": receipt_pin, "source_patch_sha256": plan["source_patch"]["sha256"],
                  "all_other_AST_preserved": all(p["all_preexisting_other_named_AST_equal"] for p in preserved.values()),
                  "tracked_unchanged": receipt["tracked_ports_unchanged"]}))
