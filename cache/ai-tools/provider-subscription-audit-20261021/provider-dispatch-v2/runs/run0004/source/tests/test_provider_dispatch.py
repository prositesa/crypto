"""Hypothetical fake transports only; no account/model/CLI readiness evidence."""

import ast
import hashlib
import inspect
import traceback
from collections.abc import Callable, Iterator, Mapping
from types import MappingProxyType
from typing import cast

import pytest

from trader_domain.brain_catalog import ProviderId, Role, VendorPlan
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_ids import MAX_INT64, cycle_id_of, pack_ref_of, request_id_of
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
    ProviderStatusReport,
)
from trader_harness.providers import dispatch
from trader_harness.providers.dispatch import (
    ProviderAdapter,
    ProviderContractError,
    dispatch_role_once,
    observe,
    role_chain,
)

IDS = (
    ProviderId.CLAUDE_CLI,
    ProviderId.AGY_CLI,
    ProviderId.CODEX_CLI,
    ProviderId.GROK_CLI,
    ProviderId.COPILOT_CLI,
    ProviderId.KIMI_CLI,
    ProviderId.DSH_CLI,
    ProviderId.OLLAMA,
)
NOW, DEADLINE = 100, 200
ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
OTHER_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
CANARY = "PUBLIC_SYNTHETIC_UNTRUSTED_TEXT_01a16039"
PACK_SHA = hashlib.sha256(b"public synthetic pack identity only").hexdigest()
CYCLE = cycle_id_of(1_792_000_800_000)


def request(provider: ProviderId = ProviderId.CLAUDE_CLI) -> BrainCallRequest:
    return BrainCallRequest(
        request_id=request_id_of(CYCLE, Role.FORECASTER, provider, 0),
        cycle_id=CYCLE,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.forecast.v1",
        pack_sha256=PACK_SHA,
        pack_ref=pack_ref_of(PACK_SHA),
        system_text="Synthetic system",
        user_text="Synthetic input",
        model_id="public-model",
        account_id=ACCOUNT,
        deadline_utc_ns=DEADLINE,
    )


def answer(req: BrainCallRequest, provider: ProviderId = ProviderId.CLAUDE_CLI) -> BrainCallResult:
    return BrainCallResult(
        request_id=req.request_id,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=provider,
        account_id=req.account_id,
        model=req.model_id,
        model_reported=None,
        cli_version="1.0.0",
        output_json="{}",
        output_sha256=hashlib.sha256(b"{}").hexdigest(),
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


def status(provider: ProviderId, *, installed: bool = True) -> ProviderStatusReport:
    return ProviderStatusReport(
        provider_id=provider,
        account_id=None,
        installed=installed,
        cli_version="1.0.0" if installed else None,
        tree_sha256=hashlib.sha256(b"public fake mechanism").hexdigest() if installed else None,
        version_ok=True if installed else None,
        signed_in=None,
        auth_method=None,
        reason=None if installed else BrainReason.VERSION_MISMATCH,
        observed_utc_ns=NOW,
    )


class Fake:
    def __init__(self, provider: ProviderId = ProviderId.CLAUDE_CLI) -> None:
        self.provider = provider
        self.calls: list[BrainCallRequest] = []
        self.observations = 0
        self.report = status(provider)
        self.offered: object | None = None
        self.callback: Callable[[BrainCallRequest], None] | None = None
        self.status_error = self.call_error = False

    def status(self) -> ProviderStatusReport:
        self.observations += 1
        if self.status_error:
            raise RuntimeError(CANARY)
        return self.report

    def call(self, req: BrainCallRequest) -> BrainCallResult:
        self.calls.append(req)
        if self.callback is not None:
            self.callback(req)
        if self.call_error:
            raise RuntimeError(CANARY)
        return (
            answer(req, self.provider)
            if self.offered is None
            else cast("BrainCallResult", self.offered)
        )


def run(fake: Fake, req: BrainCallRequest | None = None, *, now: int = NOW) -> BrainCallResult:
    result = dispatch_role_once(
        Role.FORECASTER,
        RoleRouting(forecasters=frozenset({fake.provider})),
        {fake.provider: SeatState(ready=True)},
        {fake.provider: fake},
        {fake.provider: request(fake.provider) if req is None else req},
        now_utc_ns=now,
    )
    assert result is not None
    return result


def private_refusal(action: Callable[[], object], code: str) -> ProviderContractError:
    with pytest.raises(ProviderContractError) as caught:
        action()
    error = caught.value
    assert error.code == code
    assert str(error) == "provider contract refused: " + code
    assert error.__context__ is None
    assert error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    params = {
        "provider",
        "adapter",
        "role",
        "routing",
        "states",
        "bindings",
        "requests",
        "now_utc_ns",
    }
    cleared = {
        "chain",
        "provider",
        "adapter",
        "prepared",
        "offered",
        "method",
        "checked",
        "snapshot",
        "expected_request",
        "expected_account",
        "expected_model",
        "deadline",
        "now",
        "policy",
        "ready",
    }
    tb, found = error.__traceback__, False
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == dispatch.__file__:
            found = True
            local = frame.f_locals
            assert all(name not in local or local[name] is None for name in params | cleared)
            assert CANARY not in repr(local)
        tb = tb.tb_next
    assert found
    return error


@pytest.mark.parametrize("provider", IDS)
def test_all_eight_hypothetical_transports(provider: ProviderId) -> None:
    fake, original = Fake(provider), request(provider)
    result = run(fake, original)
    assert len(fake.calls) == 1
    assert fake.calls[0] is not original
    assert fake.calls[0] == original
    assert result.provider_id is provider
    assert result.request_id == original.request_id
    assert result.output_json == "{}"  # B1 permits this; it is not a B2 forecast/decision.
    assert fake.observations == 0


def test_status_observation_never_promotes_current_not_ready() -> None:
    states = {p: SeatState(ready=False) for p in IDS}
    fakes = {p: Fake(p) for p in IDS}
    fakes[ProviderId.DSH_CLI].report = status(ProviderId.DSH_CLI, installed=False)
    for provider, fake in fakes.items():
        result = observe(provider, fake)
        assert result == fake.report
        assert result is not fake.report
        assert result.signed_in is None
        assert states[provider].ready is False
    assert not observe(ProviderId.DSH_CLI, fakes[ProviderId.DSH_CLI]).installed
    assert (
        dispatch_role_once(Role.FORECASTER, RoleRouting(), states, fakes, {}, now_utc_ns=NOW)
        is None
    )
    assert all(not fake.calls for fake in fakes.values())


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (Role.BULL, (ProviderId.AGY_CLI, ProviderId.GROK_CLI, ProviderId.CODEX_CLI)),
        (Role.BEAR, (ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI, ProviderId.GROK_CLI)),
        (Role.RISK, (ProviderId.AGY_CLI, ProviderId.CODEX_CLI, ProviderId.GROK_CLI)),
        (Role.FINAL, (ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI, ProviderId.AGY_CLI)),
    ],
)
def test_existing_routing_order_and_hop_limit(role: Role, expected: tuple[ProviderId, ...]) -> None:
    assert role_chain(role, RoleRouting(), {p: SeatState(ready=True) for p in IDS}) == expected


def test_native_routing_reserved_local_plan_and_forecast_rules() -> None:
    states = {p: SeatState(ready=True) for p in ProviderId}
    assert role_chain(Role.FORECASTER, RoleRouting(), states) == tuple(
        sorted((*IDS, ProviderId.VIBE_CLI), key=str)
    )
    routing = RoleRouting({Role.FINAL: (ProviderId.COPILOT_CLI, ProviderId.CLAUDE_CLI)})
    assert role_chain(Role.FINAL, routing, states) == (ProviderId.CLAUDE_CLI,)
    states[ProviderId.COPILOT_CLI] = SeatState(ready=True, plan=VendorPlan.COPILOT_FREE)
    assert role_chain(Role.FINAL, routing, states) == (ProviderId.CLAUDE_CLI,)
    states[ProviderId.COPILOT_CLI] = SeatState(ready=True, plan=VendorPlan.COPILOT_PRO)
    assert role_chain(Role.FINAL, routing, states) == (
        ProviderId.COPILOT_CLI,
        ProviderId.CLAUDE_CLI,
    )
    assert role_chain(
        Role.SCREENER, RoleRouting({Role.SCREENER: (ProviderId.OLLAMA,)}), states
    ) == (ProviderId.OLLAMA,)


@pytest.mark.parametrize("ready", [1, 0, "true", "false", None, [], object()])
def test_non_bool_readiness_never_delegates(ready: object) -> None:
    state, fake = SeatState(ready=False), Fake()
    object.__setattr__(state, "ready", ready)
    private_refusal(
        lambda: dispatch_role_once(
            Role.FORECASTER,
            RoleRouting(),
            {fake.provider: state},
            {fake.provider: fake},
            {fake.provider: request()},
            now_utc_ns=NOW,
        ),
        "INPUT",
    )
    assert fake.calls == []


class NotNativeMapping(Mapping[ProviderId, SeatState]):
    def __getitem__(self, key: ProviderId) -> SeatState:
        raise AssertionError("must not access external mapping")

    def __iter__(self) -> Iterator[ProviderId]:
        raise AssertionError("must not iterate external mapping")

    def __len__(self) -> int:
        raise AssertionError("must not measure external mapping")


@pytest.mark.parametrize(
    "mutation", ["role", "provider", "state", "plan", "routing", "chain", "forecasters", "mapping"]
)
def test_exact_native_guards(mutation: str) -> None:
    role, routing = Role.FORECASTER, RoleRouting()
    states: dict[ProviderId, SeatState] = {ProviderId.CLAUDE_CLI: SeatState(ready=True)}
    if mutation == "role":
        role = cast("Role", "FORECASTER")
    elif mutation == "provider":
        states = cast("dict[ProviderId, SeatState]", {"claude_cli": SeatState(ready=True)})
    elif mutation == "state":
        states[ProviderId.CLAUDE_CLI] = cast("SeatState", object())
    elif mutation == "plan":
        object.__setattr__(states[ProviderId.CLAUDE_CLI], "plan", "CLAUDE_FREE")
    elif mutation == "routing":
        routing = cast("RoleRouting", object())
    elif mutation == "chain":
        object.__setattr__(routing, "chains", {Role.BULL: [ProviderId.CLAUDE_CLI]})
    elif mutation == "forecasters":
        object.__setattr__(routing, "forecasters", {ProviderId.CLAUDE_CLI})
    else:
        states = cast("dict[ProviderId, SeatState]", NotNativeMapping())
    private_refusal(lambda: role_chain(role, routing, states), "INPUT")


def test_existing_family_separation_and_bad_plan_refuse() -> None:
    states = {p: SeatState(ready=True) for p in IDS}
    routing = RoleRouting(
        {
            Role.BULL: (ProviderId.CLAUDE_CLI,),
            Role.BEAR: (ProviderId.CLAUDE_CLI, ProviderId.GROK_CLI),
            Role.FINAL: (ProviderId.CLAUDE_CLI,),
            Role.RISK: (ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI),
        }
    )
    assert role_chain(Role.BEAR, routing, states) == (ProviderId.GROK_CLI, ProviderId.CLAUDE_CLI)
    assert role_chain(Role.RISK, routing, states) == (ProviderId.CODEX_CLI,)
    states[ProviderId.CLAUDE_CLI] = SeatState(ready=True, plan=VendorPlan.GROK_FREE)
    private_refusal(lambda: role_chain(Role.BULL, routing, states), "INPUT")


@pytest.mark.parametrize("missing", ["binding", "request", "both"])
def test_first_seat_missing_never_skips(missing: str) -> None:
    first, second = ProviderId.AGY_CLI, ProviderId.GROK_CLI
    fake = Fake(second)
    bindings: dict[ProviderId, ProviderAdapter] = {second: fake}
    requests = {second: request(second)}
    if missing == "binding":
        requests[first] = request(first)
    if missing == "request":
        bindings[first] = Fake(first)
    private_refusal(
        lambda: dispatch_role_once(
            Role.BULL,
            RoleRouting(),
            {first: SeatState(ready=True), second: SeatState(ready=True)},
            bindings,
            requests,
            now_utc_ns=NOW,
        ),
        "NOT_BOUND",
    )
    assert fake.calls == []


def test_abstain_is_one_call_without_fallback() -> None:
    first, second = ProviderId.AGY_CLI, ProviderId.GROK_CLI
    f1, f2 = Fake(first), Fake(second)
    r1, r2 = request(first).model_copy(update={"role": Role.BULL}), request(second)
    f1.offered = answer(r1, first).model_copy(
        update={
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.TIMEOUT,
            "output_json": None,
            "output_sha256": None,
        }
    )
    result = dispatch_role_once(
        Role.BULL,
        RoleRouting(),
        {first: SeatState(ready=True), second: SeatState(ready=True)},
        {first: f1, second: f2},
        {first: r1, second: r2},
        now_utc_ns=NOW,
    )
    assert result is not None
    assert result.outcome is CallOutcome.ABSTAIN
    assert len(f1.calls) == 1
    assert not f2.calls


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "FORECASTER"),
        ("purpose", "DECISION"),
        ("pack_ref", "pk_0000000000000000"),
        ("deadline_utc_ns", True),
        ("user_text", CANARY + "\x00"),
        ("model_id", "bad model"),
        ("role", Role.BEAR),
    ],
)
def test_strict_request_refusal_precedes_external_call(field: str, value: object) -> None:
    fake = Fake()
    req = request().model_copy(update={field: value})
    private_refusal(lambda: run(fake, req), "REQUEST")
    assert not fake.calls


@pytest.mark.parametrize("now", [-1, MAX_INT64 + 1, True, "100", None])
def test_invalid_explicit_now_precedes_call(now: object) -> None:
    fake = Fake()
    private_refusal(lambda: run(fake, now=cast("int", now)), "INPUT")
    assert not fake.calls


@pytest.mark.parametrize("now", [DEADLINE, DEADLINE + 1])
def test_deadline_equality_is_already_closed(now: int) -> None:
    fake = Fake()
    private_refusal(lambda: run(fake, now=now), "DEADLINE")
    assert not fake.calls


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_id", ProviderId.CODEX_CLI),
        ("account_id", OTHER_ACCOUNT),
        ("model", "different-model"),
        ("request_id", request_id_of(CYCLE, Role.FORECASTER, ProviderId.CODEX_CLI, 0)),
    ],
)
def test_result_identity(field: str, value: object) -> None:
    fake = Fake()
    fake.offered = answer(request()).model_copy(update={field: value})
    private_refusal(lambda: run(fake), "IDENTITY")
    assert len(fake.calls) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("output_sha256", "0" * 64),
        ("lockdown_ok", False),
        ("outcome", "OK"),
        ("reason", BrainReason.TIMEOUT),
        ("signal", 1),
        ("latency_ms", True),
        ("received_utc_ns", NOW - 1),
        ("quota_until_utc_ns", NOW + 1),
        ("usage", {"input_tokens": 1}),
        ("output_json", CANARY + "\x00"),
    ],
)
def test_result_revalidates_full_b1_invariants(field: str, value: object) -> None:
    fake = Fake()
    fake.offered = answer(request()).model_copy(update={field: value})
    private_refusal(lambda: run(fake), "RESULT")


def test_nested_usage_revalidated_and_detached() -> None:
    fake, offered = Fake(), answer(request())
    fake.offered = offered
    result = run(fake)
    assert result is not offered
    assert result.usage is not offered.usage
    object.__setattr__(offered.usage, "input_tokens", CANARY)
    private_refusal(lambda: run(fake), "RESULT")


@pytest.mark.parametrize(("started", "received"), [(NOW - 1, NOW), (NOW, DEADLINE + 1)])
def test_supplied_chronology_rejects_outside_window(started: int, received: int) -> None:
    fake = Fake()
    fake.offered = answer(request()).model_copy(
        update={"started_utc_ns": started, "received_utc_ns": received}
    )
    private_refusal(lambda: run(fake), "CHRONOLOGY")


@pytest.mark.parametrize(
    ("started", "received"), [(NOW, NOW), (NOW, DEADLINE), (DEADLINE, DEADLINE)]
)
def test_supplied_chronology_inclusive_endpoints(started: int, received: int) -> None:
    fake = Fake()
    fake.offered = answer(request()).model_copy(
        update={"started_utc_ns": started, "received_utc_ns": received}
    )
    assert run(fake).received_utc_ns == received


def test_detached_selection_survives_caller_mutation() -> None:
    fake, original = Fake(), request()
    states = {fake.provider: SeatState(ready=True)}
    requests = {fake.provider: original}
    bindings: dict[ProviderId, ProviderAdapter] = {fake.provider: fake}
    expected = answer(original)

    def mutate(prepared: BrainCallRequest) -> None:
        assert prepared is not original
        assert prepared == original
        object.__setattr__(original, "account_id", OTHER_ACCOUNT)
        object.__setattr__(original, "deadline_utc_ns", 0)
        states.clear()
        requests.clear()
        bindings.clear()

    fake.callback, fake.offered = mutate, expected
    result = dispatch_role_once(
        Role.FORECASTER, RoleRouting(), states, bindings, requests, now_utc_ns=NOW
    )
    assert result == expected
    assert len(fake.calls) == 1


def test_external_mutation_of_detached_request_cannot_rebind_identity_or_deadline() -> None:
    fake = Fake()

    def mutate(prepared: BrainCallRequest) -> None:
        object.__setattr__(prepared, "account_id", OTHER_ACCOUNT)
        object.__setattr__(prepared, "deadline_utc_ns", MAX_INT64)

    fake.callback = mutate
    private_refusal(lambda: run(fake), "IDENTITY")
    assert len(fake.calls) == 1


@pytest.mark.parametrize("method", ["status", "call"])
def test_foreign_refusal_no_context_or_owned_locals(
    method: str, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Fake()
    fake.status_error = fake.call_error = True
    private_refusal(
        lambda: observe(fake.provider, fake) if method == "status" else run(fake), "ADAPTER"
    )
    assert CANARY not in repr(capsys.readouterr())


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("provider_id", ProviderId.CODEX_CLI, "IDENTITY"),
        ("installed", 1, "STATUS"),
        ("tree_sha256", None, "STATUS"),
        ("observed_utc_ns", True, "STATUS"),
    ],
)
def test_status_strict_validation(field: str, value: object, code: str) -> None:
    fake = Fake()
    fake.report = fake.report.model_copy(update={field: value})
    private_refusal(lambda: observe(fake.provider, fake), code)


def test_native_readonly_mappings_and_empty_chain() -> None:
    fake = Fake()
    result = dispatch_role_once(
        Role.FORECASTER,
        RoleRouting(),
        MappingProxyType({fake.provider: SeatState(ready=True)}),
        MappingProxyType({fake.provider: fake}),
        MappingProxyType({fake.provider: request()}),
        now_utc_ns=NOW,
    )
    assert result is not None
    assert len(fake.calls) == 1
    assert dispatch_role_once(Role.BULL, RoleRouting({}), {}, {}, {}, now_utc_ns=0) is None


def test_new_seam_has_no_second_catalog_io_clock_or_b2_authority() -> None:
    tree = ast.parse(inspect.getsource(dispatch))
    modules = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert modules == {
        "collections.abc",
        "types",
        "typing",
        "pydantic",
        "trader_domain.brain_catalog",
        "trader_domain.brain_ensemble",
        "trader_domain.brain_wire",
    }
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))
    assert not (
        {"ProviderId", "Role", "SeatState", "RoleRouting", "ProviderBook"}
        & {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    )
    assert not any(
        isinstance(node, ast.Name) and node.id in {"parse_output", "EvidencePack", "DecisionV1"}
        for node in ast.walk(tree)
    )


@pytest.mark.parametrize("code", [CANARY, "READY", "", None, object()])
def test_closed_contract_error_codes(code: object) -> None:
    error = ProviderContractError(cast("str", code))
    assert error.code == "INPUT"
    assert str(error) == "provider contract refused: INPUT"


@pytest.mark.parametrize("placement", ["states", "chains", "bindings", "requests"])
def test_foreign_type_hash_never_runs_before_native_rejection(placement: str) -> None:
    effects: list[str] = []

    class HashMeta(type):
        def __hash__(cls) -> int:
            effects.append("foreign-type-hash")
            return type.__hash__(cls)

    class Foreign(metaclass=HashMeta):
        pass

    foreign = Foreign()
    fake = Fake()
    routing = RoleRouting()
    states: Mapping[ProviderId, SeatState] = {fake.provider: SeatState(ready=True)}
    bindings: Mapping[ProviderId, ProviderAdapter] = {fake.provider: fake}
    requests: Mapping[ProviderId, BrainCallRequest] = {fake.provider: request()}
    if placement == "states":
        states = cast("Mapping[ProviderId, SeatState]", foreign)
    elif placement == "chains":
        object.__setattr__(routing, "chains", foreign)
    elif placement == "bindings":
        bindings = cast("Mapping[ProviderId, ProviderAdapter]", foreign)
    else:
        requests = cast("Mapping[ProviderId, BrainCallRequest]", foreign)
    assert effects == []
    private_refusal(
        lambda: dispatch_role_once(
            Role.FORECASTER, routing, states, bindings, requests, now_utc_ns=NOW
        ),
        "INPUT",
    )
    assert effects == []
    assert fake.calls == []
    assert fake.observations == 0
