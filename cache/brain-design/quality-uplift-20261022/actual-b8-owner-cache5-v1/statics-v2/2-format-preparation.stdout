"""Private one-attempt B8 owner over trusted core-side ports, with no live wiring.

The link must enforce the supplied timeout and one-response framing; this sync
owner cannot interrupt an arbitrary Python callback. B6/B7/L8 still own process,
clock, peer identity, durable correlation and real cancellation. A local refusal
does not fabricate a BrainCallResult, ABSTAIN, AI_CALL, UTC or provider state.

Ports and this single-owner instance are trusted composition inputs. No hostile
callback/introspection, concurrent-owner or durable replay isolation is claimed.
Returned nested B2 data is INTERNAL and not safe for public logs. The ordinary
refusal shell drops owned sensitive aliases; active BaseException identity wins
over cleanup faults. No retry, provider readiness or financial authority exists.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple, Protocol

from trader.agent.brain.prompts import (
    PreparedCallPlan,
    PromptBinding,
    _capture_plan,
    _existing_code,
    _HeldPlan,
    _refuse,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    BrainCallResult,
    CallCancel,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
)

_TIMING_FIELDS = 3


def _timing_shape(value: object) -> bool:
    return (
        type(value) is tuple
        and len(value) == _TIMING_FIELDS
        and all(type(item) is int for item in value)
        and value[0] > 0
        and value[1] > 0
        and value[2] >= 0
    )


class LinkPort(Protocol):
    """Trusted bounded B6 handoff; finish does not retry an ambiguous exchange."""

    def exchange(self, frame: bytes, timeout_ns: int) -> bytes: ...

    def cancel(self, frame: bytes) -> None: ...

    def finish(self, request_id: str) -> None: ...


class DeadlinePort(Protocol):
    """L8-owned remaining duration of this captured request, never a new UTC."""

    def remaining_ns(self) -> int: ...


class JournalTerminal(NamedTuple):
    """Native immutable facts from a real result, without mutable/raw answer DTOs."""

    binding: PromptBinding
    response_frame_sha256: str
    transport_outcome: str
    output_sha256: str | None
    checked_kind: str
    checked_reason: str | None


class JournalPort(Protocol):
    """Observational fake sink; not the future B7 durable record protocol."""

    def begin(self, binding: PromptBinding) -> None: ...

    def local_refusal(self, binding: PromptBinding, stage: str) -> None: ...

    def completed(self, terminal: JournalTerminal) -> None: ...


@dataclass(frozen=True, slots=True, repr=False)
class CheckedCallFacts:
    """A real B1 result plus canonical B2 result; no missing B7 fields invented."""

    binding: PromptBinding
    response_frame_sha256: str
    transport_result: BrainCallResult
    checked_output: Parsed | Abstain

    def __repr__(self) -> str:
        del self
        return "CheckedCallFacts()"


def _timeout_ns(timing: tuple[int, int, int], provider: str, remaining: int) -> int:
    # Explicit supplied C9 values: effective role timeout, cloud ceiling, margin.
    # No numeric default or newly selected provider/role setting is introduced.
    if not (_timing_shape(timing) and type(remaining) is int):
        _refuse("INPUT")
    cap = timing[0] if provider == ProviderId.OLLAMA.value else min(timing[0], timing[1])
    selected = min(cap, remaining - timing[2])
    if selected <= 0:
        _refuse("UNAVAILABLE")
    return selected


def _remaining(read: Callable[[], int]) -> int:
    try:
        value = read()
        if type(value) is not int:
            _refuse("UNAVAILABLE")
        return value
    finally:
        del read


def _budget(read: Callable[[], int], timing: tuple[int, int, int], provider: str) -> int:
    failed = False
    remaining = 0
    try:
        try:
            remaining = _remaining(read)
        except Exception:  # noqa: BLE001 -- A deadline port cannot donate a canonical code.
            failed = True
        if failed:
            _refuse("UNAVAILABLE")
        return _timeout_ns(timing, provider, remaining)
    finally:
        del read, timing, provider


def _decode_and_check(held: _HeldPlan, raw: bytes) -> CheckedCallFacts:
    decoded = result = checked = None
    try:
        if type(raw) is not bytes or len(raw) > MAX_FRAME_BYTES + FRAME_HEADER_BYTES:
            _refuse("UNAVAILABLE")
        decoded = decode_frame(raw, accept=frozenset({LinkVerb.CALL_RESULT}))
        result = decoded.body
        if type(result) is not BrainCallResult:
            _refuse("UNAVAILABLE")
        checked = held.validate(result)
        if type(checked) is not Parsed and type(checked) is not Abstain:
            _refuse("UNAVAILABLE")
        return CheckedCallFacts(held.binding, hashlib.sha256(raw).hexdigest(), result, checked)
    finally:
        del held, raw
        decoded = result = checked = None


def _cleanup(
    cancel: Callable[[bytes], None],
    finish: Callable[[str], None],
    request_id: str,
    cancel_frame: bytes,
    *,
    do_cancel: bool,
    active_control: bool,
) -> bool:
    failed = False
    pending: BaseException | None = None
    try:
        if do_cancel:
            try:
                cancel(cancel_frame)
            except Exception:  # noqa: BLE001 -- Continue finish; ordinary failures stay fixed.
                failed = True
            except BaseException as control:  # noqa: BLE001 -- Preserve the first control identity.
                pending = control
        try:
            finish(request_id)
        except Exception:  # noqa: BLE001 -- Nominal success must not hide failed cleanup.
            failed = True
        except BaseException as control:  # noqa: BLE001 -- Active body control takes precedence.
            if pending is None:
                pending = control
        if pending is not None and not active_control:
            raise pending
        return failed
    finally:
        del cancel, finish, request_id, cancel_frame
        pending = None


def _terminal(facts: CheckedCallFacts) -> JournalTerminal:
    checked = facts.checked_output
    return JournalTerminal(
        facts.binding,
        facts.response_frame_sha256,
        facts.transport_result.outcome.value,
        facts.transport_result.output_sha256,
        "PARSED" if type(checked) is Parsed else "ABSTAIN",
        checked.reason.value if type(checked) is Abstain else None,
    )


def _record(
    binding: PromptBinding,
    answer: CheckedCallFacts | None,
    stage: str,
    completed: Callable[[JournalTerminal], None],
    local_refusal: Callable[[PromptBinding, str], None],
    code: str,
) -> tuple[str, CheckedCallFacts | None]:
    try:
        if answer is not None:
            completed(_terminal(answer))
        else:
            local_refusal(binding, stage)
        return code, answer
    finally:
        del binding, answer, stage, completed, local_refusal, code


def _run_closed(
    seen: set[str],
    plan: PreparedCallPlan,
    link: LinkPort,
    deadline: DeadlinePort,
    journal: JournalPort,
    timing: tuple[int, int, int],
) -> tuple[str, CheckedCallFacts | None]:
    held = answer = raw = cancel_frame = None
    exchange = cancel = finish = read = begin = completed = local_refusal = None
    stage, code = "CAPTURE", "UNAVAILABLE"
    attempted = active_control = False
    try:
        code, held = _capture_plan(plan)
        if held is None:
            return code, None
        code = "UNAVAILABLE"
        exchange, cancel, finish = link.exchange, link.cancel, link.finish
        read, begin = deadline.remaining_ns, journal.begin
        completed, local_refusal = journal.completed, journal.local_refusal
        cancel_frame = encode_frame(
            LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=held.binding.request_id))
        )
        try:
            stage = "DUPLICATE"
            if held.binding.request_id in seen:
                _refuse("UNAVAILABLE")
            # Reserve before any external operation; ambiguous handoff is never retried.
            seen.add(held.binding.request_id)
            stage = "TIMING"
            timeout = _budget(read, timing, held.binding.provider_id)
            stage = "BEGIN"
            begin(held.binding)
            # BEGIN may consume time. Reapply the same supplied C9 values at the
            # actual handoff, without renewing a deadline or selecting defaults.
            stage = "TIMING"
            timeout = _budget(read, timing, held.binding.provider_id)
            stage, attempted = "PORT", True
            raw = exchange(held.frame, timeout)
            stage = "TIMEOUT"
            if _remaining(read) <= 0:
                _refuse("UNAVAILABLE")
            stage = "VALIDATE"
            answer = _decode_and_check(held, raw)
        except TimeoutError:
            code, stage, answer = "UNAVAILABLE", "TIMEOUT", None
        except Exception as error:  # noqa: BLE001 -- Ports cannot donate identity/validation codes.
            code = _existing_code(error) if stage in {"TIMING", "VALIDATE"} else "UNAVAILABLE"
            answer = None
        except BaseException:  # Never convert process control into a fake result.
            active_control = True
            raise
        finally:
            if attempted and _cleanup(
                cancel,
                finish,
                held.binding.request_id,
                cancel_frame,
                do_cancel=answer is None,
                active_control=active_control,
            ):
                code, stage, answer = "UNAVAILABLE", "FINISH", None
        return _record(held.binding, answer, stage, completed, local_refusal, code)  # noqa: TRY300 -- Completed cleanup first.
    except Exception:  # noqa: BLE001 -- Journal/port binding failures do not release a result.
        return "UNAVAILABLE", None
    finally:
        del seen, plan, link, deadline, journal, timing
        held = answer = raw = cancel_frame = None
        exchange = cancel = finish = read = begin = completed = local_refusal = None


class OutputCheck:
    """One trusted in-process owner; a new instance is not durable replay fencing."""

    __slots__ = ("_pending", "_seen")

    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._pending = False

    def exchange_once(
        self,
        plan: PreparedCallPlan,
        link: LinkPort,
        deadline: DeadlinePort,
        journal: JournalPort,
        *,
        timing_ns: tuple[int, int, int],
    ) -> CheckedCallFacts:
        """Run once with explicit C9 values, returning only after terminal sink acceptance."""
        code, answer = "UNAVAILABLE", None
        reserved = False
        try:
            if (
                type(self) is OutputCheck
                and type(self._seen) is set
                and type(self._pending) is bool
            ):
                if not self._pending:
                    self._pending, reserved = True, True
                    code, answer = _run_closed(self._seen, plan, link, deadline, journal, timing_ns)
            else:
                code = "INPUT"
        except Exception:  # noqa: BLE001 -- Fresh fixed refusal after original aliases are dropped.
            answer = None
        finally:
            if reserved:
                self._pending = False
            del self, plan, link, deadline, journal, timing_ns
        if answer is None:
            _refuse(code)
        return answer
