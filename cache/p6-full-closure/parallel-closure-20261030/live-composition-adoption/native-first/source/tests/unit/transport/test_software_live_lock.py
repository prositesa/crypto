"""Software phase predicate DATA only; none of these fixtures proves actual phase acceptance."""

import asyncio
from typing import cast

import pytest

from trader.adapters.base.license import (
    PassedPhaseSource,
    SoftwareLockRefusedError,
)
from trader.adapters.base.license import (
    software_phase_check as software_live_lock,
)


class PhaseData:
    def __init__(self, phases: object) -> None:
        self.phases = phases
        self.deadlines: list[int] = []

    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...] | None:
        self.deadlines.append(deadline_ns)
        if isinstance(self.phases, Exception):
            raise self.phases
        return cast("tuple[int, ...] | None", self.phases)


def test_missing_actual_phase_producer_is_closed() -> None:
    assert software_live_lock(None, live_requires=19) is None


@pytest.mark.parametrize("required", [True, 0, 5, 18, 21, "19"])
def test_software_lock_never_lowers_existing_phase_requirement(required: object) -> None:
    with pytest.raises(SoftwareLockRefusedError, match="REQUIREMENTS_REFUSED"):
        software_live_lock(PhaseData(tuple(range(1, 21))), live_requires=cast("int", required))


@pytest.mark.parametrize(
    "phases",
    [
        None,
        (),
        tuple(range(1, 19)),
        tuple(range(2, 21)),
        (True, *range(2, 20)),
        (*range(1, 20), 19),
        (*range(1, 20), 21),
        list(range(1, 20)),
        ValueError("SYNTHETIC_PRIVATE_PRODUCER_DETAIL"),
    ],
)
def test_missing_invalid_or_failed_phase_data_refuses_without_detail(phases: object) -> None:
    checker = software_live_lock(PhaseData(phases), live_requires=19)
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError) as caught:
        asyncio.run(checker.require_open(deadline_ns=100))
    assert "SYNTHETIC_PRIVATE" not in str(caught.value)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("deadline", [True, 0, -1, "100"])
def test_invalid_deadline_never_reads_phase_producer(deadline: object) -> None:
    data = PhaseData(tuple(range(1, 20)))
    checker = software_live_lock(data, live_requires=19)
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError, match="DEADLINE_REFUSED"):
        asyncio.run(checker.require_open(deadline_ns=cast("int", deadline)))
    assert data.deadlines == []


def test_existing_predicate_is_read_afresh_without_caching_software_pass() -> None:
    data = PhaseData(tuple(range(1, 20)))
    checker = software_live_lock(cast("PassedPhaseSource", data), live_requires=19)
    assert checker is not None
    asyncio.run(checker.require_open(deadline_ns=100))
    data.phases = tuple(range(1, 6))
    with pytest.raises(SoftwareLockRefusedError, match="SOFTWARE_LOCK_CLOSED"):
        asyncio.run(checker.require_open(deadline_ns=101))
    assert data.deadlines == [100, 101]


def test_phase_twenty_requirement_is_not_satisfied_by_nineteen() -> None:
    checker = software_live_lock(PhaseData(tuple(range(1, 20))), live_requires=20)
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError, match="SOFTWARE_LOCK_CLOSED"):
        asyncio.run(checker.require_open(deadline_ns=100))


def test_base_checker_returns_phase_snapshot_without_minting_capability() -> None:
    checker = software_live_lock(PhaseData(tuple(range(1, 20))), live_requires=19)
    assert checker is not None
    snapshot = asyncio.run(checker.require_open(deadline_ns=100))
    assert type(snapshot) is tuple
    assert snapshot == tuple(range(1, 20))
