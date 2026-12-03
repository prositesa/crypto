"""Contiguous original PAPER ENTRY DATA recovery into one Core Audit FULL per page.

The concrete source owns its Page/row grammar. Core progress is independent of
any PAPER consumer cursor, including a higher cursor after restoring older Core
history. No scheduler, financial writer, second source reader or debt-clear
permission is provided here. Native ACK integration remains explicitly pending.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.learn_entry import (
    EntrySourceAnchor,
    EntrySourceHole,
    EntrySourceReceipt,
    StoredEntrySourceProgress,
    entry_source_anchor,
)
from trader.store.repos.paper_entry_used import (
    EntryUsedMissingLocator,
    EntryUsedNonEntry,
    EntryUsedSourceEntry,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_entry import LearnEntryRepository
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage, EntryUsedSourceRow


@dataclass(frozen=True, slots=True)
class EntryUsedRecoveryResult:
    progress: StoredEntrySourceProgress
    acknowledgement: Literal["ACK_PENDING"] = "ACK_PENDING"


@dataclass(frozen=True, slots=True)
class _Page:
    source_path: str
    request_sha256: str
    request_bytes: int
    after: EntrySourceAnchor | None
    head: EntrySourceAnchor | None
    through: EntrySourceAnchor | None
    held: EntrySourceHole | None
    prefix: tuple[EntryUsedSourceRow, ...]


def _positive(value: int) -> int:
    if type(value) is not int or not 1 <= value <= INT64_MAX:
        raise RepositoryError("ENTRY_RECOVERY_EXPLICIT_RESOURCE_BOUND_REQUIRED")
    return value


class EntryUsedRecovery:
    def __init__(
        self, repository: LearnEntryRepository, *, max_page_rows: int, max_page_bytes: int
    ) -> None:
        self.repository = repository
        self.max_page_rows = _positive(max_page_rows)
        self.max_page_bytes = _positive(max_page_bytes)

    async def capture(
        self, *, source_path: Path, deadline_ns: int
    ) -> StoredEntrySourceProgress | None:
        return await self.repository.source_progress(
            source_path=source_path.as_posix(), deadline_ns=deadline_ns
        )

    def _page(self, page: EntryUsedSourcePage, expected: StoredEntrySourceProgress | None) -> _Page:
        if page.database_path.name != "paper.db" or len(page.rows) > self.max_page_rows:
            raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_PAGE_BOUND_REQUIRED")
        after, head = (
            entry_source_anchor(page.after_event),
            entry_source_anchor(page.source_head_event),
        )
        position = 0 if after is None else after.sequence
        if position != page.after_sequence:
            raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_AFTER_REQUIRED")
        source_path = page.database_path.as_posix()
        if expected is not None and expected.source_path != source_path:
            raise RepositoryConflictError("ENTRY_RECOVERY_ORIGINAL_DATABASE_CHANGED")
        prefix = []
        held = None
        through = after
        anchors = []
        for row in page.rows:
            if not isinstance(
                row, EntryUsedNonEntry | EntryUsedMissingLocator | EntryUsedSourceEntry
            ):
                raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_ROW_REQUIRED")
            event = entry_source_anchor(row.event)
            if event is None or event.sequence != position + 1:
                raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_CONTIGUOUS_PREFIX_REQUIRED")
            position = event.sequence
            anchors.append(event.document())
            if held is not None:
                continue
            if isinstance(row, EntryUsedMissingLocator):
                held = EntrySourceHole(event, row.reason, row.risk_record_hash)
                continue
            prefix.append(row)
            through = event
        head_sequence = 0 if head is None else head.sequence
        if (
            position != page.through_sequence
            or not page.after_sequence <= position <= head_sequence
        ):
            raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_HEAD_REQUIRED")
        if not page.rows and position != head_sequence:
            raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_PREFIX_MISSING")
        request = canonical_bytes(
            {
                "source_path": source_path,
                "previous_core": None if expected is None else asdict(expected.audit),
                "after": None if after is None else after.document(),
                "head": None if head is None else head.document(),
                "through_sequence": page.through_sequence,
                "events": anchors,
            }
        )
        if len(request) > self.max_page_bytes:
            raise RepositoryError("ENTRY_RECOVERY_PAGE_ALLOCATION_LIMIT")
        return _Page(
            source_path,
            sha256(request).hexdigest(),
            len(request),
            after,
            head,
            through,
            held,
            tuple(prefix),
        )

    async def retain_page(
        self,
        page: EntryUsedSourcePage,
        *,
        expected: StoredEntrySourceProgress | None,
        deadline_ns: int,
    ) -> EntryUsedRecoveryResult:
        original = self._page(page, expected)
        repo = self.repository

        def write(writer: WriterConnection) -> EntryUsedRecoveryResult:
            with writer.transaction():
                completed = repo.source_completed_pending(
                    writer,
                    source_path=original.source_path,
                    request_sha256=original.request_sha256,
                    deadline_ns=deadline_ns,
                )
                if completed is not None:
                    return EntryUsedRecoveryResult(completed)
                repo._deadline(deadline_ns)  # noqa: SLF001 -- Same owned repository horizon, never renewed.
                current = repo.source_progress_pending(
                    writer, source_path=original.source_path, deadline_ns=deadline_ns
                )
                actual = None if current is None else current.audit
                prior = None if expected is None else expected.audit
                if actual != prior:
                    raise RepositoryConflictError("ENTRY_SOURCE_CORE_PROGRESS_CAS_LOST")
                if original.after != (None if current is None else current.through):
                    raise RepositoryConflictError("ENTRY_SOURCE_ORIGINAL_AFTER_ANCHOR_CHANGED")
                if (
                    current is not None
                    and current.through == original.through
                    and current.held == original.held
                ):
                    # A repeated hole cannot create an endlessly growing cursor
                    # or clear debt merely because later non-entry rows exist.
                    return EntryUsedRecoveryResult(current)
                receipts = []
                spent = original.request_bytes
                for row in original.prefix:
                    if not isinstance(row, EntryUsedSourceEntry):
                        continue
                    repo._deadline(deadline_ns)  # noqa: SLF001 -- A completed ENTRY cannot renew a NEW page traversal.
                    saved = repo.retain_pending(
                        writer,
                        intent=row.intent,
                        verdict=row.verdict,
                        approval=row.approval,
                        risk_record=row.risk_record,
                        dispatch=row.dispatch,
                        origin_json=row.origin_json,
                        deadline_ns=deadline_ns,
                    )
                    repo._deadline(deadline_ns)  # noqa: SLF001 -- Recheck the same page horizon after the actual ENTRY settles.
                    spent += len(saved.source_json)
                    if spent > self.max_page_bytes:
                        raise RepositoryError("ENTRY_RECOVERY_PAGE_ALLOCATION_LIMIT")
                    event = entry_source_anchor(row.event)
                    if event is None:
                        raise RepositoryError("ENTRY_RECOVERY_ORIGINAL_ENTRY_EVENT_REQUIRED")
                    receipts.append(EntrySourceReceipt(event, row.risk_audit_sequence, saved))
                progress = repo.advance_source_pending(
                    writer,
                    source_path=original.source_path,
                    expected=prior,
                    request_sha256=original.request_sha256,
                    after=original.after,
                    captured_head=original.head,
                    through=original.through,
                    held=original.held,
                    entries=tuple(receipts),
                    deadline_ns=deadline_ns,
                )
                if spent + len(progress.progress_json) > self.max_page_bytes:
                    raise RepositoryError("ENTRY_RECOVERY_PAGE_ALLOCATION_LIMIT")
                repo._deadline(deadline_ns)  # noqa: SLF001 -- Final native effect check before the same original COMMIT.
                return EntryUsedRecoveryResult(progress)

        return await repo._run(write)  # noqa: SLF001 -- Reuse the same original Core job settlement/cancellation lifetime.
