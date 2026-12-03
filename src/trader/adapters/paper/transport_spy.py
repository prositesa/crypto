"""Bounded BT22 observations of the original owned HTTP read transports.

The caller transfers each transport to one role wrapper and closes that wrapper. The wrapper
delegates the original lifecycle; it creates no connection, task, queue or retry. Its policy
check is the original origin/TLS check on the origin alone, never a prepared signed request.
Only SpyRequest DATA is retained. A recording limit or a path outside that DATA grammar leaves
the wire operation unchanged and makes this trace unusable for exit facts.

These observations cover the transports the caller actually attaches. Missing roles and missing
external evidence stay unknown in the original facts kernel; this is no mode or LIVE authority.
"""

from collections.abc import Iterable

from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpTransport,
    RequestRefusedError,
    TransportSettings,
)
from trader.adapters.base.transport.wire import session_origin
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.phase13_exit import MAX_COUNT, Phase13ExitFacts
from trader_domain.phase13_exit_facts import (
    RequestAudit,
    RequestOrigin,
    SpyRequest,
    assemble_exit_facts,
    audit_requests,
)
from trader_domain.venue_write_binding import WriteRow


class IncompleteTraceError(RuntimeError):
    """At least one original request could not be retained in this bounded trace."""


class TransportSpy:
    """One caller-scoped trace, shared by separately owned PAPER/SHADOW/calibration wrappers."""

    __slots__ = ("_complete", "_max_requests", "_requests")

    def __init__(self, *, max_requests: int) -> None:
        if type(max_requests) is not int or not 1 <= max_requests <= MAX_COUNT:
            raise ValueError("max_requests must be a positive native count")
        self._max_requests = max_requests
        self._requests: list[SpyRequest] = []
        self._complete = True

    @property
    def requests(self) -> tuple[SpyRequest, ...]:
        """Captured metadata only, in original send-attempt order."""
        return tuple(self._requests)

    @property
    def complete(self) -> bool:
        """Whether every attached send attempt fit this trace's size and DATA grammar."""
        return self._complete

    def own_transport(
        self,
        owned_transport: HttpTransport,
        *,
        origin: RequestOrigin,
        settings: TransportSettings,
    ) -> "SpyTransport":
        """Transfer a transport to one role; do not share or use the inner transport afterwards.

        ``settings`` must be that original transport's settings. The returned wrapper owns its
        ``aclose`` lifecycle; separate roles receive separate owned transports, not aliases.
        """
        return SpyTransport(self, owned_transport, origin=origin, settings=settings)

    def record(self, origin: RequestOrigin, request: HttpRequest, *, allowed: bool) -> None:
        """Observe the three public routing fields without touching query/header values."""
        if len(self._requests) >= self._max_requests:
            self._complete = False
            return
        try:
            row = SpyRequest(origin, request.method.value, request.path, policy_allowed=allowed)
        except ValueError:
            # SpyRequest is deliberately narrower than the original wire path grammar.
            # Missing DATA is visible to the audit, never a new wire refusal.
            self._complete = False
            return
        self._requests.append(row)

    def audit_requests(self, write_rows: Iterable[WriteRow]) -> RequestAudit:
        """Judge the complete trace with the caller's actual venue write rows."""
        if not self._complete:
            raise IncompleteTraceError("incomplete transport trace cannot attest exit counts")
        return audit_requests(self.requests, write_rows)

    def assemble_exit_facts(
        self,
        *,
        write_rows: Iterable[WriteRow],
        twin_collisions: int | None,
        labels: Iterable[CalibrationLabel | None] | None,
        setting_keys: Iterable[str] | None,
        paper_to_account_paths: int | None,
        gap_replay_goldens_green: bool | None,
    ) -> Phase13ExitFacts:
        """Use the original facts kernel; every external source is explicit and may be unknown."""
        return assemble_exit_facts(
            audit=self.audit_requests(write_rows),
            twin_collisions=twin_collisions,
            labels=labels,
            setting_keys=setting_keys,
            paper_to_account_paths=paper_to_account_paths,
            gap_replay_goldens_green=gap_replay_goldens_green,
        )


class SpyTransport:
    """The original HttpTransport seam with role-bound metadata observation."""

    __slots__ = ("_origin", "_owned_transport", "_settings", "_spy")

    def __init__(
        self,
        spy: TransportSpy,
        owned_transport: HttpTransport,
        *,
        origin: RequestOrigin,
        settings: TransportSettings,
    ) -> None:
        self._spy = spy
        self._owned_transport = owned_transport
        self._origin = origin
        self._settings = settings

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        try:
            session_origin(request.origin, self._settings)
        except RequestRefusedError:
            self._spy.record(self._origin, request, allowed=False)
            raise
        self._spy.record(self._origin, request, allowed=True)
        return await self._owned_transport.send(request, deadlines)

    async def aclose(self) -> None:
        """Delegate the owned original lifecycle, including cancellation and visible errors."""
        await self._owned_transport.aclose()
