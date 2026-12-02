"""Actual Writer rule custody; component publication does not attest native Core identity."""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import (
    counts,
    deadline,
    genesis,
    genesis_event,
    original_row,
    owner,
)
from trader.learn.adapt.activate import AdaptActivator
from trader.learn.adapt.book import AdaptBook
from trader.store.audit_db import AuditLog
from trader.store.repos.learn_adapt import AdaptStoreError, GateRunRef, LearnAdaptRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_adapt import ChallengerBinding, ChampionBinding, ParamValue, apply_change
from trader_domain.learn_vocab import Direction, FreezeMode, LearnLayer

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.learn_adapt import AdaptationSet, RuleVersion

__all__ = ["owner"]


def _publish(
    owner: WriterThread,
    manifest: AdaptationSet,
    rules: tuple[RuleVersion, ...] | None,
    *,
    revision: int = 1,
    legacy_json: str | None = None,
    event_kind: str = "GENESIS",
) -> None:
    repo = LearnAdaptRepository(owner)
    event = genesis_event(manifest) | {
        "event_id": "chg_" + str(revision).zfill(26),
        "sequence": revision,
        "after_config_version": revision,
        "kind": event_kind,
    }

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            repo._publication_pending(
                writer,
                manifest=manifest,
                original_row=original_row(manifest, version=revision),
                event=event,
                rule_version_json=legacy_json,
                rule_versions=rules,
            )

    owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _child(parent: RuleVersion) -> RuleVersion:
    return data.changed(
        parent,
        rule_version_id="rv_" + "1" * 26,
        parent_rule_version_id=parent.rule_version_id,
        version_label="v1.1",
        change_class="MINOR",
        params=(ParamValue(name="threshold", value=Decimal(11)),),
    )


def _child_set(parent: AdaptationSet, child: RuleVersion) -> AdaptationSet:
    return data.changed(
        parent,
        adapt_set_id="ads_" + "1" * 26,
        parent_ads_id=parent.adapt_set_id,
        champions=(
            ChampionBinding(lineage_id=child.lineage_id, rule_version_id=child.rule_version_id),
        ),
    )


def test_rule_tuple_shares_original_set_config_audit_full_and_survives_reopen(
    owner: WriterThread,
) -> None:
    base = data.version()
    child = _child(base)
    manifest = data.changed(
        genesis(),
        challengers=(
            ChallengerBinding(
                lineage_id=base.lineage_id, rule_version_ids=(child.rule_version_id,)
            ),
        ),
    )
    # Unsorted caller DATA is persisted in its canonical immutable ID order.
    _publish(owner, manifest, (child, base))
    repo = LearnAdaptRepository(owner)
    snapshot = asyncio.run(repo.capture(deadline_ns=deadline(owner)))
    assert snapshot.manifest == manifest
    assert snapshot.rule_versions == (base, child)
    assert counts(owner) == (1, 1, 1, 1)
    expected = canonical_bytes([loads_strict(rule.canonical_bytes()) for rule in (base, child)])

    def original(writer: WriterConnection) -> None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        (stored,) = writer.query(
            "SELECT rule_version_json,audit_seq FROM learn_adapt_set WHERE adapt_set_id=?",
            (manifest.adapt_set_id,),
        )
        raw, sequence = stored
        assert type(raw) is str
        assert raw.encode("ascii") == expected
        assert type(sequence) is int
        assert writer.query("SELECT audit_seq FROM config") == [(sequence,)]
        assert writer.query("SELECT audit_seq FROM learn_adapt_event") == [(sequence,)]
        payload = AuditLog(writer, owner.clock).payload(sequence)
        assert canonical_bytes(payload["rule_versions"]) == expected
        assert payload["rule_versions_sha256"] == hashlib.sha256(expected).hexdigest()
        assert canonical_bytes(payload["adaptation_set"]) == manifest.canonical_bytes()
        AuditLog(writer, owner.clock).verify()

    owner.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    settings, clock = owner.settings, owner.clock
    owner.close()
    restarted = WriterThread(settings, clock)
    try:
        restored = LearnAdaptRepository(restarted)
        assert asyncio.run(
            restored.read_set(manifest.adapt_set_id, deadline_ns=deadline(restarted))
        ) == (
            manifest,
            (base, child),
        )
        assert (
            asyncio.run(
                restored.stored_rule_version(
                    child.rule_version_id,
                    set_id=manifest.adapt_set_id,
                    deadline_ns=deadline(restarted),
                )
            )
            == child
        )
    finally:
        restarted.close()


@pytest.mark.parametrize("missing", ["CHAMPION", "CHALLENGER", "PARENT", "LINEAGE", "DUPLICATE"])
def test_missing_or_incoherent_rule_closure_refuses_without_any_publication(
    owner: WriterThread, missing: str
) -> None:
    base, manifest = data.version(), genesis()
    child = _child(base)
    rules: tuple[RuleVersion, ...]
    if missing == "CHAMPION":
        rules = ()
    elif missing == "CHALLENGER":
        manifest = data.changed(
            manifest,
            challengers=(
                ChallengerBinding(
                    lineage_id=base.lineage_id, rule_version_ids=(child.rule_version_id,)
                ),
            ),
        )
        rules = (base,)
    elif missing == "PARENT":
        manifest, rules = _child_set(manifest, child), (child,)
    elif missing == "LINEAGE":
        rules = (data.changed(base, lineage_id="another-original-lineage"),)
    else:
        rules = (base, base)
    with pytest.raises(AdaptStoreError):
        _publish(owner, manifest, rules)
    assert counts(owner) == (0, 0, 0, 0)


def test_parent_version_must_belong_to_the_child_lineage(owner: WriterThread) -> None:
    base = data.version()
    child = _child(base)
    other_parent = data.changed(base, lineage_id="other-lineage")
    with pytest.raises(AdaptStoreError):
        _publish(owner, _child_set(genesis(), child), (other_parent, child))
    assert counts(owner) == (0, 0, 0, 0)


def test_one_global_rule_id_cannot_be_replaced_by_later_set_bytes(owner: WriterThread) -> None:
    base, manifest = data.version(), genesis()
    _publish(owner, manifest, (base,))
    before = counts(owner)
    changed_bytes = data.changed(base, objective_ref="a-different-original-objective")
    later = data.changed(
        manifest,
        adapt_set_id="ads_" + "1" * 26,
        parent_ads_id=manifest.adapt_set_id,
    )
    with pytest.raises(AdaptStoreError):
        _publish(owner, later, (changed_bytes,), revision=2)
    assert counts(owner) == before
    repo = LearnAdaptRepository(owner)
    assert (
        asyncio.run(repo.stored_rule_version(base.rule_version_id, deadline_ns=deadline(owner)))
        == base
    )
    assert asyncio.run(repo.read_set(later.adapt_set_id, deadline_ns=deadline(owner))) is None


def test_later_rule_lookup_preserves_specific_historical_set(owner: WriterThread) -> None:
    base, first = data.version(), genesis()
    child = _child(base)
    second = _child_set(first, child)
    _publish(owner, first, (base,))
    _publish(owner, second, (base, child), revision=2)
    repo = LearnAdaptRepository(owner)
    assert asyncio.run(repo.read_set(first.adapt_set_id, deadline_ns=deadline(owner))) == (
        first,
        (base,),
    )
    assert asyncio.run(repo.read_set(second.adapt_set_id, deadline_ns=deadline(owner))) == (
        second,
        (base, child),
    )
    assert (
        asyncio.run(
            repo.stored_rule_version(
                child.rule_version_id, set_id=first.adapt_set_id, deadline_ns=deadline(owner)
            )
        )
        is None
    )
    assert (
        asyncio.run(repo.stored_rule_version(child.rule_version_id, deadline_ns=deadline(owner)))
        == child
    )


def test_sqlite_abort_leaves_no_half_rule_set_configuration_or_audit(owner: WriterThread) -> None:
    owner.call(
        lambda writer: writer.execute(
            "CREATE TEMP TRIGGER rule_custody_rollback BEFORE INSERT ON config "
            "BEGIN SELECT RAISE(ABORT,'original rule custody rollback'); END"
        )
    )
    try:
        with pytest.raises(sqlite3.IntegrityError, match="original rule custody rollback"):
            _publish(owner, genesis(), (data.version(),))
        assert counts(owner) == (0, 0, 0, 0)
        assert owner.call(lambda writer: writer.query("SELECT seq FROM audit_log")) == []
    finally:
        owner.call(lambda writer: writer.execute("DROP TRIGGER rule_custody_rollback"))
    _publish(owner, genesis(), (data.version(),))
    assert counts(owner) == (1, 1, 1, 1)


def test_new_scalar_is_refused_and_legacy_null_is_not_a_registered_tuple(
    owner: WriterThread,
) -> None:
    base, manifest = data.version(), genesis()
    with pytest.raises(AdaptStoreError, match="ORIGINAL_RULE_VERSION_TUPLE_REQUIRED"):
        _publish(owner, manifest, None, legacy_json=base.canonical_bytes().decode("ascii"))
    assert counts(owner) == (0, 0, 0, 0)
    _publish(owner, manifest, None)
    repo = LearnAdaptRepository(owner)
    snapshot = asyncio.run(repo.capture(deadline_ns=deadline(owner)))
    assert snapshot.rule_versions == ()
    assert (
        asyncio.run(repo.stored_rule_version(base.rule_version_id, deadline_ns=deadline(owner)))
        is None
    )
    book = AdaptBook(repo)
    book.install(snapshot)
    assert book.multiplier(data.cell(), "BTCUSDT", data.cell().family, 1, now_ns=100) is None


def test_registered_dtos_still_do_not_supply_executable_rule_code(owner: WriterThread) -> None:
    _publish(owner, genesis(), (data.version(),))
    book = AdaptBook(LearnAdaptRepository(owner))
    view = asyncio.run(book.recover(deadline_ns=deadline(owner)))
    assert view.stored.rule_versions == (data.version(),)
    assert book.multiplier(data.cell(), "BTCUSDT", data.cell().family, 1, now_ns=100) is None


def test_activation_rejects_a_caller_rule_replacement_argument_before_any_effect(
    owner: WriterThread,
) -> None:
    repo = LearnAdaptRepository(owner)
    activator = AdaptActivator(repo, AdaptBook(repo))
    proposal = data.proposal(data.state_change(), LearnLayer.RULE_STATE, Direction.TIGHTEN)
    kwargs: dict[str, Any] = {
        "gate": GateRunRef("original-gate-reference", 1, "a" * 64),
        "versions": (data.changed(data.version(), objective_ref="caller-replacement"),),
        "deadline_ns": deadline(owner),
    }
    with pytest.raises(TypeError, match="versions"):
        asyncio.run(activator.activate(proposal, **kwargs))
    assert counts(owner) == (0, 0, 0, 0)


def test_candidate_generated_rule_merges_only_the_persisted_parent_closure(
    owner: WriterThread,
) -> None:
    base, manifest = data.version(), genesis()
    _publish(owner, manifest, (base,))
    repo = LearnAdaptRepository(owner)
    snapshot = asyncio.run(repo.capture(deadline_ns=deadline(owner)))
    proposal = data.proposal(
        data.param_change(),
        LearnLayer.RULE_PARAM,
        Direction.TIGHTEN,
        before_hash=manifest.digest(),
        freeze=FreezeMode.HOLD,
    )
    candidate = apply_change(
        manifest, proposal, specs=(data.spec(),), versions=snapshot.rule_versions
    )
    generated = candidate.new_rule_version
    assert generated is not None
    assert generated.parent_rule_version_id == base.rule_version_id
    original_rules = repo._publication_rules(snapshot, candidate.manifest, candidate, None)
    assert original_rules == (base, generated)
    with pytest.raises(AdaptStoreError, match="CALLER_RULE_VERSION_REPLACEMENT_REFUSED"):
        repo._publication_rules(
            snapshot,
            candidate.manifest,
            candidate,
            (data.changed(base, objective_ref="caller-replaced-parent"),),
        )
    _publish(owner, candidate.manifest, original_rules, revision=2)
    assert asyncio.run(
        repo.read_set(candidate.manifest.adapt_set_id, deadline_ns=deadline(owner))
    ) == (candidate.manifest, original_rules)
    assert (
        asyncio.run(
            repo.stored_rule_version(generated.rule_version_id, deadline_ns=deadline(owner))
        )
        == generated
    )


def test_component_return_uses_specific_old_tuple_in_the_new_pointer_full(
    owner: WriterThread,
) -> None:
    base, first = data.version(), genesis()
    child = _child(base)
    second = _child_set(first, child)
    _publish(owner, first, (base,))
    _publish(owner, second, (base, child), revision=2)
    repo = LearnAdaptRepository(owner)
    old = asyncio.run(repo.read_set(first.adapt_set_id, deadline_ns=deadline(owner)))
    assert old is not None
    # This ordinary Writer component event makes no native HUMAN RESTORE claim.
    _publish(owner, old[0], old[1], revision=3, event_kind="COMPONENT_RETURN")
    snapshot = asyncio.run(repo.capture(deadline_ns=deadline(owner)))
    assert snapshot.manifest == first
    assert snapshot.rule_versions == (base,)
    assert snapshot.config_version == 3

    def original(writer: WriterConnection) -> None:
        (pointer,) = writer.query("SELECT audit_seq FROM config WHERE version=3")
        sequence = pointer[0]
        assert type(sequence) is int
        payload = AuditLog(writer, owner.clock).payload(sequence)
        assert canonical_bytes(payload["rule_versions"]) == canonical_bytes(
            [loads_strict(base.canonical_bytes())]
        )
        assert canonical_bytes(payload["adaptation_set"]) == first.canonical_bytes()
        assert writer.query("SELECT kind,audit_seq FROM learn_adapt_event WHERE sequence=3") == [
            ("COMPONENT_RETURN", sequence)
        ]

    owner.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
