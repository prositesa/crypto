"""Selected original P9 producer fixtures over public unit transport DATA only.

Original accounts, STATUS/PROBE, Core, journal and cleanup are retained.
No test suite, Decision append, fake authority, paid or native model is added.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import request as _human_request
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_original_window_p7_owner import BracketClock
from tests.unit.brain.test_pool_runtime import snapshots
from tests.unit.brain.test_runtime import TREE, probe
from tests.unit.brain.test_runtime import Channel as LegacyChannel
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as codex_data
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, CoreInvocationProducer
from trader.agent.brain.scores import _major
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    DEBATE_DEDUPE_S,
    DEBATE_DRIFT_SIGMA,
    DEBATE_MAX_PER_DAY,
    DEBATE_ROUNDS,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    ENSEMBLE_MODE,
    ENSEMBLE_POOL_MIN_OK,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    RAMP_KEYS,
    AiBook,
    EnsembleMode,
)
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_account_context import raw_call_bytes
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as _adminwire
from trader_domain import brain_adminwire as aw
from trader_domain.brain_calibration import calibrate_cell, calibration_snapshot
from trader_domain.brain_catalog import UID_OF, ProviderId, Role, VendorPlan
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiDispatchRecordV3,
    AiInvocationRecord,
    AiInvocationRecordV3,
    CalibrationSnapshotRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CheckStatus,
    SwitchReason,
    WeightSnapshotRecord,
)
from trader_domain.brain_scoring import ScoreCell, cell_score
from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC, GROK_SPEC
from trader_domain.brain_targets import CLIMATOLOGY_HORIZONS_S, TARGET_VERSION
from trader_domain.brain_weights import DEFAULT_WEIGHT_POLICY, BrainSkill, weight_snapshot
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    CallOutcome,
    CallPurpose,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInState,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from trader.agent.brain.cycle import CycleRun
    from trader.agent.brain.runtime import CallReceipt, Session
    from trader.config import ConfigRow
    from trader_domain.brain_calibration import CellCalibration
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import OffsetEstimate
from trader.agent.brain.runtime import CharterDigestReader
from trader_domain.charter import CharterDigest

UNIT_DIGEST = CharterDigest(
    7, hashlib.sha256(b"synthetic public charter admission DATA").hexdigest()
)


class PendingReader:
    """One declared unit reader port; no SafeBox publication or production authority."""

    def __init__(self) -> None:
        self.entered: asyncio.Queue[int] = asyncio.Queue()
        self.settled: asyncio.Queue[int] = asyncio.Queue()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.deadlines: list[int] = []
        self.failure: Exception | None = None

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        self.deadlines.append(deadline_ns)
        self.entered.put_nowait(deadline_ns)
        try:
            await self.release.wait()
            if self.failure is not None:
                raise self.failure
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        else:
            return UNIT_DIGEST
        finally:
            self.settled.put_nowait(deadline_ns)


@dataclass
class _P9Observations8:
    clock: ManualClock
    offset_ns: int = 0
    unavailable: bool = False

    def observe(self) -> OwnedExchangeObservation:
        utc, mono = (self.clock.now_utc_ns(), self.clock.monotonic_ns())
        sample = OffsetSample(self.offset_ns, 0, 0, utc, mono, (utc + self.offset_ns) // NS_PER_MS)
        snapshot = ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(),
            samples=() if self.unavailable else (sample,),
            invalidated=self.unavailable,
        )
        return OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=utc, monotonic_ns=mono)
        )


class _P9Channel22(LegacyChannel):
    """The existing STATUS DATA channel also admits actual original-timing debits."""

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb in {LinkVerb.PROBE_CANARY, LinkVerb.CALL_REQUEST}:
            assert isinstance(frame.body, BrainCallRequest)
            assert any(
                isinstance(entry.record, (AiDispatchRecord, AiDispatchRecordV3))
                and entry.record.request_id == frame.body.request_id
                for entry in self.journal.replay()
            )
        self.sent.put_nowait(frame)

    def request_sent(self, frame: LinkFrame, *, probe_request: bool) -> BrainCallRequest:
        assert frame.verb is (LinkVerb.PROBE_CANARY if probe_request else LinkVerb.CALL_REQUEST)
        assert isinstance(frame.body, BrainCallRequest)
        return frame.body


class _WindowInvocationChannel(_P9Channel22):
    """Declared external replies to the actual sealed native invocation/export."""

    def __init__(self, journal: BrainJournal, root: Path) -> None:
        super().__init__(journal)
        self._calls = root / "calls"

    def request_sent(self, frame: LinkFrame, *, probe_request: bool) -> BrainCallRequest:
        invocation = frame.body
        if probe_request:
            assert frame.verb is LinkVerb.CALL_INVOKE
            assert isinstance(invocation, BrainInvocationV1)
        else:
            assert frame.verb is LinkVerb.CALL_INVOKE_V2
            assert isinstance(invocation, BrainInvocationV2)
        assert isinstance(invocation.request, BrainCallRequest)
        return invocation.request

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb not in (LinkVerb.CALL_INVOKE, LinkVerb.CALL_INVOKE_V2):
            await super().send(frame)
            return
        invocation = frame.body
        assert isinstance(invocation, (BrainInvocationV1, BrainInvocationV2))
        entries = self.journal.replay()
        native = invocation.context
        debit = next(row for row in entries if row.record_hash == native.dispatch_record_hash)
        assert isinstance(debit.record, (AiDispatchRecord, AiDispatchRecordV3))
        (published,) = (
            row
            for row in entries
            if isinstance(row.record, (AiInvocationRecord, AiInvocationRecordV3))
            and row.record.request_id == invocation.request.request_id
        )
        record = published.record
        assert isinstance(record, (AiInvocationRecord, AiInvocationRecordV3))
        assert record.context == native
        assert entries.index(debit) < entries.index(published)
        digest = hashlib.sha256(raw_call_bytes(invocation)).hexdigest()
        export = loads_strict((self._calls / f"{native.call_id}.{digest}.json").read_bytes())
        assert isinstance(export, dict)
        assert (
            export["call_payload_sha256"],
            export["dispatch_record_hash"],
            export["invocation_record_hash"],
            export["provider_id"],
        ) == (digest, debit.record_hash, published.record_hash, native.provider_id.value)
        self.sent.put_nowait(frame)


def _producer_channel(journal: BrainJournal, root: Path, *, native: bool) -> _P9Channel22:
    return _WindowInvocationChannel(journal, root) if native else _P9Channel22(journal)


def _bind_producer_channels(
    owner: status_data.StatusOwnerData, providers: tuple[ProviderId, ...], *, native: bool
) -> dict[ProviderId, _P9Channel22]:
    runtime = owner.runtime
    if native:
        runtime.bind_invocations(
            CoreInvocationProducer(runtime.journal, runtime.clock, publisher=owner.publisher)
        )
    return {
        provider: _producer_channel(runtime.journal, owner.root, native=native)
        for provider in providers
    }


@dataclass
class _P9ProducerWorld4:
    runtime: BrainRuntime
    journal: BrainJournal
    clock: ManualClock
    observations: _P9Observations8
    pack: EvidencePack
    store: PackStore
    pool: ForecastPool
    cycle: BrainCycleEngine
    channels: dict[ProviderId, _P9Channel22]
    sessions: dict[ProviderId, Session]
    status_owner: status_data.StatusOwnerData
    files: SettingsFile


_P9_37_R = ProviderId.GROK_CLI
_P9_40_MODEL = "grok-4.7"
_P9_42_Q = ProviderId.CODEX_CLI
_P9_95_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _p9_97_native_answer(
    given: _P9ProducerWorld4, provider: ProviderId, request: BrainCallRequest, text: str
) -> BrainCallResult:
    """An external transport input, authenticated against its actual pending call."""
    return old.call_result(
        request_id=request.request_id,
        provider_id=provider,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=request.model_id,
        cli_version=given.sessions[provider].hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=given.clock.now_utc_ns(),
        received_utc_ns=given.clock.now_utc_ns(),
        latency_ms=0,
    )


async def _p9_89_activate_probes(given: _P9ProducerWorld4, accounts: dict[ProviderId, str]) -> None:
    for provider, account in accounts.items():
        original = probe(given.clock, account=account)
        fields = original.request.model_dump(mode="python")
        fields.update(
            request_id=request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0),
            model_id=old.MODEL if provider is P else codex_data.MODEL,
        )
        request = BrainCallRequest.model_validate(fields, strict=True)
        channel = given.channels[provider]
        intent = InvocationIntent.probe() if isinstance(channel, _WindowInvocationChannel) else None
        job = BrainJob(provider, request, None, None, 0, 0, None, "unit-echo", intent)
        future = given.runtime.submit(job)
        sent = await asyncio.wait_for(channel.sent.get(), _P9_95_WAIT_S)
        assert channel.request_sent(sent, probe_request=True) == request
        receipt = given.runtime.receive(
            given.sessions[provider],
            _p9_97_native_answer(
                given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})
            ),
        )
        assert receipt is await asyncio.wait_for(future, _P9_95_WAIT_S)


def _bind_fixture_read_ports(runtime: BrainRuntime, reader: CharterDigestReader | None) -> None:
    runtime.bind_output_guard(brain_output_has_secret)
    if reader is not None:
        runtime.bind_charter_reader(reader)


def _observe_fixture_receipt(
    observer: Callable[[BrainCallRequest, CallReceipt], None] | None,
    request: BrainCallRequest,
    receipt: CallReceipt,
) -> None:
    if observer is not None:
        observer(request, receipt)


@asynccontextmanager
async def _p9_59_world(  # noqa: PLR0913 -- Native transport is opt-in without changing the original fixture options.
    tmp_path: Path,
    root: Path,
    *,
    mixed: bool = False,
    extra_specs: tuple[ProviderSpec, ...] = (),
    extra_rows: tuple[ConfigRow, ...] = (),
    initial_snapshots: bool = True,
    charter_reader: CharterDigestReader | None = None,
    native_invocations: bool = False,
) -> AsyncIterator[_P9ProducerWorld4]:
    providers = (P, _P9_42_Q) if mixed else (P,)
    model_rows = [
        row(MODEL_KEYS[P, group], json.dumps(old.MODEL), actor=HUMAN)
        for group in ("forecaster", "advisor", "final")
    ]
    if mixed:
        model_rows.append(
            row(MODEL_KEYS[_P9_42_Q, "forecaster"], json.dumps(codex_data.MODEL), actor=HUMAN)
        )
    base = build_settings(
        valid_bootstrap(),
        tuple(model_rows)
        + tuple(
            value
            for provider in providers
            for value in (
                row(MIN_GAP_KEYS[provider], "0", actor=HUMAN),
                row(RAMP_KEYS[provider], "false", actor=HUMAN),
            )
        )
        + extra_rows,
    )
    settings, models = snapshot(base)
    clock = BracketClock(old.AT_NS) if native_invocations else ManualClock(old.AT_NS)
    directory, settings_dir, pack_dir = (
        tmp_path / "journal",
        tmp_path / "settings",
        tmp_path / "packs",
    )
    for path in (directory, settings_dir, pack_dir):
        path.mkdir(mode=448)
    with (
        BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal,
        PackStore(pack_dir) as store,
    ):
        specs = {P: replace(CLAUDE_SPEC, tree_sha256=TREE)}
        if mixed:
            specs[_P9_42_Q] = replace(CODEX_SPEC, tree_sha256=codex_data.TREE)
        specs.update((spec.provider, spec) for spec in extra_specs)
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            specs,
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None if charter_reader is not None else lambda: "c" * 64,
        )
        _bind_fixture_read_ports(runtime, charter_reader)
        observations = _P9Observations8(clock)
        runtime.bind_timing_observer(observations.observe)
        files = SettingsFile(settings_dir, journal, base)
        runtime.bind_paper_origin_reader(files.current_paper_origin)
        owner, admin = status_data.bind_owner(runtime, base, files, root)
        channels = _bind_producer_channels(owner, providers, native=native_invocations)
        cycle: BrainCycleEngine | None = None
        try:
            connected = await owner.connect(channels[P])
            sessions = {P: connected.session}
            accounts = {P: connected.account}
            if mixed:
                sessions[_P9_42_Q], accounts[_P9_42_Q] = await codex_data._connect(
                    runtime, admin, files, owner.publisher, channels[_P9_42_Q], root, model_set=True
                )
            await runtime.start()
            pack = packs.evidence_pack(as_of_ms=clock.now_utc_ns() // NS_PER_MS)
            store.put(pack)
            pooled = ForecastPool(journal, clock, load_pack=store.get, minimum_ok=lambda: 1)
            cycle = BrainCycleEngine(
                runtime,
                clock,
                build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
                exchange_ms=lambda: clock.now_utc_ns() // NS_PER_MS,
                policy=lambda: CyclePolicy(
                    enabled=True,
                    symbols=("BTCUSDT", "ETHUSDT"),
                    cycle_offset_s=30,
                    forecast_deadline_s=600,
                    horizons_s=(3600, 14400),
                    max_repair=1,
                ),
                prepare=compile_forecast_call,
                pool=pooled,
            )
            cycle.bind_original_timing()
            given = _P9ProducerWorld4(
                runtime,
                journal,
                clock,
                observations,
                pack,
                store,
                pooled,
                cycle,
                channels,
                sessions,
                owner,
                files,
            )
            await _p9_89_activate_probes(given, accounts)
            if initial_snapshots:
                snapshots(journal, clock, pack, old.MODEL)
            assert {route.provider_id for route in runtime.forecast_routes()} == set(providers)
            yield given
        finally:
            try:
                if cycle is not None:
                    await cycle.close()
                await runtime.close()
            finally:
                files.close()


_P9_103_TREE = hashlib.sha256(
    b"Grok offline fallback metadata DATA, never an installed release"
).hexdigest()


def _p9_110_applied(reply: aw.AdminReply) -> aw.AdminActionStateV2:
    assert type(reply) is aw.AdminActionStateV2
    assert reply.state == "APPLIED"
    return reply


def _p9_112_action(verb: AdminVerb, account: str | None = None) -> aw.AdminActionV2:
    return aw.AdminActionV2(
        v=2,
        request_id=f"grok-fallback-{verb.value}-DATA",
        verb=verb,
        device_id="synthetic-human-device",
        provider_id=_P9_37_R,
        account_id=account,
        plan=VendorPlan.GROK_PLUS if verb is AdminVerb.ACCOUNT_ADD else None,
        switch_reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        session_id=None,
    )


_P9_124_P = ProviderId.CLAUDE_CLI


async def _p9_122_accepted_probe(
    given: _P9ProducerWorld4, provider: ProviderId, account: str, *, index: int
) -> None:
    original = probe(given.clock, index, account=account)
    model = (
        original.request.model_id
        if provider is _P9_124_P
        else CODEX_MODEL
        if provider is _P9_42_Q
        else _P9_40_MODEL
    )
    request = BrainCallRequest.model_validate(
        {
            **original.request.model_dump(mode="python"),
            "request_id": request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0),
            "model_id": model,
        },
        strict=True,
    )
    channel = given.channels[provider]
    intent = InvocationIntent.probe() if isinstance(channel, _WindowInvocationChannel) else None
    future = given.runtime.submit(
        BrainJob(provider, request, None, None, 0, 0, None, "unit-echo", intent)
    )
    sent = await asyncio.wait_for(channel.sent.get(), _P9_95_WAIT_S)
    assert channel.request_sent(sent, probe_request=True) == request
    receipt = given.runtime.receive(
        given.sessions[provider],
        _p9_97_native_answer(
            given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})
        ),
    )
    assert receipt is await asyncio.wait_for(future, _P9_95_WAIT_S)
    assert (receipt.result.outcome, receipt.result.reason, receipt.parsed) == (
        CallOutcome.OK,
        None,
        None,
    ), receipt.result.reason
    entries = given.journal.replay()
    call = next(entry.record for entry in entries if entry.record_hash == receipt.journal_hash)
    assert type(call) is AiCallRecord
    assert (call.purpose, call.check, call.result) == (
        CallPurpose.PROBE,
        CheckStatus.NOT_CHECKED,
        receipt.result,
    )
    (verdict,) = (
        entry.record
        for entry in entries
        if type(entry.record) is CanaryVerdictRecordV1
        and entry.record.request_id == request.request_id
    )
    assert verdict.verdict is CanaryVerdict.ACCEPTED_CURRENT
    assert verdict.call_record_hash == receipt.journal_hash


def _p9_138_snapshots_for_routes(given: _P9ProducerWorld4) -> None:
    """One coherent pre-START snapshot bundle; zero history is declared unit DATA."""
    assert not any(
        isinstance(entry.record, (WeightSnapshotRecord, CalibrationSnapshotRecord))
        for entry in given.journal.replay()
    )
    routes = given.runtime.forecast_routes()
    assert {route.provider_id for route in routes} == {_P9_124_P, _P9_42_Q, _P9_37_R}
    as_of = given.pack.as_of_exch_ms
    maps: list[CellCalibration] = []
    records: list[WeightSnapshotRecord | CalibrationSnapshotRecord] = []
    for horizon in CLIMATOLOGY_HORIZONS_S:
        skills = []
        for route in routes:
            cell = ScoreCell(
                provider=route.provider_id,
                model_id=route.model_id,
                cli_major=_major(given.sessions[route.provider_id].hello.cli_version),
                role=Role.FORECASTER,
                target_version=TARGET_VERSION,
                horizon_s=horizon,
            )
            score = cell_score(
                cell,
                (),
                as_of_ms=as_of,
                cadence_s=given.runtime.settings.configured_cadence_s,
                half_life_days=DEFAULT_WEIGHT_POLICY.half_life_days,
            )
            skills.append(
                BrainSkill(cell=cell, all_time=score.skill_all, recent=score.skill_recent)
            )
            maps.append(calibrate_cell(cell, (), n_eff=score.skill_all.n_eff, as_of_ms=as_of))
        weights = weight_snapshot(
            skills, previous=None, w_clim=DEFAULT_WEIGHT_POLICY.w_clim_initial, as_of_ms=as_of
        )
        assert sum((member.weight for member in weights.members), Decimal(0)) == 1
        assert {(m.provider, m.model_id, m.cli_major) for m in weights.members} == {
            (s.cell.provider, s.cell.model_id, s.cell.cli_major) for s in skills
        }
        records.append(
            WeightSnapshotRecord(
                at_utc_ns=given.clock.now_utc_ns(),
                snapshot=weights,
                snapshot_sha256=weights.sha256(),
            )
        )
    calibration = calibration_snapshot(maps, as_of)
    records.append(
        CalibrationSnapshotRecord(
            at_utc_ns=given.clock.now_utc_ns(),
            snapshot=calibration,
            snapshot_sha256=calibration.sha256(),
        )
    )
    for record in records:
        given.journal.append(record)


async def _p9_105_connect_grok(given: _P9ProducerWorld4, root: Path) -> None:
    owner = given.status_owner
    channel = _producer_channel(
        given.journal, root, native=isinstance(given.channels[P], _WindowInvocationChannel)
    )
    session = given.runtime.attach(
        UID_OF[_P9_37_R] + 30,
        RunnerHello(
            provider_id=_P9_37_R,
            cli_version=GROK_SPEC.version_pin,
            tree_sha256=_P9_103_TREE,
            start_nonce="0123456789abcdef0123456789abcdef",
        ),
        channel,
    )
    given.channels[_P9_37_R], given.sessions[_P9_37_R] = (channel, session)
    account = _p9_110_applied(
        owner.controller.handle(_p9_112_action(AdminVerb.ACCOUNT_ADD))
    ).account_id
    assert account is not None
    _p9_110_applied(owner.controller.handle(_p9_112_action(AdminVerb.ACCOUNT_ACTIVATE, account)))
    enabled = owner.controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="enable-grok-fallback-HUMAN-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=_P9_37_R,
            if_settings_sha256=given.files.current_digest,
            changes=(),
        )
    )
    assert type(enabled) is aw.AdminStateV2
    assert enabled.state == "APPLIED"
    sid = _p9_110_applied(
        owner.controller.handle(_p9_112_action(AdminVerb.SIGNIN_START, account))
    ).session_id
    assert sid is not None
    start = await asyncio.wait_for(channel.sent.get(), _P9_95_WAIT_S)
    assert start.verb is LinkVerb.SIGNIN_START
    given.runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=_P9_37_R,
            account_id=account,
            state=SignInState.VERIFYING,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    intent = given.runtime.pending_status(session, sid)
    assert intent is not None
    path = root / "status" / f"{_P9_37_R.value}.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == intent.context_sha256
    owner.publisher.check_status(intent)
    frame = await asyncio.wait_for(channel.sent.get(), _P9_95_WAIT_S)
    assert frame.verb is LinkVerb.ACCOUNT_CHECK
    assert type(frame.body) is AccountStatusCheckV1
    assert (frame.body.session_id, frame.body.operation_id, frame.body.context_sha256) == (
        sid,
        intent.operation_id,
        intent.context_sha256,
    )
    assert path.read_bytes() == raw
    given.runtime.account_status(
        session,
        AccountStatusReportV1(
            operation_version=1,
            session_id=sid,
            operation_id=intent.operation_id,
            context_sha256=intent.context_sha256,
            provider_id=_P9_37_R,
            account_id=account,
            installed=True,
            cli_version=session.hello.cli_version,
            tree_sha256=session.hello.tree_sha256,
            version_ok=True,
            signed_in=True,
            auth_method="oauth",
            reason=None,
            observed_utc_ns=given.clock.now_utc_ns(),
        ),
    )
    given.runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=_P9_37_R,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    given.runtime.check_context_retirement()
    assert not path.exists()
    assert not (root / "login" / f"{_P9_37_R.value}.json").exists()
    await _p9_122_accepted_probe(given, _P9_37_R, account, index=0)
    for provider in (_P9_124_P, _P9_42_Q):
        active = AccountBook.of(given.journal).current(provider, given.clock.now_utc_ns())
        assert active is not None
        await _p9_122_accepted_probe(given, provider, active.account_id, index=1)
    assert {route.provider_id for route in given.runtime.forecast_routes()} == {
        _P9_124_P,
        _P9_42_Q,
        _P9_37_R,
    }
    assert {route.provider_id for route in given.runtime.decision_routes(Role.FINAL)} >= {
        _P9_124_P,
        _P9_42_Q,
    }
    assert {route.provider_id for route in given.runtime.decision_routes(Role.RISK)} >= {_P9_37_R}
    _p9_138_snapshots_for_routes(given)


class _P9UnitObservedTime154(_P9Observations8):
    """Declared offset DATA on the same actual ManualClock, no native time authority."""

    def estimate(self) -> OffsetEstimate:
        return self.observe().point.estimate

    def corrected_utc_ns(self) -> int:
        point = self.observe().point
        if not point.estimate.usable_for_signing or point.estimate.offset_ns is None:
            raise ClockOffsetUnavailableError
        return point.host_utc_ns + point.estimate.offset_ns

    def signing_timestamp_ms(self) -> int:
        return self.corrected_utc_ns() // NS_PER_MS


@asynccontextmanager
async def production_world(
    path: Path,
    root: Path,
    *,
    with_marks: bool = True,
    ensemble_mode: EnsembleMode = EnsembleMode.DISCUSSION,
    charter_reader: CharterDigestReader | None = None,
    native_invocations: bool = False,
    ai_book: AiBook = AiBook.PAPER,
) -> AsyncIterator[tuple[_P9ProducerWorld4, BrainCycleEngine, EvidencePack, int]]:
    assert ai_book in (AiBook.PAPER, AiBook.PREDICT_ONLY)
    rows = (
        *(
            row(MODEL_KEYS[_P9_37_R, group], json.dumps(_P9_40_MODEL), actor=HUMAN)
            for group in ("forecaster", "advisor")
        ),
        *(
            row(MODEL_KEYS[_P9_42_Q, group], json.dumps(CODEX_MODEL), actor=HUMAN)
            for group in ("advisor", "final")
        ),
        row(MIN_GAP_KEYS[_P9_37_R], "0", actor=HUMAN),
        row(RAMP_KEYS[_P9_37_R], "false", actor=HUMAN),
        row(AI_EARLY_ENABLED, "true", actor=HUMAN),
        row(AI_EARLY_SYMBOLS, '["BTCUSDT"]', actor=HUMAN),
        row(AI_EARLY_HORIZONS_S, "[3600,14400]", actor=HUMAN),
        row(AI_EARLY_CYCLE_OFFSET_S, "30", actor=HUMAN),
        row(AI_EARLY_FORECAST_DEADLINE_S, "600", actor=HUMAN),
        row(AI_EARLY_CADENCE_S, "1800", actor=HUMAN),
        row(ENSEMBLE_POOL_MIN_OK, "1", actor=HUMAN),
        row(ENSEMBLE_MODE, json.dumps(ensemble_mode.value), actor=HUMAN),
        row(ENSEMBLE_CANDIDATE_MIN_EDGE, '"0.15"', actor=HUMAN),
        row(DEBATE_ROUNDS, "1", actor=HUMAN),
        row(DEBATE_MAX_PER_DAY, "12", actor=HUMAN),
        row(DEBATE_DEDUPE_S, "3600", actor=HUMAN),
        row(DEBATE_DRIFT_SIGMA, '"0.4"', actor=HUMAN),
    )
    async with _p9_59_world(
        path,
        root,
        mixed=True,
        extra_specs=(replace(GROK_SPEC, tree_sha256=_P9_103_TREE),),
        extra_rows=rows,
        initial_snapshots=False,
        charter_reader=charter_reader,
        native_invocations=native_invocations,
    ) as given:
        await _p9_105_connect_grok(given, root)
        await given.cycle.close()
        if ai_book is AiBook.PAPER:
            selected = given.status_owner.controller.handle(
                _human_request(
                    given.files, changes=(_adminwire.SettingChangeV2(key="ai.book", value="PAPER"),)
                )
            )
            assert isinstance(selected, _adminwire.AdminStateV2)
            assert selected.state == "APPLIED"
            assert given.files.current_paper_origin() is not None
            for provider in (_P9_124_P, _P9_42_Q, _P9_37_R):
                active = AccountBook.of(given.journal).current(provider, given.clock.now_utc_ns())
                assert active is not None
                await _p9_122_accepted_probe(given, provider, active.account_id, index=2)
        else:
            assert given.files.current_paper_origin() is None
        facts = given.pack.facts_of("BTCUSDT")
        assert facts is not None
        pack = EvidencePack.seal(as_of_exch_ms=given.pack.as_of_exch_ms, symbols=(facts,))
        given.store.put(pack)

        def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
            assert (cut, symbols) == (pack.as_of_exch_ms, pack.symbol_names())
            assert given.store.get(pack.content_sha256()) == pack
            return PackBuild(pack, ())

        exchange = _P9UnitObservedTime154(given.clock)
        policy = cycle_policy(given.files)
        now = exchange.corrected_utc_ns() // NS_PER_MS
        boundary = now // (policy.cadence_s * 1000) * (policy.cadence_s * 1000)
        assert boundary == packs.AS_OF_MS
        production = production_cycle(
            given.runtime,
            given.files,
            build,
            exchange,
            given.store,
            marks=(lambda _symbol: Decimal(facts.mark.mark)) if with_marks else None,
        )
        try:
            yield (given, production, pack, boundary)
        finally:
            await production.close()


type FinalMode = Literal["entry", "no_trade", "mismatch_book", "legacy", "secret"]


@dataclass(frozen=True)
class _P9ActualFinal172:
    request: BrainCallRequest
    raw: str
    receipt: CallReceipt


@dataclass(frozen=True)
class _P9ActualRun169:
    result: CycleRun
    issued: tuple[BrainCallRequest, ...]
    finals: tuple[_P9ActualFinal172, ...]


_P9_180_CANARY = "sk-" + "SYNTHETICUNITDATA" * 3


def final_v2_answer(pack: EvidencePack, mode: FinalMode) -> dict[str, object]:
    """Fresh literal V2 ingress DATA; no V1 object is converted or recalled."""
    no_trade = mode == "no_trade"
    return {
        "schema_id": "brain.decision.v2",
        "book": "SIMULATION" if mode == "mismatch_book" else "PAPER",
        "authority": None
        if no_trade
        else {
            "kind": "PLAN",
            "symbols": ["BTCUSDT"],
            "families": [],
            "excluded_symbols": [],
            "exclude_venues": [],
            "sides": ["LONG"],
            "size_factor": "0.4",
            "valid_until_utc_ms": pack.as_of_exch_ms + 120 * 60000,
        },
        "pack_hash": pack.pack_ref,
        "symbol": "BTCUSDT",
        "action": "NO_TRADE" if no_trade else "ENTER_LONG",
        "no_trade_reason": "NO_EDGE" if no_trade else "NONE",
        "entry": {
            "order_kind": "NONE" if no_trade else "LIMIT",
            "price": "" if no_trade else "66900",
            "price_low": "" if no_trade else "66800",
            "price_high": "" if no_trade else "67000",
            "time_in_force": "NONE" if no_trade else "GTC",
            "ttl_min": 0 if no_trade else 30,
        },
        "stop": {
            "price": "" if no_trade else "66000",
            "working_type": "NONE" if no_trade else "MARK_PRICE",
        },
        "take_profits": []
        if no_trade
        else [{"price": "68000", "fraction_pct": 60}, {"price": "69000", "fraction_pct": 40}],
        "horizon": {"timeframe": "1h", "max_hold_min": 137},
        "probability_pct": 58,
        "h1": {"up_pct": 45, "flat_pct": 30, "down_pct": 25},
        "h4": {"up_pct": 48, "flat_pct": 22, "down_pct": 30},
        "confidence_pct": 55,
        "sizing": {
            "basis": "NONE" if no_trade else "RISK_FRACTION",
            "value": "" if no_trade else "0.005",
        },
        "leverage_request": 0 if no_trade else 3,
        "thesis": "The frozen statistics describe the supplied one-hour trend.",
        "bull_case": "The supplied trend remains positive.",
        "bear_case": "The supplied funding is positive.",
        "rationale": _P9_180_CANARY
        if mode == "secret"
        else "Declared V2 unit answer from the issued FINAL.",
        "invalidation": {"price": "66200", "condition": "a 1h close below 66200"},
        "key_risks": ["a public unit news shock"],
        "reasons_not_to_trade": ["positive funding"],
        "decisive_factors": [{"ref": "BTCUSDT.stats", "why": "The supplied statistics."}],
        "advisors": {
            "followed_bull": True,
            "followed_bear": False,
            "followed_risk": True,
            "deviation_reason": "",
        },
        "self_critique": {
            "assumptions": ["the declared trend holds"],
            "contradicting_evidence": ["funding"],
            "what_makes_it_wrong": ["a close below 66200"],
            "overconfident": False,
            "reacting_to_recent_losses": False,
            "revenge_trade": False,
            "better_than_nothing": False,
            "why": "",
        },
        "stated_risk_reward": "" if no_trade else "1.8",
        "stated_ev_r": "" if no_trade else "0.21",
        "data_used": ["BTCUSDT.stats", "BTCUSDT.bars1h", "BTCUSDT.funding"],
        "triggers": [],
        "valid_for_min": 0 if no_trade else 120,
    }


def _p9_181_declared_answer(pack: EvidencePack, role: Role) -> packs.JsonObject:
    """Public unit transport DATA for the role the actual owner issued."""
    if role is Role.FORECASTER:
        document = packs.forecast_answer(pack)
        document["forecasts"] = [
            item for item in document["forecasts"] if item["symbol"] == "BTCUSDT"
        ]
        for item in document["forecasts"]:
            item["h1"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
            item["h4"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
        return document
    if role is Role.FINAL:
        return packs.decision_answer(pack)
    assert role in {Role.BULL, Role.BEAR, Role.RISK}
    return packs.advisor_answer(pack, role.value)


async def drive(  # noqa: PLR0912, PLR0913 -- One driver retains the native owner race and both closed FINAL contracts.
    given: _P9ProducerWorld4,
    cycle: BrainCycleEngine,
    pack: EvidencePack,
    boundary: int,
    *,
    mode: FinalMode = "entry",
    final_schema: Literal["brain.decision.v1", "brain.decision.v2"] = "brain.decision.v2",
    after_first_forecast: Callable[[], None] | None = None,
    after_answer: Callable[[BrainCallRequest, CallReceipt], None] | None = None,
) -> _P9ActualRun169:
    """Respond only to real issued requests; retain the original Runtime receipts."""
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    issued: list[BrainCallRequest] = []
    finals: list[_P9ActualFinal172] = []
    changed = False
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=_P9_95_WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual production neither dispatched nor reached its terminal"
            for received in tuple(waiting):
                if received not in done:
                    continue
                provider = waiting.pop(received)
                frame = received.result()
                request = given.channels[provider].request_sent(frame, probe_request=False)
                assert (request.pack_ref, request.pack_sha256) == (
                    pack.pack_ref,
                    pack.content_sha256(),
                )
                issued.append(request)
                if request.role is Role.FORECASTER and (not changed):
                    changed = True
                    if after_first_forecast is not None:
                        after_first_forecast()
                if request.role is Role.FINAL:
                    assert request.output_schema_id == final_schema
                    document = (
                        packs.decision_answer(pack)
                        if final_schema == "brain.decision.v1" or mode == "legacy"
                        else final_v2_answer(pack, mode)
                    )
                else:
                    document = _p9_181_declared_answer(pack, request.role)
                raw = json.dumps(document)
                receipt = given.runtime.receive(
                    given.sessions[provider], _p9_97_native_answer(given, provider, request, raw)
                )
                assert receipt is not None
                _observe_fixture_receipt(after_answer, request, receipt)
                if request.role is Role.FINAL:
                    finals.append(_P9ActualFinal172(request, raw, receipt))
                else:
                    assert isinstance(receipt.parsed, Parsed)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return _P9ActualRun169(task.result(), tuple(issued), tuple(finals))
    finally:
        for child in (*waiting, task):
            if not child.done():
                child.cancel()
        for child in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await child
