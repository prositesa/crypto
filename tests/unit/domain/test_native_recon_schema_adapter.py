"""Closed Recon DATA schema reuse, never native Source or admission authority."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from dataclasses import fields, replace
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import ConfigDict, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo

from trader_domain import exec_publication as publication
from trader_domain.recon_model import ReadSet, ReconLocalState, ReconPolicy, compare
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType


def _data() -> publication.ReconPublicationData:
    local = ReconLocalState(book=RiskBook.LIVE, venue_id=VenueId.BINANCE)
    read = ReadSet(
        book=local.book,
        venue_id=local.venue_id,
        boot_id="DECLARED_SCHEMA_DATA_ONLY",
        started_mono_ns=1,
        observed_mono_ns=2,
        as_of_utc_ns=3,
        full=False,
        segments=(),
        sbox_sent_cids=frozenset(),
    )
    policy = ReconPolicy()
    ledger = ReservationLedger(local.book)
    return publication.ReconPublicationData(
        "a" * 64, local, read, policy, compare(local, read, policy), (), (), ledger, ledger, ()
    )


@contextmanager
def _constructor_calls() -> Iterator[list[int]]:
    original_code = TypeAdapter.__init__.__code__
    calls: list[int] = []

    def entered(code: CodeType, offset: int) -> None:
        assert code is original_code
        calls.append(offset)

    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "fixed-recon-schema-construction")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, original_code, sys.monitoring.events.PY_START)
        yield calls
    finally:
        sys.monitoring.set_local_events(tool, original_code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)


def test_fixed_recon_codec_does_not_rebuild_schema_for_same_declaration() -> None:
    data = _data()
    original = TypeAdapter(publication.ReconPublicationData).dump_json(data, warnings="error")
    with _constructor_calls() as calls:
        for _ in range(5):
            assert publication._recon_bytes(data) == original
    assert calls == [], f"RECON_SCHEMA_CONSTRUCTIONS={len(calls)}"


def test_prepared_copy_keeps_original_strict_roundtrip_without_schema_construction() -> None:
    data = _data()
    writer = object()  # L0 DATA ownership only, never an actual native Writer.
    prepared = publication._issue_prepared_recon(writer, data)
    expected = TypeAdapter(publication.ReconPublicationData).dump_json(data, warnings="error")
    with _constructor_calls() as calls:
        for _ in range(3):
            copied = prepared.data
            assert copied == data
            assert copied is not data
            assert publication._recon_bytes(copied) == expected
    assert calls == []


def test_each_value_is_encoded_and_existing_preparation_guards_still_refuse() -> None:
    data = _data()
    other = replace(data, financial_before="b" * 64)
    assert publication._recon_bytes(data) != publication._recon_bytes(other)
    writer = object()
    prepared = publication._issue_prepared_recon(writer, data)
    with pytest.raises(ValueError, match="owner or DATA changed"):
        prepared.check(object())
    with pytest.raises(ValueError, match="issuer refused"):
        publication.PreparedReconPublication(writer, data, seal=object())
    object.__setattr__(data, "financial_before", "c" * 64)
    try:
        with pytest.raises(ValueError, match="owner or DATA changed"):
            prepared.check(writer)
    finally:
        object.__setattr__(data, "financial_before", "a" * 64)
    prepared.check(writer)
    with pytest.raises(TypeError, match="exact closed"):
        # Actual strict type refusal.
        publication._recon_bytes(object())  # type: ignore[arg-type]


def test_cached_validation_matches_original_fresh_refusals() -> None:
    data = _data()
    original = TypeAdapter(publication.ReconPublicationData)
    raw = original.dump_json(data, warnings="error")
    for hostile in (
        raw.replace(b'"financial_before":"' + b"a" * 64 + b'"', b'"financial_before":7'),
        raw.replace(b'"observed_mono_ns":2', b'"observed_mono_ns":true'),
        raw[:-1] + b',"unknown":true}',
    ):
        assert hostile != raw
        with pytest.raises(ValidationError) as fresh:
            original.validate_json(hostile, strict=True)
        with pytest.raises(type(fresh.value)) as cached:
            publication._recon_schema_adapter().validate_json(hostile, strict=True)
        assert str(cached.value) == str(fresh.value)


def test_dependent_model_rebuild_uses_fresh_compiler_without_registration() -> None:
    model = VenueScope
    names = (
        "__pydantic_core_schema__",
        "__pydantic_validator__",
        "__pydantic_serializer__",
        "__pydantic_fields__",
        "__pydantic_complete__",
    )
    before = {name: vars(model)[name] for name in names}
    data = _data()
    try:
        model.model_rebuild(force=True)
        assert model.__pydantic_validator__ is not before["__pydantic_validator__"]
        for _ in range(2):
            adapter = publication._recon_schema_adapter()
            assert adapter is not publication._RECON_SCHEMA_ADAPTER
            assert adapter.dump_json(data, warnings="error") == TypeAdapter(
                publication.ReconPublicationData
            ).dump_json(data, warnings="error")
    finally:
        for name, value in before.items():
            setattr(model, name, value)
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER


def test_new_model_schema_hook_refuses_even_when_compiled_model_refs_are_unchanged() -> None:
    model = VenueScope
    name = "__get_pydantic_core_schema__"
    absent = object()
    previous = vars(model).get(name, absent)
    compiled = (
        model.__pydantic_core_schema__,
        model.__pydantic_validator__,
        model.__pydantic_serializer__,
    )

    def refuse(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("DECLARED_RECON_SCHEMA_HOOK_REFUSED")

    try:
        for static in (False, True):
            setattr(model, name, staticmethod(refuse) if static else classmethod(refuse))
            assert all(
                current is original
                for current, original in zip(
                    (
                        model.__pydantic_core_schema__,
                        model.__pydantic_validator__,
                        model.__pydantic_serializer__,
                    ),
                    compiled,
                    strict=True,
                )
            )
            with pytest.raises(RuntimeError, match="DECLARED_RECON_SCHEMA_HOOK_REFUSED"):
                TypeAdapter(publication.ReconPublicationData)
            with pytest.raises(RuntimeError, match="DECLARED_RECON_SCHEMA_HOOK_REFUSED"):
                publication._recon_schema_adapter()
    finally:
        if previous is absent:
            delattr(model, name)
        else:
            setattr(model, name, previous)
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER


def test_dataclass_declaration_changes_use_fresh_compiler_and_restore() -> None:
    kind = publication.ReconPublicationData
    field = fields(kind)[0]
    old_default = field.default
    configuration = cast("dict[str, object]", kind.__pydantic_config__)
    old_configuration = dict(configuration)
    old_annotations = dict(kind.__annotations__)
    old_post_init = kind.__post_init__
    data = _data()
    try:
        field.default = "d" * 64
        assert publication._recon_schema_adapter() is not publication._RECON_SCHEMA_ADAPTER
        field.default = old_default
        configuration["title"] = "changed declaration"
        assert publication._recon_schema_adapter() is not publication._RECON_SCHEMA_ADAPTER
        configuration.clear()
        configuration.update(old_configuration)
        kind.__annotations__["financial_before"] = int
        assert publication._recon_schema_adapter() is not publication._RECON_SCHEMA_ADAPTER
        kind.__annotations__.clear()
        kind.__annotations__.update(old_annotations)

        def refuse_post_init(_self: object) -> None:
            raise ValueError("DECLARED_RECON_POST_INIT_REFUSED")

        kind.__post_init__ = refuse_post_init  # type: ignore[method-assign,assignment]
        raw = TypeAdapter(kind).dump_json(data, warnings="error")
        with pytest.raises(ValueError, match="DECLARED_RECON_POST_INIT_REFUSED"):
            publication._recon_schema_adapter().validate_json(raw, strict=True)
    finally:
        field.default = old_default
        configuration.clear()
        configuration.update(old_configuration)
        kind.__annotations__.clear()
        kind.__annotations__.update(old_annotations)
        kind.__post_init__ = old_post_init  # type: ignore[method-assign]
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER


def test_unknown_declaration_never_becomes_a_cached_entry() -> None:
    kind = publication.ReconPublicationData
    configuration = cast("dict[str, object]", kind.__pydantic_config__)
    old = dict(configuration)
    try:
        configuration["json_schema_extra"] = {"unknown_metadata": object()}
        first = publication._recon_schema_adapter()
        second = publication._recon_schema_adapter()
        assert first is not publication._RECON_SCHEMA_ADAPTER
        assert second is not publication._RECON_SCHEMA_ADAPTER
        assert first is not second
    finally:
        configuration.clear()
        configuration.update(old)
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER


def test_mutated_cached_adapter_is_not_used_for_values() -> None:
    adapter = publication._RECON_SCHEMA_ADAPTER
    original = adapter.serializer

    class ForbiddenSerializer:
        def to_json(self, *_args: object, **_kwargs: object) -> bytes:
            raise AssertionError("tampered cached serializer executed")

    # Deliberate metadata tamper.
    adapter.serializer = ForbiddenSerializer()  # type: ignore[assignment]
    try:
        data = _data()
        assert publication._recon_bytes(data) == TypeAdapter(
            publication.ReconPublicationData
        ).dump_json(data, warnings="error")
    finally:
        adapter.serializer = original
    assert publication._recon_schema_adapter() is adapter


def test_changed_factory_uses_original_fresh_constructor_path() -> None:
    original = TypeAdapter.__init__
    calls: list[int] = []

    def counted(
        self: TypeAdapter[publication.ReconPublicationData],
        schema: object,
        *,
        config: ConfigDict | None = None,
        _parent_depth: int = 2,
        module: str | None = None,
    ) -> None:
        calls.append(1)
        original(self, schema, config=config, _parent_depth=_parent_depth, module=module)

    # Deliberate class metadata change, delegated original constructor.
    TypeAdapter.__init__ = counted  # type: ignore[method-assign,assignment]
    try:
        data = _data()
        publication._recon_bytes(data)
        publication._recon_bytes(data)
        assert calls == [1, 1]
    finally:
        TypeAdapter.__init__ = original  # type: ignore[method-assign]
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER


def test_metadata_layout_drift_after_last_declaration_forces_fresh_compilation() -> None:
    original_code = publication._recon_schema_class_definition.__code__
    name = "_recon_schema_test_late_layout"
    assert name not in vars(FieldInfo)
    returns = 0
    mutated = False

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal returns, mutated
        assert code is original_code
        returns += 1
        if returns == len(publication._RECON_SCHEMA_DEPENDENCIES):
            # Actual original declarations have all been checked. Drift must
            # still be detected before returning the stored compiled adapter.
            setattr(FieldInfo, name, object())
            mutated = True

    tool = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    sys.monitoring.use_tool_id(tool, "recon-late-declaration-layout-drift")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, original_code, sys.monitoring.events.PY_RETURN)
        adapter = publication._recon_schema_adapter()
        assert mutated
        assert returns == len(publication._RECON_SCHEMA_DEPENDENCIES)
        assert adapter is not publication._RECON_SCHEMA_ADAPTER
        assert publication._recon_schema_adapter() is not publication._RECON_SCHEMA_ADAPTER
    finally:
        sys.monitoring.set_local_events(tool, original_code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        if mutated:
            delattr(FieldInfo, name)
    assert publication._recon_schema_adapter() is publication._RECON_SCHEMA_ADAPTER
