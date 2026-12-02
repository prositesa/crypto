"""Actual HUMAN storage and Core pipeline book joins over declared unit DATA.

No provider/native execution, captured account, Source custody or PAPER order is
proved. The existing owners create all decisions; none is converted to record2.
"""

from __future__ import annotations

import asyncio
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_admin import owners, request
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_final_v2_production import actual_decision, drive
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in STATUS fixture.
from trader.config.brain_keys import AI_BOOK, AiBook
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.paper_brain_authority import (
    BrainAuthorityUnavailableError,
    BrainOrderAuthorities,
)
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import DecisionV2
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    BrainAdminRecord,
    BrainAdminRecordV2,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("base_paper", [False, True])
def test_only_durable_human_selection_creates_origin_and_storage_stays_v3(
    tmp_path: Path, base_paper: bool
) -> None:
    base = build_settings(
        valid_bootstrap(),
        (row(AI_BOOK, '"PAPER"', actor=HUMAN),) if base_paper else (),
    )
    assert base.get(AI_BOOK) is (AiBook.PAPER if base_paper else AiBook.PREDICT_ONLY)
    with owners(tmp_path, base) as (_base, _clock, journal, _runtime, files, controller):
        assert files.current_paper_origin() is None
        before = journal.replay()
        path = tmp_path / "settings.json"
        assert not path.exists()
        live = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key=AI_BOOK.name, value="LIVE"),))
        )
        assert isinstance(live, aw.AdminRefusedV2)
        assert journal.replay() == before
        assert not path.exists()
        reply = controller.handle(
            request(files, changes=(aw.SettingChangeV2(key=AI_BOOK.name, value="PAPER"),))
        )
        assert isinstance(reply, aw.AdminStateV2)
        assert reply.state == "APPLIED"
        origin = files.current_paper_origin()
        assert origin is not None
        assert origin.settings_record_hash == reply.journal_hash
        assert origin.settings_generation == files.generation == reply.generation
        assert origin.settings_sha256 == files.current_digest == reply.settings_sha256
        human = next(entry for entry in journal.replay() if entry.record_hash == reply.journal_hash)
        assert isinstance(human.record, (BrainAdminRecord, BrainAdminRecordV2))
        assert human.record.actor == "HUMAN"
        assert human.record.after_sha256 == origin.settings_sha256
        raw = path.read_bytes()
        document = loads_strict(raw)
        assert isinstance(document, dict)
        assert document["v"] == 3
        assert document["journal_base_revision"] == 3
        assert reply.storage_revision == 3
        assert reply.settings_revision == 3
        assert files.current_paper_origin() == origin
        assert path.read_bytes() == raw
        files.close()
        with closing(SettingsFile(tmp_path, journal, base)) as reopened:
            assert reopened.current_paper_origin() == origin
            assert path.read_bytes() == raw


def test_real_paper_selection_keeps_one_original_final_call_and_same_accepted_refs(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            origin = given.files.current_paper_origin()
            assert origin is not None
            actual = await drive(given, cycle, pack, boundary)
            assert len(actual.finals) == 1
            entries = given.journal.replay()
            decision = actual_decision(entries, actual)
            assert decision.final_origin == origin
            opening = next(
                entry
                for entry in entries
                if entry.record_hash == decision.episode_opened_record_hash
            )
            assert isinstance(opening.record, EpisodeOpenedRecord)
            start = next(
                entry
                for entry in entries
                if entry.record_hash == opening.record.started_record_hash
            )
            assert isinstance(start.record, CycleStartedRecordV3)
            assert start.record.final_origin == opening.record.final_origin == origin
            human = next(
                entry for entry in entries if entry.record_hash == origin.settings_record_hash
            )
            assert entries.index(human) < entries.index(start)
            with (
                closing(
                    BrainOrderAuthorities(
                        given.journal, given.store, given.clock, given.runtime._specs
                    )
                ) as unbound,
                pytest.raises(
                    BrainAuthorityUnavailableError, match="BRAIN_CURRENT_PAPER_ORIGIN_UNAVAILABLE"
                ),
            ):
                unbound.for_book(RiskBook.PAPER).accepted_entry(decision.decision_id)
            with closing(
                BrainOrderAuthorities(
                    given.journal,
                    given.store,
                    given.clock,
                    given.runtime._specs,
                    current_paper_origin=given.files.current_paper_origin,
                )
            ) as owner:
                accepted = owner.for_book(RiskBook.PAPER).accepted_entry(decision.decision_id)
                assert accepted is not None
                answer, decision_entry, final_entry = accepted
                assert isinstance(answer, DecisionV2)
                assert answer.book is RiskBook.PAPER
                assert isinstance(decision_entry.record, DecisionRecordV3)
                assert decision_entry.record == decision
                assert isinstance(final_entry.record, AiCallRecordV3)
                assert final_entry.record.result.output_json == actual.finals[0].raw
                assert final_entry.record_hash == actual.finals[0].receipt.journal_hash
                assert (
                    decision.decision_id in owner.for_book(RiskBook.PAPER).registered_authorities()
                )
                assert (
                    owner.for_book(RiskBook.SIMULATION).accepted_entry(decision.decision_id) is None
                )
                assert given.journal.replay() == entries
                reply = given.status_owner.controller.handle(
                    request(
                        given.files,
                        changes=(aw.SettingChangeV2(key=AI_BOOK.name, value="PREDICT_ONLY"),),
                    )
                )
                assert isinstance(reply, aw.AdminStateV2)
                assert reply.state == "APPLIED"
                assert given.files.current_paper_origin() is None
                assert owner.for_book(RiskBook.PAPER).accepted_entry(decision.decision_id) is None
                assert sum(
                    isinstance(entry.record, AiDispatchRecordV3) for entry in given.journal.replay()
                ) == sum(isinstance(entry.record, AiDispatchRecordV3) for entry in entries)
                assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())


def test_predict_only_default_finishes_forecasts_without_any_final_or_paper_grant(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files, paper_book=False) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            assert given.files.current_paper_origin() is None
            actual = await drive(given, cycle, pack, boundary)
            assert actual.result.handoff_reason == "PAPER_SELECTION_REQUIRED"
            assert actual.finals == ()
            assert actual.issued
            assert {request.role for request in actual.issued} == {Role.FORECASTER}
            assert not any(
                isinstance(entry.record, DecisionRecordV3) for entry in given.journal.replay()
            )
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())
