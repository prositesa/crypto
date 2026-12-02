"""A typed REST failure for one original subject cannot starve healthy subjects."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.binance_read.scripted import query_of, response
from tests.unit.service.test_brain_label_publication import labelled_world, mature
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.labels import label_subjects
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_records import ExchangeTimingV1, OutcomeLabelRecordV2
from trader_domain.brain_targets import DEFAULT_LABEL_POLICY
from trader_domain.clock_service import ObservedExchangeTime

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.base.transport import HttpRequest, HttpResponse


def test_typed_rest_failure_keeps_healthy_original_subjects_publishable(tmp_path: Path) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            await mature(source)
            exchange = source.world.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            point = ExchangeTimingV1.from_owned(exchange.observe())
            assert point.exchange_ms is not None
            subjects = label_subjects(
                source.journal.replay(),
                load_pack=source.packs.get,
                now_ms=point.exchange_ms,
                policy=DEFAULT_LABEL_POLICY,
            )
            assert len(subjects) == 4
            first = subjects[0]
            failed_key = (first.prediction.symbol, first.target.horizon_s // 60)
            failed_ids = {
                (row.prediction.prediction_id, row.target.horizon_s)
                for row in subjects
                if (row.prediction.symbol, row.target.horizon_s // 60) == failed_key
            }
            healthy_ids = {
                (row.prediction.prediction_id, row.target.horizon_s)
                for row in subjects
                if (row.prediction.symbol, row.target.horizon_s // 60) != failed_key
            }
            assert failed_ids
            assert healthy_ids
            handler = source.world.http.handlers["/fapi/v1/klines"]
            attempts: list[tuple[str, int]] = []

            def answer(request: HttpRequest) -> HttpResponse:
                query = query_of(request)
                key = (query["symbol"], int(query["limit"]))
                attempts.append(key)
                if key == failed_key:
                    return response({"code": -1000, "msg": "synthetic REST fault"}, status=500)
                result = handler(request)
                # The original healthy scripted handler returns an HTTP response.
                assert not isinstance(result, Exception)
                return result

            source.world.http.on("/fapi/v1/klines", answer)
            original = tuple(entry.line() for entry in source.journal.replay())
            first_run = await source.owner.advance()
            assert attempts
            assert attempts[0] == failed_key
            published = tuple(
                entry
                for entry in source.journal.replay()
                if isinstance(entry.record, OutcomeLabelRecordV2)
            )
            assert {
                (entry.record.subject_id, entry.record.horizon_s)
                for entry in published
                if isinstance(entry.record, OutcomeLabelRecordV2)
            } == healthy_ids
            assert set(first_run.record_hashes) == {entry.record_hash for entry in published}
            assert (
                tuple(entry.line() for entry in source.journal.replay()[: len(original)])
                == original
            )
            saved = tuple(entry.line() for entry in published)
            healthy_reads = tuple(source.reads)
            for _ in range(2):
                repeated = await source.owner.advance()
                assert repeated.record_hashes == ()
                assert tuple(source.reads) == healthy_reads
                assert (
                    tuple(
                        entry.line()
                        for entry in source.journal.replay()
                        if isinstance(entry.record, OutcomeLabelRecordV2)
                    )
                    == saved
                )
            remaining = label_subjects(
                source.journal.replay(),
                load_pack=source.packs.get,
                now_ms=point.exchange_ms,
                policy=DEFAULT_LABEL_POLICY,
            )
            assert {
                (row.prediction.prediction_id, row.target.horizon_s) for row in remaining
            } == failed_ids
        with BrainJournal.open(
            tmp_path / "journal", source.world.clock, state_digest=provider_state_digest
        ) as reopened:
            assert (
                tuple(
                    entry.line()
                    for entry in reopened.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                )
                == saved
            )

    asyncio.run(run())
