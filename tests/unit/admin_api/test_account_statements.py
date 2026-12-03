"""Native peer refusal and positive original Core statement export API."""

import asyncio

import pytest

from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Original deterministic fixture.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Original native owner dependency.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest fixture.
from tests.unit.store.test_account_statements import repository
from tests.unit.store.test_portal_account_reads import deadline, income
from trader.admin.api.account_statements import AccountStatementApi, StatementRefused
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.writer_thread import WriterThread
from trader_domain.account_statement import StatementExport, StatementFormat, StatementQuery
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.risk_intent import RiskBook


@pytest.mark.parametrize("uid", [1000, 1001, 1003, -1, True])
def test_native_peer_policy_refuses_without_any_export_audit(owner: WriterThread, uid: int) -> None:
    async def scenario() -> None:
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        result = await AccountStatementApi(repository(owner)).export(
            uid,
            StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
            StatementFormat.CSV,
            deadline_ns=deadline(owner),
        )
        assert isinstance(result, StatementRefused)
        assert result.code is PortalRefusalCode.PEER_REFUSED
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [0, 1002])
def test_original_account_read_peers_receive_an_audited_exact_export(
    owner: WriterThread,
    uid: int,
) -> None:
    async def scenario() -> None:
        income(owner, 1, 100)
        result = await AccountStatementApi(repository(owner)).export(
            uid,
            StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
            StatementFormat.CSV,
            deadline_ns=deadline(owner),
        )
        assert isinstance(result, StatementExport)
        assert result.document.rows
        assert result.content_sha256 == result.document.content_sha256

    asyncio.run(scenario())


def test_immutable_expired_deadline_is_a_closed_unavailable_response(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        result = await AccountStatementApi(repository(owner)).export(
            1002,
            StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
            StatementFormat.CSV,
            deadline_ns=owner.clock.monotonic_ns(),
        )
        assert isinstance(result, StatementRefused)
        assert result.code is PortalRefusalCode.UNAVAILABLE
        assert result.detail == "SOURCE_UNAVAILABLE"

    asyncio.run(scenario())


@pytest.mark.parametrize("observer_fails", [False, True])
def test_integrity_fault_notifies_original_owner_once_and_observer_errors_stay_visible(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    observer_fails: bool,
) -> None:
    async def scenario() -> None:
        source = repository(owner)
        observed: list[str] = []
        observer_error = LookupError("synthetic original owner failure")

        async def fault(
            query: StatementQuery, export_format: StatementFormat, *, deadline_ns: int
        ) -> StatementExport:
            del query, export_format, deadline_ns
            raise AuditIntegrityError("synthetic original statement integrity detail")

        def integrity(verb: str) -> None:
            observed.append(verb)
            if observer_fails:
                raise observer_error

        monkeypatch.setattr(source, "export", fault)
        api = AccountStatementApi(source, integrity=integrity)
        query = StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200)
        if observer_fails:
            with pytest.raises(LookupError, match="synthetic original owner failure") as caught:
                await api.export(1002, query, StatementFormat.CSV, deadline_ns=deadline(owner))
            assert caught.value is observer_error
        else:
            result = await api.export(1002, query, StatementFormat.CSV, deadline_ns=deadline(owner))
            assert isinstance(result, StatementRefused)
            assert result.detail == "SOURCE_UNAVAILABLE"
            assert "integrity detail" not in repr(result)
        assert observed == ["account.statement.export"]

    asyncio.run(scenario())


@pytest.mark.parametrize("cancelled", [False, True])
def test_drained_late_integrity_failure_reaches_owner_even_after_caller_interruption(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    cancelled: bool,
) -> None:
    async def scenario() -> None:
        source = repository(owner)
        observed: list[str] = []
        late_error = AuditIntegrityError("synthetic original late audit failure")
        primary = (
            asyncio.CancelledError("original caller cancellation") if cancelled else TimeoutError()
        )

        async def fault(
            query: StatementQuery, export_format: StatementFormat, *, deadline_ns: int
        ) -> StatementExport:
            del query, export_format, deadline_ns
            raise primary from late_error

        monkeypatch.setattr(source, "export", fault)
        api = AccountStatementApi(source, integrity=observed.append)
        query = StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200)
        if cancelled:
            with pytest.raises(asyncio.CancelledError) as caught:
                await api.export(1002, query, StatementFormat.CSV, deadline_ns=deadline(owner))
            assert caught.value is primary
            assert caught.value.__cause__ is late_error
        else:
            result = await api.export(1002, query, StatementFormat.CSV, deadline_ns=deadline(owner))
            assert isinstance(result, StatementRefused)
            assert result.detail == "SOURCE_UNAVAILABLE"
        assert observed == ["account.statement.export"]

    asyncio.run(scenario())


def _reachable_exceptions(error: BaseException) -> tuple[BaseException, ...]:
    pending = [error]
    found: list[BaseException] = []
    identities: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in identities:
            continue
        identities.add(id(current))
        found.append(current)
        if current.__cause__ is not None:
            pending.append(current.__cause__)
        if current.__context__ is not None:
            pending.append(current.__context__)
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
    return tuple(found)


@pytest.mark.parametrize("cancelled", [False, True])
def test_original_interruption_retains_both_late_audit_and_observer_failure_identities(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    cancelled: bool,
) -> None:
    async def scenario() -> None:
        source = repository(owner)
        observed: list[str] = []
        late_error = AuditIntegrityError("synthetic original late audit failure")
        observer_error = LookupError("synthetic original observer failure")
        primary = asyncio.CancelledError("original cancellation") if cancelled else TimeoutError()

        async def fault(
            query: StatementQuery, export_format: StatementFormat, *, deadline_ns: int
        ) -> StatementExport:
            del query, export_format, deadline_ns
            raise primary from late_error

        def integrity(verb: str) -> None:
            observed.append(verb)
            raise observer_error

        monkeypatch.setattr(source, "export", fault)
        api = AccountStatementApi(source, integrity=integrity)
        with pytest.raises(type(primary)) as caught:
            await api.export(
                1002,
                StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=0, to_ms=200),
                StatementFormat.CSV,
                deadline_ns=deadline(owner),
            )
        assert caught.value is primary
        group = primary.__cause__
        assert isinstance(group, BaseExceptionGroup)
        assert group.exceptions[0] is late_error
        assert group.exceptions[1] is observer_error
        reachable = _reachable_exceptions(primary)
        assert any(error is late_error for error in reachable)
        assert any(error is observer_error for error in reachable)
        assert observed == ["account.statement.export"]

    asyncio.run(scenario())
