"""POLICY-IDENTITY-EXCLUDES-OBSERVATION-TIMES-20261122 controls.

A restart builds its financial policy again, with new observation times (ceilings.as_of_ns read
at the start, instruments[].profile.latency_ns measured at the start). The loader reads paper.db's
first audited policy on a read-only handle and keeps it when nothing else differs.
"""

import asyncio
import hashlib
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper.test_financial_root import financial_rig, open_position
from trader.store.repos.paper_financial import stored_first_policy
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    _adopt_stored_policy,
)
from trader_domain.paper_financial import PaperFinancialPolicy, encode_financial

_COMPANIONS = ("", "-wal", "-shm")


def _files(database: Path) -> dict[str, tuple[bool, str | None]]:
    """paper.db and its WAL companions: whether each exists, and its bytes' digest."""
    result = {}
    for suffix in _COMPANIONS:
        path = database.with_name(database.name + suffix)
        result[suffix] = (
            path.exists(),
            hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None,
        )
    return result


def _restarted(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    """The same configuration built at a later start: only the two observation times moved."""
    return policy.model_copy(
        update={
            "ceilings": replace(policy.ceilings, as_of_ns=policy.ceilings.as_of_ns + 1),
            "instruments": tuple(
                row.model_copy(
                    update={
                        "profile": row.profile.model_copy(
                            update={"latency_ns": row.profile.latency_ns + 7}
                        )
                    }
                )
                for row in policy.instruments
            ),
        }
    )


def _changed_ceiling(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    values = dict(policy.ceilings.values)
    key, value = next((key, value) for key, value in values.items() if type(value) is Decimal)
    assert type(value) is Decimal
    values[key] = value + 1
    return policy.model_copy(update={"ceilings": replace(policy.ceilings, values=values)})


def _changed_fee(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    first, *rest = policy.instruments
    profile = first.profile.model_copy(
        update={"taker_fee": first.profile.taker_fee + Decimal("0.0001")}
    )
    return policy.model_copy(
        update={"instruments": (first.model_copy(update={"profile": profile}), *rest)}
    )


def test_restart_keeps_paper_db_first_policy_read_only(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "identity") as f:
            await open_position(f)
            database = f.r.owner.settings.path
            before = _files(database)
            stored = stored_first_policy(
                database.parent, busy_timeout_ms=f.r.owner.settings.busy_timeout_ms
            )
            # The read-only handle creates and changes no file: paper.db, -wal, -shm.
            assert _files(database) == before
            assert stored is not None
            assert encode_financial(stored) == encode_financial(f.policy)
            fresh = _restarted(f.policy)
            assert encode_financial(fresh) != encode_financial(stored)
            assert _adopt_stored_policy(stored, fresh) is stored

    asyncio.run(scenario())


@pytest.mark.parametrize("change", [_changed_ceiling, _changed_fee], ids=["ceiling", "fee"])
def test_any_other_policy_difference_keeps_the_refusal(tmp_path: Path, change: object) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "changed") as f:
            await open_position(f)
            stored = stored_first_policy(
                f.r.owner.settings.path.parent, busy_timeout_ms=f.r.owner.settings.busy_timeout_ms
            )
            assert stored is not None
            assert callable(change)
            fresh = change(_restarted(f.policy))
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match="PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED",
            ):
                _adopt_stored_policy(stored, fresh)

    asyncio.run(scenario())


def test_without_financial_history_the_start_keeps_its_own_policy(tmp_path: Path) -> None:
    assert stored_first_policy(tmp_path / "fresh", busy_timeout_ms=1000) is None
