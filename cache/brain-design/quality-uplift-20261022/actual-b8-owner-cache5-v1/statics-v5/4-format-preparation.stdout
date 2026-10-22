"""Trusted in-memory B8 ports only; no live transport, clock, sink or account."""

import hashlib
import traceback
from collections.abc import Callable
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.brain.pack_builders import DECISION, FORECAST, no_trade_answer, text, valid_answer
from tests.unit.brain.test_prompt_binding import CANARY, POLICY, ROLE_CARD, originals, plan_for
from trader.agent.brain import check
from trader.agent.brain.check import (
    CheckedCallFacts,
    JournalTerminal,
    OutputCheck,
)
from trader.agent.brain.prompts import (
    PreparedCallPlan,
    PromptBinding,
    _capture_plan,
    prepare_call_plan,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import PreparedGroundedContext
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import Abstain, DecisionV1, Parsed, SchemaMode
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallUsage,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
)

NS = 1_000_000_000
# Supplied original C9 example values, not candidate production defaults.
TIMING = (150 * NS, 300 * NS, 2 * NS)


class Link:
    def __init__(self, events: list[str], returned: bytes) -> None:
        self.events, self.returned = events, returned
        self.sent: list[tuple[bytes, int]] = []
        self.cancels: list[bytes] = []
        self.finishes: list[str] = []
        self.action: Callable[[bytes], bytes] | None = None
        self.error: BaseException | None = None
        self.cancel_error: BaseException | None = None
        self.finish_error: BaseException | None = None

    def exchange(self, frame: bytes, timeout_ns: int) -> bytes:
        self.events.append("EXCHANGE")
        self.sent.append((frame, timeout_ns))
        if self.error is not None:
            raise self.error
        return self.returned if self.action is None else self.action(frame)

    def cancel(self, frame: bytes) -> None:
        self.events.append("CANCEL")
        self.cancels.append(frame)
        if self.cancel_error is not None:
            raise self.cancel_error

    def finish(self, request_id: str) -> None:
        self.events.append("FINISH")
        self.finishes.append(request_id)
        if self.finish_error is not None:
            raise self.finish_error


class Deadline:
    def __init__(self, *values: int) -> None:
        self.values = list(values or (20 * NS, 20 * NS, 19 * NS))
        self.error: BaseException | None = None

    def remaining_ns(self) -> int:
        if self.error is not None:
            raise self.error
        return self.values.pop(0) if len(self.values) > 1 else self.values[0]


class Journal:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.bindings: list[PromptBinding] = []
        self.refusals: list[tuple[PromptBinding, str]] = []
        self.terminals: list[JournalTerminal] = []
        self.begin_error: BaseException | None = None
        self.completed_error: BaseException | None = None
        self.refusal_error: BaseException | None = None
        self.begin_action: Callable[[], None] | None = None

    def begin(self, binding: PromptBinding) -> None:
        self.events.append("BEGIN")
        self.bindings.append(binding)
        if self.begin_action is not None:
            self.begin_action()
        if self.begin_error is not None:
            raise self.begin_error

    def local_refusal(self, binding: PromptBinding, stage: str) -> None:
        self.events.append("LOCAL_REFUSAL")
        self.refusals.append((binding, stage))
        if self.refusal_error is not None:
            raise self.refusal_error

    def completed(self, terminal: JournalTerminal) -> None:
        self.events.append("COMPLETED")
        self.terminals.append(terminal)
        if self.completed_error is not None:
            raise self.completed_error


def result_for(request: BrainCallRequest, raw: str) -> BrainCallResult:
    return BrainCallResult(
        request_id=request.request_id,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=None,
        cli_version="1.0.0",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=100,
        received_utc_ns=101,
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


def setup(schema: str = FORECAST) -> tuple[PreparedCallPlan, Link, Deadline, Journal, list[str]]:
    request, pack = originals(schema)
    result = result_for(request, text(valid_answer(pack, schema)))
    events: list[str] = []
    return (
        plan_for(request, pack),
        Link(events, encode_frame(LinkFrame(LinkVerb.CALL_RESULT, result))),
        Deadline(),
        Journal(events),
        events,
    )


def own_frames_clean(error: BaseException) -> None:
    tb = error.__traceback__
    found = False
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == check.__file__:
            found = True
            assert frame.f_code.co_freevars == ()
            assert CANARY not in repr(frame.f_locals)
            for name in (
                "self",
                "seen",
                "plan",
                "link",
                "deadline",
                "journal",
                "timing",
                "timing_ns",
                "held",
                "answer",
                "raw",
                "cancel_frame",
                "exchange",
                "cancel",
                "finish",
                "read",
                "begin",
                "completed",
                "local_refusal",
                "decoded",
                "result",
                "checked",
                "error",
                "pending",
            ):
                assert name not in frame.f_locals or frame.f_locals[name] is None
        tb = tb.tb_next
    assert found


def refused(action: Callable[[], object], code: str = "UNAVAILABLE") -> GroundingContractError:
    with pytest.raises(GroundingContractError) as caught:
        action()
    error = caught.value
    assert type(error) is GroundingContractError
    assert error.code == code
    assert error.args == ("grounding contract refused: " + code,)
    assert error.__context__ is error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    own_frames_clean(error)
    return error


def run(
    owner: OutputCheck, data: tuple[PreparedCallPlan, Link, Deadline, Journal, list[str]]
) -> CheckedCallFacts:
    plan, link, deadline, journal, _events = data
    return owner.exchange_once(plan, link, deadline, journal, timing_ns=TIMING)


@pytest.mark.parametrize("schema", [FORECAST, DECISION])
def test_real_b1_and_b2_roundtrip_releases_only_after_truthful_terminal_sink(schema: str) -> None:
    data = setup(schema)
    plan, link, _deadline, journal, events = data
    _, held = _capture_plan(plan)
    assert held is not None
    facts = run(OutputCheck(), data)
    assert events == ["BEGIN", "EXCHANGE", "FINISH", "COMPLETED"]
    assert len(link.sent) == len(link.finishes) == len(journal.terminals) == 1
    assert link.sent[0][0] is held.frame
    assert link.sent[0][1] == 18 * NS
    assert link.cancels == []
    assert type(facts.checked_output) is Parsed
    assert facts.transport_result.outcome is CallOutcome.OK
    assert facts.binding == journal.bindings[0] == held.binding
    assert facts.response_frame_sha256 == hashlib.sha256(link.returned).hexdigest()
    terminal = journal.terminals[0]
    assert type(terminal) is JournalTerminal
    assert terminal.checked_kind == "PARSED"
    assert terminal.output_sha256 == facts.transport_result.output_sha256
    assert all(type(value) is str or value is None for value in terminal[1:])
    assert CANARY not in repr(terminal)
    assert repr(facts) == "CheckedCallFacts()"


def test_callback_cannot_replace_captured_bytes_or_selected_canonical_validator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = originals()
    plan = plan_for(request, pack)
    _, held = _capture_plan(plan)
    assert held is not None
    events: list[str] = []
    good = result_for(request, text(valid_answer(pack, FORECAST)))
    link = Link(events, encode_frame(LinkFrame(LinkVerb.CALL_RESULT, good)))
    journal = Journal(events)

    def mutate() -> None:
        object.__setattr__(request, "account_id", "acc_01JABCDEFGHJKMNPQRSTVWXYZ1")
        object.__setattr__(pack.symbols[0].mark, "mark", Decimal(1))
        plan._frame = b"changed after capture"  # Explicit trusted-plan mutation fixture.
        plan._context = PreparedGroundedContext()  # Held original still used.
        monkeypatch.setattr(PreparedGroundedContext, "validate_result", lambda *_args: object())

    journal.begin_action = mutate
    facts = OutputCheck().exchange_once(plan, link, Deadline(), journal, timing_ns=TIMING)
    assert type(facts.checked_output) is Parsed
    assert link.sent[0][0] is held.frame
    assert facts.binding.account_id == good.account_id
    assert events == ["BEGIN", "EXCHANGE", "FINISH", "COMPLETED"]


@pytest.mark.parametrize("kind", ["transport_abstain", "parser_abstain", "no_trade"])
def test_transport_abstain_parser_abstain_and_parsed_no_trade_are_distinct(kind: str) -> None:
    data = setup(DECISION)
    plan, link, deadline, journal, events = data
    request, pack = originals(DECISION)
    raw = "{}" if kind == "parser_abstain" else text(no_trade_answer(pack))
    result = result_for(request, raw)
    if kind == "transport_abstain":
        result = result.model_copy(
            update={
                "outcome": CallOutcome.ABSTAIN,
                "reason": BrainReason.TIMEOUT,
                "output_json": None,
                "output_sha256": None,
            }
        )
    link.returned = encode_frame(LinkFrame(LinkVerb.CALL_RESULT, result))
    facts = OutputCheck().exchange_once(plan, link, deadline, journal, timing_ns=TIMING)
    assert facts.transport_result.outcome is result.outcome
    if kind == "no_trade":
        assert type(facts.checked_output) is Parsed
        assert type(facts.checked_output.answer) is DecisionV1
        assert facts.checked_output.answer.action == "NO_TRADE"
        assert journal.terminals[0].checked_kind == "PARSED"
    else:
        assert type(facts.checked_output) is Abstain
        assert facts.checked_output.reason is (
            BrainReason.TIMEOUT if kind == "transport_abstain" else BrainReason.INVALID_OUTPUT
        )
        assert journal.terminals[0].checked_kind == "ABSTAIN"
    assert events[-1] == "COMPLETED"


@pytest.mark.parametrize("when", ["pre_begin", "after_begin", "after_exchange"])
def test_deadline_exhaustion_never_invents_a_transport_result(when: str) -> None:
    plan, link, _deadline, journal, events = setup()
    values = {
        "pre_begin": (2 * NS,),
        "after_begin": (20 * NS, 2 * NS),
        "after_exchange": (20 * NS, 20 * NS, 0),
    }[when]
    refused(
        lambda: OutputCheck().exchange_once(
            plan, link, Deadline(*values), journal, timing_ns=TIMING
        )
    )
    assert journal.terminals == []
    assert len(link.sent) == (1 if when == "after_exchange" else 0)
    assert len(link.cancels) == len(link.finishes) == (1 if when == "after_exchange" else 0)
    assert ("BEGIN" in events) is (when != "pre_begin")
    assert journal.refusals[0][1] == ("TIMEOUT" if when == "after_exchange" else "TIMING")


def test_begin_time_is_subtracted_again_at_handoff_without_renewing_budget() -> None:
    plan, link, _deadline, journal, _events = setup()
    facts = OutputCheck().exchange_once(
        plan, link, Deadline(20 * NS, 7 * NS, 6 * NS), journal, timing_ns=TIMING
    )
    assert type(facts.checked_output) is Parsed
    assert link.sent[0][1] == 5 * NS


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("request_id", "req_00000000000000000000000000", "IDENTITY"),
        ("account_id", "acc_01JABCDEFGHJKMNPQRSTVWXYZ1", "IDENTITY"),
        ("received_utc_ns", 201, "CHRONOLOGY"),
    ],
)
def test_canonical_identity_and_received_deadline_refusal_remain_distinct_from_local_timeout(
    field: str,
    value: object,
    code: str,
) -> None:
    plan, link, deadline, journal, events = setup()
    decoded = decode_frame(link.returned, accept=frozenset({LinkVerb.CALL_RESULT}))
    assert type(decoded.body) is BrainCallResult
    link.returned = encode_frame(
        LinkFrame(LinkVerb.CALL_RESULT, decoded.body.model_copy(update={field: value}))
    )
    refused(
        lambda: OutputCheck().exchange_once(plan, link, deadline, journal, timing_ns=TIMING), code
    )
    assert events == ["BEGIN", "EXCHANGE", "CANCEL", "FINISH", "LOCAL_REFUSAL"]
    assert journal.refusals[0][1] == "VALIDATE"
    assert journal.terminals == []


def test_timeout_is_one_ambiguous_attempt_original_cancel_once_and_finish_once() -> None:
    data = setup()
    plan, link, deadline, journal, events = data
    link.error = TimeoutError(CANARY)
    owner = OutputCheck()
    refused(lambda: owner.exchange_once(plan, link, deadline, journal, timing_ns=TIMING))
    assert len(link.sent) == len(link.cancels) == len(link.finishes) == 1
    cancel = decode_frame(link.cancels[0], accept=frozenset({LinkVerb.CALL_CANCEL})).body
    assert type(cancel) is CallCancel
    assert cancel.request_id == journal.bindings[0].request_id
    assert journal.refusals[0][1] == "TIMEOUT"
    assert journal.terminals == []
    refused(lambda: owner.exchange_once(plan, link, Deadline(), journal, timing_ns=TIMING))
    assert len(link.sent) == 1
    assert events[-1] == "LOCAL_REFUSAL"
    assert journal.refusals[-1][1] == "DUPLICATE"


def test_success_cannot_be_reopened_by_a_duplicate_call_on_the_same_owner() -> None:
    data = setup()
    owner = OutputCheck()
    run(owner, data)
    refused(lambda: run(owner, data))
    assert len(data[1].sent) == len(data[3].terminals) == 1
    assert data[3].refusals[-1][1] == "DUPLICATE"


@pytest.mark.parametrize("where", ["begin", "exchange"])
def test_distinct_id_reentry_cannot_overlap_pending_but_next_ordinary_call_is_allowed(
    where: str,
) -> None:
    first = setup()
    request, pack = originals()
    request = request.model_copy(
        update={
            "request_id": request_id_of(request.cycle_id, request.role, ProviderId.CLAUDE_CLI, 1)
        }
    )
    second_plan = plan_for(request, pack)
    second_events: list[str] = []
    second_result = result_for(request, text(valid_answer(pack, FORECAST)))
    second_link = Link(second_events, encode_frame(LinkFrame(LinkVerb.CALL_RESULT, second_result)))
    second_journal = Journal(second_events)
    owner = OutputCheck()
    nested_errors: list[GroundingContractError] = []

    def reenter() -> None:
        nested_errors.append(
            refused(
                lambda: owner.exchange_once(
                    second_plan, second_link, Deadline(), second_journal, timing_ns=TIMING
                )
            )
        )
        assert second_link.sent == []
        assert second_events == []

    def exchange(_raw: bytes) -> bytes:
        reenter()
        return first[1].returned

    if where == "begin":
        first[3].begin_action = reenter
    else:
        first[1].action = exchange
    first_facts = run(owner, first)
    assert len(nested_errors) == 1
    assert type(first_facts.checked_output) is Parsed
    assert len(first[1].sent) == len(first[3].terminals) == 1
    second_facts = owner.exchange_once(
        second_plan, second_link, Deadline(), second_journal, timing_ns=TIMING
    )
    assert second_facts.binding.request_id == request.request_id
    assert second_facts.binding.request_id != first_facts.binding.request_id
    assert type(second_facts.checked_output) is Parsed
    assert second_events == ["BEGIN", "EXCHANGE", "FINISH", "COMPLETED"]


@pytest.mark.parametrize("where", ["begin", "completed", "finish", "refusal"])
def test_ordinary_journal_or_cleanup_failure_never_releases_checked_call_facts(where: str) -> None:
    data = setup()
    _plan, link, _deadline, journal, events = data
    error = RuntimeError(CANARY)
    if where == "begin":
        journal.begin_error = error
    elif where == "completed":
        journal.completed_error = error
    elif where == "finish":
        link.finish_error = error
    else:
        link.error, journal.refusal_error = error, error
    caught = refused(lambda: run(OutputCheck(), data))
    assert caught is not cast("BaseException", error)
    assert len(link.sent) == (0 if where == "begin" else 1)
    assert len(link.finishes) == (0 if where == "begin" else 1)
    assert ("COMPLETED" in events) is (where == "completed")
    assert all(type(item) is JournalTerminal for item in journal.terminals)


@pytest.mark.parametrize("control_type", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("where", ["exchange", "begin", "completed"])
def test_active_control_identity_survives_cleanup_and_no_checked_facts_are_released(
    control_type: type[BaseException],
    where: str,
) -> None:
    data = setup()
    _plan, link, _deadline, journal, events = data
    original = control_type(CANARY)
    if where == "exchange":
        link.error = original
        link.cancel_error = SystemExit("secondary cancel")
        link.finish_error = KeyboardInterrupt("secondary finish")
    elif where == "begin":
        journal.begin_error = original
    else:
        journal.completed_error = original
    with pytest.raises(control_type) as caught:
        run(OutputCheck(), data)
    assert caught.value is original
    own_frames_clean(original)
    assert len(link.sent) == (0 if where == "begin" else 1)
    assert len(link.finishes) == (0 if where == "begin" else 1)
    assert len(link.cancels) == (1 if where == "exchange" else 0)
    assert events[-1] == ("FINISH" if where == "exchange" else where.upper())


def test_first_cleanup_control_is_preserved_and_later_cleanup_is_still_attempted() -> None:
    data = setup()
    link = data[1]
    first = SystemExit(CANARY)
    link.error, link.cancel_error = TimeoutError("timed out"), first
    link.finish_error = KeyboardInterrupt("later finish")
    with pytest.raises(SystemExit) as caught:
        run(OutputCheck(), data)
    assert caught.value is first
    assert len(link.cancels) == len(link.finishes) == 1
    assert data[3].terminals == []
    own_frames_clean(first)


@pytest.mark.parametrize("where", ["exchange", "deadline", "begin", "completed"])
def test_external_ports_cannot_donate_canonical_error_codes(where: str) -> None:
    data = setup()
    donated = GroundingContractError("IDENTITY")
    if where == "exchange":
        data[1].error = donated
    elif where == "deadline":
        data[2].error = donated
    elif where == "begin":
        data[3].begin_error = donated
    else:
        data[3].completed_error = donated
    error = refused(lambda: run(OutputCheck(), data))
    assert error is not donated
    assert error.code == "UNAVAILABLE"


@pytest.mark.parametrize(
    "kind", ["bytes_subclass", "bytearray", "over_cap", "wrong_verb", "bad_frame"]
)
def test_response_shape_caps_and_original_codec_are_fail_closed(
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = setup()
    plan, link, _deadline, journal, _events = data
    called: list[str] = []
    decoded: list[bytes] = []

    def decode(raw: bytes, *, accept: frozenset[LinkVerb]) -> LinkFrame:
        decoded.append(raw)
        return decode_frame(raw, accept=accept)

    monkeypatch.setattr(check, "decode_frame", decode)

    class ForeignBytes(bytes):
        def __len__(self) -> int:
            called.append("len")
            raise AssertionError("reject before the offered protocol")

    _, held = _capture_plan(plan)
    assert held is not None
    offered: object = {
        "bytes_subclass": ForeignBytes(b"bad"),
        "bytearray": bytearray(b"bad"),
        "over_cap": b"x" * (512 * 1024 + 5),
        "wrong_verb": held.frame,
        "bad_frame": b"bad",
    }[kind]
    link.returned = cast("bytes", offered)
    refused(lambda: run(OutputCheck(), data))
    assert called == []
    assert len(decoded) == (0 if kind in {"bytes_subclass", "bytearray", "over_cap"} else 1)
    assert len(link.sent) == len(link.cancels) == len(link.finishes) == 1
    assert journal.terminals == []


@pytest.mark.parametrize(
    "timing",
    [
        (True, 300 * NS, 2 * NS),
        (0, 300 * NS, 2 * NS),
        (150 * NS, 300 * NS, -1),
        (150 * NS, 300 * NS),
    ],
)
def test_invalid_supplied_timing_is_rejected_before_begin_or_handoff(timing: object) -> None:
    plan, link, deadline, journal, events = setup()
    refused(
        lambda: OutputCheck().exchange_once(
            plan, link, deadline, journal, timing_ns=cast("tuple[int, int, int]", timing)
        ),
        "INPUT",
    )
    assert link.sent == []
    assert link.cancels == []
    assert link.finishes == []
    assert journal.bindings == []
    assert journal.terminals == []
    assert events == ["LOCAL_REFUSAL"]


def test_wrong_plan_is_refused_without_any_port_method_call() -> None:
    _plan, link, deadline, journal, events = setup()
    refused(
        lambda: OutputCheck().exchange_once(
            cast("PreparedCallPlan", object()), link, deadline, journal, timing_ns=TIMING
        ),
        "INPUT",
    )
    assert events == []


@pytest.mark.parametrize(
    ("provider", "role_seconds", "expected_seconds"),
    [
        (ProviderId.CLAUDE_CLI, 150, 150),
        (ProviderId.OLLAMA, 600, 600),
    ],
)
def test_supplied_cloud_and_local_c9_budgets_are_used_without_a_new_default(
    provider: ProviderId,
    role_seconds: int,
    expected_seconds: int,
) -> None:
    request, pack = originals()
    plan = prepare_call_plan(
        provider,
        request,
        pack,
        mode=SchemaMode.NATIVE,
        symbol=None,
        policy=POLICY,
        role_card=ROLE_CARD,
    )
    result = result_for(request, text(valid_answer(pack, FORECAST))).model_copy(
        update={"provider_id": provider}
    )
    events: list[str] = []
    link = Link(events, encode_frame(LinkFrame(LinkVerb.CALL_RESULT, result)))
    facts = OutputCheck().exchange_once(
        plan,
        link,
        Deadline(1000 * NS),
        Journal(events),
        timing_ns=(role_seconds * NS, 300 * NS, 2 * NS),
    )
    assert type(facts.checked_output) is Parsed
    assert link.sent[0][1] == expected_seconds * NS
