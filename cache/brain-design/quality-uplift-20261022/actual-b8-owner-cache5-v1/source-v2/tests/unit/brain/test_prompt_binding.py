"""Synthetic private B8 prompt binding tests; no active cards, models or delivery."""

import hashlib
import traceback
from collections.abc import Callable
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.brain.pack_builders import ADVISOR, DECISION, FORECAST, call_request, evidence_pack
from trader.agent.brain import prompts
from trader.agent.brain.prompts import PreparedCallPlan, _capture_plan, prepare_call_plan
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import PreparedGroundedContext
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_ids import pack_ref_of
from trader_domain.brain_outputs import GroundingPolicy, SchemaMode
from trader_domain.brain_pack import EvidencePack, SelfReview, pack_bytes
from trader_domain.brain_wire import BrainCallRequest, LinkVerb, decode_frame
from trader_domain.canonical_json import canonical_bytes, loads_strict

CANARY = "PUBLIC_SYNTHETIC_B8_PRIVATE_CANARY_01a16039"
CARD = "SYNTHETIC role instructions only; no active role card or authority.\n" + CANARY
ROLE_CARD = ("synthetic-v1", CARD, hashlib.sha256(CARD.encode("utf-8")).hexdigest())
POLICY = GroundingPolicy(Decimal("0.01"))
PROVIDER = ProviderId.CLAUDE_CLI


def originals(schema: str = FORECAST) -> tuple[BrainCallRequest, EvidencePack]:
    pack = evidence_pack()
    request = call_request(pack, schema).model_copy(
        update={
            "system_text": CANARY,
            "user_text": "replaced template data",
            "deadline_utc_ns": 200,
        }
    )
    return request, pack


def plan_for(request: BrainCallRequest, pack: EvidencePack) -> PreparedCallPlan:
    return prepare_call_plan(
        PROVIDER,
        request,
        pack,
        mode=SchemaMode.NATIVE,
        symbol=None if request.output_schema_id == FORECAST else "BTCUSDT",
        policy=POLICY,
        role_card=ROLE_CARD,
    )


def refused(action: Callable[[], object], code: str) -> GroundingContractError:
    with pytest.raises(GroundingContractError) as caught:
        action()
    error = caught.value
    assert type(error) is GroundingContractError
    assert error.code == code
    assert error.args == ("grounding contract refused: " + code,)
    assert error.__context__ is error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    tb = error.__traceback__
    found = False
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == prompts.__file__:
            found = True
            assert frame.f_code.co_freevars == ()
            assert CANARY not in repr(frame.f_locals)
            for name in (
                "bound_provider",
                "request",
                "pack",
                "mode",
                "symbol",
                "policy",
                "role_card",
                "held_pack",
                "held_request",
                "tree",
                "context",
                "frame",
                "owner",
                "card_text",
                "error",
            ):
                assert name not in frame.f_locals or frame.f_locals[name] is None
        tb = tb.tb_next
    assert found
    return error


@pytest.mark.parametrize("schema", [FORECAST, ADVISOR, DECISION])
def test_original_context_receives_exact_embedded_fullpack_and_original_binding(
    schema: str,
) -> None:
    request, pack = originals(schema)
    owner = plan_for(request, pack)
    code, held = _capture_plan(owner)
    assert code == "UNAVAILABLE"
    assert held is not None
    outbound = decode_frame(held.frame, accept=frozenset({LinkVerb.CALL_REQUEST})).body
    assert type(outbound) is BrainCallRequest
    assert outbound.system_text == request.system_text + "\n" + CARD
    envelope = loads_strict(outbound.user_text.encode("utf-8"))
    assert type(envelope) is dict
    assert set(envelope) == {"evidence_pack"}
    assert canonical_bytes(envelope["evidence_pack"]) == pack_bytes(pack)
    assert outbound.pack_sha256 == pack.content_sha256() == held.binding.market_pack_sha256
    assert outbound.pack_ref == pack.pack_ref
    assert held.binding.full_pack_sha256 == hashlib.sha256(pack_bytes(pack)).hexdigest()
    assert (
        held.binding.core_text_pair_v1_sha256
        == hashlib.sha256(
            canonical_bytes(
                {
                    "system_text": outbound.system_text,
                    "user_text": outbound.user_text,
                }
            )
        ).hexdigest()
    )
    assert (
        held.binding.system_text_sha256 == hashlib.sha256(outbound.system_text.encode()).hexdigest()
    )
    assert held.binding.user_text_sha256 == hashlib.sha256(outbound.user_text.encode()).hexdigest()
    assert held.binding.request_frame_sha256 == hashlib.sha256(held.frame).hexdigest()
    assert held.binding.request_frame_sha256 != hashlib.sha256(held.frame[4:]).hexdigest()
    assert held.binding.card_version == ROLE_CARD[0]
    assert held.binding.card_sha256 == ROLE_CARD[2]
    assert held.binding.provider_id == PROVIDER.value
    assert repr(owner) == "PreparedCallPlan()"
    assert CANARY not in repr(owner)


def test_self_review_only_change_changes_fullpack_text_pair_frame_but_not_market_sha() -> None:
    request, pack = originals()
    review = SelfReview(
        invalid_outputs="INSUFFICIENT_DATA",
        late_answers="INSUFFICIENT_DATA",
        calibration="INSUFFICIENT_DATA",
        confident_misses="INSUFFICIENT_DATA",
        lessons="INSUFFICIENT_DATA",
    )
    reviewed = EvidencePack.seal(
        as_of_exch_ms=pack.as_of_exch_ms, symbols=pack.symbols, self_review=review
    )
    _, first = _capture_plan(plan_for(request, pack))
    _, second = _capture_plan(plan_for(request, reviewed))
    assert first is not None
    assert second is not None
    assert first.binding.market_pack_sha256 == second.binding.market_pack_sha256
    assert first.binding.full_pack_sha256 != second.binding.full_pack_sha256
    assert first.binding.core_text_pair_v1_sha256 != second.binding.core_text_pair_v1_sha256
    assert first.binding.user_text_sha256 != second.binding.user_text_sha256
    assert first.binding.system_text_sha256 == second.binding.system_text_sha256
    assert first.frame != second.frame
    assert first.binding.request_frame_sha256 != second.binding.request_frame_sha256


def test_caller_mutation_after_factory_cannot_change_captured_pack_request_or_policy() -> None:
    request, pack = originals()
    owner = plan_for(request, pack)
    _, before = _capture_plan(owner)
    assert before is not None
    object.__setattr__(request, "account_id", "acc_01JABCDEFGHJKMNPQRSTVWXYZ1")
    object.__setattr__(request, "user_text", "changed after capture")
    object.__setattr__(pack.symbols[0].mark, "mark", Decimal(1))
    _, after = _capture_plan(owner)
    assert after is not None
    assert after.frame is before.frame
    assert after.binding == before.binding


@pytest.mark.parametrize("field", ["pack_sha256", "pack_ref", "purpose"])
def test_bad_template_context_is_not_silently_repaired_by_rendering(field: str) -> None:
    request, pack = originals()
    changes: dict[str, object] = {
        "pack_sha256": "0" * 64,
        "pack_ref": "pk_0000000000000000",
        "purpose": "PROBE",
    }
    bad = request.model_copy(update={field: changes[field]})
    error = refused(lambda: plan_for(bad, pack), "INPUT")
    assert type(error) is GroundingContractError


@pytest.mark.parametrize(
    "card",
    [
        ("synthetic-v1", CARD, "0" * 64),
        ("", CARD, ROLE_CARD[2]),
        ("synthetic-v1", "", ROLE_CARD[2]),
        ("synthetic-v1", CARD),
        ["synthetic-v1", CARD, ROLE_CARD[2]],
    ],
)
def test_card_version_text_hash_and_exact_native_shape_are_required(card: object) -> None:
    request, pack = originals()
    refused(
        lambda: prepare_call_plan(
            PROVIDER,
            request,
            pack,
            mode=SchemaMode.NATIVE,
            symbol=None,
            policy=POLICY,
            role_card=cast("tuple[str, str, str]", card),
        ),
        "INPUT",
    )


def test_foreign_card_subclass_is_rejected_before_offered_len_or_hash() -> None:
    request, pack = originals()
    called: list[str] = []

    class ForeignTuple(tuple[str, ...]):
        __slots__ = ()

        def __len__(self) -> int:
            called.append("len")
            raise AssertionError("must reject the native shape first")

    offered = ForeignTuple(ROLE_CARD)
    refused(
        lambda: prepare_call_plan(
            PROVIDER,
            request,
            pack,
            mode=SchemaMode.NATIVE,
            symbol=None,
            policy=POLICY,
            role_card=cast("tuple[str, str, str]", offered),
        ),
        "INPUT",
    )
    assert called == []


@pytest.mark.parametrize("field", ["request", "pack", "provider", "policy", "mode"])
def test_exact_original_types_are_required(field: str) -> None:
    request, pack = originals()
    values: dict[str, object] = {
        "request": request,
        "pack": pack,
        "provider": PROVIDER,
        "policy": POLICY,
        "mode": SchemaMode.NATIVE,
    }
    values[field] = object()
    refused(
        lambda: prepare_call_plan(
            cast("ProviderId", values["provider"]),
            cast("BrainCallRequest", values["request"]),
            cast("EvidencePack", values["pack"]),
            mode=cast("SchemaMode", values["mode"]),
            symbol=None,
            policy=cast("GroundingPolicy", values["policy"]),
            role_card=ROLE_CARD,
        ),
        "INPUT",
    )


def test_request_caps_and_nonforecast_explicit_symbol_use_original_contracts() -> None:
    request, pack = originals(DECISION)
    refused(
        lambda: prepare_call_plan(
            PROVIDER,
            request,
            pack,
            mode=SchemaMode.NATIVE,
            symbol=None,
            policy=POLICY,
            role_card=ROLE_CARD,
        ),
        "CONTEXT",
    )
    oversized = "x" * (32 * 1024)
    refused(
        lambda: prepare_call_plan(
            PROVIDER,
            request,
            pack,
            mode=SchemaMode.NATIVE,
            symbol="BTCUSDT",
            policy=POLICY,
            role_card=("synthetic-v1", oversized, hashlib.sha256(oversized.encode()).hexdigest()),
        ),
        "INPUT",
    )


def test_unexpected_original_context_fault_does_not_escape_private_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = originals()

    def fail(*_args: object, **_kwargs: object) -> PreparedGroundedContext:
        raise RuntimeError(CANARY)

    monkeypatch.setattr(prompts, "prepare_grounded_context", fail)
    refused(lambda: plan_for(request, pack), "UNAVAILABLE")


def test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = originals()
    wrong_sha = "0" * 64
    assert wrong_sha != pack.content_sha256()
    tree = request.model_dump(mode="python", warnings="error")
    tree["pack_sha256"] = wrong_sha
    tree["pack_ref"] = pack_ref_of(wrong_sha)
    bad = BrainCallRequest.model_validate(tree, strict=True)
    assert type(bad) is BrainCallRequest
    assert bad.pack_sha256 == wrong_sha
    assert bad.pack_ref == pack_ref_of(wrong_sha)
    assert bad.pack_ref != pack.pack_ref
    rendered: list[EvidencePack] = []

    def forbidden_render(value: EvidencePack) -> bytes:
        rendered.append(value)
        raise AssertionError("a refused context must not reach the core renderer")

    monkeypatch.setattr(prompts, "pack_bytes", forbidden_render)
    refused(lambda: plan_for(bad, pack), "CONTEXT")
    assert rendered == []
