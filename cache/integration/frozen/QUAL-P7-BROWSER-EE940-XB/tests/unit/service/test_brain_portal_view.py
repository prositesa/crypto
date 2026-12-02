"""Original Journal/Admin/AccountBook/signin mechanics; synthetic private DATA.

Component reads use actual Admin/codec/resource owners. No test calls a provider/CLI, supplies a
current identity observation, forges canary readiness or authenticates uid1002.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from types import FunctionType, MethodType
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_admin as native
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.record_builders import MODEL
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, hello
from trader.agent.brain.accounts import signin_session_id_of
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.sys.service.brain_admin import SignInObservation
from trader.sys.service.brain_portal_view import BrainPortalProjection
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import EmailState, IdentityReason
from trader_domain.brain_portal_view import (
    PortalRead,
    PrivateProjectionRefusedError,
    private_view_bytes,
)
from trader_domain.brain_records import AdminVerb, ProviderBookState, ProviderStateRecord
from trader_domain.brain_wire import BrainReason, SignInState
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


def test_actual_admin_private_read_preserves_native_scope_and_read_only_state(
    tmp_path: Path,
) -> None:
    with _signin(tmp_path) as data:
        data.controller.bind_portal_projection(data.projection)
        request = aw.AdminPortalReadV2(
            v=2,
            request_id="a" * 32,
            verb="brain.status",
            projection="private-portal/v1",
            query=data.query(),
        )
        before = (
            _disk(tmp_path),
            data.journal.tip,
            data.files.generation,
            tuple(data.runtime._outbox),
        )
        response = data.controller.handle(aw.decode_request(aw.encode_request(request)))
        assert isinstance(response, aw.AdminPortalStateV2)
        assert response.request_id == request.request_id
        assert response.query == request.query
        assert response.view.provider_id is P
        assert tuple(row.account_id for row in response.view.accounts) == (data.account,)
        assert response.view.signin is not None
        assert response.view.signin.session_id == data.sid
        assert response.view.journal_tip == data.journal.tip
        assert response.view.settings.sha256 == data.files.current_digest
        assert aw.decode_reply(aw.encode_reply(response)) == response
        assert before == (
            _disk(tmp_path),
            data.journal.tip,
            data.files.generation,
            tuple(data.runtime._outbox),
        )
        with pytest.raises(PrivateProjectionRefusedError):
            data.controller.bind_portal_projection(data.projection)


def test_actual_admin_refuses_binding_another_runtime_and_settings_owner(
    tmp_path: Path,
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    with (
        native.owners(first) as (_base, _clock, journal, runtime, files, controller),
        native.owners(second) as (
            _other_base,
            _other_clock,
            other_journal,
            other_runtime,
            other_files,
            _other_controller,
        ),
    ):
        foreign = BrainPortalProjection(other_runtime, other_files)
        before = (_disk(tmp_path), journal.tip, other_journal.tip)
        with pytest.raises(PrivateProjectionRefusedError):
            controller.bind_portal_projection(foreign)
        assert before == (_disk(tmp_path), journal.tip, other_journal.tip)
        controller.bind_portal_projection(BrainPortalProjection(runtime, files))
        request = aw.AdminPortalReadV2(
            v=2,
            request_id="b" * 32,
            verb="brain.status",
            projection="private-portal/v1",
            query=PortalRead(provider_id=P),
        )
        response = controller.handle(request)
        assert isinstance(response, aw.AdminPortalStateV2)
        assert response.view.journal_tip == journal.tip
        assert response.view.settings.sha256 == files.current_digest
        assert before == (_disk(tmp_path), journal.tip, other_journal.tip)


def test_brain_portal_view_pins_its_subject_constants() -> None:
    assert NS_PER_S == 1000000000
    assert ProviderId.CODEX_CLI.value == "codex_cli"
    assert SignInState.CANCELLED.value == "CANCELLED"
    assert SignInState.EXPIRED.value == "EXPIRED"


def _subscribe(data: _SignInData) -> aw.AdminSignInSubscribeV2:
    return aw.AdminSignInSubscribeV2(
        v=2,
        request_id="a" * 32,
        verb="brain.stream",
        projection="private-signin/v1",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=data.account,
        session_id=data.sid,
    )


def test_original_signin_observation_is_private_read_only_and_keeps_actual_null_expiry(
    tmp_path: Path,
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
        data.controller.bind_portal_projection(data.projection)
        before = (_disk(tmp_path), data.journal.tip, tuple(data.runtime._outbox))
        first = data.controller.signin_observation(_subscribe(data))
        second = data.controller.signin_observation(_subscribe(data))
        assert isinstance(first, SignInObservation)
        assert isinstance(second, SignInObservation)
        assert first.changed is second.changed
        assert not first.changed.is_set()
        assert not first.terminal
        assert first.signin is not None
        assert first.signin.expires_utc_ns is None
        assert first.as_of_utc_ns == data.clock.now_utc_ns()
        assert first.signin.url == accounts.ALLOWED_URL
        assert accounts.ALLOWED_URL not in repr(first)
        assert before == (_disk(tmp_path), data.journal.tip, tuple(data.runtime._outbox))


def test_capture_before_original_projection_read_preserves_an_in_read_wake(tmp_path: Path) -> None:
    with _signin(tmp_path) as data:
        data.controller.bind_portal_projection(data.projection)
        changed = data.runtime.signin_changed(data.sid)
        assert changed is not None
        definition = BrainRuntime.signin_view.__code__
        previous = sys.getprofile()
        mutations: list[bool] = []

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event == "call" and frame.f_code is definition and not mutations:
                mutations.append(True)
                data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))

        sys.setprofile(observe)
        try:
            result = data.controller.signin_observation(_subscribe(data))
        finally:
            sys.setprofile(previous)
        assert isinstance(result, SignInObservation)
        assert result.changed is changed
        assert changed.is_set()
        assert result.signin is not None
        assert result.signin.expires_utc_ns is None
        next_result = data.controller.signin_observation(_subscribe(data))
        assert isinstance(next_result, SignInObservation)
        assert next_result.changed is not changed
        assert not next_result.changed.is_set()
        assert mutations == [True]


@pytest.mark.parametrize("transition", ["final", "detach", "refuse", "close", "code"])
def test_original_signin_transitions_wake_every_scoped_reader(
    tmp_path: Path,
    transition: str,
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
        data.controller.bind_portal_projection(data.projection)
        first = data.controller.signin_observation(_subscribe(data))
        second = data.controller.signin_observation(_subscribe(data))
        assert isinstance(first, SignInObservation)
        assert isinstance(second, SignInObservation)
        assert first.changed is second.changed
        if transition == "final":
            data.runtime.signin_event(
                data.session,
                accounts.event(
                    data.sid, data.account, state=SignInState.CANCELLED, url=None, needs_paste=False
                ),
            )
        elif transition == "detach":
            data.runtime.detach(data.session)
        elif transition == "refuse":
            data.runtime.refuse_configuration()
        elif transition == "close":
            asyncio.run(data.runtime.close())
        else:
            data.runtime.signin_code(P, data.sid, accounts.CODE)
        assert first.changed.is_set()
        assert second.changed.is_set()
        result = data.controller.signin_observation(_subscribe(data))
        if transition in {"detach", "refuse", "close"}:
            assert isinstance(result, aw.AdminRefusedV2)
        else:
            assert isinstance(result, SignInObservation)
            assert result.terminal is (transition == "final")
            assert result.signin is not None
            if transition == "final":
                assert (result.signin.url, result.signin.user_code, result.signin.needs_paste) == (
                    None,
                    None,
                    False,
                )
            else:
                assert result.signin.state is SignInState.CODE_SUBMITTED
                assert (result.signin.url, result.signin.user_code, result.signin.needs_paste) == (
                    None,
                    None,
                    False,
                )


def test_snapshot_v2_uses_the_original_provider_fact_and_keeps_v1_bytes(tmp_path: Path) -> None:
    with _signin(tmp_path) as data:
        data.controller.bind_portal_projection(data.projection)
        query = data.query()
        legacy_request = aw.AdminPortalReadV2(
            v=2,
            request_id="b" * 32,
            verb="brain.status",
            projection="private-portal/v1",
            query=query,
        )
        # An original durable provider-wide fact remains factual after a wall-clock step back.
        data.clock.step_utc_ns(NS_PER_S)
        recorded = data.clock.now_utc_ns()
        data.journal.append(
            ProviderStateRecord(
                at_utc_ns=recorded,
                provider_id=P,
                account_id=None,
                previous=None,
                state=ProviderBookState.QUOTA,
                until_utc_ns=recorded + NS_PER_S,
                disabled_reason=None,
                cause=BrainReason.QUOTA_EXHAUSTED,
                consecutive_faults=0,
            )
        )
        data.clock.step_utc_ns(-NS_PER_S)
        before = data.controller.handle(legacy_request)
        assert isinstance(before, aw.AdminPortalStateV2)
        disk = (_disk(tmp_path), data.journal.tip, tuple(data.runtime._outbox))
        snapshot = data.controller.handle(
            aw.AdminPortalSnapshotReadV2(
                v=2,
                request_id="c" * 32,
                verb="brain.status",
                projection="private-portal/v2",
                query=query,
            )
        )
        assert isinstance(snapshot, aw.AdminPortalSnapshotStateV2)
        assert snapshot.view == before.view
        assert snapshot.provider_state is not None
        assert snapshot.provider_state.state is ProviderBookState.QUOTA
        assert snapshot.provider_state.at_utc_ns == recorded > snapshot.view.as_of_utc_ns
        assert snapshot.view.accounts[0].last_state is not None
        assert snapshot.view.accounts[0].last_state.state is ProviderBookState.SIGNING_IN
        assert aw.encode_reply(data.controller.handle(legacy_request)) == aw.encode_reply(before)
        assert disk == (_disk(tmp_path), data.journal.tip, tuple(data.runtime._outbox))


def test_original_snapshot_builder_refuses_a_real_in_read_journal_change(tmp_path: Path) -> None:
    with _signin(tmp_path) as data:
        definition = BrainRuntime.signin_view.__code__
        previous = sys.getprofile()
        mutations: list[str] = []

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event == "call" and frame.f_code is definition and not mutations:
                mutations.append("in-progress")
                mutations[0] = accounts.add(data.controller)

        sys.setprofile(observe)
        try:
            with pytest.raises(PrivateProjectionRefusedError):
                data.projection.read_snapshot(data.query())
        finally:
            sys.setprofile(previous)
        assert len(mutations) == 1
        healthy, provider = data.projection.read_snapshot(data.query())
        assert healthy.journal_tip == data.journal.tip
        assert provider is None


def test_original_retirement_failure_wakes_its_reader_and_remains_visible(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _signin(tmp_path) as data:
        changed = data.runtime.signin_changed(data.sid)
        assert changed is not None

        def fail_retirement(_runtime: BrainRuntime, _sid: str) -> None:
            raise OSError("public synthetic retirement failure")

        monkeypatch.setattr(BrainRuntime, "_retire_status", fail_retirement)
        with pytest.raises(OSError, match="public synthetic retirement failure"):
            data.runtime.signin_cancel(P, data.sid)
        assert changed.is_set()
        assert data.runtime.signin_view(data.sid) is not None


def test_an_old_replaced_session_wakes_and_cannot_retain_its_challenge(tmp_path: Path) -> None:
    with _signin(tmp_path) as data:
        data.controller.bind_portal_projection(data.projection)
        data.runtime.signin_cancel(P, data.sid)
        final = data.controller.signin_observation(_subscribe(data))
        assert isinstance(final, SignInObservation)
        assert final.terminal
        # Original Admin creates the new SID from its actual durable action lineage.
        started = accounts.applied(
            data.controller.handle(
                native.action(AdminVerb.SIGNIN_START, account=data.account).model_copy(
                    update={"request_id": "new-scoped-signin-session"}
                )
            )
        )
        assert started.session_id is not None
        assert started.session_id != data.sid
        assert final.changed.is_set()
        assert isinstance(data.controller.signin_observation(_subscribe(data)), aw.AdminRefusedV2)
        current = data.runtime.signin_view(started.session_id)
        assert current is not None
        assert current.state is SignInState.STARTING


def test_new_protocols_clear_submitted_challenge_without_mutating_legacy_or_runtime(
    tmp_path: Path,
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
        data.runtime.signin_code(P, data.sid, accounts.CODE)
        data.controller.bind_portal_projection(data.projection)
        native_view = data.runtime.signin_view(data.sid)
        assert native_view is not None
        assert native_view.url == accounts.ALLOWED_URL
        legacy = data.projection.read(data.query())
        legacy_bytes = private_view_bytes(legacy)
        assert legacy.signin is not None
        assert legacy.signin.url == accounts.ALLOWED_URL
        snapshot, _provider = data.projection.read_snapshot(data.query())
        observed = data.controller.signin_observation(_subscribe(data))
        assert isinstance(observed, SignInObservation)
        for signin in (snapshot.signin, observed.signin):
            assert signin is not None
            assert signin.state is SignInState.CODE_SUBMITTED
            assert (signin.url, signin.user_code, signin.needs_paste) == (None, None, False)
        assert data.runtime.signin_view(data.sid) == native_view
        assert private_view_bytes(data.projection.read(data.query())) == legacy_bytes


@pytest.mark.parametrize("mismatch", ["account", "session"])
def test_flat_signin_observer_never_relabels_another_native_scope(
    tmp_path: Path,
    mismatch: str,
) -> None:
    with _signin(tmp_path) as data:
        data.controller.bind_portal_projection(data.projection)
        other = accounts.add(data.controller)
        fields: dict[str, object] = (
            {"account_id": other}
            if mismatch == "account"
            else {"session_id": signin_session_id_of(P, other, data.journal.tip)}
        )
        reply = data.controller.signin_observation(_subscribe(data).model_copy(update=fields))
        assert isinstance(reply, aw.AdminRefusedV2)
        assert accounts.ALLOWED_URL not in aw.encode_reply(reply).decode("utf-8")
        healthy = data.controller.signin_observation(_subscribe(data))
        assert isinstance(healthy, SignInObservation)
        assert healthy.signin is not None
        assert healthy.signin.session_id == data.sid


def test_runner_submission_counter_distinguishes_old_and_coalesced_fresh_prompt(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        with _signin(tmp_path) as data:
            data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
            data.controller.bind_portal_projection(data.projection)
            displayed = data.controller.signin_observation(_subscribe(data))
            assert isinstance(displayed, SignInObservation)
            assert displayed.code_submissions == 0
            legacy = private_view_bytes(data.projection.read(data.query()))
            # Core acceptance only queues; an older native challenge may still arrive next.
            data.runtime.signin_code(P, data.sid, accounts.CODE)
            assert data.runtime.signin_code_submissions(P, data.account, data.sid) == 0
            data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
            older_prompt = data.controller.signin_observation(_subscribe(data))
            assert isinstance(older_prompt, SignInObservation)
            assert older_prompt.code_submissions == 0

            async def reader() -> SignInObservation:
                await older_prompt.changed.wait()
                observed = data.controller.signin_observation(_subscribe(data))
                assert isinstance(observed, SignInObservation)
                return observed

            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                pending = asyncio.create_task(reader())
                try:
                    # The original runner confirms its actual PTY write before the new challenge.
                    # No yield lets the consumer miss CODE_SUBMITTED and see only latest WAITING.
                    data.runtime.signin_event(
                        data.session,
                        accounts.event(
                            data.sid,
                            data.account,
                            state=SignInState.CODE_SUBMITTED,
                            url=None,
                            needs_paste=False,
                        ),
                    )
                    data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
                    observed = await pending
                finally:
                    if not pending.done():
                        pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            assert observed.code_submissions == 1
            assert observed.signin is not None
            assert observed.signin.state is SignInState.WAITING_USER
            assert observed.signin.needs_paste
            assert private_view_bytes(data.projection.read(data.query())) == legacy
            data.runtime.signin_code(P, data.sid, accounts.CODE)
            assert data.runtime.signin_code_submissions(P, data.account, data.sid) == 1
            data.runtime.signin_event(
                data.session,
                accounts.event(
                    data.sid,
                    data.account,
                    state=SignInState.CODE_SUBMITTED,
                    url=None,
                    needs_paste=False,
                ),
            )
            data.runtime.signin_cancel(P, data.sid)
            final = data.controller.signin_observation(_subscribe(data))
            assert isinstance(final, SignInObservation)
            assert final.terminal
            assert final.code_submissions == 2

    asyncio.run(run())


@pytest.mark.parametrize("invalid", ["code", "session"])
def test_rejected_code_and_notification_alone_preserve_original_acceptance_count(
    tmp_path: Path,
    invalid: str,
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
        data.controller.bind_portal_projection(data.projection)
        initial = data.controller.signin_observation(_subscribe(data))
        assert isinstance(initial, SignInObservation)
        other = accounts.add(data.controller)
        sid = data.sid if invalid == "code" else signin_session_id_of(P, other, data.journal.tip)
        code = "invalid\ncode" if invalid == "code" else accounts.CODE
        before = (data.runtime.signin_view(data.sid), tuple(data.runtime._outbox), data.journal.tip)
        with pytest.raises(RuntimeRefusedError, match="SIGNIN_REFUSED"):
            data.runtime.signin_code(P, sid, code)
        assert data.runtime.signin_code_submissions(P, data.account, data.sid) == 0
        assert before == (
            data.runtime.signin_view(data.sid),
            tuple(data.runtime._outbox),
            data.journal.tip,
        )
        wrong_sid = signin_session_id_of(P, other, data.journal.tip)
        with pytest.raises(RuntimeRefusedError, match="SIGNIN_EVENT_REFUSED"):
            data.runtime.signin_event(
                data.session,
                accounts.event(
                    wrong_sid,
                    other,
                    state=SignInState.CODE_SUBMITTED,
                    url=None,
                    needs_paste=False,
                ),
            )
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))
        unchanged = data.controller.signin_observation(_subscribe(data))
        assert isinstance(unchanged, SignInObservation)
        assert initial.changed.is_set()
        assert unchanged.code_submissions == 0
        assert data.runtime.signin_code_submissions(P, other, data.sid) is None


def test_original_relay_refusal_is_not_counted_as_accepted_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _signin(tmp_path) as data:
        data.runtime.signin_event(data.session, accounts.event(data.sid, data.account))

        def refuse_relay(_runtime: BrainRuntime, _session: Session, _frame: object) -> None:
            raise RuntimeRefusedError("RUNNER_UNAVAILABLE")

        monkeypatch.setattr(BrainRuntime, "_relay", refuse_relay)
        with pytest.raises(RuntimeRefusedError, match="RUNNER_UNAVAILABLE"):
            data.runtime.signin_code(P, data.sid, accounts.CODE)
        assert data.runtime.signin_code_submissions(P, data.account, data.sid) == 0
