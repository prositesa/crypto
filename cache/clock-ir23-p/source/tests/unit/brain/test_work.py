"""Logical identity contracts only: no worker execution, eligibility or votes."""

import pytest
from pydantic import ValidationError

from trader_domain import brain_work
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, episode_id_of, pack_ref_of, request_id_of
from trader_domain.brain_wire import CallPurpose
from trader_domain.brain_work import (
    DispatchBindingV2,
    DispatchDefinitionV2,
    WorkDefinitionV1,
    WorkGraphV1,
    WorkItemV1,
    WorkScopeV1,
    dispatch_id_of,
    validate_dispatch_binding,
    work_graph_sha256,
    work_id_of,
)
from trader_domain.canonical_json import canonical_bytes, content_id

CYCLE = cycle_id_of(123000)
ACCOUNT = "acc_" + "0" * 26
PACK = "a" * 64
CONTEXT = "b" * 64
PROMPT = "c" * 64


def scope(**changes: object) -> WorkScopeV1:
    fields: dict[str, object] = {
        "v": 1,
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "context_ref": "execution-home-a",
        "context_generation": 7,
        "context_sha256": CONTEXT,
        "cycle_id": CYCLE,
        "episode_id": None,
        "symbol": None,
        "pack_sha256": PACK,
        "pack_ref": pack_ref_of(PACK),
        "purpose": CallPurpose.DECISION,
        "deadline_utc_ns": 5000000000,
    }
    fields.update(changes)
    return WorkScopeV1.model_validate(fields)


def worker(
    *,
    held_scope: WorkScopeV1 | None = None,
    parent: str | None = None,
    role: Role = Role.SCREENER,
    specialty: str = "coordinator",
) -> WorkItemV1:
    definition = WorkDefinitionV1(
        v=1,
        scope=scope() if held_scope is None else held_scope,
        parent_work_id=parent,
        role=role,
        specialty=specialty,
    )
    return WorkItemV1(v=1, work_id=work_id_of(definition), definition=definition)


def graph(*items: WorkItemV1) -> WorkGraphV1:
    return WorkGraphV1(v=1, coordinator_work_id=items[0].work_id, items=items)


def dispatch(item: WorkItemV1, **changes: object) -> DispatchBindingV2:
    fields: dict[str, object] = {
        "v": 2,
        "work": item,
        "model_id": "test-model",
        "output_schema_id": "forecast.v1",
        "prompt_sha256": PROMPT,
        "round_no": 0,
        "attempt": 0,
    }
    fields.update(changes)
    definition = DispatchDefinitionV2.model_validate(fields)
    return DispatchBindingV2(v=2, request_id=dispatch_id_of(definition), definition=definition)


def test_same_role_provider_workers_have_distinct_ids_without_attempt_abuse() -> None:
    root = worker()
    children = tuple(
        worker(parent=root.work_id, specialty=specialty)
        for specialty in ("volume", "liquidity", "funding")
    )
    declared = graph(root, *children)
    requests = tuple(dispatch(item) for item in children)
    assert len({item.work_id for item in children}) == 3
    assert len({item.request_id for item in requests}) == 3
    for request in requests:
        assert request.definition.round_no == 0
        assert request.definition.attempt == 0
        assert request.definition.work.definition.scope.provider_id is ProviderId.CLAUDE_CLI
        assert validate_dispatch_binding(declared, request) == request


def test_canonical_identity_inputs_and_new_namespaces_preserve_v1() -> None:
    item = worker()
    definition = item.definition
    expected = {
        "v": 1,
        "scope": scope().model_dump(mode="python"),
        "parent_work_id": None,
        "role": Role.SCREENER,
        "specialty": "coordinator",
    }
    assert work_id_of(definition) == content_id("wrk1_", expected)
    request = dispatch(item)
    assert request.request_id == content_id("req2_", request.definition.model_dump(mode="python"))
    old_fields = {
        "v": 1,
        "scope_id": CYCLE,
        "role": "SCREENER",
        "provider": "claude_cli",
        "round": 0,
        "attempt": 0,
    }
    old_id = request_id_of(CYCLE, Role.SCREENER, ProviderId.CLAUDE_CLI, 0)
    assert old_id == content_id("req_", old_fields)
    assert old_id != request.request_id
    assert canonical_bytes(expected) == canonical_bytes(definition.model_dump(mode="python"))


@pytest.mark.parametrize(
    "change",
    [
        {"provider_id": ProviderId.CODEX_CLI},
        {"account_id": "acc_" + "1" * 26},
        {"context_ref": "execution-home-b"},
        {"context_generation": 8},
        {"context_sha256": "d" * 64},
        {"cycle_id": cycle_id_of(124000)},
        {"pack_sha256": "d" * 64, "pack_ref": pack_ref_of("d" * 64)},
        {"deadline_utc_ns": 5000000001},
        {"purpose": CallPurpose.PROBE, "pack_sha256": None, "pack_ref": None},
    ],
)
def test_each_scope_dimension_changes_work_and_dispatch_identity(change: dict[str, object]) -> None:
    first, other = worker(), worker(held_scope=scope(**change))
    assert first.work_id != other.work_id
    assert dispatch(first).request_id != dispatch(other).request_id
    with pytest.raises(ValueError, match="outside declared graph"):
        validate_dispatch_binding(graph(first), dispatch(other))


@pytest.mark.parametrize(
    "change",
    [
        {"model_id": "other-model"},
        {"output_schema_id": "forecast.v2"},
        {"prompt_sha256": "d" * 64},
        {"attempt": 1},
    ],
)
def test_each_per_call_dimension_changes_dispatch_identity(change: dict[str, object]) -> None:
    item = worker()
    assert dispatch(item).request_id != dispatch(item, **change).request_id


def test_parent_role_and_episode_change_identity() -> None:
    root = worker()
    child = worker(parent=root.work_id, specialty="volume")
    moved = worker(parent=child.work_id, specialty="volume")
    assert child.work_id != moved.work_id
    forecast = worker(role=Role.FORECASTER)
    assert root.work_id != forecast.work_id
    symbol_scope = scope(episode_id=episode_id_of(CYCLE, "BTCUSDT"), symbol="BTCUSDT")
    bull = worker(held_scope=symbol_scope, role=Role.BULL)
    one, two = dispatch(bull, round_no=1), dispatch(bull, round_no=2)
    assert one.request_id != two.request_id
    assert validate_dispatch_binding(graph(bull), one) == one


def test_tree_order_digest_and_membership_are_deterministic() -> None:
    root = worker()
    child = worker(parent=root.work_id, specialty="volume")
    grandchild = worker(parent=child.work_id, specialty="subwindow")
    first = graph(root, child, grandchild)
    reordered = WorkGraphV1(v=1, coordinator_work_id=root.work_id, items=(grandchild, child, root))
    assert work_graph_sha256(first) == work_graph_sha256(reordered)
    assert validate_dispatch_binding(reordered, dispatch(grandchild)) == dispatch(grandchild)
    assert work_graph_sha256(first) != work_graph_sha256(graph(root, child))


@pytest.mark.parametrize("duplicate", [False, True])
def test_missing_parent_and_duplicate_declaration_are_refused(*, duplicate: bool) -> None:
    root = worker()
    child = worker(parent="wrk1_" + "0" * 26, specialty="volume")
    with pytest.raises(ValueError, match=r"duplicate|missing parent"):
        graph(root, root if duplicate else child)


def test_multiple_roots_and_nonroot_coordinator_are_refused() -> None:
    root, other = worker(), worker(specialty="volume")
    with pytest.raises(ValueError, match="multiple roots"):
        graph(root, other)
    child = worker(parent=root.work_id, specialty="volume")
    with pytest.raises(ValueError, match="coordinator"):
        WorkGraphV1(v=1, coordinator_work_id=child.work_id, items=(root, child))


def test_hash_collision_is_refused_not_silently_deduplicated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Fault injection: even a content-id collision cannot hide a second declaration.
    monkeypatch.setattr(brain_work, "content_id", lambda *_: "wrk1_" + "0" * 26)
    first, second = worker(), worker(specialty="volume")
    assert first.definition != second.definition
    with pytest.raises(ValueError, match="duplicate or colliding"):
        graph(first, second)


def test_parent_cycle_guard_bites_even_if_id_check_is_faulted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = worker()
    a, b = "wrk1_" + "1" * 26, "wrk1_" + "2" * 26
    # Cryptographic cycles are not normally constructible; fault only that check
    # to exercise the independent graph topology defense with native models.
    original = brain_work.work_id_of

    def faulted_id(definition: WorkDefinitionV1) -> str:
        if definition.parent_work_id is None:
            return original(definition)
        return b if definition.parent_work_id == a else a

    monkeypatch.setattr(brain_work, "work_id_of", faulted_id)
    definitions = (
        WorkDefinitionV1(v=1, scope=scope(), parent_work_id=b, role=Role.SCREENER, specialty="one"),
        WorkDefinitionV1(v=1, scope=scope(), parent_work_id=a, role=Role.SCREENER, specialty="two"),
    )
    # The module validator and native fixture construction must use the same
    # injected id function, not the helper's original imported work_id_of alias.
    one, two = (
        WorkItemV1(v=1, work_id=faulted_id(definition), definition=definition)
        for definition in definitions
    )
    assert one.work_id == a
    assert two.work_id == b
    with pytest.raises(ValueError, match="parent cycle"):
        graph(root, one, two)


@pytest.mark.parametrize(
    "change",
    [
        {"context_generation": True},
        {"context_generation": -1},
        {"context_generation": 2**63},
        {"deadline_utc_ns": "5000000000"},
        {"deadline_utc_ns": False},
        {"provider_id": "claude_cli"},
        {"purpose": "DECISION"},
        {"v": True},
        {"v": 2},
        {"context_ref": "wrong context"},
        {"context_sha256": "A" * 64},
        {"account_id": "user@example.invalid"},
        {"pack_ref": pack_ref_of("f" * 64)},
        {"episode_id": episode_id_of(CYCLE, "BTCUSDT")},
        {"symbol": "BTCUSDT"},
        {"episode_id": episode_id_of(CYCLE, "ETHUSDT"), "symbol": "BTCUSDT"},
        {"purpose": CallPurpose.PROBE},
        {"pack_sha256": None, "pack_ref": None},
        {"unknown": "field"},
    ],
)
def test_invalid_native_scope_and_cross_field_bindings(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        scope(**change)


@pytest.mark.parametrize(
    "change",
    [
        {"v": True},
        {"v": 1},
        {"round_no": True},
        {"round_no": 4},
        {"round_no": 1},
        {"attempt": True},
        {"attempt": 2},
        {"model_id": "bad model"},
        {"prompt_sha256": "wrong"},
        {"output_schema_id": ""},
    ],
)
def test_invalid_dispatch_version_round_attempt_or_types(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        dispatch(worker(), **change)


def test_discussion_role_and_round_require_matching_episode() -> None:
    with pytest.raises(ValueError, match="role and episode"):
        dispatch(worker(role=Role.FINAL))
    held = scope(episode_id=episode_id_of(CYCLE, "BTCUSDT"), symbol="BTCUSDT")
    with pytest.raises(ValueError, match="round and episode"):
        dispatch(worker(held_scope=held, role=Role.FINAL))
    with pytest.raises(ValueError, match="role and episode"):
        dispatch(worker(held_scope=held), round_no=1)


@pytest.mark.parametrize("field", ["role", "specialty", "parent_work_id", "scope"])
def test_changed_declaration_cannot_reuse_work_id(field: str) -> None:
    item = worker()
    changes: dict[str, object] = {
        "role": Role.FORECASTER,
        "specialty": "volume",
        "parent_work_id": "wrk1_" + "0" * 26,
        "scope": scope(context_generation=8),
    }
    offered = item.definition.model_copy(update={field: changes[field]})
    with pytest.raises(ValueError, match="work id"):
        WorkItemV1(v=1, work_id=item.work_id, definition=offered)


def test_changed_request_cannot_reuse_dispatch_id() -> None:
    original = dispatch(worker())
    changed = original.definition.model_copy(update={"model_id": "other-model"})
    with pytest.raises(ValueError, match="dispatch id"):
        DispatchBindingV2(v=2, request_id=original.request_id, definition=changed)


@pytest.mark.parametrize("pollution", ["fields", "fields_set", "extra", "private"])
def test_unchecked_model_envelopes_are_refused(pollution: str) -> None:
    offered = scope()
    if pollution == "fields":
        offered.__dict__["extra"] = "not a field"
    elif pollution == "fields_set":
        offered.__pydantic_fields_set__.remove("context_generation")
    elif pollution == "extra":
        object.__setattr__(offered, "__pydantic_extra__", {"extra": 1})
    else:
        object.__setattr__(offered, "__pydantic_private__", {"private": 1})
    with pytest.raises(ValueError, match="envelope"):
        worker(held_scope=offered)


def test_nested_unchecked_fields_are_revalidated_before_hashing() -> None:
    item = worker()
    bad_scope = item.definition.scope.model_copy(update={"context_generation": True})
    bad_definition = item.definition.model_copy(update={"scope": bad_scope})
    bad_item = item.model_copy(update={"definition": bad_definition})
    with pytest.raises(ValueError, match="field type"):
        work_id_of(bad_definition)
    with pytest.raises(ValidationError, match="field type"):
        graph(bad_item)
    with pytest.raises(ValidationError, match="field type"):
        dispatch(bad_item)


def test_exact_native_model_and_primitive_kinds_are_required() -> None:
    class ScopeSubclass(WorkScopeV1):
        pass

    class TextSubclass(str):
        __slots__ = ()

    offered = ScopeSubclass.model_validate(scope().model_dump(mode="python"))
    with pytest.raises(ValueError, match="kind"):
        worker(held_scope=offered)
    with pytest.raises(ValueError, match="field type"):
        scope(context_ref=TextSubclass("execution-home-a"))
    with pytest.raises(ValueError, match="kind"):
        WorkScopeV1.model_validate(offered)


def test_owned_snapshots_are_fresh_and_immutable() -> None:
    root = worker()
    child = worker(parent=root.work_id, specialty="volume")
    declaration = graph(root, child)
    original = dispatch(child)
    checked = validate_dispatch_binding(declaration, original)
    assert checked == original
    assert checked is not original
    assert checked.definition.work is not original.definition.work
    original.definition.work.definition.scope.__dict__["context_generation"] = 99
    assert checked.definition.work.definition.scope.context_generation == 7
    assert declaration.items[1].definition.scope.context_generation == 7
    with pytest.raises(ValidationError):
        checked.__setattr__("request_id", "req2_" + "0" * 26)


def test_no_vote_budget_authority_or_runtime_fields_can_be_smuggled() -> None:
    declared = graph(worker())
    for field in ("votes", "quorum", "ready", "authority", "max_parallel", "tools", "admitted"):
        fields: dict[str, object] = declared.model_dump(mode="python")
        fields[field] = 1
        with pytest.raises(ValidationError):
            WorkGraphV1.model_validate(fields)
    assert set(WorkGraphV1.model_fields) == {"v", "coordinator_work_id", "items"}
    assert set(DispatchBindingV2.model_fields) == {"v", "request_id", "definition"}


def test_independently_derived_golden_id_and_declaration_digest() -> None:
    item = worker()
    assert item.work_id == "wrk1_RABX8NX512RWR29Z7WDV6T7PXY"
    assert dispatch(item).request_id == "req2_TREAZN8SRB3A61XKBMA2W8TZSH"
    assert (
        request_id_of(CYCLE, Role.SCREENER, ProviderId.CLAUDE_CLI, 0)
        == "req_TE977CZJ043B231PRT70GNF9RP"
    )
    assert (
        work_graph_sha256(graph(item))
        == "ac9c87b47e63af4723356873a51f7f6264085a8d8a34aebe8b2f0bab9f6eb9fe"
    )
