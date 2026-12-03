"""HUMAN-owned charter byte limit uses the existing consent and ceiling history."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.consent.support import RELEASE, book
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.approve.web import render_numbers
from trader_safebox.consent.acts import numbers_answer
from trader_safebox.consent.ceilings import (
    CHARTER_DEFAULT_BYTES,
    CeilingError,
    document_of,
    image_defaults,
    numbers_of,
)
from trader_safebox.consent.live import ActPeerError
from trader_safebox.ledger import LedgerKind
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from pathlib import Path


def test_legacy_document_and_live_consent_keep_their_original_identity(tmp_path: Path) -> None:
    defaults, _ = image_defaults()
    legacy = replace(defaults, brain_charter_max_bytes=None, venue_key_intake=None)
    with book(tmp_path, seed=legacy) as first:
        assert first.consent.ceilings.charter_max_bytes() == CHARTER_DEFAULT_BYTES == 3072
        first.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        before = first.ledger.read(
            "SELECT version, sha256, document FROM ceiling_set ORDER BY version"
        )
        assert "brain_charter_max_bytes" not in json.loads(str(before[0][2]))
        answer = numbers_answer(first.consent)
        numbers = answer["numbers"]
        assert isinstance(numbers, dict)
        assert "brain_charter_max_bytes" not in numbers
        assert "venue_key_intake" not in numbers
        assert answer["effective"] == {
            "brain_charter_max_bytes": 3072,
            "venue_key_intake": {
                "ttl_s": 600,
                "max_per_10min": 5,
                "max_failures": 5,
                "lockout_s": 900,
            },
        }
        assert answer["sha256"] == first.consent.ceilings.current().sha256
        rendered = render_numbers({"available": True, **answer})
        assert 'data-num="brain_charter_max_bytes"' in rendered
        assert 'data-old="3072"' in rendered
        assert "brain_charter_max_bytes" not in numbers
        consent_before = first.consent.state()
    with book(tmp_path) as reopened:
        assert (
            reopened.ledger.read(
                "SELECT version, sha256, document FROM ceiling_set ORDER BY version"
            )
            == before
        )
        assert reopened.consent.state() == consent_before
        assert reopened.consent.live_on()
        assert reopened.consent.ceilings.charter_max_bytes() == 3072
        with reopened.ledger.transaction() as tx:
            assert reopened.consent.ceilings.charter_max_bytes_in(tx) == 3072


def test_human_save_rebinds_and_legacy_omission_keeps_current_limit(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        consent_id = b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        old = b.consent.ceilings.current()
        document = document_of(b.consent.ceilings.numbers())
        document["brain_charter_max_bytes"] = 2048
        saved = b.consent.save_ceilings(numbers_of(document), peer="sbweb")
        assert b.consent.ceilings.charter_max_bytes() == 2048
        assert saved.new.sha256 != old.sha256
        assert b.consent.state().consent_id == consent_id
        assert b.consent.state().ceiling_set_sha256 == saved.new.sha256
        assert b.consent.live_on()
        assert b.ledger.read("SELECT ceiling_set_sha256, live_on FROM consent") == [
            (saved.new.sha256, 1)
        ]
        assert b.ledger.rows(LedgerKind.CEILING_SET)[-1][1]["consent_rebound"] == consent_id
        assert (
            len(b.ledger.read("SELECT fields FROM outbox WHERE template_id = 'RECEIPT_CEILINGS'"))
            == 1
        )
        legacy = document_of(b.consent.ceilings.numbers())
        del legacy["brain_charter_max_bytes"]
        b.consent.save_ceilings(numbers_of(legacy), peer="sbweb")
        assert b.consent.ceilings.charter_max_bytes() == 2048
        with pytest.raises(ActPeerError):
            b.consent.save_ceilings(numbers_of(legacy), peer="core")
    with book(tmp_path) as reopened:
        assert reopened.consent.ceilings.charter_max_bytes() == 2048
        assert reopened.consent.live_on()


@pytest.mark.parametrize("value", [True, False, None, "3072", 1023, 16385])
def test_limit_refuses_invalid_wire_values(value: object) -> None:
    defaults, _ = image_defaults()
    document = document_of(defaults)
    document["brain_charter_max_bytes"] = value
    with pytest.raises(CeilingError):
        numbers_of(document)


@pytest.mark.parametrize("value", [1024, 3072, 16384])
def test_limit_accepts_declared_integer_range_as_data(value: int) -> None:
    defaults, _ = image_defaults()
    document = document_of(defaults)
    document["brain_charter_max_bytes"] = value
    assert numbers_of(document).brain_charter_max_bytes == value


def test_raise_requires_actual_b12_evidence_and_changes_nothing(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        initial = document_of(b.consent.ceilings.numbers())
        initial["brain_charter_max_bytes"] = 2048
        b.consent.save_ceilings(numbers_of(initial), peer="sbweb")
        before = b.ledger.read("SELECT version, sha256, document FROM ceiling_set ORDER BY version")
        receipts = b.ledger.read("SELECT fields FROM outbox WHERE template_id = 'RECEIPT_CEILINGS'")
        for value in (2049, 3072, 16384):
            changed = dict(initial)
            changed["brain_charter_max_bytes"] = value
            with pytest.raises(CeilingError, match="B12 latency evidence"):
                b.consent.save_ceilings(numbers_of(changed), peer="sbweb")
        assert (
            b.ledger.read("SELECT version, sha256, document FROM ceiling_set ORDER BY version")
            == before
        )
        assert (
            b.ledger.read("SELECT fields FROM outbox WHERE template_id = 'RECEIPT_CEILINGS'")
            == receipts
        )
        assert b.consent.ceilings.charter_max_bytes() == 2048


def test_owned_transaction_sees_database_after_commit_before_memory_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = threading.Event(), threading.Event()
    failures: list[BaseException] = []
    timeout = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    with book(tmp_path) as b:
        original = b.consent.ceilings.committed

        def hold_publication() -> None:
            entered.set()
            if not release.wait(timeout):
                raise AssertionError("owned publication hold expired")
            original()

        monkeypatch.setattr(b.consent.ceilings, "committed", hold_publication)
        document = document_of(b.consent.ceilings.numbers())
        document["brain_charter_max_bytes"] = 2048

        def save() -> None:
            try:
                b.consent.save_ceilings(numbers_of(document), peer="sbweb")
            except BaseException as error:  # noqa: BLE001 -- Return the writer's original failure to the test.
                failures.append(error)

        worker = threading.Thread(target=save)
        worker.start()
        try:
            assert entered.wait(timeout), "actual save did not reach post-COMMIT publication"
            assert b.consent.ceilings.charter_max_bytes() == 3072
            with b.ledger.transaction() as tx:
                assert b.consent.ceilings.charter_max_bytes_in(tx) == 2048
        finally:
            release.set()
            worker.join(timeout)
        assert not worker.is_alive()
        assert not failures
        assert b.consent.ceilings.charter_max_bytes() == 2048
