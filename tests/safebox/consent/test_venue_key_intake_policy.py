"""Actual original Ledger/CeilingStore policy lifecycle; no key/HUMAN authority witness."""

import json
import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from tests.safebox.consent.support import RELEASE, book
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.consent import ceilings as owner
from trader_safebox.consent.ceilings import (
    KEY_INTAKE_MAX_INT,
    CeilingError,
    Direction,
    VenueKeyIntakePolicy,
    ceiling_sha256,
    direction,
    document_of,
    image_defaults,
    numbers_of,
)
from trader_safebox.consent.live import ActPeerError
from trader_safebox.ledger import LedgerKind
from trader_safebox.wire import Venue

_FIELDS = ("ttl_s", "max_per_10min", "max_failures", "lockout_s")


def test_legacy_history_and_live_consent_keep_exact_identity_with_cached_image_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image, defaults = image_defaults()
    policy = image.venue_key_intake
    assert policy is not None
    legacy = replace(image, venue_key_intake=None)
    with book(tmp_path, seed=legacy) as first:
        first.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        before = first.ledger.read("SELECT version, sha256, document, constants FROM ceiling_set")
        assert "venue_key_intake" not in json.loads(str(before[0][2]))
        assert first.consent.ceilings.current().sha256 == ceiling_sha256(legacy, defaults)
        state = first.consent.state()

        def forbidden() -> NoReturn:
            raise AssertionError("policy getter reread image DATA")

        with monkeypatch.context() as patch:
            patch.setattr(owner, "image_defaults", forbidden)
            assert first.consent.ceilings.venue_key_intake() == policy
            with first.ledger.transaction() as tx:
                assert first.consent.ceilings.venue_key_intake_in(tx) == policy
        assert (
            first.ledger.read("SELECT version, sha256, document, constants FROM ceiling_set")
            == before
        )
    with book(tmp_path) as restored:
        assert (
            restored.ledger.read("SELECT version, sha256, document, constants FROM ceiling_set")
            == before
        )
        assert restored.consent.state() == state
        assert restored.consent.live_on()
        assert restored.consent.ceilings.venue_key_intake() == policy
        assert restored.consent.ceilings.numbers().venue_key_intake is None


def test_absent_image_policy_is_unavailable_not_a_parallel_code_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Owned input DATA for the original loader; this is not an installed-image witness.
    original_image, _ = image_defaults()
    explicit_policy = original_image.venue_key_intake
    assert explicit_policy is not None
    source = owner.DATA
    data = tmp_path / "image-input"
    (data / "allowlist").mkdir(parents=True)
    for name in ("ceilings.default.json", "allowlist/kraken.json"):
        (data / name).write_bytes((source / name).read_bytes())
    document = json.loads((source / "numbers.default.json").read_bytes())
    document.pop("venue_key_intake")
    (data / "numbers.default.json").write_text(json.dumps(document), encoding="ascii")
    monkeypatch.setattr(owner, "DATA", data)
    with book(tmp_path) as original:
        assert original.consent.ceilings.numbers().venue_key_intake is None
        assert original.consent.ceilings.venue_key_intake() is None
        with original.ledger.transaction() as tx:
            assert original.consent.ceilings.venue_key_intake_in(tx) is None
        saved = original.consent.save_ceilings(
            replace(original.consent.ceilings.numbers(), venue_key_intake=explicit_policy),
            peer="sbweb",
        )
        assert saved.direction is Direction.LOOSER
        assert original.consent.ceilings.venue_key_intake() == explicit_policy
        with original.ledger.transaction() as tx:
            assert original.consent.ceilings.venue_key_intake_in(tx) == explicit_policy


def test_human_save_rebinds_original_transaction_and_legacy_omission_keeps_policy(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as actual:
        consent_id = actual.consent.go_live(
            peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE
        )
        store = actual.consent.ceilings
        original = document_of(store.numbers())
        before = store.current()
        changed = dict(original)
        original_policy = changed["venue_key_intake"]
        assert isinstance(original_policy, dict)
        policy = dict(original_policy)
        policy["max_per_10min"] = 3
        changed["venue_key_intake"] = policy
        saved = actual.consent.save_ceilings(numbers_of(changed), peer="sbweb")
        assert saved.direction is Direction.TIGHTER
        committed_policy = store.venue_key_intake()
        assert committed_policy is not None
        assert committed_policy.max_per_10min == 3
        assert saved.new.sha256 != before.sha256
        assert actual.consent.state().consent_id == consent_id
        assert actual.consent.live_on()
        assert actual.consent.state().ceiling_set_sha256 == saved.new.sha256
        assert actual.ledger.rows(LedgerKind.CEILING_SET)[-1][1]["consent_rebound"] == consent_id
        rows = actual.ledger.read(
            "SELECT fields FROM outbox WHERE template_id = 'RECEIPT_CEILINGS'"
        )
        receipt = json.loads(str(rows[-1][0]))
        assert receipt["old_sha256"] == before.sha256
        assert receipt["new_sha256"] == saved.new.sha256
        current = document_of(store.numbers())
        old_policy = current.pop("venue_key_intake")
        old_original = dict(original)
        del old_original["venue_key_intake"]
        assert current == old_original  # All financial/family/charter fields stay exact.
        actual.consent.save_ceilings(numbers_of(current), peer="sbweb")
        assert document_of(store.numbers())["venue_key_intake"] == old_policy
        with pytest.raises(ActPeerError):
            actual.consent.save_ceilings(numbers_of(current), peer="core")
    with book(tmp_path) as restored:
        committed_policy = restored.consent.ceilings.venue_key_intake()
        assert committed_policy is not None
        assert committed_policy.max_per_10min == 3
        assert restored.consent.live_on()


def test_failed_save_rolls_back_policy_history_and_consent_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with book(tmp_path) as actual:
        store = actual.consent.ceilings
        before = actual.ledger.read("SELECT version, sha256, document, constants FROM ceiling_set")
        policy = store.venue_key_intake()
        assert policy is not None
        changed = replace(store.numbers(), venue_key_intake=replace(policy, max_failures=2))

        def fail(*_args: object, **_kwargs: object) -> NoReturn:
            raise sqlite3.OperationalError("synthetic receipt failure")

        monkeypatch.setattr(actual.consent.outbox, "queue", fail)
        with pytest.raises(sqlite3.OperationalError):
            actual.consent.save_ceilings(changed, peer="sbweb")
        assert (
            actual.ledger.read("SELECT version, sha256, document, constants FROM ceiling_set")
            == before
        )
        assert store.venue_key_intake() == policy
        with actual.ledger.transaction() as tx:
            assert store.venue_key_intake_in(tx) == policy
        actual.ledger.verify()


def test_owned_transaction_observes_commit_before_memory_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = threading.Event(), threading.Event()
    failures: list[BaseException] = []
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    with book(tmp_path) as actual:
        store = actual.consent.ceilings
        original = store.committed
        before = store.venue_key_intake()
        assert before is not None
        expected = replace(before, max_per_10min=3)

        def publish() -> None:
            entered.set()
            assert release.wait(wait), "owned publication was not released"
            original()

        monkeypatch.setattr(store, "committed", publish)

        def save() -> None:
            try:
                actual.consent.save_ceilings(
                    replace(store.numbers(), venue_key_intake=expected), peer="sbweb"
                )
            except BaseException as error:  # noqa: BLE001 -- Preserve the writer's actual failure.
                failures.append(error)

        worker = threading.Thread(target=save)
        worker.start()
        try:
            assert entered.wait(wait)
            assert store.venue_key_intake() == before
            with actual.ledger.transaction() as tx:
                assert store.venue_key_intake_in(tx) == expected
        finally:
            release.set()
            worker.join(wait)
        assert not worker.is_alive()
        assert not failures
        assert store.venue_key_intake() == expected


@pytest.mark.parametrize("field", _FIELDS)
@pytest.mark.parametrize("value", [True, False, None, "5", 0, -1, 1.25, KEY_INTAKE_MAX_INT + 1])
def test_policy_wire_refuses_invalid_native_integer_values(field: str, value: object) -> None:
    numbers, _ = image_defaults()
    document = document_of(numbers)
    policy = document["venue_key_intake"]
    assert isinstance(policy, dict)
    policy[field] = value
    with pytest.raises(CeilingError):
        numbers_of(document)


@pytest.mark.parametrize(
    ("field", "new_value", "expected"),
    [
        ("ttl_s", 601, Direction.LOOSER),
        ("max_per_10min", 6, Direction.LOOSER),
        ("max_failures", 6, Direction.LOOSER),
        ("lockout_s", 901, Direction.TIGHTER),
    ],
)
def test_policy_direction_follows_actual_admission_room(
    field: str, new_value: int, expected: Direction
) -> None:
    image, _ = image_defaults()
    assert image.venue_key_intake is not None
    changed = replace(image, venue_key_intake=replace(image.venue_key_intake, **{field: new_value}))
    assert direction(image, changed) is expected


@pytest.mark.parametrize("value", [1, KEY_INTAKE_MAX_INT])
def test_policy_accepts_same_ijson_bounds_as_data(value: int) -> None:
    policy = VenueKeyIntakePolicy(
        ttl_s=value, max_per_10min=value, max_failures=value, lockout_s=value
    )
    assert policy.ttl_s == value


def test_committed_policy_integrity_failure_is_never_reported_as_absence(tmp_path: Path) -> None:
    with book(tmp_path) as actual:
        row = actual.ledger.read("SELECT document FROM ceiling_set WHERE version = 1")
        document = json.loads(str(row[0][0]))
        document["venue_key_intake"]["max_failures"] = 2
        # Corrupt only this owned on-disk public policy row, without its notary.
        with closing(sqlite3.connect(actual.path)) as database, database:
            database.execute(
                "UPDATE ceiling_set SET document = ? WHERE version = 1",
                (json.dumps(document, sort_keys=True, separators=(",", ":")),),
            )
        with actual.ledger.transaction() as tx, pytest.raises(CeilingError):
            actual.consent.ceilings.venue_key_intake_in(tx)
