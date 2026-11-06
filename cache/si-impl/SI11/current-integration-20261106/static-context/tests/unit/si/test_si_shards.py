"""J3 sharding: the shard count formula, LPT placement and the active-time budget (si-design
4.11 J3, PLAT-10, PLAT-17; task SI11, mutation "a file in two shards").

The count goldens use the plan's own estimates: memory-high 1.875 GiB and 0.35-0.6 GB per shard
give 2-4 shards.
"""

from decimal import Decimal
from typing import Final

import pytest

from trader_domain.si_shards import (
    BUDGET_FLOOR_S,
    HEADROOM_BYTES,
    MAX_SHARDS,
    MIB,
    MIN_SHARDS,
    WALL_CAP_S,
    plan_shards,
    shard_budget_s,
    shard_count,
)

D = Decimal
MEMORY_HIGH: Final = 1920 * MIB  # 1.875 GiB


def test_the_constants_are_the_plans() -> None:
    assert (MIN_SHARDS, MAX_SHARDS) == (2, 6)
    assert HEADROOM_BYTES == 256 * 1024 * 1024
    assert D(900) == BUDGET_FLOOR_S
    assert D(21_600) == WALL_CAP_S


@pytest.mark.parametrize(
    ("bench", "twin", "peak", "count"),
    [
        (200, 0, 350, 4),  # 1464 / 350 = 4.18
        (200, 0, 450, 3),  # 1464 / 450 = 3.25
        (200, 0, 600, 2),  # 1464 / 600 = 2.44
        (200, 800, 350, 2),  # 664 / 350 = 1.9, raised to the minimum
        (0, 0, 1, 6),  # capped at 6
        (1664, 0, 1, 2),  # room 1920 - 1664 - 256 = 0: floor 0, raised to the minimum
    ],
)
def test_shard_count_goldens(bench: int, twin: int, peak: int, count: int) -> None:
    assert shard_count(MEMORY_HIGH, bench * MIB, twin * MIB, peak * MIB) == count


def test_shard_count_at_the_edges() -> None:
    room = 5 * 100 * MIB
    assert shard_count(room + HEADROOM_BYTES, 0, 0, 100 * MIB) == 5
    assert shard_count(room + HEADROOM_BYTES - 1, 0, 0, 100 * MIB) == 4
    assert shard_count(10 * MIB, 0, 0, 100 * MIB) == MIN_SHARDS  # negative room
    assert shard_count(7 * 100 * MIB + HEADROOM_BYTES, 0, 0, 100 * MIB) == MAX_SHARDS


def test_shard_count_inputs() -> None:
    with pytest.raises(ValueError, match="peak"):
        shard_count(MEMORY_HIGH, 0, 0, 0)
    with pytest.raises(ValueError, match="negative"):
        shard_count(MEMORY_HIGH, -1, 0, MIB)
    with pytest.raises(TypeError):
        shard_count(MEMORY_HIGH, 0, 0, 1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        shard_count(MEMORY_HIGH, True, 0, MIB)  # noqa: FBT003


def test_lpt_places_the_longest_file_on_the_least_loaded_shard() -> None:
    durations = {"a": D(10), "b": D(9), "c": D(8), "d": D(7), "e": D(6), "f": D(5)}
    first, second = plan_shards(durations, 2)
    assert (first.index, first.files, first.load_s) == (0, ("a", "d", "e"), D(23))
    assert (second.index, second.files, second.load_s) == (1, ("b", "c", "f"), D(22))


def test_ties_go_by_path_and_then_by_shard_index() -> None:
    shards = plan_shards({"y": D(5), "x": D(5)}, 2)
    assert [shard.files for shard in shards] == [("x",), ("y",)]


def test_the_order_of_the_mapping_does_not_matter() -> None:
    forward = {f"t{index}.py": D(index % 7) for index in range(40)}
    backward = dict(reversed(list(forward.items())))
    assert plan_shards(forward, 4) == plan_shards(backward, 4)


def test_every_file_is_in_exactly_one_shard_and_spare_shards_are_empty() -> None:
    shards = plan_shards({"a": D(1), "b": D(2), "c": D(3)}, 5)
    assert len(shards) == 5
    placed = [path for shard in shards for path in shard.files]
    assert sorted(placed) == ["a", "b", "c"]
    assert [shard.files for shard in shards[3:]] == [(), ()]
    assert plan_shards({}, 3) == tuple(plan_shards({}, 3))
    assert all(shard.files == () for shard in plan_shards({}, 3))


def test_one_shard_holds_everything() -> None:
    (only,) = plan_shards({"a": D(1), "b": D(2)}, 1)
    assert only.files == ("b", "a")
    assert only.load_s == D(3)


def test_plan_shards_inputs() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        plan_shards({"a": D(1)}, 0)
    with pytest.raises(ValueError, match="not negative"):
        plan_shards({"a": D(-1)}, 2)
    with pytest.raises(ValueError, match="finite"):
        plan_shards({"a": D("NaN")}, 2)
    with pytest.raises(TypeError):
        plan_shards({"a": 1.0}, 2)  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        plan_shards({"a": D(1)}, 2.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-empty"):
        plan_shards({"": D(1)}, 2)


@pytest.mark.parametrize(
    ("load", "budget"), [("0", "900"), ("100", "900"), ("600", "900"), ("1000", "1500")]
)
def test_the_shard_budget_is_one_and_a_half_times_the_load_with_a_15_minute_floor(
    load: str, budget: str
) -> None:
    assert shard_budget_s(D(load)) == D(budget)


def test_the_shard_budget_input() -> None:
    with pytest.raises(ValueError, match="not negative"):
        shard_budget_s(D(-1))
