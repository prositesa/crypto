"""Scratch review measurement (NOT for commit): per-decision ledger work vs history."""

import asyncio
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from tests.unit.execution.test_risk_delta import _intent, _release
from tests.unit.execution.test_reservations_handoff import handoff_rig
from trader.risk import durable_state
from trader.store.repos import reservations, risk_publication
from trader_domain import risk_reservations


def _audit_sizes(current: Any) -> list[tuple[int, str, int]]:
    owner = current.runtime.journal.owner
    return [
        (int(row[0]), str(row[1]), len(str(row[2])))
        for row in owner.call(
            lambda writer: writer.query("SELECT seq,action,payload_json FROM audit_log ORDER BY seq")
        )
    ]


def test_scratch_measure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    counts: Counter[str] = Counter()
    inside: list[bool] = [False]
    original_validate = risk_reservations._validate_item

    def validate(value: Any) -> None:
        counts["validate_item_total"] += 1
        if inside[0]:
            counts["validate_item_in_step_ledger"] += 1
        original_validate(value)

    monkeypatch.setattr(risk_reservations, "_validate_item", validate)
    original_step_ledger = durable_state._step_ledger

    def step_ledger(*args: Any) -> Any:
        inside[0] = True
        try:
            return original_step_ledger(*args)
        finally:
            inside[0] = False

    monkeypatch.setattr(durable_state, "_step_ledger", step_ledger)
    original_hash = risk_publication._ledger_hash

    def ledger_hash(ledger: Any) -> str:
        counts["ledger_hash_calls"] += 1
        counts["ledger_hash_items"] += len(ledger.items)
        return original_hash(ledger)

    monkeypatch.setattr(risk_publication, "_ledger_hash", ledger_hash)
    original_load = reservations.load_row

    def load_row(*args: Any, **kwargs: Any) -> Any:
        counts["keep_pending_load_row"] += 1
        return original_load(*args, **kwargs)

    monkeypatch.setattr(reservations, "load_row", load_row)
    lines = []
    with handoff_rig(tmp_path) as current:
        for number in range(8):
            before = len(_audit_sizes(current))
            counts.clear()
            answer = asyncio.run(current.engine.evaluate(_intent(current, number)))
            new = _audit_sizes(current)[before:]
            ledger_bytes = sum(size for _, action, size in new if action == "RESERVATION_LEDGER")
            lines.append(
                f"decision {number} approved={answer.approval is not None} "
                f"{dict(sorted(counts.items()))} reservation_ledger_audit_bytes={ledger_bytes}"
            )
            _release(current, answer)
    print("\nSCRATCH-MEASURE\n" + "\n".join(lines))


def test_scratch_changed_old_receipt_is_not_expressed(tmp_path: Path) -> None:
    from dataclasses import replace
    from types import MappingProxyType

    from trader.risk.durable_state import encode_step

    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        _release(current, asyncio.run(current.engine.evaluate(_intent(current, 0))))
        before = repository._root
        digest = repository.financial_digest()
        asyncio.run(current.engine.evaluate(_intent(current, 1)))
        after = repository._root
        keys = list(after.receipts)
        changed = dict(after.receipts)
        changed[keys[0]] = after.receipts[keys[-1]]
        forged = replace(after, receipts=MappingProxyType(changed))
        try:
            body = encode_step(before, forged, digest)
            outcome = (
                "ACCEPTED identical-step="
                + str(body == encode_step(before, after, digest))
                + f" receipts={len(before.receipts)}->{len(after.receipts)}"
            )
        except Exception as exc:  # noqa: BLE001 - scratch evidence
            outcome = "REFUSED " + type(exc).__name__ + ": " + str(exc)
        print("\nSCRATCH-B " + outcome)
