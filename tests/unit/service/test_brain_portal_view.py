"""Original Journal/Admin/AccountBook/signin mechanics; synthetic private DATA.

The producer is deliberately unhooked. No test calls a provider/CLI, supplies a
current identity observation, forges canary readiness or authenticates uid1002.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from dataclasses import dataclass
from types import FunctionType, MethodType
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain import test_admin as native
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.record_builders import MODEL
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, hello
from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.providers_state import ProviderBook
from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service.brain_portal_view import BrainPortalProjection
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import EmailState, IdentityReason
from trader_domain.brain_portal_view import (
    PortalRead,
    PrivateProjectionRefusedError,
    private_view_bytes,
)
from trader_domain.brain_records import AdminVerb, ProviderBookState
from trader_domain.brain_wire import SignInState
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path
    from types import FrameType

    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.runtime import Session
    from trader.sys.service.brain_admin import BrainAdmin, SettingsFile

_DEVICE_CODE = "ABCD-1234"


@dataclass
class _SignInData:
    clock: ManualClock
    journal: BrainJournal
    runtime: BrainRuntime
    files: SettingsFile
    controller: BrainAdmin
    session: Session
    account: str
    sid: str
    projection: BrainPortalProjection

    def query(self) -> PortalRead:
        return PortalRead(provider_id=P, account_id=self.account, session_id=self.sid)


@contextmanager
def _signin(tmp_path: Path) -> Iterator[_SignInData]:
    with native.owners(tmp_path, accounts.model_base()) as (
        _base,
        clock,
        journal,
        runtime,
        files,
        controller,
    ):
        account = accounts.add(controller)
        session = runtime.attach(1131, hello(), Channel(journal))
        started = accounts.applied(
            controller.handle(native.action(AdminVerb.SIGNIN_START, account=account))
        )
        assert started.session_id is not None
        sid = started.session_id
        runtime.signin_event(
            session,
            accounts.event(
                sid,
                account,
                user_code=_DEVICE_CODE,
                needs_paste=False,
                expires_utc_ns=clock.now_utc_ns() + NS_PER_S,
            ),
        )
        yield _SignInData(
            clock,
            journal,
            runtime,
            files,
            controller,
            session,
            account,
            sid,
            BrainPortalProjection(runtime, files),
        )


def _disk(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()
    }


def test_read_uses_actual_human_models_and_full_native_accounts_without_mutation(
    tmp_path: Path,
) -> None:
    with native.owners(tmp_path, accounts.model_base()) as (
        _base,
        _clock,
        journal,
        runtime,
        files,
        controller,
    ):
        active = native.enable_through_admin(controller, files)
        other = accounts.add(controller)
        projection = BrainPortalProjection(runtime, files)
        before = (_disk(tmp_path), journal.tip, files.generation, tuple(runtime._outbox))
        view = projection.read(PortalRead(provider_id=P, account_id=other))
        after = (_disk(tmp_path), journal.tip, files.generation, tuple(runtime._outbox))
        assert before == after
        assert view.total_accounts == 2
        assert tuple(row.account_id for row in view.accounts) == (other,)
        assert view.active is not None
        assert view.active.account_id == active
        assert view.accounts[0].last_state is not None
        assert view.accounts[0].last_state.state is ProviderBookState.NEW
        assert view.models.forecaster == MODEL
        assert view.settings.sha256 == files.current_digest
        assert view.settings.record_hash == files.record_hash
        assert view.journal_tip == journal.tip
        assert view.journal_tip != view.settings.record_hash
        assert view.dispatch_capability == "UNVERIFIED"
        assert view.models.available_models == "UNKNOWN"
        assert view.accounts[0].identity.email_state is EmailState.UNKNOWN
        assert view.accounts[0].identity.reason is IdentityReason.NO_OBSERVATION
        assert view.accounts[0].identity.email is None
        assert b"identity_generation" not in private_view_bytes(view)


def test_account_pages_preserve_every_actual_row_and_refuse_stale_cursor(
    tmp_path: Path,
) -> None:
    with native.owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        expected = tuple(sorted(accounts.add(controller) for _ in range(3)))
        projection = BrainPortalProjection(runtime, files)
        first = projection.read(PortalRead(provider_id=P, page_size=1))
        assert first.accounts[0].account_id == expected[0]
        assert first.next_after_account_id == expected[0]
        second_query = PortalRead(
            provider_id=P,
            page_size=2,
            after_account_id=first.next_after_account_id,
            expected_journal_tip=first.journal_tip,
        )
        second = projection.read(second_query)
        assert tuple(row.account_id for row in second.accounts) == expected[1:]
        assert second.next_after_account_id is None
        assert first.total_accounts == second.total_accounts == 3
        tip = journal.tip
        added = accounts.add(controller)
        with pytest.raises(PrivateProjectionRefusedError):
            projection.read(second_query)
        current = projection.read(PortalRead(provider_id=P))
        assert current.total_accounts == 4
        assert added in tuple(row.account_id for row in current.accounts)
        assert current.journal_tip != tip


@pytest.mark.parametrize("elapsed", [NS_PER_S - 1, NS_PER_S])
def test_official_challenge_expiry_is_display_only_at_actual_clock_boundary(
    tmp_path: Path, elapsed: int
) -> None:
    with _signin(tmp_path) as data:
        query = data.query()
        native_before = data.runtime.signin_view(data.sid)
        before = (_disk(tmp_path), tuple(data.runtime._outbox), data.runtime.budget.view(P))
        data.clock.advance_ns(elapsed)
        view = data.projection.read(query)
        native_after = data.runtime.signin_view(data.sid)
        after = (_disk(tmp_path), tuple(data.runtime._outbox), data.runtime.budget.view(P))
        assert native_before == native_after
        assert before == after
        assert view.signin is not None
        assert view.signin.state is SignInState.WAITING_USER
        assert view.signin.challenge_expired is (elapsed == NS_PER_S)
        assert view.signin.url == (None if elapsed == NS_PER_S else accounts.ALLOWED_URL)
        assert view.signin.user_code == (None if elapsed == NS_PER_S else _DEVICE_CODE)
        assert accounts.ALLOWED_URL not in repr(view) + repr(view.signin)
        assert _DEVICE_CODE not in repr(view) + repr(view.signin)


@pytest.mark.parametrize("final", [SignInState.CANCELLED, SignInState.EXPIRED])
def test_original_final_signin_event_clears_private_challenge(
    tmp_path: Path, final: SignInState
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(
            data.session,
            accounts.event(
                data.sid,
                data.account,
                state=final,
                url=None,
                user_code=None,
                needs_paste=False,
            ),
        )
        native_view = data.runtime.signin_view(data.sid)
        before = data.journal.tip
        view = data.projection.read(data.query())
        assert data.runtime.signin_view(data.sid) == native_view
        assert data.journal.tip == before
        assert view.signin is not None
        assert view.signin.state is final
        assert (view.signin.url, view.signin.user_code, view.signin.needs_paste) == (
            None,
            None,
            False,
        )


@pytest.mark.parametrize("mismatch", ["provider", "account", "sid"])
def test_selector_never_relabels_a_different_native_signin_scope(
    tmp_path: Path, mismatch: str
) -> None:
    with _signin(tmp_path) as data:
        other = accounts.add(data.controller)
        fields = data.query().model_dump(mode="python")
        if mismatch == "provider":
            fields["provider_id"] = ProviderId.CODEX_CLI
        elif mismatch == "account":
            fields["account_id"] = other
        else:
            fields["session_id"] = signin_session_id_of(P, other, data.journal.tip)
        query = PortalRead.model_validate(fields, strict=True)
        before = _disk(tmp_path)
        with pytest.raises(PrivateProjectionRefusedError) as refused:
            data.projection.read(query)
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert healthy.signin.account_id == data.account
        assert healthy.signin.session_id == data.sid
        assert _disk(tmp_path) == before
        assert accounts.ALLOWED_URL not in str(refused.value)
        assert _DEVICE_CODE not in str(refused.value)


def test_real_human_settings_generation_change_refuses_an_old_selected_generation(
    tmp_path: Path,
) -> None:
    with native.owners(tmp_path) as (_base, _clock, _journal, runtime, files, controller):
        projection = BrainPortalProjection(runtime, files)
        before = projection.read(PortalRead(provider_id=P))
        applied = controller.handle(native.request(files))
        assert type(applied) is aw.AdminStateV2
        with pytest.raises(PrivateProjectionRefusedError):
            projection.read(
                PortalRead(
                    provider_id=P,
                    expected_settings_generation=before.settings.generation,
                )
            )
        current = projection.read(PortalRead(provider_id=P))
        assert current.settings.generation == before.settings.generation + 1
        assert current.settings.sha256 != before.settings.sha256


def test_real_journal_change_during_original_signin_read_refuses_mixed_snapshot(
    tmp_path: Path,
) -> None:
    with _signin(tmp_path) as data:
        operation = data.runtime.signin_view
        assert type(operation) is MethodType
        assert operation.__self__ is data.runtime
        definition = operation.__func__
        assert isinstance(definition, FunctionType)
        assert definition is BrainRuntime.__dict__["signin_view"]
        original_code = definition.__code__
        previous = sys.getprofile()
        added: list[str] = []

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if (
                event == "call"
                and frame.f_code is original_code
                and frame.f_locals.get("self") is data.runtime
                and not added
            ):
                added.append("IN_PROGRESS_DATA")
                added[0] = accounts.add(data.controller)

        before = data.journal.tip
        sys.setprofile(observe)
        try:
            try:
                data.projection.read(data.query())
            except PrivateProjectionRefusedError as caught:
                refusal: PrivateProjectionRefusedError | None = caught
            else:
                refusal = None
        finally:
            sys.setprofile(previous)
        after = data.journal.tip
        healthy = data.projection.read(data.query())
        assert sys.getprofile() is previous
        assert type(refusal) is PrivateProjectionRefusedError
        assert before != after
        assert len(added) == 1
        assert healthy.total_accounts == 2
        assert healthy.signin is not None


@pytest.mark.parametrize("change", ["clock_owner", "signin_operation"])
def test_current_original_owner_and_defining_operation_are_rechecked_on_reads(
    tmp_path: Path, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _signin(tmp_path) as data:
        calls: list[str] = []
        original = BrainRuntime.signin_view

        def substituted(owner: BrainRuntime, sid: str) -> object:
            calls.append("SUBSTITUTED_DATA")
            return original(owner, sid)

        with monkeypatch.context() as changed:
            if change == "clock_owner":
                changed.setattr(data.runtime, "clock", ManualClock(data.clock.now_utc_ns()))
            else:
                changed.setattr(BrainRuntime, "signin_view", substituted)
            before = _disk(tmp_path)
            with pytest.raises(PrivateProjectionRefusedError):
                data.projection.read(data.query())
            after = _disk(tmp_path)
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert data.runtime.clock is data.clock
        assert BrainRuntime.signin_view is original
        assert before == after
        assert calls == []


def test_closed_actual_settings_owner_refuses_instead_of_empty_success(tmp_path: Path) -> None:
    with native.owners(tmp_path) as (_base, _clock, journal, runtime, files, _controller):
        projection = BrainPortalProjection(runtime, files)
        tip = journal.tip
        files.close()
        with pytest.raises(PrivateProjectionRefusedError):
            projection.read(PortalRead(provider_id=P))
        assert journal.tip == tip


def test_constructed_selector_is_validated_before_serialization_without_private_input_echo(
    tmp_path: Path,
) -> None:
    marker = "PRIVATE_QUERY_INPUT_DATA"
    with native.owners(tmp_path) as (_base, _clock, journal, runtime, files, _controller):
        projection = BrainPortalProjection(runtime, files)
        query = PortalRead(provider_id=P)
        values: dict[str, object] = {name: getattr(query, name) for name in PortalRead.model_fields}
        values["provider_id"] = marker
        construct = cast("Callable[..., PortalRead]", PortalRead.model_construct)
        bypass = construct(**values)
        before = (_disk(tmp_path), journal.tip)
        with pytest.raises(PrivateProjectionRefusedError) as refused:
            projection.read(bypass)
        healthy = projection.read(query)
        assert healthy.provider_id is P
        assert before == (_disk(tmp_path), journal.tip)
        assert marker not in str(refused.value)
        assert str(refused.value) == "PRIVATE_BRAIN_PROJECTION_REFUSED"


def test_replaced_available_property_is_refused_before_substituted_getter_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _signin(tmp_path) as data:
        definition = BrainRuntime.__dict__["available"]
        assert isinstance(definition, property)
        assert isinstance(definition.fget, FunctionType)
        calls: list[str] = []

        def substituted(_owner: BrainRuntime) -> bool:
            calls.append("SUBSTITUTED_AVAILABLE_DATA")
            return True

        before = _disk(tmp_path)
        with monkeypatch.context() as changed:
            changed.setattr(BrainRuntime, "available", property(substituted))
            try:
                data.projection.read(data.query())
            except PrivateProjectionRefusedError as caught:
                refusal: PrivateProjectionRefusedError | None = caught
            else:
                refusal = None
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert BrainRuntime.__dict__["available"] is definition
        assert _disk(tmp_path) == before
        assert (type(refusal), calls) == (PrivateProjectionRefusedError, [])


@pytest.mark.parametrize("delegate", ["account_at", "provider_rebuild", "provider_healthy"])
def test_original_field_producing_delegates_are_current_before_consumption(
    tmp_path: Path, delegate: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _signin(tmp_path) as data:
        if delegate == "account_at":
            kind: type[object] = AccountBook
            name = "_at"
        else:
            kind = ProviderBook
            name = "rebuild" if delegate == "provider_rebuild" else "_healthy"
        definition = kind.__dict__[name]
        assert isinstance(definition, FunctionType)
        calls: list[str] = []

        def substituted(*arguments: object) -> object:
            calls.append("SUBSTITUTED_DELEGATE_DATA")
            return definition(*arguments)

        before = _disk(tmp_path)
        with monkeypatch.context() as changed:
            changed.setattr(kind, name, substituted)
            try:
                data.projection.read(data.query())
            except PrivateProjectionRefusedError as caught:
                refusal: PrivateProjectionRefusedError | None = caught
            else:
                refusal = None
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert kind.__dict__[name] is definition
        assert _disk(tmp_path) == before
        assert (type(refusal), calls) == (PrivateProjectionRefusedError, [])


@pytest.mark.parametrize("operation", ["read", "constructor"])
def test_missing_actual_settings_directory_is_data_free_refusal_after_real_rename(
    tmp_path: Path, operation: str
) -> None:
    with native.owners(tmp_path) as (_base, _clock, journal, runtime, files, _controller):
        projection = BrainPortalProjection(runtime, files)
        query = PortalRead(provider_id=P)
        retained = tmp_path.with_name(tmp_path.name + "-retained-DATA")
        before = (_disk(tmp_path), journal.tip)
        tmp_path.rename(retained)
        try:
            try:
                if operation == "read":
                    projection.read(query)
                else:
                    BrainPortalProjection(runtime, files)
            except (PrivateProjectionRefusedError, OSError) as caught:
                refusal: PrivateProjectionRefusedError | OSError | None = caught
            else:
                refusal = None
            retained_disk = _disk(retained)
        finally:
            retained.rename(tmp_path)
        healthy = projection.read(query)
        assert healthy.provider_id is P
        assert before == (retained_disk, journal.tip)
        assert _disk(tmp_path) == retained_disk
        assert type(refusal) is PrivateProjectionRefusedError
        assert str(refusal) == "PRIVATE_BRAIN_PROJECTION_REFUSED"
        assert str(tmp_path) not in str(refusal)


@pytest.mark.parametrize("delegate", ["signin_view", "check"])
def test_constructor_refuses_returned_boundmethod_properties_before_getter_call(
    tmp_path: Path, delegate: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _signin(tmp_path) as data:
        owner = data.runtime if delegate == "signin_view" else data.files
        kind = type(owner)
        definition = kind.__dict__[delegate]
        assert isinstance(definition, FunctionType)
        calls: list[str] = []

        def substituted(received: object) -> MethodType:
            assert received is owner
            calls.append("SUBSTITUTED_CONSTRUCTOR_GETTER_DATA")
            return MethodType(definition, received)

        before = (_disk(tmp_path), data.journal.tip)
        with monkeypatch.context() as changed:
            changed.setattr(kind, delegate, property(substituted))
            try:
                BrainPortalProjection(data.runtime, data.files)
            except PrivateProjectionRefusedError as caught:
                refusal: PrivateProjectionRefusedError | None = caught
            else:
                refusal = None
        healthy = BrainPortalProjection(data.runtime, data.files).read(data.query())
        assert healthy.signin is not None
        assert kind.__dict__[delegate] is definition
        assert before == (_disk(tmp_path), data.journal.tip)
        assert (type(refusal), calls) == (PrivateProjectionRefusedError, [])


def test_original_account_book_constructor_is_checked_before_actual_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _signin(tmp_path) as data:
        definition = AccountBook.__dict__["__init__"]
        assert isinstance(definition, FunctionType)
        calls: list[str] = []

        def substituted(*arguments: object) -> object:
            calls.append("SUBSTITUTED_ACCOUNT_CONSTRUCTOR_DATA")
            return definition(*arguments)

        before = (_disk(tmp_path), data.journal.tip)
        with monkeypatch.context() as changed:
            changed.setattr(AccountBook, "__init__", substituted)
            try:
                data.projection.read(data.query())
            except PrivateProjectionRefusedError as caught:
                refusal: PrivateProjectionRefusedError | None = caught
            else:
                refusal = None
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert AccountBook.__dict__["__init__"] is definition
        assert before == (_disk(tmp_path), data.journal.tip)
        assert (type(refusal), calls) == (PrivateProjectionRefusedError, [])


@pytest.mark.parametrize("rename_settings", [False, True])
def test_original_signin_primary_survives_actual_postcheck_path_failure(
    tmp_path: Path, rename_settings: bool
) -> None:
    with _signin(tmp_path) as data:
        operation = data.runtime.signin_view
        assert type(operation) is MethodType
        assert operation.__self__ is data.runtime
        definition = operation.__func__
        assert isinstance(definition, FunctionType)
        assert definition is BrainRuntime.__dict__["signin_view"]
        original_code = definition.__code__
        primary = RuntimeError("ORIGINAL_SIGNIN_PRIMARY_DATA")
        primary.add_note("ORIGINAL_PRIMARY_NOTE_DATA")
        retained = tmp_path.with_name(tmp_path.name + "-primary-retained-DATA")
        before = (_disk(tmp_path), data.journal.tip)
        fired: list[str] = []
        moved: list[bool] = []
        previous = sys.getprofile()

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if (
                event == "call"
                and frame.f_code is original_code
                and frame.f_locals.get("self") is data.runtime
                and not fired
            ):
                fired.append("ORIGINAL_SIGNIN_CALL_DATA")
                if rename_settings:
                    tmp_path.rename(retained)
                    moved.append(True)
                raise primary

        sys.setprofile(observe)
        try:
            try:
                data.projection.read(data.query())
            except (RuntimeError, PrivateProjectionRefusedError) as caught:
                observed: RuntimeError | PrivateProjectionRefusedError | None = caught
            else:
                observed = None
            notes = tuple(getattr(primary, "__notes__", ()))
        finally:
            sys.setprofile(previous)
            if moved:
                retained.rename(tmp_path)
        healthy = data.projection.read(data.query())
        assert healthy.signin is not None
        assert sys.getprofile() is previous
        assert definition.__code__ is original_code
        assert before == (_disk(tmp_path), data.journal.tip)
        assert fired == ["ORIGINAL_SIGNIN_CALL_DATA"]
        assert bool(moved) is rename_settings
        assert observed is primary
        assert notes == (
            ("ORIGINAL_PRIMARY_NOTE_DATA", "PRIVATE_SOURCE_POSTCHECK_REFUSED")
            if rename_settings
            else ("ORIGINAL_PRIMARY_NOTE_DATA",)
        )
        assert str(tmp_path) not in repr(notes)


def test_brain_portal_view_pins_its_subject_constants() -> None:
    assert NS_PER_S == 1000000000
    assert ProviderId.CODEX_CLI.value == "codex_cli"
    assert SignInState.CANCELLED.value == "CANCELLED"
    assert SignInState.EXPIRED.value == "EXPIRED"
