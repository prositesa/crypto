"""One neutral PAPER account read port and its typed caller refusals.

This is an injected contract, not a bound reader or a source of account facts.
A concrete provider must capture the caller-owned native max_source_bytes and
raw-admission resource in its constructor, retain the SAME already-opened
repository/service lifetime, and delegate read_frame to ONE account_page job.
No source budget is inferred from the requested data or its measured length.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from trader_domain.venue_models import VenueScope


class PaperAccountReadLimitError(ValueError):
    """The caller's original source or selected-frame budget cannot admit this read."""


class PaperAccountCursorChangedError(ValueError):
    """Valid caller continuation no longer describes the original source cut (409)."""


class PaperAccountUnknownScopeError(ValueError):
    """No original configured or retained PAPER scope matches this selection (400)."""


class PaperAccountUnavailableError(RuntimeError):
    """The original PAPER owner/service cannot currently serve this read (503)."""


class PaperAccountReadPort(Protocol):
    """Public frames from one original PAPER owner; no implicit scope or budget.

    Implementations use the unchanged caller H for source reads, validation,
    byte admission and settlement. An unavailable owner is distinct from an
    unknown requested scope. Typed read refusals must be handled before generic
    malformed-input ValueError. Original AuditIntegrityError and TimeoutError
    propagate unchanged; no digest, protocol or DATA copy grants authority.
    """

    async def admitted_scopes(self, *, deadline_ns: int) -> tuple[VenueScope, ...]:
        """Enumerate only the original opened repository's admitted PAPER scopes.

        No default scope or new account/repository/reader is constructed.
        """
        ...

    async def read_frame(
        self,
        scope: VenueScope,
        *,
        after_sequence: int,
        limit: int,
        expected_cut_sha256: str | None,
        max_frame_bytes: int,
        deadline_ns: int,
    ) -> bytes:
        """Return ONE selected public frame, never an internal FinancialCut dump.

        The implementation's captured native source budget remains mandatory.
        Current verified cut/request mismatch is CursorChanged after native
        validation; invalid transport binding remains malformed ValueError.
        """
        ...
