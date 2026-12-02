"""Bounded local FinBERT prefilter before any NEWS_ANALYST raw-text delivery.

This is the actual injected-port DATA pipeline: causal selection, same-source content dedupe,
classification, strict model/request binding and a NEWS_ANALYST-only quarantined delivery.
Neither an unavailable classifier nor an unsupported language becomes fake-neutral evidence.
No provider catalogue, availability counter, vote, brain pack or order path is imported.

The backend is owned by one prefilter. Its classify/retire transport remains the lawful,
qualified supervised CPU worker's responsibility. The separate Lab implementation supplies
synchronous local inference inside that worker; Core imports no model backend. retire confirms that
request work and pipes have ended before reuse. Its absolute
cleanup deadline is supplied by the caller, never invented or extended. Cancellation shields that
bounded retirement, preserves completed results, and exposes cleanup failures without reuse.
Actual model/runtime admission and the P9 role/nonce consumer remain OPEN.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, Protocol

from trader_domain.brain_ids import MAX_INT64
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S
from trader_domain.news_sentiment import (
    ClassificationRequest,
    ClassifiedNews,
    LogitObservation,
    NewsAnalystDelivery,
    NewsBudget,
    NewsFilterStatus,
    NewsItem,
    SeenNews,
    SentimentEvidence,
    SentimentModel,
    SentimentObservationAudit,
    SentimentUnavailable,
    classified_evidence,
    observation_audit,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from trader_domain.clock import Clock


class ClassificationPort(Protocol):
    async def classify(self, request: ClassificationRequest) -> LogitObservation:
        """One original request under request.deadline_ns; no unbounded native thread."""
        ...

    async def retire(self, request_ref: str, *, deadline_ns: int) -> None:
        """Finish this request's supervised work and pipes, including after cancellation.

        Successful return confirms retirement, not merely a requested cancellation. The
        implementation must obey the unchanged deadline and remain cancellation-cooperative.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsFilterDecision:
    item_id: str
    source_id: str
    content_sha256: str
    status: NewsFilterStatus
    unavailable_reason: SentimentUnavailable | None = None


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class NewsFilterBatch:
    """Completed DATA survives cancellation/failure; pending raw text stays quarantined."""

    state: Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"]
    delivery: NewsAnalystDelivery
    decisions: tuple[NewsFilterDecision, ...]
    completed: tuple[SentimentEvidence, ...]
    late_observations: tuple[SentimentObservationAudit, ...]
    accepted: tuple[SeenNews, ...]
    pending: tuple[NewsItem, ...]


class NewsFilterError(RuntimeError):
    def __init__(
        self,
        partial: NewsFilterBatch,
        error: BaseException | None,
        retirement_error: BaseException | None,
    ) -> None:
        super().__init__(
            "news classifier failed; completed DATA retained; original errors attached"
        )
        self.partial, self.error, self.retirement_error = partial, error, retirement_error


class NewsFilterCancelledError(asyncio.CancelledError):
    def __init__(
        self, partial: NewsFilterBatch, retirement_error: BaseException | None = None
    ) -> None:
        super().__init__("news classifier cancelled; completed DATA retained")
        self.partial, self.retirement_error = partial, retirement_error


@dataclass(frozen=True, slots=True)
class _Attempt:
    evidence: SentimentEvidence | None
    late_observation: SentimentObservationAudit | None
    error: BaseException | None
    retirement_error: BaseException | None
    cancelled: bool
    deadline: bool


def _native_time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("news time/deadline must be an int in the native range")
    return value


def _decision(
    item: NewsItem, status: NewsFilterStatus, unavailable: SentimentUnavailable | None = None
) -> NewsFilterDecision:
    return NewsFilterDecision(
        item_id=item.item_id,
        source_id=item.source_id,
        content_sha256=item.content_sha256,
        status=status,
        unavailable_reason=unavailable,
    )


class NewsSentimentPrefilter:
    """One caller-owned classification port, explicit budgets and no hidden history or locks."""

    def __init__(
        self,
        backend: ClassificationPort | None,
        model: SentimentModel | None,
        clock: Clock,
        *,
        budget: NewsBudget,
        unavailable_reason: SentimentUnavailable | None = None,
    ) -> None:
        if type(budget) is not NewsBudget:
            raise TypeError("an explicit native NewsBudget is required")
        if model is not None and type(model) is not SentimentModel:
            raise TypeError("a native sentiment model is required")
        if unavailable_reason is not None and type(unavailable_reason) is not SentimentUnavailable:
            raise TypeError("unavailable reason must be closed DATA")
        self._backend, self._model, self._clock, self._budget = backend, model, clock, budget
        self._unavailable = unavailable_reason
        if self._unavailable is None:
            if backend is None:
                self._unavailable = SentimentUnavailable.NO_BACKEND
            elif model is None:
                self._unavailable = SentimentUnavailable.ASSET_NOT_ACQUIRED
        self._active = False
        self._retirement_failed = False

    def _now(self) -> int:
        return _native_time(self._clock.monotonic_ns())

    async def _retire(
        self, request: ClassificationRequest, cleanup_deadline_ns: int
    ) -> tuple[bool, BaseException | None]:
        backend = self._backend
        if backend is None:
            raise RuntimeError("actual classifier backend is unavailable")

        async def bounded() -> None:
            remaining = cleanup_deadline_ns - self._now()
            if remaining <= 0:
                raise TimeoutError("original news retirement deadline expired")
            async with asyncio.timeout(remaining / NS_PER_S):
                await backend.retire(request.request_ref, deadline_ns=cleanup_deadline_ns)
            if self._now() >= cleanup_deadline_ns:
                raise TimeoutError("news retirement completed after its original deadline")

        task = asyncio.create_task(bounded())
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
            except Exception:  # noqa: BLE001 - observe the owned task's original error below.
                break  # The original retirement error is observed below.
        try:
            task.result()
        except BaseException as error:  # noqa: BLE001 - retain cancellation and all cleanup failures.
            self._retirement_failed = True
            return cancelled, error
        return cancelled, None

    async def _classify(self, request: ClassificationRequest, cleanup_deadline_ns: int) -> _Attempt:
        backend = self._backend
        if backend is None:
            raise RuntimeError("actual classifier backend is unavailable")
        evidence: SentimentEvidence | None = None
        late_observation: SentimentObservationAudit | None = None
        error: BaseException | None = None
        cancelled = deadline = False
        remaining = request.deadline_ns - self._now()
        if remaining <= 0:
            return _Attempt(
                evidence=None,
                late_observation=None,
                error=None,
                retirement_error=None,
                cancelled=False,
                deadline=True,
            )
        boundary = asyncio.timeout(remaining / NS_PER_S)
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("news classification requires its owning async task")
        cancellations = owner.cancelling()
        try:
            async with boundary:
                observation = await backend.classify(request)
            # Timeout removes its own cancellation on exit. A backend may validly return a
            # just-completed result while swallowing caller cancellation; the batch must stop.
            cancelled = owner.cancelling() > cancellations
            returned_mono = self._now()
            returned_utc = _native_time(self._clock.now_utc_ns())
            audit = observation_audit(
                request,
                observation,
                returned_utc_ns=returned_utc,
                returned_mono_ns=returned_mono,
            )
            if boundary.expired() or returned_mono >= request.deadline_ns:
                late_observation = audit
                deadline = True
            else:
                evidence = classified_evidence(
                    request,
                    observation,
                    completed_utc_ns=returned_utc,
                    completed_mono_ns=returned_mono,
                )
                # Conversion/validation also finishes under the original request deadline.
                completed = self._now()
                if completed >= request.deadline_ns:
                    late_observation = audit
                    evidence, deadline = None, True
                else:
                    evidence = replace(
                        evidence,
                        completed_mono_ns=completed,
                        completed_utc_ns=_native_time(self._clock.now_utc_ns()),
                    )
        except asyncio.CancelledError as fault:
            error, cancelled = fault, True
        except TimeoutError as fault:
            if boundary.expired():
                deadline = True
            else:
                error = fault
        except BaseException as fault:  # noqa: BLE001 - retire before exposing the original failure.
            error = fault
        retirement_cancelled, retirement_error = await self._retire(request, cleanup_deadline_ns)
        return _Attempt(
            evidence,
            late_observation,
            error,
            retirement_error,
            cancelled or retirement_cancelled,
            deadline,
        )

    async def process(  # noqa: C901, PLR0912, PLR0915 - one bounded ordered batch
        self,
        items: Sequence[NewsItem],
        *,
        as_of_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
        seen: Sequence[SeenNews] = (),
    ) -> NewsFilterBatch:
        """Classify then select; return only a typed NEWS_ANALYST raw-text delivery.

        Preserve caller order, retain neutral items, and dedupe same-source identical content.
        Previously accepted history from after this cutoff cannot alter a historical replay.
        Cleanup failure refuses reuse; cancellation/failure exposes immutable completed results.
        The actual consumer must still recheck this delivery's unchanged deadline and I-2 role.
        """
        if self._active or self._retirement_failed:
            raise RuntimeError("news classifier is busy or its retirement is unproven")
        _native_time(as_of_utc_ns)
        _native_time(deadline_ns)
        if _native_time(cleanup_deadline_ns) < deadline_ns:
            raise ValueError("cleanup deadline cannot precede the original request deadline")
        if len(items) > self._budget.max_items or len(seen) > self._budget.max_history_items:
            raise ValueError("news batch/history exceeds its caller item budget")
        if any(type(item) is not NewsItem for item in items) or any(
            type(row) is not SeenNews for row in seen
        ):
            raise TypeError("news items/history must be native DATA")
        source = tuple(items)
        known = {row.identity for row in seen if row.accepted_utc_ns <= as_of_utc_ns}
        decisions: list[NewsFilterDecision] = []
        selected: list[ClassifiedNews] = []
        completed: list[SentimentEvidence] = []
        late_observations: list[SentimentObservationAudit] = []
        accepted: list[SeenNews] = []

        def batch(
            state: Literal["COMPLETE", "DEADLINE", "CANCELLED", "FAILED"],
            pending: tuple[NewsItem, ...],
        ) -> NewsFilterBatch:
            return NewsFilterBatch(
                state=state,
                delivery=NewsAnalystDelivery(
                    as_of_utc_ns=as_of_utc_ns, deadline_ns=deadline_ns, items=tuple(selected)
                ),
                decisions=tuple(decisions),
                completed=tuple(completed),
                late_observations=tuple(late_observations),
                accepted=tuple(accepted),
                pending=pending,
            )

        self._active = True
        try:
            for index, item in enumerate(source):
                if self._now() >= deadline_ns:
                    return batch("DEADLINE", source[index:])
                if item.received_utc_ns > as_of_utc_ns:
                    decisions.append(_decision(item, NewsFilterStatus.AFTER_CUTOFF))
                    continue
                if item.identity in known:
                    decisions.append(_decision(item, NewsFilterStatus.DUPLICATE))
                    continue
                if len(item.text) > self._budget.max_item_chars:
                    decisions.append(_decision(item, NewsFilterStatus.INPUT_BUDGET))
                    continue
                if self._unavailable is not None:
                    decisions.append(
                        _decision(item, NewsFilterStatus.UNAVAILABLE, self._unavailable)
                    )
                    continue
                model = self._model
                if model is None:
                    raise RuntimeError("actual classifier model is unavailable")
                if item.language.split("-", 1)[0].casefold() != model.language.casefold():
                    decisions.append(_decision(item, NewsFilterStatus.UNSUPPORTED_LANGUAGE))
                    continue
                if len(selected) >= self._budget.max_selected_items:
                    decisions.append(_decision(item, NewsFilterStatus.SELECTION_BUDGET))
                    continue
                request = ClassificationRequest(
                    item=item,
                    model=model,
                    as_of_utc_ns=as_of_utc_ns,
                    deadline_ns=deadline_ns,
                )
                if len(canonical_bytes(request.to_record())) > self._budget.max_wire_bytes:
                    decisions.append(_decision(item, NewsFilterStatus.INPUT_BUDGET))
                    continue
                attempt = await self._classify(request, cleanup_deadline_ns)
                if attempt.late_observation is not None:
                    late_observations.append(attempt.late_observation)
                if attempt.evidence is not None:
                    result = attempt.evidence
                    completed.append(result)
                    candidate = ClassifiedNews(item=item, evidence=result)
                    delivery = NewsAnalystDelivery(
                        as_of_utc_ns=as_of_utc_ns,
                        deadline_ns=deadline_ns,
                        items=(*selected, candidate),
                    )
                    if len(delivery.to_bytes()) > self._budget.max_wire_bytes:
                        decisions.append(_decision(item, NewsFilterStatus.SELECTION_BUDGET))
                    else:
                        selected.append(candidate)
                        known.add(item.identity)
                        accepted.append(
                            SeenNews(
                                source_id=item.source_id,
                                content_sha256=item.content_sha256,
                                accepted_utc_ns=result.completed_utc_ns,
                            )
                        )
                        decisions.append(_decision(item, NewsFilterStatus.CLASSIFIED))
                else:
                    status = NewsFilterStatus.ERROR
                    if attempt.cancelled:
                        status = NewsFilterStatus.CANCELLED
                    elif attempt.deadline:
                        status = NewsFilterStatus.DEADLINE
                    decisions.append(_decision(item, status))
                pending = source[index + 1 :]
                if attempt.cancelled:
                    raise NewsFilterCancelledError(
                        batch("CANCELLED", pending), attempt.retirement_error
                    ) from attempt.error
                if attempt.error is not None or attempt.retirement_error is not None:
                    raise NewsFilterError(
                        batch("FAILED", pending), attempt.error, attempt.retirement_error
                    ) from (
                        attempt.error if attempt.error is not None else attempt.retirement_error
                    )
                if attempt.deadline:
                    return batch("DEADLINE", pending)
            return batch("COMPLETE", ())
        finally:
            self._active = False
