"""Crash-boundary DATA consistency controls using the original native stores.

Synthetic post-publication errors are not physical power-loss acceptance. The
native writer crash suite and complete restart/private-stream train remain
separate required evidence.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.consent.test_key_entry_native import BY, native
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.vault.errors import (
    KeyMismatchError,
    VaultCommitUncertainError,
    VaultGenerationChangedError,
)
from trader_safebox.vault.keys import KeyManager, SigningKey

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.vault.filevault import CommitReceipt, FileVault
    from trader_safebox.vault.secret import Secret

__all__ = ("world",)


@pytest.mark.parametrize("published", [False, True])
def test_unacked_intent_stays_real_and_never_becomes_a_success_receipt(
    world: World, tmp_path: Path, published: bool
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        if published:
            n.publish(intent)
        latest = n.book.consent.key_activation_latest(BY)
        assert latest == intent
        assert n.book.consent.key_activation_acknowledged(intent) is None
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]
        reopened = world.reopen()
        manager = KeyManager(reopened, world.clock)
        assert manager.pending_activation("bybit") == (intent.sha256 if published else None)
        # The encrypted old native pair and original active RAM have not been discarded.
        assert "key_bybit_private_next" in reopened.names("key_bybit_")
        assert n.keys.key(BY) is n.old


def test_actual_cas_effect_then_controlled_error_retains_unknown_publication(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        original = world.vault.batch

        def uncertain(
            self: FileVault,
            expected_generation: int,
            *,
            stores: tuple[tuple[str, Secret], ...],
            deletes: tuple[str, ...],
        ) -> CommitReceipt:
            assert self is world.vault
            original(expected_generation, stores=stores, deletes=deletes)
            raise VaultCommitUncertainError

        monkeypatch.setattr(type(world.vault), "batch", uncertain)
        with pytest.raises(VaultCommitUncertainError):
            n.publish(intent)
        assert n.manager.pending_activation("bybit") == intent.sha256
        assert n.book.consent.key_activation_acknowledged(intent) is None
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]
        assert n.keys.key(BY) is n.old
        assert "key_bybit_private_next" in world.vault.names("key_bybit_")


def test_real_ack_survives_reopen_and_native_cleanup_keeps_original_receipt(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        ack = n.book.consent.key_activation_ack(
            BY,
            intent,
            publication,
            lease=n.lease,
            cookie="synthetic-fn16-device-cookie",
            devices=n.devices,
        )
        reopened = world.reopen()
        manager = KeyManager(reopened, world.clock)
        assert manager.pending_activation("bybit") == intent.sha256
        assert n.book.consent.key_activation_acknowledged(replace(intent)) == ack
        manager.finish_activation(
            "bybit", intent_sha256=intent.sha256, expected_generation=manager.generation()
        )
        fresh = VaultKeys(manager)
        try:
            holder = fresh.key(BY)
            assert isinstance(holder, SigningKey)
            assert holder.api_key_id == "synthetic-candidate-bybit-key-id"
            assert holder.load_generation == reopened.generation()
        finally:
            fresh.drop(BY)
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL", "RECEIPT_KEY"]
        assert n.book.consent.key_activation_acknowledged(intent) == ack


def test_changed_relation_and_cancel_cannot_delete_retained_old_pair(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        with pytest.raises(KeyMismatchError, match="relation unavailable"):
            n.manager.finish_activation(
                "bybit", intent_sha256="a" * 64, expected_generation=publication.generation
            )
        with pytest.raises(KeyMismatchError, match="pending"):
            n.manager.discard_candidate("bybit", expected_generation=publication.generation)
        assert n.manager.pending_activation("bybit") == intent.sha256
        assert "key_bybit_private_next" in world.vault.names("key_bybit_")
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]


def test_lost_ack_replay_returns_real_unchanged_receipt_and_needs_current_human(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        holder = n.manager.signer("bybit")
        try:
            observation = n.manager.reconcile_activation(
                "bybit",
                holder,
                intent_sha256=intent.sha256,
                expected_generation=publication.generation,
            )
            assert observation.receipt.generation == publication.generation
            assert observation.receipt.committed is False
            assert observation.generation == publication.generation
            assert n.book.consent.key_activation_acknowledged(intent) is None
            ack = n.book.consent.key_activation_ack(
                BY,
                replace(intent, fields=dict(intent.fields)),
                replace(observation),
                lease=n.lease,
                cookie="synthetic-fn16-device-cookie",
                devices=n.devices,
            )
            assert ack.fields["mode"] == "RECONCILED"
            assert n.book.outbox_ids() == ["RECEIPT_APPROVAL", "RECEIPT_KEY"]
        finally:
            holder.close()


def test_replay_mismatch_generation_and_changed_checked_native_pair_refuse(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        holder = n.manager.signer("bybit")
        try:
            with pytest.raises(VaultGenerationChangedError):
                n.manager.reconcile_activation(
                    "bybit",
                    holder,
                    intent_sha256=intent.sha256,
                    expected_generation=publication.generation - 1,
                )
            with pytest.raises(KeyMismatchError):
                n.manager.reconcile_activation(
                    "bybit",
                    holder,
                    intent_sha256="b" * 64,
                    expected_generation=publication.generation,
                )
            with pytest.raises(KeyMismatchError):
                n.manager.reconcile_activation(
                    "bybit",
                    n.old,
                    intent_sha256=intent.sha256,
                    expected_generation=publication.generation,
                )
            assert n.book.consent.key_activation_acknowledged(intent) is None
            assert n.manager.pending_activation("bybit") == intent.sha256
        finally:
            holder.close()
