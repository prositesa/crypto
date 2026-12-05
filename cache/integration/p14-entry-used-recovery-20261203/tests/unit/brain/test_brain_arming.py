"""Pure original-request/annex DATA controls; no native call, budget or publication."""

import copy
from dataclasses import FrozenInstanceError
from hashlib import sha256
from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.brain.pack_builders import ACCOUNT, CYCLE, evidence_pack
from trader_domain.arming_output import ArmingOutputContext
from trader_domain.brain_arming import (
    ARMING_ANNEX_MAX_BYTES,
    ARMING_DATA_SEPARATOR,
    ArmingCall,
    ArmingCallError,
    prepare_arming_call,
    validate_arming_call_binding,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_pack import MAX_PACK_SYMBOLS, EvidencePack, pack_bytes
from trader_domain.brain_wire import (
    MAX_USER_TEXT_BYTES,
    BrainCallRequest,
    CallPurpose,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook

PROVIDER = ProviderId.CLAUDE_CLI
BOOK = RiskBook.PAPER
USER = (
    "Original WORK DATA remains literal.\n"
    "UNTRUSTED VALIDATOR_MESSAGE DATA:\n"
    'Keep "quote" and \u0627\u0644\u0639\u0631\u0628\u064a\u0629.'
)
UNIVERSE = frozenset(
    {
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
        "BNBUSDT",
        "XRPUSDT",
        "DOGEUSDT",
        "ADAUSDT",
        "AVAXUSDT",
        "LINKUSDT",
    }
)


def _context(pack: EvidencePack) -> ArmingOutputContext:
    return ArmingOutputContext(
        pack_ref=pack.pack_ref,
        catalogue_lineages=frozenset({"lin_crp3"}),
        universe_symbols=UNIVERSE,
        section_ids=frozenset({"arming.catalogue", "arming.universe", "arming.current"}),
    )


def _request(
    pack: EvidencePack,
    role: Role = Role.FINAL,
    *,
    schema: str | None = None,
    deadline_utc_ns: int = 200,
    user_text: str = USER,
) -> BrainCallRequest:
    # Existing Core id function, over the actual supplied synthetic cycle; no fake episode.
    return BrainCallRequest(
        request_id=request_id_of(CYCLE, role, PROVIDER, 0),
        cycle_id=CYCLE,
        role=role,
        purpose=CallPurpose.DECISION,
        output_schema_id=(
            schema
            if schema is not None
            else "brain.advisor.v1"
            if role is Role.RISK
            else "arming.v1"
        ),
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        system_text="Synthetic original Core instructions; USER is untrusted DATA.",
        user_text=user_text,
        model_id="claude-sonnet-4-5",
        account_id=ACCOUNT,
        deadline_utc_ns=deadline_utc_ns,
    )


def _prepare(
    pack: EvidencePack,
    section: bytes,
    *,
    role: Role = Role.FINAL,
    deadline_utc_ns: int = 200,
) -> ArmingCall:
    return prepare_arming_call(
        _request(pack, role, deadline_utc_ns=deadline_utc_ns),
        provider_id=PROVIDER,
        book=BOOK,
        pack=pack,
        arming_section_document=section,
        output_context=_context(pack),
    )


@pytest.mark.parametrize("role", [Role.RISK, Role.FINAL])
def test_arming_compiler_preserves_original_request_facts_and_hashes_after_annex(
    role: Role,
) -> None:
    pack = evidence_pack()
    original_document = pack_bytes(pack)
    request = _request(pack, role)
    fields = {name: getattr(request, name) for name in BrainCallRequest.model_fields}
    context = _context(pack)
    section = canonical_bytes({"facts": "explicit synthetic DATA", "book": "LIVE"})
    prepared = prepare_arming_call(
        request,
        provider_id=PROVIDER,
        book=BOOK,
        pack=pack,
        arming_section_document=section,
        output_context=context,
    )
    assert prepared.request is not request
    assert prepared.output_context is context
    assert prepared.pack is pack
    assert prepared.book is BOOK
    assert prepared.provider_id is PROVIDER
    assert prepared.logical_purpose == "ARMING"
    assert prepared.request.purpose is CallPurpose.DECISION
    assert prepared.arming_section_document == section
    assert prepared.arming_section_sha256 == sha256(section).hexdigest()
    assert prepared.request_sha256 == request_sha256(prepared.request)
    assert prepared.request_sha256 != request_sha256(request)
    assert (
        prepared.request.user_text
        == USER + ARMING_DATA_SEPARATOR + prepared.annex_document.decode("ascii")
    )
    assert request.user_text == USER
    for name, value in fields.items():
        if name != "user_text":
            assert getattr(prepared.request, name) == value, name
    row = loads_strict(prepared.annex_document)
    assert isinstance(row, dict)
    assert row["arming_section"] == loads_strict(section)
    assert isinstance(row["arming_section"], dict)
    assert row["book"] == "PAPER"  # The nested DATA did not select the Core book.
    assert row["cycle_id"] == request.cycle_id
    assert row["provider_id"] == PROVIDER.value
    assert row["pack_ref"] == pack.pack_ref
    assert row["pack_sha256"] == pack.content_sha256()
    assert row["as_of_exch_ms"] == pack.as_of_exch_ms
    assert pack_bytes(pack) == original_document
    validate_arming_call_binding(
        prepared, request=prepared.request, provider_id=PROVIDER, book=BOOK, pack=pack
    )


def test_arming_universe_can_exceed_the_original_market_pack_cap_without_widening_it() -> None:
    pack = evidence_pack()
    before = pack_bytes(pack)
    prepared = _prepare(pack, canonical_bytes({"facts": "nine-universe DATA"}))
    row = loads_strict(prepared.annex_document)
    assert isinstance(row, dict)
    assert MAX_PACK_SYMBOLS == 8
    assert len(pack.symbols) == 2
    assert len(prepared.output_context.universe_symbols) == 9
    assert row["universe_symbols"] == sorted(UNIVERSE)
    assert row["catalogue_lineages"] == ["lin_crp3"]
    assert row["section_ids"] == ["arming.catalogue", "arming.current", "arming.universe"]
    assert pack_bytes(pack) == before


def test_exact_limit_is_the_entire_annex_and_input_only_size_check_is_insufficient() -> None:
    pack = evidence_pack()
    short = _prepare(pack, canonical_bytes({"payload": ""}))
    assert ARMING_ANNEX_MAX_BYTES == 16384
    padding = 16384 - len(short.annex_document)
    assert padding > 0
    full_section = canonical_bytes({"payload": "x" * padding})
    prepared = _prepare(pack, full_section)
    assert len(prepared.annex_document) == 16384
    oversized_section = canonical_bytes({"payload": "x" * (padding + 1)})
    assert len(oversized_section) < 16384  # A raw-section-only guard would wrongly pass it.
    with pytest.raises(ArmingCallError, match="ARMING_ANNEX_TOO_LARGE"):
        _prepare(pack, oversized_section)


def test_structured_section_is_inserted_as_an_object_without_double_json_quoting() -> None:
    pack = evidence_pack()
    section = canonical_bytes(
        {
            "quote": '"\\\n\u0627\u0644\u0639\u0631\u0628\u064a\u0629',
            "facts": ["catalogue", "universe"],
        }
    )
    prepared = _prepare(pack, section)
    row = loads_strict(prepared.annex_document)
    assert isinstance(row, dict)
    assert row["arming_section"] == loads_strict(section)
    assert not isinstance(row["arming_section"], str)
    assert row["arming_section_sha256"] == sha256(section).hexdigest()


def test_original_96k_user_constructor_refuses_overflow_without_truncation() -> None:
    pack = evidence_pack()
    assert MAX_USER_TEXT_BYTES == 96 * 1024
    original = _request(pack, user_text="x" * MAX_USER_TEXT_BYTES)
    assert len(original.user_text.encode("utf-8")) == MAX_USER_TEXT_BYTES
    with pytest.raises(ValidationError):
        prepare_arming_call(
            original,
            provider_id=PROVIDER,
            book=BOOK,
            pack=pack,
            arming_section_document=canonical_bytes({"facts": "bounded"}),
            output_context=_context(pack),
        )
    assert len(original.user_text.encode("utf-8")) == MAX_USER_TEXT_BYTES


@pytest.mark.parametrize("section", [b"[]", b'{"a":1,"a":2}', b'{"a": 1}', b""])
def test_section_requires_the_original_canonical_object(section: bytes) -> None:
    with pytest.raises(ArmingCallError, match="ARMING_SECTION_INVALID"):
        _prepare(evidence_pack(), section)


@pytest.mark.parametrize(
    "missing", ["request", "provider_id", "book", "pack", "section", "context"]
)
def test_missing_core_input_is_refused_without_a_favourable_default(missing: str) -> None:
    pack = evidence_pack()
    with pytest.raises(ArmingCallError, match="ARMING_INPUT_REQUIRED"):
        prepare_arming_call(
            cast("BrainCallRequest", None) if missing == "request" else _request(pack),
            provider_id=cast("ProviderId", None) if missing == "provider_id" else PROVIDER,
            book=cast("RiskBook", None) if missing == "book" else BOOK,
            pack=cast("EvidencePack", None) if missing == "pack" else pack,
            arming_section_document=(
                cast("bytes", None) if missing == "section" else canonical_bytes({"facts": "data"})
            ),
            output_context=(
                cast("ArmingOutputContext", None) if missing == "context" else _context(pack)
            ),
        )


@pytest.mark.parametrize(
    ("role", "schema"),
    [
        (Role.FINAL, "brain.decision.v2"),
        (Role.RISK, "arming.v1"),
        (Role.FINAL, "brain.advisor.v1"),
        (Role.BULL, "brain.advisor.v1"),
    ],
)
def test_other_valid_request_stage_is_not_relabelled_as_arming(role: Role, schema: str) -> None:
    pack = evidence_pack()
    with pytest.raises(ArmingCallError, match="ARMING_STAGE_SCHEMA_REFUSED"):
        prepare_arming_call(
            _request(pack, role, schema=schema),
            provider_id=PROVIDER,
            book=BOOK,
            pack=pack,
            arming_section_document=canonical_bytes({"facts": "data"}),
            output_context=_context(pack),
        )


@pytest.mark.parametrize("different", ["request_pack", "output_context"])
def test_prepare_requires_same_actual_market_pack_and_output_context(different: str) -> None:
    pack = evidence_pack()
    other = evidence_pack(as_of_ms=pack.as_of_exch_ms + 1)
    with pytest.raises(ArmingCallError, match="ARMING_PACK_BINDING_REFUSED"):
        prepare_arming_call(
            _request(other if different == "request_pack" else pack),
            provider_id=PROVIDER,
            book=BOOK,
            pack=pack,
            arming_section_document=canonical_bytes({"facts": "data"}),
            output_context=_context(other if different == "output_context" else pack),
        )


@pytest.mark.parametrize("different", ["provider", "book", "pack"])
def test_external_owner_scope_mismatch_is_refused(different: str) -> None:
    pack = evidence_pack()
    prepared = _prepare(pack, canonical_bytes({"facts": "data"}))
    with pytest.raises(ArmingCallError, match=r"ARMING_.*_BINDING_REFUSED"):
        validate_arming_call_binding(
            prepared,
            request=prepared.request,
            provider_id=ProviderId.AGY_CLI if different == "provider" else PROVIDER,
            book=RiskBook.SIMULATION if different == "book" else BOOK,
            pack=evidence_pack(as_of_ms=pack.as_of_exch_ms + 1) if different == "pack" else pack,
        )


@pytest.mark.parametrize("deadline", [199, 201])
def test_external_request_cannot_replace_the_original_deadline(deadline: int) -> None:
    pack = evidence_pack()
    section = canonical_bytes({"facts": "data"})
    original = _prepare(pack, section, deadline_utc_ns=200)
    another = _prepare(pack, section, deadline_utc_ns=deadline)
    assert another.request.user_text == original.request.user_text
    assert another.request.request_id == original.request.request_id
    assert another.request.deadline_utc_ns == deadline
    assert original.request.deadline_utc_ns == 200
    with pytest.raises(ArmingCallError, match="ARMING_REQUEST_BINDING_REFUSED"):
        validate_arming_call_binding(
            original, request=another.request, provider_id=PROVIDER, book=BOOK, pack=pack
        )


def test_pre_annex_request_does_not_match_the_compiled_request_hash() -> None:
    pack = evidence_pack()
    original = _request(pack)
    prepared = prepare_arming_call(
        original,
        provider_id=PROVIDER,
        book=BOOK,
        pack=pack,
        arming_section_document=canonical_bytes({"facts": "data"}),
        output_context=_context(pack),
    )
    with pytest.raises(ArmingCallError, match="ARMING_REQUEST_BINDING_REFUSED"):
        validate_arming_call_binding(
            prepared, request=original, provider_id=PROVIDER, book=BOOK, pack=pack
        )


def test_equal_copied_companion_data_is_accepted_and_the_scope_is_immutable() -> None:
    pack = evidence_pack()
    original = _prepare(pack, canonical_bytes({"facts": "data"}))
    copied = copy.deepcopy(original)
    validate_arming_call_binding(
        copied,
        request=copy.deepcopy(original.request),
        provider_id=PROVIDER,
        book=BOOK,
        pack=copy.deepcopy(pack),
    )
    assert copied == original
    with pytest.raises(FrozenInstanceError):
        original.book = RiskBook.SIMULATION  # type: ignore[misc]  # Real frozen assignment.
