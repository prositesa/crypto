"""Only new supplied-context owner tests; synthetic data and in-memory fake calls."""

import ast
import hashlib
import inspect
import traceback
import warnings
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.brain.pack_builders import (
    ADVISOR,
    DECISION,
    FORECAST,
    call_request,
    changed,
    evidence_pack,
    no_trade_answer,
    text,
    valid_answer,
)
from tests.unit.brain.provider_dispatch_fixture import dispatch_role_once
from trader_domain import brain_context as context
from trader_domain import brain_grounding as grounding
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import (
    GroundedContextView,
    PreparedGroundedContext,
    prepare_grounded_context,
)
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_outputs import (
    DEFAULT_GROUNDING,
    Abstain,
    DecisionAction,
    DecisionV1,
    GroundingPolicy,
    Parsed,
    SchemaMode,
)
from trader_domain.brain_outputs import _checked_call as real_checked_call
from trader_domain.brain_pack import EvidencePack, SelfReview, pack_bytes
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
    ProviderStatusReport,
)
from trader_domain.canonical_json import canonical_bytes

PROVIDER = ProviderId.CLAUDE_CLI
NOW, DEADLINE = 100, 200
OTHER_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
CANARY = "PUBLIC_SYNTHETIC_PRECALL_CONTEXT_CANARY_01a16039"


def original(schema: str = FORECAST) -> tuple[BrainCallRequest, EvidencePack]:
    pack = evidence_pack()
    request = call_request(pack, schema).model_copy(
        update={
            "deadline_utc_ns": DEADLINE,
            "system_text": CANARY,
            "user_text": CANARY + "\n\u0627\u0644\u0639\u0631\u0628\u064a\u0629",
        }
    )
    return request, pack


def result_for(request: BrainCallRequest, raw: str) -> BrainCallResult:
    return BrainCallResult(
        request_id=request.request_id,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=PROVIDER,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=None,
        cli_version="1.0.0",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        started_utc_ns=NOW,
        received_utc_ns=NOW + 1,
        latency_ms=1,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )


def prepare(
    request: BrainCallRequest,
    pack: EvidencePack,
    *,
    mode: SchemaMode = SchemaMode.NATIVE,
    symbol: str | None = None,
    policy: GroundingPolicy = DEFAULT_GROUNDING,
) -> PreparedGroundedContext:
    return prepare_grounded_context(
        PROVIDER, request, pack, mode=mode, symbol=symbol, policy=policy
    )


def private_refusal(
    action: Callable[[], object], code: str, *private: object
) -> GroundingContractError:
    with pytest.raises(GroundingContractError) as caught:
        action()
    error = caught.value
    assert error.code == code
    assert str(error) == "grounding contract refused: " + code
    assert error.args == ("grounding contract refused: " + code,)
    assert error.__context__ is None
    assert error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    found = False
    tb = error.__traceback__
    forbidden = {
        "self",
        "owner",
        "bound_provider",
        "request",
        "pack",
        "result",
        "mode",
        "symbol",
        "policy",
        "checker",
        "method",
        "held_request",
        "held_pack",
        "tree",
        "held_policy",
        "error",
    }
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == context.__file__:
            found = True
            assert frame.f_code.co_freevars == ()
            local = frame.f_locals
            assert all(key not in local or local[key] is None for key in forbidden)
            assert CANARY not in repr(local)
            assert all(value is not item for value in local.values() for item in private)
        tb = tb.tb_next
    assert found
    return error


@pytest.mark.parametrize("schema", [FORECAST, ADVISOR, DECISION])
@pytest.mark.parametrize("mode", [SchemaMode.NATIVE, SchemaMode.EXTRACT])
def test_real_context_seam_and_existing_grounding(schema: str, mode: SchemaMode) -> None:
    request, pack = original(schema)
    owner = prepare(request, pack, mode=mode, symbol=None if schema == FORECAST else "BTCUSDT")
    answer = owner.validate_result(result_for(request, text(valid_answer(pack, schema))))
    assert type(answer) is Parsed
    assert answer.schema_id.value == schema
    assert owner.inspection().mode == mode.value
    assert owner.inspection().symbol == (None if schema == FORECAST else "BTCUSDT")


def test_true_precall_owner_survives_caller_and_transport_mutation() -> None:
    request, pack = original()
    good_result = result_for(request, text(valid_answer(pack, FORECAST)))
    owner = prepare(request, pack)
    before = owner.inspection()
    outbound = owner.outbound_request()
    requests = {PROVIDER: outbound}

    class Fake:
        calls = 0

        def status(self) -> ProviderStatusReport:
            raise AssertionError("no status/account/model call")

        def call(self, supplied: BrainCallRequest) -> BrainCallResult:
            self.calls += 1
            assert supplied is not request
            assert supplied is not outbound
            object.__setattr__(request, "account_id", OTHER_ACCOUNT)
            object.__setattr__(request, "deadline_utc_ns", 1)
            object.__setattr__(request, "user_text", "changed caller text")
            object.__setattr__(pack.symbols[0].mark, "mark", Decimal(1))
            object.__setattr__(outbound, "account_id", OTHER_ACCOUNT)
            object.__setattr__(supplied, "system_text", "changed delivered copy")
            requests.clear()
            return good_result

    fake = Fake()
    result = dispatch_role_once(
        Role.FORECASTER,
        RoleRouting(),
        {PROVIDER: SeatState(ready=True)},
        {PROVIDER: fake},
        requests,
        now_utc_ns=NOW,
    )
    assert result is not None
    assert fake.calls == 1
    assert type(owner.validate_result(result)) is Parsed
    assert owner.inspection() == before
    assert owner.outbound_request().account_id == good_result.account_id
    assert owner.outbound_request().deadline_utc_ns == DEADLINE


def test_every_outbound_and_inspection_is_a_fresh_detached_value() -> None:
    request, pack = original()
    owner = prepare(request, pack)
    first, second = owner.outbound_request(), owner.outbound_request()
    assert first is not second
    assert first is not request
    assert second is not request
    assert first == second == request
    object.__setattr__(first, "account_id", OTHER_ACCOUNT)
    assert second.account_id == request.account_id == owner.outbound_request().account_id
    a, b = owner.inspection(), owner.inspection()
    assert a is not b
    assert a == b
    with pytest.raises(FrozenInstanceError):
        a.provider_id = "changed"  # type: ignore[misc]  # Exercise frozen assignment refusal.
    object.__setattr__(a, "market_pack_sha256", "0" * 64)
    assert owner.inspection() == b
    assert all(type(getattr(b, f.name)) in (str, int, type(None)) for f in fields(b))
    assert repr(owner) == "PreparedGroundedContext()"
    assert repr(b) == "GroundedContextView()"
    assert CANARY not in repr(owner) + repr(b) + repr(vars(GroundedContextView))


def review_pack(pack: EvidencePack) -> EvidencePack:
    return EvidencePack.seal(
        as_of_exch_ms=pack.as_of_exch_ms,
        symbols=pack.symbols,
        self_review=SelfReview(
            invalid_outputs="INSUFFICIENT_DATA",
            late_answers="INSUFFICIENT_DATA",
            calibration="INSUFFICIENT_DATA",
            confident_misses="INSUFFICIENT_DATA",
            lessons="INSUFFICIENT_DATA",
        ),
    )


def test_fullpack_hash_does_not_collapse_selfreview_into_market_hash() -> None:
    request, pack = original()
    other = review_pack(pack)
    first, second = prepare(request, pack).inspection(), prepare(request, other).inspection()
    assert first.market_pack_sha256 == second.market_pack_sha256 == pack.content_sha256()
    assert first.pack_ref == second.pack_ref == pack.pack_ref
    assert first.full_pack_canonical_sha256 != second.full_pack_canonical_sha256
    assert first.full_pack_canonical_sha256 == hashlib.sha256(pack_bytes(pack)).hexdigest()
    assert second.full_pack_canonical_sha256 == hashlib.sha256(pack_bytes(other)).hexdigest()
    assert pack_bytes(other) == canonical_bytes(other.model_dump(mode="python", warnings="error"))
    # Supplied user_text encodes neither pack; this primitive makes no delivery claim.
    assert prepare(request, pack).outbound_request().user_text == request.user_text


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize(
    "suffix", ["\n", "\r\n", "\u00e9", "e\u0301", "\u0627\u0644\u0639\u0631\u0628\u064a\u0629"]
)
def test_exact_utf8_text_hashes_without_normalization(field: str, suffix: str) -> None:
    request, pack = original()
    before = prepare(request, pack).inspection()
    changed_request = request.model_copy(update={field: getattr(request, field) + suffix})
    after = prepare(changed_request, pack).inspection()
    digest = field + "_utf8_sha256"
    assert (
        getattr(after, digest)
        == hashlib.sha256(getattr(changed_request, field).encode("utf-8")).hexdigest()
    )
    assert getattr(before, digest) != getattr(after, digest)
    other = "user_text" if field == "system_text" else "system_text"
    assert getattr(before, other + "_utf8_sha256") == getattr(after, other + "_utf8_sha256")
    assert before.full_pack_canonical_sha256 == after.full_pack_canonical_sha256


@pytest.mark.parametrize("deviation", [Decimal("0.001"), Decimal("0.0200"), Decimal("0.2")])
def test_explicit_policy_keeps_inherited_range_and_canonical_view(deviation: Decimal) -> None:
    request, pack = original()
    policy = GroundingPolicy(deviation)
    owner = prepare(request, pack, policy=policy)
    before = owner.inspection()
    object.__setattr__(policy, "max_entry_deviation", Decimal("0.2"))
    assert Decimal(owner.inspection().max_entry_deviation) == deviation
    assert owner.inspection() == before


@pytest.mark.parametrize(
    "case",
    [
        "schema",
        "role",
        "probe",
        "pack",
        "forecast_symbol",
        "candidate_missing",
        "candidate_unknown",
    ],
)
def test_invalid_context_refuses_before_any_parser_or_transport(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = original(ADVISOR if case.startswith("candidate") else FORECAST)
    symbol = "BTCUSDT" if case.startswith("candidate") else None
    updates: dict[str, object] = {}
    if case == "schema":
        updates["output_schema_id"] = "brain.unknown.v1"
    elif case == "role":
        updates["role"] = Role.FINAL
    elif case == "probe":
        updates.update(purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None)
    elif case == "pack":
        updates.update(pack_sha256="0" * 64, pack_ref="pk_" + "0" * 16)
    elif case == "forecast_symbol":
        symbol = "BTCUSDT"
    elif case == "candidate_missing":
        symbol = None
    elif case == "candidate_unknown":
        symbol = "DOGEUSDT"
        assert symbol not in pack.symbol_names()
    request = request.model_copy(update=updates)
    calls: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> None:
        calls.append("parse or validation")
        raise AssertionError("preparation must not invent a result")

    monkeypatch.setattr(grounding, "parse_output", forbidden)
    monkeypatch.setattr(context, "validate_transport_output", forbidden)
    private_refusal(lambda: prepare(request, pack, symbol=symbol), "CONTEXT", request, pack)
    assert calls == []


def test_valid_preparation_reuses_original_context_checker_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = original()
    calls: list[str] = []

    def check(*args: object) -> object:
        calls.append("context")
        return real_checked_call(
            *cast("tuple[str, BrainCallRequest, EvidencePack, str | None]", args)
        )

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("no parser or result validator during preparation")

    monkeypatch.setattr(context, "_checked_call", check)
    monkeypatch.setattr(context, "validate_transport_output", forbidden)
    monkeypatch.setattr(grounding, "parse_output", forbidden)
    assert type(prepare(request, pack)) is PreparedGroundedContext
    assert calls == ["context"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bound_provider", "claude-cli"),
        ("request", {}),
        ("pack", {}),
        ("mode", "NATIVE"),
        ("symbol", 1),
        ("policy", {}),
    ],
)
def test_exact_native_input_guards(field: str, value: object) -> None:
    request, pack = original()
    args: dict[str, object] = {
        "bound_provider": PROVIDER,
        "request": request,
        "pack": pack,
        "mode": SchemaMode.NATIVE,
        "symbol": None,
    }
    args[field] = value
    private_refusal(
        lambda: prepare_grounded_context(
            cast("ProviderId", args["bound_provider"]),
            cast("BrainCallRequest", args["request"]),
            cast("EvidencePack", args["pack"]),
            mode=cast("SchemaMode", args["mode"]),
            symbol=cast("str | None", args["symbol"]),
            policy=cast("GroundingPolicy", args.get("policy", DEFAULT_GROUNDING)),
        ),
        "INPUT",
        request,
        pack,
    )


@pytest.mark.parametrize("deviation", [True, Decimal("NaN"), Decimal(0), Decimal("0.201"), "0.02"])
def test_forged_policy_is_strictly_revalidated(deviation: object) -> None:
    request, pack = original()
    policy = GroundingPolicy()
    object.__setattr__(policy, "max_entry_deviation", deviation)
    private_refusal(lambda: prepare(request, pack, policy=policy), "INPUT", request, pack, policy)


@pytest.mark.parametrize(
    "case", ["request_unicode", "request_bool_deadline", "nested_pack_negative", "pack_warning"]
)
def test_constructed_domain_refusal_has_no_warnings_or_raw_context(case: str) -> None:
    request, pack = original()
    if case == "request_unicode":
        object.__setattr__(request, "system_text", CANARY + "\ud800")
    elif case == "request_bool_deadline":
        object.__setattr__(request, "deadline_utc_ns", True)
    elif case == "nested_pack_negative":
        object.__setattr__(pack.symbols[0].mark, "mark", Decimal(-1))
    else:
        object.__setattr__(pack.symbols[0].mark, "mark", CANARY)
    with warnings.catch_warnings(record=True) as emitted:
        warnings.simplefilter("always")
        private_refusal(lambda: prepare(request, pack), "INPUT", request, pack)
    assert emitted == []


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("provider_id", ProviderId.AGY_CLI, "IDENTITY"),
        ("account_id", OTHER_ACCOUNT, "IDENTITY"),
        ("model", "other-model", "IDENTITY"),
        ("received_utc_ns", DEADLINE + 1, "CHRONOLOGY"),
    ],
)
def test_supplied_result_cannot_rebind_original_context(
    field: str, value: object, code: str
) -> None:
    request, pack = original()
    owner = prepare(request, pack)
    good = result_for(request, text(valid_answer(pack, FORECAST)))
    bad = good.model_copy(update={field: value})
    before = owner.inspection()
    private_refusal(lambda: owner.validate_result(bad), code, owner, request, pack, bad)
    assert type(owner.validate_result(good)) is Parsed
    assert owner.inspection() == before


@pytest.mark.parametrize(
    ("raw", "reason"),
    [("{}", BrainReason.INVALID_OUTPUT), ("bad json", BrainReason.INVALID_OUTPUT)],
)
def test_transport_ok_is_not_schema_valid_output(raw: str, reason: BrainReason) -> None:
    request, pack = original()
    answer = prepare(request, pack).validate_result(result_for(request, raw))
    assert type(answer) is Abstain
    assert answer.reason is reason


def test_real_ungrounded_and_internal_repair_message_remain_unchanged() -> None:
    request, pack = original()
    raw = text(changed(valid_answer(pack, FORECAST), "pack_hash", "pk_0000000000000000"))
    answer = prepare(request, pack).validate_result(result_for(request, raw))
    assert type(answer) is Abstain
    assert answer.reason is BrainReason.UNGROUNDED_OUTPUT
    assert "pk_0000000000000000" in answer.message
    assert len(answer.message) <= 200


def test_real_no_trade_is_parsed_without_entry_authority() -> None:
    request, pack = original(DECISION)
    result = result_for(request, text(no_trade_answer(pack)))
    answer = prepare(request, pack, symbol="BTCUSDT").validate_result(result)
    assert type(answer) is Parsed
    assert type(answer.answer) is DecisionV1
    assert answer.answer.action is DecisionAction.NO_TRADE


def test_transport_abstain_remains_closed_without_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    request, pack = original()
    offered = result_for(request, text(valid_answer(pack, FORECAST))).model_copy(
        update={
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.TIMEOUT,
            "output_json": None,
            "output_sha256": None,
        }
    )
    monkeypatch.setattr(
        grounding, "parse_output", lambda *_args, **_kwargs: pytest.fail("no answer to parse")
    )
    answer = prepare(request, pack).validate_result(offered)
    assert type(answer) is Abstain
    assert answer.reason is BrainReason.TIMEOUT
    assert answer.message == "transport abstained"


@pytest.mark.parametrize(
    ("method", "helper"), [("outbound_request", "_copy_request"), ("inspection", "replace")]
)
def test_all_public_copy_failures_clear_owned_frames_and_keep_owner_usable(
    method: str, helper: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = original()
    owner = prepare(request, pack)
    before = owner.inspection()
    original_helper = getattr(context, helper)

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError(CANARY)

    with monkeypatch.context() as patch:
        patch.setattr(context, helper, refuse)
        private_refusal(getattr(owner, method), "UNAVAILABLE", owner, request, pack)
    assert getattr(context, helper) is original_helper
    assert owner.inspection() == before
    assert owner.outbound_request() == request
    assert (
        type(owner.validate_result(result_for(request, text(valid_answer(pack, FORECAST)))))
        is Parsed
    )


@pytest.mark.parametrize(
    ("method", "checker"),
    [
        ("outbound_request", "_outbound_closed"),
        ("inspection", "_inspection_closed"),
        ("validate_result", "_validate_closed"),
    ],
)
def test_outer_shell_even_discards_checker_failure_without_private_freevars(
    method: str, checker: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = original()
    owner = prepare(request, pack)
    result = result_for(request, text(valid_answer(pack, FORECAST)))

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError(CANARY)

    with monkeypatch.context() as patch:
        patch.setattr(context, checker, refuse)
        private_refusal(
            lambda: getattr(owner, method)(*([result] if method == "validate_result" else [])),
            "UNAVAILABLE",
            owner,
            request,
            pack,
            result,
        )
    assert type(owner.validate_result(result)) is Parsed


def test_factory_outer_shell_discards_unexpected_checker_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = original()

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError(CANARY)

    monkeypatch.setattr(context, "_prepare_closed", refuse)
    private_refusal(lambda: prepare(request, pack), "UNAVAILABLE", request, pack)


def test_result_validator_unexpected_return_and_foreign_error_are_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = original()
    owner = prepare(request, pack)
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    with monkeypatch.context() as patch:
        patch.setattr(context, "validate_transport_output", lambda *_a, **_k: object())
        private_refusal(lambda: owner.validate_result(result), "UNAVAILABLE", owner, result)
    with monkeypatch.context() as patch:

        def foreign(*_args: object, **_kwargs: object) -> None:
            raise ValueError(CANARY)

        patch.setattr(context, "validate_transport_output", foreign)
        private_refusal(lambda: owner.validate_result(result), "UNAVAILABLE", owner, result)
    assert type(owner.validate_result(result)) is Parsed


def test_wrong_native_owner_refuses_without_foreign_protocol() -> None:
    events: list[str] = []

    class Foreign:
        def __getattribute__(self, name: str) -> object:
            events.append(name)
            raise AssertionError("no attribute protocol")

    foreign = cast("PreparedGroundedContext", Foreign())
    private_refusal(lambda: PreparedGroundedContext.outbound_request(foreign), "INPUT", foreign)
    private_refusal(lambda: PreparedGroundedContext.inspection(foreign), "INPUT", foreign)
    private_refusal(
        lambda: PreparedGroundedContext.validate_result(foreign, cast("BrainCallResult", object())),
        "INPUT",
        foreign,
    )
    assert events == []


def test_public_shells_no_private_freevars_no_transport_clock_registry_or_parser() -> None:
    for method in [
        prepare_grounded_context,
        PreparedGroundedContext.outbound_request,
        PreparedGroundedContext.validate_result,
        PreparedGroundedContext.inspection,
    ]:
        assert method.__code__.co_freevars == ()
    tree = ast.parse(inspect.getsource(context))
    imports = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not imports.intersection({"time", "datetime", "subprocess", "socket", "os"})
    calls = {
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert "_checked_call" in calls
    assert "validate_transport_output" in calls
    assert not calls.intersection(
        {"parse_output", "BrainCallResult", "ProviderBook", "dispatch_role_once"}
    )
    assert type(DEFAULT_GROUNDING) is GroundingPolicy
