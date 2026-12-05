"""Actual Core FULL/component provenance and original P10 callable controls.

Public controlled fixture publications establish no Core UID, HUMAN, feature publisher,
PAPER coverage, arming or order admission. The original runtime alone composes setups.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_adapt_runtime import genesis_event, original_row, owner
from tests.unit.plans.test_crp3_plan import KEY, Case, case
from trader.learn.adapt.book import AdaptBook
from trader.learn.adapt.compiled import NativeCompiledRules
from trader.learn.adapt.models import AdaptControl
from trader.learn.adapt.registered import NativeRegisteredRules
from trader.store.connection import WriterConnection
from trader.store.repos.learn_adapt import AdaptStoreError, LearnAdaptRepository
from trader.store.repos.strategy import StrategyRepository
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_adapt import CellKey
from trader_domain.learn_vocab import FreezeMode
from trader_domain.plan_eval import TriggerParams
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import plain_object
from trader_domain.strategy_definition import CodeSourcePin

if TYPE_CHECKING:
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import Params, Row
    from trader.store.writer_thread import WriterThread
    from trader_domain.learn_adapt import AdaptationSet

__all__ = ["owner"]
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
PHYSICAL_READ = (
    "WITH RECURSIVE compiled_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM compiled_read WHERE n<1000000) "
    "SELECT sum(n) FROM compiled_read"
)


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + WAIT_NS


def publish(
    owner: WriterThread,
    value: Case,
    manifest: AdaptationSet,
    *,
    freeze: FreezeMode,
    revision: int = 1,
) -> None:
    repository = LearnAdaptRepository(owner)
    event = genesis_event(manifest)
    event.update(
        event_id="chg_" + str(revision - 1) * 26,
        sequence=revision,
        after_config_version=revision,
        control=plain_object(
            AdaptControl(freeze=freeze, baseline_set_id=value.manifest.adapt_set_id).model_dump(
                mode="json"
            )
        ),
    )

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            # Original Store component publication grants no process/HUMAN authority.
            repository._publication_pending(
                writer,
                manifest=manifest,
                original_row=original_row(manifest, version=revision),
                event=event,
                rule_versions=(value.version,),
            )

    owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def registered(
    owner: WriterThread, value: Case, *, freeze: FreezeMode = FreezeMode.HOLD
) -> tuple[LearnAdaptRepository, NativeRegisteredRules, StrategyRegistrationReceipt]:
    publish(owner, value, value.manifest, freeze=freeze)
    adaptation = LearnAdaptRepository(owner)
    strategies = StrategyRepository(owner, max_definition_bytes=262_144)
    receipt = await strategies.register(
        value.definition,
        adapt_set_id=value.manifest.adapt_set_id,
        parent_strategy_version_id=None,
        deadline_ns=deadline(owner),
    )
    return adaptation, NativeRegisteredRules(adaptation, strategies), receipt


@pytest.mark.parametrize("freeze", [FreezeMode.HOLD, FreezeMode.FULL])
def test_actual_registered_callable_and_current_factor_survive_change_freeze(
    owner: WriterThread, freeze: FreezeMode
) -> None:
    async def run() -> None:
        value = case()
        adaptation, reader, receipt = await registered(owner, value, freeze=freeze)
        compiler = NativeCompiledRules(
            reader,
            selections=((value.definition, receipt),),
            facts=value.facts,
            params=TriggerParams(),
        )
        book = AdaptBook(adaptation, compiler=compiler)
        view = await book.recover(deadline_ns=deadline(owner))
        native_id = receipt.registration.strategy_version_id
        assert view.compiled is not None
        assert view.control.freeze is freeze
        assert "ADAPT_REGISTERED_RULES_UNAVAILABLE" not in view.control.safe_holds
        assert book.multiplier(
            value.cell, KEY.symbol, value.cell.family, 1, now_ns=100, strategy_version_id=native_id
        ) == Decimal("0.25")
        actual = view.compiled.runtime_for(value.cell, native_id)
        assert actual is not None
        clock = owner.clock
        assert isinstance(clock, ManualClock)
        clock.step_utc_ns(value.clock.now_utc_ns() - clock.now_utc_ns())
        setup = actual(
            key=KEY,
            origin_id="original-setup-reference",
            cell=value.cell,
            family="CRYPTO",
            cluster="L1",
            valid_until_ms=clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
            book=RiskBook.PAPER,
        )
        assert actual.strategy_version_id == native_id
        assert setup.request is not None
        assert setup.request.book is RiskBook.PAPER
        assert setup.request.cell == value.cell
        assert setup.request.plan.trigger_all[0].value == Decimal("103.01")
        before = view.compiled
        book.hold("CONTROLLED_ADAPT_READER_UNAVAILABLE")
        assert book.view is not None
        assert book.view.compiled is before
        assert book.multiplier(
            value.cell, KEY.symbol, value.cell.family, 1, now_ns=100, strategy_version_id=native_id
        ) == Decimal("0.25")

    asyncio.run(run())


@pytest.mark.parametrize(
    "missing", ["native-id", "rule-id", "facts", "params", "cell", "selection"]
)
def test_missing_original_compiler_inputs_never_become_a_neutral_factor(
    owner: WriterThread, missing: str
) -> None:
    async def run() -> None:
        value = case()
        adaptation, reader, receipt = await registered(owner, value)
        compiler = NativeCompiledRules(
            reader,
            selections=() if missing == "selection" else ((value.definition, receipt),),
            facts=None if missing == "facts" else value.facts,
            params=None if missing == "params" else TriggerParams(),
        )
        book = AdaptBook(adaptation, compiler=compiler)
        await book.recover(deadline_ns=deadline(owner))
        cell = (
            CellKey(
                lineage_id=value.cell.lineage_id, family=value.cell.family, regime_bucket="UNKNOWN"
            )
            if missing == "cell"
            else value.cell
        )
        native_id = (
            None
            if missing == "native-id"
            else value.version.rule_version_id
            if missing == "rule-id"
            else receipt.registration.strategy_version_id
        )
        assert (
            book.multiplier(
                cell, KEY.symbol, cell.family, 1, now_ns=100, strategy_version_id=native_id
            )
            is None
        )
        legacy = AdaptBook(adaptation)
        await legacy.recover(deadline_ns=deadline(owner))
        assert (
            legacy.multiplier(
                value.cell,
                KEY.symbol,
                value.cell.family,
                1,
                now_ns=100,
                strategy_version_id=receipt.registration.strategy_version_id,
            )
            is None
        )

    asyncio.run(run())


def test_actual_current_fire_set_reuses_the_same_original_registered_rule_version(
    owner: WriterThread,
) -> None:
    async def run() -> None:
        value = case()
        adaptation, reader, receipt = await registered(owner, value)
        compiler = NativeCompiledRules(
            reader,
            selections=((value.definition, receipt),),
            facts=value.facts,
            params=TriggerParams(),
        )
        book = AdaptBook(adaptation, compiler=compiler)
        first = await book.recover(deadline_ns=deadline(owner))
        later = value.manifest.model_copy(
            update={"adapt_set_id": "ads_" + "1" * 26, "parent_ads_id": value.manifest.adapt_set_id}
        )
        publish(owner, value, later, freeze=FreezeMode.FULL, revision=2)
        current = await adaptation.capture(deadline_ns=deadline(owner))
        assert current.manifest == later
        installed = book.install(current)
        assert installed.compiled is not None
        native_id = receipt.registration.strategy_version_id
        actual = installed.compiled.runtime_for(value.cell, native_id)
        assert actual is not None
        assert actual.version == value.version
        assert first.compiled is not None
        assert actual is first.compiled.runtime_for(value.cell, native_id)
        assert receipt.registration.rule_source.adapt_set_id != later.adapt_set_id
        assert book.multiplier(
            value.cell, KEY.symbol, value.cell.family, 1, now_ns=100, strategy_version_id=native_id
        ) == Decimal("0.25")
        recovered = await book.recover(deadline_ns=deadline(owner))
        assert recovered.stored.manifest == later
        assert recovered.compiled is not None
        assert recovered.compiled.runtime_for(value.cell, native_id) is not None
        stale = book.install(first.stored)
        assert stale.stored == current

    asyncio.run(run())


def test_same_snapshot_metadata_without_matching_compiled_source_stays_unavailable(
    owner: WriterThread,
) -> None:
    async def run() -> None:
        value = case()
        adaptation, reader, receipt = await registered(owner, value)
        compiler = NativeCompiledRules(
            reader,
            selections=((value.definition, receipt),),
            facts=value.facts,
            params=TriggerParams(),
        )
        book = AdaptBook(adaptation, compiler=compiler)
        view = await book.recover(deadline_ns=deadline(owner))
        assert view.compiled is not None
        mismatched = replace(view.compiled, stored=replace(view.stored, event_sequence=0))
        held = book.install(view.stored, compiled=mismatched)
        assert held.compiled is None
        assert "ADAPT_REGISTERED_RULES_UNAVAILABLE" in held.control.safe_holds
        assert (
            book.multiplier(
                value.cell,
                KEY.symbol,
                value.cell.family,
                1,
                now_ns=100,
                strategy_version_id=receipt.registration.strategy_version_id,
            )
            is None
        )

    asyncio.run(run())


def test_pending_capture_preserves_actual_parent_lease_and_interrupts_child_sql(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = case()
    publish(owner, value, value.manifest, freeze=FreezeMode.HOLD)
    repository = LearnAdaptRepository(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    child = deadline(owner)
    parent = child + WAIT_NS
    original_query, original_clock = WriterConnection.query, clock.monotonic_ns
    state = {"inside": False, "checks": 0, "completed": False}

    def at_progress() -> int:
        if state["inside"]:
            state["checks"] += 1
            if state["checks"] == 2:
                clock.advance_ns(child - original_clock())
        return original_clock()

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT sequence,event_json,audit_seq FROM learn_adapt_event"):
            state["inside"] = True
            try:
                original_query(writer, PHYSICAL_READ)
                state["completed"] = True
            finally:
                state["inside"] = False
        return original_query(writer, sql, params)

    def parent_check() -> None:
        if original_clock() >= parent:
            raise TimeoutError("controlled original parent horizon ended")

    def read(writer: WriterConnection) -> None:
        with writer.transaction(), writer.read_budget(parent_check):
            token = (
                writer._active_read_budget()
            )  # Actual native parent token, not a DATA surrogate.
            with pytest.raises(TimeoutError, match="ADAPT_ORIGINAL_DEADLINE_ENDED"):
                repository.capture_pending(writer, deadline_ns=child)
            assert (
                writer._active_read_budget() is token
            )  # The original physical lease must be restored.
            assert writer.query("SELECT 1") == [(1,)]

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", at_progress)
        patch.setattr(WriterConnection, "query", query)
        owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert state["checks"] == 2
    assert not state["completed"]
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_pending_capture_requires_the_original_full_transaction(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)
    with pytest.raises(AdaptStoreError, match="ADAPT_CAPTURE_CALLER_TRANSACTION_REQUIRED"):
        owner.call(lambda writer: repository.capture_pending(writer, deadline_ns=deadline(owner)))


def test_missing_actual_current_pointer_does_not_seed_from_catalogue_data(
    owner: WriterThread,
) -> None:
    async def run() -> None:
        value = case()
        adaptation = LearnAdaptRepository(owner)
        reader = NativeRegisteredRules(
            adaptation, StrategyRepository(owner, max_definition_bytes=262_144)
        )
        compiler = NativeCompiledRules(
            reader, selections=(), facts=value.facts, params=TriggerParams()
        )
        book = AdaptBook(adaptation, compiler=compiler)
        result = await book.recover(deadline_ns=deadline(owner))
        assert result.stored.manifest is None
        assert result.compiled is not None
        assert result.compiled.rules == ()
        assert book.multiplier(value.cell, KEY.symbol, value.cell.family, 1, now_ns=100) is None
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM config")) == [(0,)]

    asyncio.run(run())


def test_actual_definition_without_its_matching_native_registration_is_not_compiled(
    owner: WriterThread,
) -> None:
    async def run() -> None:
        value = case()
        adaptation, reader, receipt = await registered(owner, value)
        different = value.definition.model_copy(
            update={
                "source_pins": (
                    CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="b" * 64),
                )
            }
        )
        compiler = NativeCompiledRules(
            reader, selections=((different, receipt),), facts=value.facts, params=TriggerParams()
        )
        book = AdaptBook(adaptation, compiler=compiler)
        result = await book.recover(deadline_ns=deadline(owner))
        assert result.compiled is not None
        assert result.compiled.rules == ()
        assert "ADAPT_REGISTERED_RULES_UNAVAILABLE" in result.control.safe_holds
        assert (
            book.multiplier(
                value.cell,
                KEY.symbol,
                value.cell.family,
                1,
                now_ns=100,
                strategy_version_id=receipt.registration.strategy_version_id,
            )
            is None
        )

    asyncio.run(run())
