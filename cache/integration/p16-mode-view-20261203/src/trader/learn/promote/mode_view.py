"""A short-lock metadata publication of actual original Core stage reads.

Only refresh reads the original repository, outside the metadata lock. capture
is synchronous and never reads a clock, joins a queue or asserts current mode,
prospective use, live permission or atomicity with a later PAPER FULL. Core's
actual owner lifecycle must wire refresh/retire/close; this module installs no hook.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING

from trader_domain.promo_stage import Stage
from trader_domain.promotion_mode import StageUseSnapshot

if TYPE_CHECKING:
    from trader.learn.promote.models import PromotionStageAssignment
    from trader.store.repos.promotion import PromotionRepository


class StageUseViewClosedError(RuntimeError):
    """The actual owner or this metadata lifetime is already closed."""


class StageUseSourceError(ValueError):
    """An original publication contradicts its requested scope or immutable source."""


@dataclass(frozen=True, slots=True)
class _Published:
    source: StageUseSnapshot
    available: bool
    request: int


def _order(source: StageUseSnapshot) -> tuple[int, int, int]:
    return source.revision, source.current_niche_revision, source.original_audit_sequence


def _same_version_source(left: StageUseSnapshot, right: StageUseSnapshot) -> bool:
    return (
        left.version_id,
        left.niche_id,
        left.stage,
        left.stage_entered_ns,
        left.original_audit_sequence,
        left.payload_sha256,
        left.prm_record_id,
    ) == (
        right.version_id,
        right.niche_id,
        right.stage,
        right.stage_entered_ns,
        right.original_audit_sequence,
        right.payload_sha256,
        right.prm_record_id,
    )


def _original_snapshot(
    original: PromotionStageAssignment | None, version_id: str, niche_id: str
) -> StageUseSnapshot | None:
    if original is None:
        return None
    # Conversion retains actual source times, never a replacement read clock.
    incoming = StageUseSnapshot.model_validate(original.model_dump(mode="python"), strict=True)
    incoming.canonical_bytes()  # The original assignment allocation bound.
    if (incoming.version_id, incoming.niche_id) != (version_id, niche_id):
        raise StageUseSourceError("STAGE_USE_ORIGINAL_SCOPE_MISMATCH")
    return incoming


class CoreOriginalStageUseView:
    """Last actual publications, never an at-entry or financial authority cache."""

    def __init__(self, repository: PromotionRepository) -> None:
        self.repository = repository
        self._lock = Lock()
        self._closed = False
        self._retired: set[str] = set()
        self._published: dict[str, _Published] = {}
        self._requests: dict[str, int] = {}
        self._request = 0

    def _open(self) -> bool:
        # WriterThread.closed is its public synchronous lifetime metadata only.
        if self._closed or self.repository.owner.closed:
            self._closed = True
            self._published.clear()
            self._requests.clear()
            self._retired.clear()
            return False
        return True

    def capture(self, version_id: str) -> StageUseSnapshot | None:
        """Copy one immutable reference; no Store/clock/queue/scheduling occurs here."""
        with self._lock:
            if not self._open() or version_id in self._retired:
                return None
            publication = self._published.get(version_id)
            return publication.source if publication is not None and publication.available else None

    def retire(self, version_id: str) -> None:
        """Conservative local invalidation, no persisted retirement or trading effect."""
        with self._lock:
            if not self._open():
                return
            self._retired.add(version_id)
            self._published.pop(version_id, None)
            self._requests.pop(version_id, None)

    def close(self) -> None:
        """Invalidate this lifetime; never close the caller's foreign Core writer."""
        with self._lock:
            self._closed = True
            self._published.clear()
            self._requests.clear()
            self._retired.clear()

    async def refresh(
        self, version_id: str, niche_id: str, *, deadline_ns: int
    ) -> StageUseSnapshot | None:
        with self._lock:
            if not self._open():
                raise StageUseViewClosedError("STAGE_USE_VIEW_CLOSED")
            if version_id in self._retired:
                return None
            self._request += 1
            request = self._request
            self._requests[version_id] = request
        try:
            original = await self.repository.stage_assignment(
                version_id, niche_id, deadline_ns=deadline_ns
            )
            incoming = _original_snapshot(original, version_id, niche_id)
        except BaseException:
            with self._lock:
                if self._requests.get(version_id) == request:
                    current = self._published.get(version_id)
                    if current is not None:
                        self._published[version_id] = _Published(
                            current.source, available=False, request=request
                        )
                    self._requests.pop(version_id, None)
            raise
        with self._lock:
            if not self._open() or version_id in self._retired:
                return None
            return self._publish(version_id, request, incoming)

    def _publish(
        self, version_id: str, request: int, incoming: StageUseSnapshot | None
    ) -> StageUseSnapshot | None:
        """Called only after actual refresh, with the short metadata lock already held."""
        current = self._published.get(version_id)
        if incoming is None:
            if self._requests.get(version_id) == request:
                self._requests.pop(version_id, None)
                if current is not None:
                    self._published[version_id] = _Published(
                        current.source, available=False, request=request
                    )
                return None
            return current.source if current is not None and current.available else None
        if current is not None:
            old, new = _order(current.source), _order(incoming)
            if incoming.revision == current.source.revision and not _same_version_source(
                incoming, current.source
            ):
                self._published[version_id] = _Published(
                    current.source, available=False, request=request
                )
                raise StageUseSourceError("STAGE_USE_IMMUTABLE_SOURCE_CHANGED")
            if all(left <= right for left, right in zip(new, old, strict=True)) and new != old:
                return current.source if current.available else None
            if not all(left >= right for left, right in zip(new, old, strict=True)):
                self._published[version_id] = _Published(
                    current.source, available=False, request=request
                )
                raise StageUseSourceError("STAGE_USE_SOURCE_ORDER_CONTRADICTION")
            if new == old and request < current.request:
                return current.source if current.available else None
        if incoming.stage is Stage.RETIRED:
            self._retired.add(version_id)
            self._published.pop(version_id, None)
            self._requests.pop(version_id, None)
            return None
        self._published[version_id] = _Published(incoming, available=True, request=request)
        return incoming
