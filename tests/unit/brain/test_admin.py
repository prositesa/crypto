"""C5 actual journal/file/runtime and loopback mechanics; patched UID is policy-only.

No unit fixture supplies production portal identity, installed CLI, charter,
account or live decision authority. Native wrong UID is tested without a patch.
"""

import asyncio
import hashlib
import os
import stat
from collections.abc import Callable, Iterable, Iterator
from contextlib import AsyncExitStack, ExitStack, contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from shutil import copyfile
from typing import cast

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_budget import P, debit
from tests.unit.brain.test_runtime import TREE, Channel, answer, probe
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit actual STATUS fixture prerequisite.
)
from tests.unit.service.test_app import make_ports, settings_at
from tests.unit.service.test_brain_account_context import (
    files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.
)
from tests.unit.service.test_server import FakePublicHub, health
from trader.agent.brain.budget import BudgetRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.brain_keys import AI_EARLY_CADENCE_S, MODEL_KEYS
from trader.config.keys import PROVIDER_ENABLED_KEYS, default_registry
from trader.config.registry import Registry
from trader.config.settings import Settings, build_settings
from trader.sys.service import app, brain, server
from trader.sys.service import brain_admin as admin
from trader.sys.service import brain_installation as installation_data
from trader.sys.service import brain_status_listener as status_listener_data
from trader.sys.service import brain_status_rpc as status_rpc_data
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader.sys.service.brain_cycle import cycle_policy
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import (
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    DayAnchorRecord,
    JournalEntry,
    SwitchReason,
)
from trader_domain.brain_specs import CLAUDE_SPEC, SPECS
from trader_domain.brain_wire import AccountOperationRequestV1, BrainReason
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, Clock, ManualClock
from trader_domain.health_wire import (
    HealthReply,
    HealthRequest,
    decode_reply,
    encode_request,
    frame_length,
)


@contextmanager
def owners(
    tmp_path: Path,
    base: Settings | None = None,
    *,
    account_operations: Path | None = None,
    journal_seed: Path | None = None,
) -> Iterator[
    tuple[Settings, ManualClock, BrainJournal, BrainRuntime, admin.SettingsFile, admin.BrainAdmin]
]:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    if journal_seed is not None:
        # The closed public fixture contains daily DATA only, never locks or owners.
        # copyfile creates independent files; native open below validates and fsyncs
        # every copied line/file/directory before constructing the fresh owners.
        for source in sorted(journal_seed.glob("brain-*.jsonl")):
            target = directory / source.name
            copyfile(source, target)
            target.chmod(0o600)
    base = build_settings(valid_bootstrap()) if base is None else base
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        settings, models = admin.snapshot(base)
        specs = {**SPECS, P: replace(CLAUDE_SPEC, tree_sha256=TREE)}
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            specs,
            models,
            prompt_guard=lambda _text: False,
            charter_hash=None,
        )
        files = admin.SettingsFile(tmp_path, journal, base)
        try:
            with ExitStack() as entered:
                controller = admin.BrainAdmin(base, runtime, files)
                if account_operations is not None:
                    controller = entered.enter_context(
                        operation_controller_data(base, runtime, files, account_operations)
                    )
                yield base, clock, journal, runtime, files, controller
        finally:
            files.close()


@pytest.fixture
def account_operation_files(owned_status_files: Path) -> Path:
    """Explicit original file-mechanics DATA; no native account/CLI authority."""
    child = owned_status_files / "operations"
    child.mkdir(mode=0o755)
    child.chmod(0o755)
    return owned_status_files


def operation_files_data(clock: Clock, root: Path, identity: ContextIdentity) -> tuple[Path, Path]:
    """Reuse/reify existing closed unit DATA; no native producer authority."""
    from tests.unit.brain.test_account_operation_current_rpc import policy_data  # noqa: PLC0415 -- Reuse the existing closed projection/policy DATA builder after test-module initialization.

    value, template = policy_data()
    projection = cast("dict[str, object]", loads_strict(template.data))
    now = clock.monotonic_ns()
    projection.update(
        boot_id=identity.boot_id,
        time_namespace=identity.time_namespace,
        published_mono_ns=now,
    )
    observations = cast("list[dict[str, object]]", projection["observations"])
    observed = next(row for row in observations if row["provider_id"] == P.value)
    observed.update(tree_pin_sha256=TREE, tree_sha256=TREE, measured_mono_ns=now)
    projection["observations"] = [observed]
    raw = canonical_bytes(projection) + b"\n"
    projection_path = root / "installation-DATA.json"
    projection_path.write_bytes(raw)
    projection_path.chmod(0o444)
    body = cast("dict[str, object]", value["policy"])
    budget = cast("list[dict[str, object]]", body["providers"])[0]
    budget.update(tree_pin_sha256=TREE, tree_sha256=TREE)
    value.update(
        boot_id=identity.boot_id,
        time_namespace=identity.time_namespace,
        published_mono_ns=now,
        installation_projection_sha256=hashlib.sha256(raw).hexdigest(),
        policy_sha256=canonical_sha256(body),
    )
    policy_path = root / "account-operation-policy-DATA.json"
    policy_path.write_bytes(canonical_bytes(value) + b"\n")
    policy_path.chmod(0o444)
    return projection_path, policy_path


@contextmanager
def operation_controller_data(
    base: Settings, runtime: BrainRuntime, files: admin.SettingsFile, root: Path
) -> Iterator[admin.BrainAdmin]:
    """Real owners/files with an explicit installation reader DATA boundary.

    The same boundary as installation-factory unit tests supplies closed synthetic
    projection/policy bytes. Original codecs, double reads, freshness, original
    Clock and actual owner lifecycle still run. No UID/stat/mount/Root/CLI result
    is fabricated, and PUBLISHED is never treated as physical completion.
    """
    identity_reader = brain._CoreContextIdentityReader()
    identity = identity_reader.measure()
    projection_path, policy_path = operation_files_data(runtime.clock, root, identity)
    mount = root / "mountinfo-DATA"
    mount.write_text("1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n", encoding="utf-8")

    with pytest.MonkeyPatch.context() as patch:
        # PR196: the original reader runs (codec, double read, freshness, original Clock);
        # only its native IO leaves are DATA, so the factory's installation census and
        # NativeHistory hold (brain._bind_installation_owner, as production_brain binds it).
        patch.setattr(installation_data, "MOUNTINFO", mount)
        patch.setattr(installation_data, "_boot_id", lambda: identity_reader.measure().boot_id)
        patch.setattr(
            installation_data,
            "_time_namespace",
            lambda: identity_reader.measure().time_namespace,
        )
        patch.setattr(installation_data, "_protected_projection", projection_path.read_bytes)
        patch.setattr(installation_data, "_protected_account_policy", policy_path.read_bytes)
        native_server = server.BrainServer(
            runtime, path=root / "brain.sock", socket_gid=os.getegid()
        )
        installed = brain._bind_installation_owner(runtime, native_server, make_ports([]).log)
        contexts = AccountContextPublisher(runtime.journal, runtime.clock, identity_reader)
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        operation = AccountOperationOwner(runtime, contexts)
        operation.recover()
        runtime.bind_account_operation_retirement(operation)
        installed.initialize()  # The original factory's empty-native-registry baseline.
        controller = admin.BrainAdmin(base, runtime, files, contexts=contexts)
        controller.bind_account_operations(operation)
        try:
            yield controller
        finally:
            if not runtime._closed:
                operation.retire_provider(P)
            installed.begin_close()


def published_operation(
    controller: admin.BrainAdmin, reply: aw.AdminReply
) -> AccountOperationRequestV1:
    """Observe original publication DATA/lineage; never manufacture completion."""
    assert type(reply) is aw.AdminActionStateV2
    assert reply.state == "DEFERRED"
    assert reply.effective_utc_ns is None
    operation = controller._account_operations
    assert type(operation) is AccountOperationOwner
    entries = operation.runtime.journal.replay()
    rows = [
        entry
        for entry in entries
        if type(entry.record) is AccountOperationRecordV1
        and entry.record.admin_record_hash == reply.journal_hash
    ]
    assert [cast("AccountOperationRecordV1", entry.record).stage for entry in rows] == [
        "INTENT",
        "PUBLISHED",
    ]
    intent, publication = rows
    assert type(intent.record) is AccountOperationRecordV1
    assert type(publication.record) is AccountOperationRecordV1
    assert intent.record.result is publication.record.result is None
    assert publication.record.previous_operation_record_hash == intent.record_hash
    assert entries.index(intent) < entries.index(publication)
    human = next(entry for entry in entries if entry.record_hash == reply.journal_hash)
    assert type(human.record) is BrainAdminRecord
    assert entries.index(human) < entries.index(intent)
    pending = operation._pending[intent.record.operation_id]
    native = pending.request
    assert type(native) is AccountOperationRequestV1
    assert native.action == "RUN"
    assert native.admin_record_hash == human.record_hash
    assert native.intent_record_hash == intent.record_hash
    assert native.publication_record_hash == publication.record_hash
    assert native.operation_id == publication.record.operation_id
    assert native.account_id == reply.account_id == human.record.account_id
    assert native.start_nonce == pending.session.hello.start_nonce
    assert pending.completion is None
    operation.contexts.check_operation_context(pending.context, native.context_sha256)
    witness = operation.contexts.read_operation_current(native.provider_id, native.account_id)
    assert witness is not None
    current = cast("dict[str, object]", loads_strict(witness))
    assert current["stage"] == "PUBLISHED"
    assert current["request"] == native.model_dump(mode="json")
    assert current["core_dispatch_claim_sha256"] is None
    return native


def request(
    files: admin.SettingsFile,
    *,
    verb: AdminVerb = AdminVerb.CYCLE_SET,
    provider: ProviderId | None = None,
    changes: tuple[aw.SettingChangeV2, ...] | None = None,
) -> aw.AdminWriteV2:
    return aw.AdminWriteV2(
        v=2,
        request_id="synthetic-admin",
        verb=verb,
        device_id="synthetic-portal-device",
        provider_id=provider,
        if_settings_sha256=files.current_digest,
        changes=(aw.SettingChangeV2(key="ai.early.cadence_s", value=1200),)
        if changes is None
        else changes,
    )


def rows(journal: BrainJournal) -> tuple[BrainAdminRecord | BrainAdminRecordV2, ...]:
    """Every BRAIN_ADMIN record: version1, and version2 for brain.account.add."""
    return tuple(
        e.record
        for e in journal.replay()
        if isinstance(e.record, (BrainAdminRecord, BrainAdminRecordV2))
    )


def status(controller: admin.BrainAdmin) -> aw.AdminReply:
    return controller.handle(aw.AdminReadV2(v=2, request_id="status", verb="brain.status"))


def action(
    verb: AdminVerb,
    *,
    provider: ProviderId = P,
    account: str | None = None,
    plan: VendorPlan | None = None,
    reason: SwitchReason | None = None,
    session: str | None = None,
) -> aw.AdminActionV2:
    return aw.AdminActionV2(
        v=2,
        request_id="synthetic-action",
        verb=verb,
        device_id="synthetic-portal-device",
        provider_id=provider,
        account_id=account,
        plan=plan,
        switch_reason=reason,
        session_id=session,
    )


def enable_through_admin(
    controller: admin.BrainAdmin,
    files: admin.SettingsFile,
    plan: VendorPlan = VendorPlan.CLAUDE_TEAM,
) -> str:
    """Synthetic account; the three replies are the actual B7 HUMAN verbs, journal first."""
    added = controller.handle(action(AdminVerb.ACCOUNT_ADD, plan=plan))
    assert type(added) is aw.AdminActionStateV2
    assert added.account_id is not None
    account = added.account_id
    first = controller.handle(
        action(AdminVerb.ACCOUNT_ACTIVATE, account=account, reason=SwitchReason.OTHER)
    )
    assert type(first) is aw.AdminActionStateV2
    assert first.state == "APPLIED"
    enabled_reply = controller.handle(
        request(files, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
    )
    assert type(enabled_reply) is aw.AdminStateV2, enabled_reply
    assert enabled_reply.state == "APPLIED"
    return account


def test_journal_fsync_precedes_private_materialization_and_runtime_effect_and_reopens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        initial = status(controller)
        assert type(initial) is aw.AdminStateV2
        effective = {row.key: row.value for row in initial.values}
        assert effective["ai.early.cadence_s"] == 900
        assert effective["provider.claude_cli.models.forecaster"] is None
        budget = runtime.budget
        writer = admin._write
        seen = []

        def observed(fd: int, data: bytes) -> int:
            entry = journal.replay()[-1]
            assert type(entry.record) is BrainAdminRecord
            assert entry.record.actor == "HUMAN"
            assert entry.record.device_id == "synthetic-portal-device"
            assert entry.record.before_sha256 == initial.settings_sha256
            assert runtime.settings.configured_cadence_s == 900
            assert not (tmp_path / "settings.json").exists()
            seen.append(entry.record_hash)
            return writer(fd, data)

        monkeypatch.setattr(admin, "_write", observed)
        reply = controller.handle(request(files))
        assert type(reply) is aw.AdminStateV2
        assert reply.state == "APPLIED"
        assert len(seen) == 1
        assert reply.journal_hash == seen[0]
        assert rows(journal)[-1].after_sha256 == reply.settings_sha256
        assert reply.generation == 1
        assert reply.dispatch_capability == "UNVERIFIED"
        path = tmp_path / "settings.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert path.stat().st_nlink == 1
        payload = path.read_bytes()
        assert canonical_bytes(loads_strict(payload)) == payload
        assert runtime.budget is budget
        assert runtime.settings.configured_cadence_s == 1200
        assert admin.snapshot(base)[0].configured_cadence_s == 900
        files.close()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            second = BrainRuntime(
                journal,
                runtime.clock,
                settings=admin.snapshot(base)[0],
                specs=SPECS,
                models={},
                prompt_guard=lambda _text: False,
                charter_hash=None,
            )
            restored_controller = admin.BrainAdmin(base, second, restored)
            again = status(restored_controller)
            assert again == reply.model_copy(update={"request_id": "status", "state": "CURRENT"})
            assert second.settings.configured_cadence_s == 1200
            assert path.read_bytes() == payload
        finally:
            restored.close()


def test_configuration_preserves_budget_debits_and_original_clock_anchor(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, files, controller):
        journal.append(debit(clock))
        assert runtime.budget.view(P).hour == 1
        reply = controller.handle(
            request(
                files,
                changes=(aw.SettingChangeV2(key="budget.claude_cli.max_calls_hour", value=1),),
            )
        )
        assert type(reply) is aw.AdminStateV2
        assert runtime.budget.view(P).hour == 1
        clock.step_utc_ns(3601 * NS_PER_S)
        with pytest.raises(BudgetRefusedError) as caught:
            runtime.budget.view(P)
        assert caught.value.reason is BrainReason.STALE_RESPONSE
        assert len(rows(journal)) == 1


def test_roles_select_only_explicit_native_provider_models_and_never_enable(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        chosen = aw.SettingChangeV2(key="provider.claude_cli.models.forecaster", value=old.MODEL)
        reply = controller.handle(
            request(files, verb=AdminVerb.ROLES_SET, provider=P, changes=(chosen,))
        )
        assert type(reply) is aw.AdminStateV2
        assert reply.state == "APPLIED"
        assert runtime._models[(P, "forecaster")] == old.MODEL
        assert P not in runtime.settings.enabled
        assert not runtime._canaries
        assert rows(journal)[-1].verb is AdminVerb.ROLES_SET


@pytest.mark.parametrize(
    ("changes", "verb", "provider"),
    [
        ((aw.SettingChangeV2(key="risk.limits.fake", value=1),), AdminVerb.CYCLE_SET, None),
        ((aw.SettingChangeV2(key="ai.early.cadence_s", value=True),), AdminVerb.CYCLE_SET, None),
        (
            (aw.SettingChangeV2(key="budget.claude_cli.max_calls_hour", value=1001),),
            AdminVerb.CYCLE_SET,
            None,
        ),
        (
            (aw.SettingChangeV2(key="budget.claude_cli.max_calls_week", value=1051),),
            AdminVerb.CYCLE_SET,
            None,
        ),
        ((aw.SettingChangeV2(key="ai.early.cadence_s", value=None),), AdminVerb.CYCLE_SET, None),
        (
            (aw.SettingChangeV2(key="provider.claude_cli.enabled", value=True),),
            AdminVerb.CYCLE_SET,
            None,
        ),
        (
            (aw.SettingChangeV2(key="provider.agy_cli.models.forecaster", value=old.MODEL),),
            AdminVerb.ROLES_SET,
            P,
        ),
        (
            (
                aw.SettingChangeV2(
                    key="provider.claude_cli.models.forecaster",
                    value="not-an-accepted-claude-model",
                ),
            ),
            AdminVerb.ROLES_SET,
            P,
        ),
    ],
)
def test_wrong_scope_coercion_missing_required_or_unaccepted_model_has_no_journal_or_effect(
    tmp_path: Path,
    changes: tuple[aw.SettingChangeV2, ...],
    verb: AdminVerb,
    provider: ProviderId | None,
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        original = runtime.settings
        reply = controller.handle(request(files, verb=verb, provider=provider, changes=changes))
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "SETTINGS_REFUSED"
        assert rows(journal) == ()
        assert runtime.settings is original
        assert not (tmp_path / "settings.json").exists()


def test_stale_portal_hash_never_overwrites_a_new_human_write_and_idempotent_value_noops(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, _runtime, files, controller):
        old_request = request(files)
        assert type(controller.handle(old_request)) is aw.AdminStateV2
        before = (tmp_path / "settings.json").read_bytes()
        stale = controller.handle(old_request)
        assert type(stale) is aw.AdminRefusedV2
        assert stale.code == "STALE_SETTINGS"
        assert len(rows(journal)) == 1
        assert (tmp_path / "settings.json").read_bytes() == before
        no_change = controller.handle(request(files))
        assert type(no_change) is aw.AdminStateV2
        assert no_change.state == "CURRENT"
        assert len(rows(journal)) == 1


@pytest.mark.parametrize(
    "verb",
    [
        # Account/sign-in verbs have their own private messages; never a settings write.
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_ACTIVATE,
        AdminVerb.ACCOUNT_REMOVE,
        AdminVerb.ACCOUNT_SIGNOUT,
        AdminVerb.SIGNIN_START,
        AdminVerb.SIGNIN_CODE,
        AdminVerb.SIGNIN_CANCEL,
        # No canary contract (brain.test) or release owner (cli.activate) exists yet.
        AdminVerb.TEST,
        AdminVerb.CLI_ACTIVATE,
    ],
)
def test_absent_owner_capabilities_do_not_fabricate_auth_or_dispatch(
    tmp_path: Path, verb: AdminVerb
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        reply = controller.handle(request(files, verb=verb, provider=P, changes=()))
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "CAPABILITY_UNAVAILABLE"
        assert rows(journal) == ()
        assert not runtime.settings.enabled
        assert not (tmp_path / "settings.json").exists()


def test_disable_is_explicit_false_without_resetting_any_provider_ledger(tmp_path: Path) -> None:
    # A validated HUMAN row is a unit input, not portal authentication or canary.
    key = PROVIDER_ENABLED_KEYS[list(ProviderId).index(P)]
    base = build_settings(valid_bootstrap(), (row(key, "true", actor=HUMAN),))
    with owners(tmp_path, base) as (_base, clock, journal, runtime, files, controller):
        assert P in runtime.settings.enabled
        journal.append(debit(clock))
        reply = controller.handle(
            request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
        )
        assert type(reply) is aw.AdminStateV2
        assert reply.state == "APPLIED"
        assert runtime.budget.view(P).hour == 1
        assert not runtime.settings.enabled
        assert len(rows(journal)) == 1
        assert rows(journal)[0].verb is AdminVerb.PROVIDER_DISABLE
        assert not runtime._canaries


def test_open_call_queue_refuses_config_before_any_journal_or_materialized_effect(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, clock, journal, runtime, files, controller):
            pending = runtime.submit(probe(clock))
            before = runtime.settings
            reply = controller.handle(request(files))
            assert type(reply) is aw.AdminRefusedV2
            assert reply.code == "CALLS_BUSY"
            assert rows(journal) == ()
            assert runtime.settings is before
            assert not (tmp_path / "settings.json").exists()
            pending.cancel()
            await runtime.close()

    asyncio.run(run())


def test_changed_registry_or_supplied_base_cannot_rebind_an_old_settings_projection(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, _runtime, files, controller):
        assert type(controller.handle(request(files))) is aw.AdminStateV2
        before = (tmp_path / "settings.json").read_bytes()
        files.close()
        different = build_settings(
            valid_bootstrap(), (row(AI_EARLY_CADENCE_S, "1800", actor=HUMAN),)
        )
        with pytest.raises(admin.SettingsRefusedError):
            admin.SettingsFile(tmp_path, journal, different)
        assert (tmp_path / "settings.json").read_bytes() == before
        assert len(rows(journal)) == 1


@pytest.mark.parametrize(
    "attack", ["mode", "symlink", "hardlink", "directory", "oversize", "noncanonical"]
)
def test_foreign_settings_are_retained_and_never_repaired_on_open(
    tmp_path: Path, attack: str
) -> None:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    path = tmp_path / "settings.json"
    victim = tmp_path / "victim"
    victim.write_bytes(b"synthetic-private-victim")
    victim.chmod(0o600)
    if attack == "symlink":
        path.symlink_to(victim)
    elif attack == "hardlink":
        os.link(victim, path)
    elif attack == "directory":
        path.mkdir(mode=0o700)
    else:
        path.write_bytes(b"x" * (admin._MAX_BYTES + 1) if attack == "oversize" else b"{} ")
        path.chmod(0o644 if attack == "mode" else 0o600)
    before = path.lstat().st_ino
    with BrainJournal.open(
        directory, ManualClock(old.AT_NS), state_digest=provider_state_digest
    ) as journal:
        with pytest.raises((OSError, ValueError, admin.SettingsRefusedError)):
            admin.SettingsFile(tmp_path, journal, build_settings(valid_bootstrap()))
        assert path.lstat().st_ino == before
        assert victim.read_bytes() == b"synthetic-private-victim"
        assert journal.replay() == ()


def test_real_parent_flock_excludes_second_settings_owner(tmp_path: Path) -> None:
    with (
        owners(tmp_path) as (base, _clock, journal, _runtime, _files, _controller),
        pytest.raises(BlockingIOError),
    ):
        admin.SettingsFile(tmp_path, journal, base)


def test_crash_after_durable_journal_before_materialization_refuses_restart_and_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):

        def failed(_fd: int, _data: bytes) -> int:
            assert len(rows(journal)) == 1
            raise OSError("synthetic write failure never returned to peer")

        monkeypatch.setattr(admin, "_write", failed)
        reply = controller.handle(request(files))
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "PENDING_OR_BROKEN"
        assert not runtime.available
        assert runtime.settings.configured_cadence_s == 900
        assert not (tmp_path / "settings.json").exists()
        assert not any(p.name.startswith(".settings.") for p in tmp_path.iterdir())
        files.close()
        with pytest.raises(admin.SettingsRefusedError):
            admin.SettingsFile(tmp_path, journal, base)
        assert len(rows(journal)) == 1


def test_uncertain_postrename_fsync_never_acknowledges_but_fresh_owner_can_verify_and_resync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        sync = admin._sync

        def failed(fd: int) -> None:
            if stat.S_ISDIR(os.fstat(fd).st_mode) and (tmp_path / "settings.json").exists():
                raise OSError("synthetic final directory sync failure")
            sync(fd)

        monkeypatch.setattr(admin, "_sync", failed)
        reply = controller.handle(request(files))
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "PENDING_OR_BROKEN"
        assert runtime.settings.configured_cadence_s == 900
        assert not runtime.available
        payload = (tmp_path / "settings.json").read_bytes()
        files.close()
        monkeypatch.setattr(admin, "_sync", sync)
        recovered = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert recovered.digest == rows(journal)[-1].after_sha256
            assert (tmp_path / "settings.json").read_bytes() == payload
        finally:
            recovered.close()


def test_tamper_detected_on_status_disables_only_brain_admission(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        assert type(controller.handle(request(files))) is aw.AdminStateV2
        path = tmp_path / "settings.json"
        data = loads_strict(path.read_bytes())
        assert isinstance(data, dict)
        values = data["values"]
        assert isinstance(values, list)
        assert isinstance(values[0], dict)
        values[0]["value"] = 1800
        path.write_bytes(canonical_bytes(data))
        tampered = path.read_bytes()
        reply = status(controller)
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "PENDING_OR_BROKEN"
        assert not runtime.available
        assert runtime.settings.configured_cadence_s == 1200
        assert path.read_bytes() == tampered
        assert len(rows(journal)) == 1


async def receive(reader: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(2):
        header = await reader.readexactly(4)
        return header + await reader.readexactly(frame_length(header))


@pytest.mark.parametrize("uid", [0, 1002, 1003])
def test_real_core_socket_keeps_public_reads_but_brain_requires_exact_portal_uid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uid: int
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, _runtime, files, controller):
            # Policy-only substitution; actual native wrong UID has a separate case.
            monkeypatch.setattr(
                server, "peer_identity", lambda _peer: server.PeerIdentity(1, uid, 1)
            )
            listener = server.CoreServer(
                FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getegid()
            )
            listener.bind_brain_admin(controller)
            await listener.start()
            try:
                reader, writer = await asyncio.open_unix_connection(listener.path)
                writer.write(aw.encode_request(request(files)))
                await writer.drain()
                if uid == 1002:
                    reply = aw.decode_reply(await receive(reader))
                    assert type(reply) is aw.AdminStateV2
                    assert reply.state == "APPLIED"
                    assert len(rows(journal)) == 1
                else:
                    async with asyncio.timeout(2):
                        assert await reader.read() == b""
                    assert rows(journal) == ()
                writer.close()
                await writer.wait_closed()
                reader, writer = await asyncio.open_unix_connection(listener.path)
                writer.write(encode_request(HealthRequest(v=1, request_id="public", verb="health")))
                await writer.drain()
                assert type(decode_reply(await receive(reader))) is HealthReply
                writer.close()
                await writer.wait_closed()
                assert stat.S_IMODE(listener.path.stat().st_mode) == 0o660
            finally:
                await listener.close()
            assert not listener.path.exists()

    asyncio.run(run())


def test_actual_unpatched_kernel_uid1000_never_reaches_admin(tmp_path: Path) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, _runtime, _files, controller):
            assert os.geteuid() == 1000
            listener = server.CoreServer(
                FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getegid()
            )
            listener.bind_brain_admin(controller)
            await listener.start()
            try:
                reader, writer = await asyncio.open_unix_connection(listener.path)
                async with asyncio.timeout(2):
                    assert await reader.read() == b""
                assert rows(journal) == ()
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()
            finally:
                await listener.close()

    asyncio.run(run())


def status_service_data(patch: pytest.MonkeyPatch, root: Path) -> None:
    """Same explicit tester DATA profile as installation-factory composition."""
    assert (root / "status").is_dir()
    patch.setattr(status_listener_data, "_group", os.getegid)
    patch.setattr(status_rpc_data, "_CORE_UID", os.geteuid())


def test_production_component_binds_same_admin_on_existing_core_socket_and_releases_all_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_status_files: Path
) -> None:
    async def run() -> None:
        settings = settings_at(tmp_path / "service")
        endpoint = tmp_path / "endpoint"
        endpoint.mkdir(mode=0o710)
        # Explicit unit composition seams, not nativeCoreUID/brainrun provisioning.
        monkeypatch.setattr(brain, "_CORE_UID", os.geteuid())
        monkeypatch.setattr(brain, "_native_group", os.getegid)
        # The same opt-in tester DATA profile used by installation-factory
        # composition; the real status listener still owns its socket and files.
        status_service_data(monkeypatch, owned_status_files)
        monkeypatch.setattr(brain, "_BRAIN_SOCKET", endpoint / "brain.sock")
        monkeypatch.setattr(server, "peer_identity", lambda _peer: server.PeerIdentity(1, 1002, 1))
        rig = make_hub()
        ports = replace(make_ports([]), brain_factory=brain.production_brain)
        core = server.CoreServer(
            rig.hub, health, path=tmp_path / "core.sock", socket_gid=os.getegid()
        )
        await core.start()
        try:
            async with AsyncExitStack() as owned:
                await app._start_brain(
                    settings, ports, owned, rig.hub, rig.parts.clock_service.exchange_time, core
                )
                assert (endpoint / "brain.sock").exists()
                reader, writer = await asyncio.open_unix_connection(core.path)
                writer.write(
                    aw.encode_request(
                        aw.AdminReadV2(v=2, request_id="current", verb="brain.status")
                    )
                )
                await writer.drain()
                current = aw.decode_reply(await receive(reader))
                assert type(current) is aw.AdminStateV2
                assert current.generation == 0
                assert current.dispatch_capability == "UNVERIFIED"
                writer.close()
                await writer.wait_closed()
                reader, writer = await asyncio.open_unix_connection(core.path)
                change = aw.AdminWriteV2(
                    v=2,
                    request_id="apply",
                    verb=AdminVerb.CYCLE_SET,
                    device_id="synthetic-portal",
                    provider_id=None,
                    if_settings_sha256=current.settings_sha256,
                    changes=(aw.SettingChangeV2(key="ai.early.cadence_s", value=1200),),
                )
                writer.write(aw.encode_request(change))
                await writer.drain()
                result = aw.decode_reply(await receive(reader))
                assert type(result) is aw.AdminStateV2
                assert result.state == "APPLIED"
                writer.close()
                await writer.wait_closed()
                assert (settings.bootstrap.data_path() / "brain" / "settings.json").is_file()
            assert not (endpoint / "brain.sock").exists()
        finally:
            await core.close()
        assert not core.path.exists()
        reopened = brain.production_brain(settings, ports.clock, ports.log)
        try:
            assert reopened.admin is not None
            assert reopened.runtime.settings.configured_cadence_s == 1200
            assert not reopened.runtime.settings.enabled
        finally:
            await reopened.close()

    asyncio.run(run())


def test_disable_after_real_synthetic_loopback_probe_prevents_next_dispatch_without_refund(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        base = build_settings(
            valid_bootstrap(),
            (row(MODEL_KEYS[(P, "forecaster")], '"' + old.MODEL + '"', actor=HUMAN),),
        )
        with owners(tmp_path, base) as (_base, clock, journal, runtime, files, _controller):
            # The real B7 HUMAN path: add, first activation, enable with the terms shown.
            status_owner, controller = status_data.bind_owner(
                runtime, _base, files, owned_status_files
            )
            channel = Channel(journal)
            completed = await status_owner.connect(channel)
            account, session = completed.account, completed.session
            assert P in runtime.settings.enabled
            await runtime.start()
            try:
                job = probe(clock, account=account)
                done = runtime.submit(job)
                async with asyncio.timeout(2):
                    sent = await channel.sent.get()
                assert sent.body == job.request
                assert runtime.receive(session, answer(clock, job)) is not None
                assert (await done).result.request_id == job.request.request_id
                assert runtime.budget.view(P).hour == 1
                reply = controller.handle(
                    request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
                )
                assert type(reply) is aw.AdminStateV2
                assert reply.state == "APPLIED"
                assert P not in runtime.settings.enabled
                assert (P, account) not in runtime._status_completed
                assert reply.settings_sha256 == files.current_digest
                after_disable = journal.replay()
                disabled = [
                    entry.record
                    for entry in after_disable
                    if type(entry.record) is BrainAdminRecord
                    and entry.record.verb is AdminVerb.PROVIDER_DISABLE
                ]
                assert len(disabled) == 1
                assert disabled[0].actor == "HUMAN"
                assert disabled[0].provider_id is P
                assert disabled[0].before_sha256 != disabled[0].after_sha256
                assert disabled[0].after_sha256 == files.current_digest
                before_refusal = runtime.budget.view(P)
                refused = runtime.submit(probe(clock, 1, account))
                # Real disable retires STATUS; this current guard precedes the
                # downstream disabled-state guard. No STATUS proof is restored.
                with pytest.raises(RuntimeRefusedError) as raised:
                    async with asyncio.timeout(2):
                        await refused
                assert raised.value.code == "SIGNED_IN_CONTEXT_REQUIRED"
                assert channel.sent.empty()
                assert runtime.budget.view(P).hour == 1
                assert runtime.budget.view(P) == before_refusal
                assert journal.replay() == after_disable
                assert not runtime._canaries
            finally:
                await runtime.close()

    asyncio.run(run())


def test_settings_owner_reuses_one_actual_registry_without_skipping_value_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = default_registry
    constructions = []

    def actual_registry() -> Registry:
        native = factory()
        constructions.append(native)
        return native

    monkeypatch.setattr(admin, "default_registry", actual_registry)
    with owners(tmp_path) as (base, _clock, journal, _runtime, files, controller):
        # Public snapshot + one SettingsFile owner; no substituted validators.
        assert len(constructions) == 2
        assert type(status(controller)) is aw.AdminStateV2
        assert type(controller.handle(request(files))) is aw.AdminStateV2
        assert type(status(controller)) is aw.AdminStateV2
        bad = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="ai.early.cadence_s", value=True),))
        )
        assert type(bad) is aw.AdminRefusedV2
        assert bad.code == "SETTINGS_REFUSED"
        assert len(rows(journal)) == 1
        assert len(constructions) == 2
        # Separate public snapshots remain fresh even though their native keys agree.
        policy, _models = admin.snapshot(base)
        assert policy.configured_cadence_s == 900
        assert len(constructions) == 3
        assert constructions[-1] is not constructions[0]
        assert constructions[1] is not constructions[0]


@pytest.mark.parametrize(
    ("verb", "provider", "change"),
    [
        (AdminVerb.CYCLE_SET, None, aw.SettingChangeV2(key="risk.limits.fake", value=1)),
        (AdminVerb.CYCLE_SET, None, aw.SettingChangeV2(key="ai.early.cadence_s", value=None)),
        (
            AdminVerb.CYCLE_SET,
            None,
            aw.SettingChangeV2(key="provider.claude_cli.enabled", value=True),
        ),
        (
            AdminVerb.ROLES_SET,
            P,
            aw.SettingChangeV2(key="provider.agy_cli.models.forecaster", value=old.MODEL),
        ),
    ],
)
def test_invalid_human_input_cannot_poison_healthy_owner_and_next_valid_write_applies(
    tmp_path: Path, verb: AdminVerb, provider: ProviderId | None, change: aw.SettingChangeV2
) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        before = status(controller)
        assert type(before) is aw.AdminStateV2
        rejected = controller.handle(
            request(files, verb=verb, provider=provider, changes=(change,))
        )
        assert type(rejected) is aw.AdminRefusedV2
        assert rejected.code == "SETTINGS_REFUSED"
        assert runtime.available
        assert status(controller) == before
        assert rows(journal) == ()
        assert not (tmp_path / "settings.json").exists()
        applied = controller.handle(request(files))
        assert type(applied) is aw.AdminStateV2
        assert applied.state == "APPLIED"
        assert runtime.available
        assert runtime.settings.configured_cadence_s == 1200
        assert len(rows(journal)) == 1
        assert rows(journal)[0].before_sha256 == before.settings_sha256
        assert rows(journal)[0].after_sha256 == applied.settings_sha256


def test_human_paper_selection_is_bound_to_actual_reopened_settings(tmp_path: Path) -> None:
    with owners(tmp_path) as (base, _clock, journal, runtime, files, controller):
        started = journal.replay()
        initial = files.current_digest
        assert files.current_paper_origin() is None
        result = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="ai.book", value="LIVE"),))
        )
        assert isinstance(result, aw.AdminRefusedV2)
        assert result.code == "SETTINGS_REFUSED"
        assert journal.replay() == started
        assert files.current_digest == initial
        assert not (tmp_path / "settings.json").exists()

        paper = aw.SettingChangeV2(key="ai.book", value="PAPER")
        result = controller.handle(request(files, changes=(paper,)))
        assert isinstance(result, aw.AdminStateV2)
        assert (result.state, result.storage_revision) == ("APPLIED", 2)
        prefix = journal.replay()
        assert prefix[: len(started)] == started
        day_anchor, selection = prefix[len(started) :]
        assert isinstance(day_anchor.record, DayAnchorRecord)
        assert selection.prev_hash == day_anchor.record_hash
        row = selection.record
        assert isinstance(row, BrainAdminRecord)
        assert row.verb is AdminVerb.CYCLE_SET
        assert row.actor == "HUMAN"
        assert row.before_sha256 == initial
        original = files.current_paper_origin()
        assert original is not None
        assert original.book.value == "PAPER"
        assert original.settings_generation == result.generation == 1
        assert original.settings_record_hash == result.journal_hash == selection.record_hash
        assert original.settings_sha256 == result.settings_sha256 == row.after_sha256

        files.close()
        settings_path = tmp_path / "settings.json"
        stored = settings_path.read_bytes()
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert restored.current_paper_origin() == original
            assert settings_path.read_bytes() == stored
            owner = admin.BrainAdmin(base, runtime, restored)
            repeated = owner.handle(request(restored, changes=(paper,)))
            assert isinstance(repeated, aw.AdminStateV2)
            assert (
                repeated.state,
                repeated.storage_revision,
                repeated.generation,
                repeated.journal_hash,
                repeated.settings_sha256,
            ) == (
                "CURRENT",
                2,
                original.settings_generation,
                original.settings_record_hash,
                original.settings_sha256,
            )
            assert (journal.replay(), settings_path.read_bytes()) == (prefix, stored)

            predict = aw.SettingChangeV2(key="ai.book", value="PREDICT_ONLY")
            result = owner.handle(request(restored, changes=(predict,)))
            assert isinstance(result, aw.AdminStateV2)
            assert restored.current_paper_origin() is None
            assert journal.replay()[: len(prefix)] == prefix
        finally:
            restored.close()


def test_scalar_v1_cannot_silently_drop_v2_settings_or_acknowledge_effect(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        before = journal.replay()
        result = controller.handle(aw.AdminRead(v=1, request_id="old-read", verb="brain.status"))
        assert type(result) is aw.AdminRefused
        assert result.code == "CAPABILITY_UNAVAILABLE"
        result = controller.handle(
            aw.AdminWrite(
                v=1,
                request_id="old-write",
                verb=AdminVerb.CYCLE_SET,
                device_id="synthetic-portal",
                provider_id=None,
                if_settings_sha256=files.current_digest,
                changes=(aw.SettingChange(key="ai.early.cadence_s", value=1200),),
            )
        )
        assert type(result) is aw.AdminRefused
        assert result.code == "CAPABILITY_UNAVAILABLE"
        assert journal.replay() == before
        assert runtime.settings.configured_cadence_s == 900
        assert not (tmp_path / "settings.json").exists()


def test_private_v1_file_reads_without_rewrite_then_explicit_v2_write_preserves_prefix(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (base, clock, journal, runtime, files, _controller):
        excluded = {
            "ai.early.symbols",
            "ai.early.horizons_s",
            "ai.early.cycle_offset_s",
            "ai.early.forecast_deadline_s",
            "episode.max_repair",
            "ensemble.pool.min_ok",
        }
        legacy_base = {k: v for k, v in files.effective_values(()).items() if k not in excluded}
        legacy_after = {**legacy_base, "ai.early.cadence_s": 1200}
        event = journal.append(
            BrainAdminRecord(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.CYCLE_SET,
                actor="HUMAN",
                device_id="synthetic-portal-device",
                provider_id=None,
                account_id=None,
                before_sha256=canonical_sha256(legacy_base),
                after_sha256=canonical_sha256(legacy_after),
                terms_status=None,
                switch_reason=None,
                code_chars=None,
            )
        )
        payload = canonical_bytes(
            {
                "v": 1,
                "generation": 1,
                "record_hash": event.record_hash,
                "base_sha256": canonical_sha256(legacy_base),
                "values": ({"key": "ai.early.cadence_s", "value": 1200},),
            }
        )
        files.close()
        path = tmp_path / "settings.json"
        path.write_bytes(payload)
        path.chmod(0o600)
        restored = admin.SettingsFile(tmp_path, journal, base)
        try:
            controller = admin.BrainAdmin(base, runtime, restored)
            current = status(controller)
            assert type(current) is aw.AdminStateV2
            assert current.storage_revision == 1
            assert current.settings_revision == 2
            assert path.read_bytes() == payload
            prefix = tuple(entry.line() for entry in journal.replay())
            reply = controller.handle(
                request(
                    restored, changes=(aw.SettingChangeV2(key="ai.early.cadence_s", value=1800),)
                )
            )
            assert type(reply) is aw.AdminStateV2
            assert reply.storage_revision == 2
            assert rows(journal)[-1].before_sha256 == canonical_sha256(legacy_after)
            assert tuple(e.line() for e in journal.replay())[: len(prefix)] == prefix
            stored = loads_strict(path.read_bytes())
            assert type(stored) is dict
            assert stored["v"] == 2
            assert stored["journal_base_revision"] == 1
        finally:
            restored.close()
        with_file = admin.SettingsFile(tmp_path, journal, base)
        try:
            assert with_file.generation == 2
            assert with_file.current_digest == reply.settings_sha256
        finally:
            with_file.close()


@pytest.mark.parametrize("version", [1, 2])
def test_unbound_admin_capability_refusal_matches_native_private_request_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: int
) -> None:
    async def run() -> None:
        # UID substitution exercises codec/branch mechanics only, not peer authority.
        monkeypatch.setattr(server, "peer_identity", lambda _peer: server.PeerIdentity(1, 1002, 1))
        listener = server.CoreServer(
            FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getegid()
        )
        await listener.start()
        try:
            message: aw.AdminRequest
            if version == 1:
                message = aw.AdminRead(v=1, request_id="unbound", verb="brain.status")
            else:
                message = aw.AdminReadV2(v=2, request_id="unbound", verb="brain.status")
            reader, writer = await asyncio.open_unix_connection(listener.path)
            writer.write(aw.encode_request(message))
            await writer.drain()
            reply = aw.decode_reply(await receive(reader))
            assert reply.v == version
            assert type(reply) is (aw.AdminRefused if version == 1 else aw.AdminRefusedV2)
            assert isinstance(reply, (aw.AdminRefused, aw.AdminRefusedV2))
            assert reply.code == "CAPABILITY_UNAVAILABLE"
            assert not (tmp_path / "settings.json").exists()
            writer.close()
            await writer.wait_closed()
        finally:
            await listener.close()
        assert not listener.path.exists()

    asyncio.run(run())


def test_native_repair_policy_zero_comes_from_actual_human_settings_file(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        assert cycle_policy(files).max_repair == 1
        budget = runtime.budget
        result = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="episode.max_repair", value=0),))
        )
        assert type(result) is aw.AdminStateV2
        assert cycle_policy(files).max_repair == 0
        assert {row.key: row.value for row in result.values}["episode.max_repair"] == 0
        before, body = journal.replay(), (tmp_path / "settings.json").read_bytes()
        rejected = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key="episode.max_repair", value=False),))
        )
        assert type(rejected) is aw.AdminRefusedV2
        assert rejected.code == "SETTINGS_REFUSED"
        assert journal.replay() == before
        assert (tmp_path / "settings.json").read_bytes() == body
        assert runtime.budget is budget


def test_unreleased_file2_prior_scope_is_preserved_and_refused_without_reset(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (base, clock, journal, _runtime, files, _controller):
        old_base = {
            name: value
            for name, value in files.effective_values(()).items()
            if name != "episode.max_repair"
        }
        old_after = {**old_base, "ai.early.cadence_s": 1200}
        entry = journal.append(
            BrainAdminRecord(
                at_utc_ns=clock.now_utc_ns(),
                verb=AdminVerb.CYCLE_SET,
                actor="HUMAN",
                device_id="synthetic-portal",
                provider_id=None,
                account_id=None,
                before_sha256=canonical_sha256(old_base),
                after_sha256=canonical_sha256(old_after),
                terms_status=None,
                switch_reason=None,
                code_chars=None,
            )
        )
        body = canonical_bytes(
            {
                "v": 2,
                "generation": 1,
                "record_hash": entry.record_hash,
                "base_sha256": canonical_sha256(old_base),
                "journal_base_revision": 2,
                "values": ({"key": "ai.early.cadence_s", "value": 1200},),
            }
        )
        files.close()
        path = tmp_path / "settings.json"
        path.write_bytes(body)
        path.chmod(0o600)
        before = tuple(e.line() for e in journal.replay())
        with pytest.raises(admin.SettingsRefusedError):
            admin.SettingsFile(tmp_path, journal, base)
        assert path.read_bytes() == body
        assert tuple(e.line() for e in journal.replay()) == before


def test_actual_setting_scopes_are_read_only_without_changing_legacy_or_current_projection() -> (
    None
):
    for revision in (1, 2):
        scope = admin._scope(revision)
        before = tuple(scope.items())
        key = scope["ai.early.enabled"]
        with pytest.raises(TypeError):
            scope["injected.setting"] = key  # type: ignore[index]
        with pytest.raises(TypeError):
            del scope["ai.early.enabled"]  # type: ignore[attr-defined]
        assert tuple(scope.items()) == before
        assert scope["ai.early.enabled"] is key


def test_identical_human_replay_queues_distinct_lookup_without_new_human_or_effect(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import lifecycle_files_data  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader.agent.brain.accounts import AccountBook  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader_domain.brain_wire import AccountOperationLookupControlV1, LinkVerb  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        owner.recover()
        owner = type(owner)(runtime, owner.contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        book = AccountBook.of(journal).digest()
        reply = controller.handle(pending.action)
        assert type(reply) is aw.AdminActionStateV2
        assert reply.state == "DEFERRED"
        assert len(runtime._outbox) == 1
        session, frame = runtime._outbox[0]
        assert frame.verb is LinkVerb.SIGNOUT
        assert type(frame.body) is AccountOperationLookupControlV1
        assert frame.body.action == "LOOKUP"
        assert frame.body.session_start_nonce == session.hello.start_nonce
        assert pending.request is not None
        assert frame.body.operation_id == pending.request.operation_id
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert AccountBook.of(journal).digest() == book
        assert pending.completion is None
        # Same outstanding metadata request refuses rather than queueing another or renewing it.
        captured = owner._lookups[session.provider_id]
        refused = controller.handle(pending.action)
        assert type(refused) is aw.AdminRefusedV2
        assert owner._lookups[session.provider_id] is captured
        assert len(runtime._outbox) == 1
        assert tuple(entry.line() for entry in journal.replay()) == before
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(session.provider_id)


def test_identical_human_unknown_lookup_without_current_runner_is_held_without_queue(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import lifecycle_files_data  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        owner.recover()
        owner = type(owner)(runtime, owner.contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        runtime.detach(runtime.runner_session(pending.action.provider_id))
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        reply = controller.handle(pending.action)
        assert type(reply) is aw.AdminRefusedV2
        assert owner._lookups == {}
        assert list(runtime._outbox) == []
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_historical_lookup_keeps_different_actual_current_account_and_newer_session_unchanged(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import lifecycle_files_data  # noqa: PLC0415 -- Existing helper import cycle.
    from trader.agent.brain.accounts import AccountBook  # noqa: PLC0415 -- Local DATA-only cross-owner witness.
    from trader_domain.brain_wire import AccountOperationLookupControlV1  # noqa: PLC0415 -- Local DATA-only cross-owner witness.

    base = build_settings(
        valid_bootstrap(),
        (row(MODEL_KEYS[(P, "forecaster")], '"' + old.MODEL + '"', actor=HUMAN),),
    )
    with owners(tmp_path, base) as (base, clock, journal, runtime, settings_file, first_controller):
        # Real public HUMAN add/activate/enabled history, before any operation debt exists.
        current_account = enable_through_admin(first_controller, settings_file)
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        assert pending.action.account_id != current_account
        owner.recover()
        owner = type(owner)(runtime, owner.contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        book = AccountBook.of(journal)
        actual_current = book.current(pending.action.provider_id, clock.now_utc_ns())
        assert actual_current is not None
        assert actual_current.account_id == current_account
        session = runtime.runner_session(pending.action.provider_id)
        reply = controller.handle(pending.action)
        assert type(reply) is aw.AdminActionStateV2
        assert reply.state == "DEFERRED"
        control = runtime._outbox[-1][1].body
        assert type(control) is AccountOperationLookupControlV1
        assert control.account_id == pending.action.account_id
        assert control.account_id != current_account
        assert runtime.runner_session(pending.action.provider_id) is session
        assert (
            AccountBook.of(journal).current(pending.action.provider_id, clock.now_utc_ns())
            == actual_current
        )
        assert AccountBook.of(journal).digest() == book.digest()
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_known_late_unknown_human_replay_emits_no_lookup_or_run_and_keeps_debt(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket  # noqa: PLC0415 -- Actual ordinary-UID socket DATA seam.

    from tests.unit.brain.test_account_operation_current_rpc import (  # noqa: PLC0415 -- Existing helper cycle.
        lifecycle_files_data,
        lookup_completion_data,
    )
    from trader.sys.service import brain_account_operation as operations  # noqa: PLC0415 -- Actual guarded owner; no native role proof.

    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        owner.recover()
        owner = type(owner)(runtime, owner.contexts)
        owner.recover()
        assert pending.request is not None
        history = owner.history(pending.request.operation_id, "e" * 32)
        completion = lookup_completion_data(history)
        left, right = socket.socketpair()
        try:
            ack = owner.complete_lookup(left, completion, completion.nonce)
        finally:
            left.close()
            right.close()
        runtime.bind_account_operation_retirement(owner)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        reply = controller.handle(pending.action)
        assert type(reply) is aw.AdminActionStateV2
        assert reply.state == "DEFERRED"
        assert reply.journal_hash == ack.record_hash
        assert list(runtime._outbox) == []
        assert owner._lookups == {}
        assert tuple(entry.line() for entry in journal.replay()) == before
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(pending.action.provider_id)


def test_actual_runtime_drops_queued_lookup_at_captured_core_frame_deadline_without_send(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import lifecycle_files_data  # noqa: PLC0415 -- Existing helper cycle.

    async def exercise() -> None:
        with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
            owner, pending, _context, _current = lifecycle_files_data(
                account_context_files, clock, journal, runtime
            )
            owner.recover()
            owner = type(owner)(runtime, owner.contexts)
            owner.recover()
            runtime.bind_account_operation_retirement(owner)
            controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
            controller.bind_account_operations(owner)
            session = runtime.runner_session(pending.action.provider_id)
            assert isinstance(session.channel, Channel)
            before = tuple(entry.line() for entry in journal.replay())
            reply = controller.handle(pending.action)
            assert type(reply) is aw.AdminActionStateV2
            captured = owner._lookups[session.provider_id]
            assert captured[3] - captured[2] == runtime.settings.frame_timeout_ms * 1000000
            clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
            await runtime.start()
            # Event-loop FIFO barrier follows the already-scheduled real pump; no delay/budget lift.
            barrier = asyncio.Event()
            asyncio.get_running_loop().call_soon(barrier.set)
            try:
                await barrier.wait()
                assert session.channel.sent.empty()
                assert list(runtime._outbox) == []
                assert owner._lookups == {}
                assert tuple(entry.line() for entry in journal.replay()) == before
                assert pending.completion is None
            finally:
                await runtime.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("frontier", ["settings", "accounts"])
def test_actual_human_lookup_replay_aborts_at_first_native_row_before_any_success_or_queued_read(
    frontier: str,
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import lifecycle_files_data  # noqa: PLC0415 -- Existing helper cycle.
    from trader.agent.brain import accounts  # noqa: PLC0415 -- Actual required reply projection.
    from trader_domain.brain_records import read_entry as native_read  # noqa: PLC0415 -- Settings keeps its actual durable decoder.

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        owner.recover()
        owner = type(owner)(runtime, owner.contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        observed: list[object] = []

        def expires_after_actual_decode(line: bytes, *, position: int = 0) -> JournalEntry:
            entry = native_read(line, position=position)
            observed.append(entry)
            clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
            return entry

        if frontier == "settings":
            monkeypatch.setattr(admin, "read_entry", expires_after_actual_decode)
        else:
            actual_rows = accounts._aborting_rows

            def expires_after_actual_row[T](
                entries: Iterable[T], abort: Callable[[], None]
            ) -> Iterator[T]:
                for entry in actual_rows(entries, abort):
                    observed.append(entry)
                    clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
                    yield entry

            monkeypatch.setattr(accounts, "_aborting_rows", expires_after_actual_row)
        reply = controller.handle(pending.action)
        assert type(reply) is aw.AdminRefusedV2
        assert observed == [journal.replay()[0]]
        assert len(before) > len(observed)
        assert list(runtime._outbox) == []
        assert owner._lookups == {}
        assert owner._pending == {}
        assert pending.completion is None
        assert tuple(entry.line() for entry in journal.replay()) == before


@pytest.mark.parametrize("ending", ["unknown-known", "terminal"])
@pytest.mark.parametrize("damage", ["none", "predecessor", "account-add"])
def test_actual_admin_retained_known_result_requires_full_sealed_operation_lineage(  # noqa: PLR0915 -- One whole actual Admin/journal lineage witness.
    ending: str,
    damage: str,
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_account_operation_current_rpc import (  # noqa: PLC0415 -- Existing helper cycle; no native role proof.
        lifecycle_files_data,
        lookup_completion_data,
    )
    from tests.unit.brain.test_account_operation_wire import completed_data  # noqa: PLC0415 -- Synthetic result DATA only.
    from trader.sys.service.brain_account_operation import AccountOperationOwner  # noqa: PLC0415 -- Actual bounded producer.
    from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415 -- Actual native journal schema.
    from trader_domain.brain_wire import AccountOperationResultV1  # noqa: PLC0415 -- Existing result codec.
    from trader_domain.canonical_json import canonical_bytes, canonical_sha256  # noqa: PLC0415 -- Original digest algorithm.

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        owner, pending, _context, _current = lifecycle_files_data(
            account_context_files, clock, journal, runtime
        )
        assert pending.request is not None
        assert pending.claim is not None
        if ending == "unknown-known":
            owner.recover()
            history = owner.history(pending.request.operation_id, "c" * 32)
            result = lookup_completion_data(history).result
            previous = journal.replay()[-1]
            stage = "UNKNOWN"
        else:
            value = completed_data()
            for key in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "operation_id",
                "admin_record_hash",
                "intent_record_hash",
                "publication_record_hash",
                "context_sha256",
                "start_nonce",
            ):
                value[key] = getattr(pending.request, key)
            value["core_dispatch_claim_sha256"] = pending.claim.record_hash
            terminal = {key: item for key, item in value.items() if key != "root_terminal_sha256"}
            terminal["format"] = "helper.account-operation.exit.v1"
            value["root_terminal_sha256"] = canonical_sha256(terminal)
            result = AccountOperationResultV1.model_validate_json(canonical_bytes(value))
            previous = pending.claim
            stage = "TERMINAL"
            owner.contexts.retire_operation(pending.request, expected=pending.witness)
        assert isinstance(previous.record, AccountOperationRecordV1)
        body = {
            **previous.record.body(),
            "stage": stage,
            "result": result,
            "previous_operation_record_hash": previous.record_hash,
        }
        if damage == "predecessor":
            body["previous_operation_record_hash"] = "e" * 64
        elif damage == "account-add":
            body["account_add_record_hash"] = "e" * 64
        sealed = journal.append(AccountOperationRecordV1.model_validate(body, strict=True))
        fresh = AccountOperationOwner(runtime, owner.contexts)
        fresh.recover()
        runtime.bind_account_operation_retirement(fresh)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=fresh.contexts)
        controller.bind_account_operations(fresh)
        before = tuple(entry.line() for entry in journal.replay())
        reply = controller.handle(pending.action)
        if damage == "none":
            assert type(reply) is aw.AdminActionStateV2
            assert reply.journal_hash == sealed.record_hash
            assert reply.state == ("APPLIED" if ending == "terminal" else "DEFERRED")
        else:
            assert type(reply) is aw.AdminRefusedV2
        assert list(runtime._outbox) == []
        assert fresh._lookups == {}
        assert fresh._pending == {}
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_actual_prepare_failure_early_unknown_replay_is_deferred_without_dispatch_or_lookup(
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
    tmp_path: Path,
) -> None:
    from tests.unit.brain.test_journal import admin as human_data  # noqa: PLC0415 -- Existing actual journal DATA builder.
    from trader.sys.service.brain import _CoreContextIdentityReader  # noqa: PLC0415 -- Existing native-file DATA seam.
    from trader.sys.service.brain_account_context import AccountContextPublisher  # noqa: PLC0415 -- Actual same journal/Clock owner.
    from trader.sys.service.brain_account_operation import AccountOperationOwner  # noqa: PLC0415 -- Actual prepare producer.
    from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415 -- Existing native codec.

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _controller):
        category = account_context_files / "operations"
        category.mkdir(mode=0o755)
        category.chmod(0o755)
        template = human_data(clock).body()
        journal.append(
            BrainAdminRecord.model_validate(
                {**template, "verb": AdminVerb.ACCOUNT_ADD}, strict=True
            )
        )
        native = action(AdminVerb.ACCOUNT_SIGNOUT, account=cast("str", template["account_id"]))
        human = journal.append(
            BrainAdminRecord.model_validate(
                {**template, "verb": native.verb, "device_id": native.device_id}, strict=True
            )
        )
        owner = AccountOperationOwner(
            runtime, AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        )
        owner.recover()
        with pytest.raises(RuntimeRefusedError, match="RUNNER_UNAVAILABLE"):
            owner.prepare(native, human)
        records = [
            entry
            for entry in journal.replay()
            if isinstance(entry.record, AccountOperationRecordV1)
        ]
        assert [cast("AccountOperationRecordV1", entry.record).stage for entry in records] == [
            "INTENT",
            "UNKNOWN",
        ]
        assert all(
            cast("AccountOperationRecordV1", entry.record).request is None
            and cast("AccountOperationRecordV1", entry.record).result is None
            for entry in records
        )
        runtime.bind_account_operation_retirement(owner)
        controller = admin.BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        reply = controller.handle(native)
        assert type(reply) is aw.AdminActionStateV2
        assert reply.state == "DEFERRED"
        assert reply.journal_hash == records[-1].record_hash
        assert owner._pending == {}
        assert owner._lookups == {}
        assert list(runtime._outbox) == []
        assert tuple(entry.line() for entry in journal.replay()) == before
