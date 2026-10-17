import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


P = "src/trader/config/consistency.py"
sub(
    P,
    """    the ``book.*`` keys; the Phase 3 close-out (task T19) added the rule between
    ``book.verify_max_age_s`` and the REST proof cadence. Later phases add the rules between keys
    they introduce.""",
    """    the ``book.*`` keys; the Phase 3 close-out (task T19) added the rule between
    ``book.verify_max_age_s`` and the REST proof cadence; the hardening fix of 2026-10-15 (finding
    H6-F1) added the rule that the pace of the history bootstrap leaves the reserve of the hub's
    urgent reads free. Later phases add the rules between keys they introduce.""",
)
sub(
    P,
    """from collections.abc import Mapping
from typing import Final
""",
    """import math
from collections.abc import Mapping
from decimal import Decimal
from typing import Final
""",
)
sub(
    P,
    """from trader_domain.market_quality import (""",
    """from trader_domain.market_ports import (
    DEPTH_SNAPSHOT_WEIGHTS,
    SHARED_POOL_WEIGHT_PER_MINUTE,
    urgent_weight_reserve,
)
from trader_domain.market_quality import (""",
)
sub(
    P,
    """    issues += _book_keys(values)
    return issues
""",
    """    issues += _book_keys(values)
    issues += _history_pace(values)
    return issues
""",
)
sub(
    P,
    """def _book_keys(values: Mapping[str, object]) -> list[ConfigIssue]:""",
    """def _history_pace(values: Mapping[str, object]) -> list[ConfigIssue]:
    \"\"\"``intel.history.weight_per_min`` leaves the reserve of the hub's urgent reads free.

    The share of the pool this process may use (``rate.ip_weight_fraction`` of 2400, 1200 at the
    default) minus the reserve (every book snapshot at once, ``book.max_symbols`` of
    ``book.snapshot_limit`` levels, and the other urgent reads of a minute: 590 at the defaults)
    must hold the pace of the history bootstrap (600 at the default). Hardening finding H6-F1: the
    registry allowed a pace up to the whole pool, and the book snapshots were the reads refused.
    \"\"\"
    pace = _as_int(values.get(keys.INTEL_HISTORY_WEIGHT_PER_MIN.name))
    books = _as_int(values.get(MAX_SYMBOLS_KEY))
    limit = _as_int(values.get(SNAPSHOT_LIMIT_KEY))
    fraction = values.get(keys.RATE_IP_WEIGHT_FRACTION.name)
    if pace is None or books is None or limit not in DEPTH_SNAPSHOT_WEIGHTS:
        return []
    if not isinstance(fraction, float | int) or isinstance(fraction, bool):
        return []
    if not math.isfinite(fraction):
        return []
    share = int(Decimal(SHARED_POOL_WEIGHT_PER_MINUTE) * Decimal(str(fraction)))
    room = share - urgent_weight_reserve(books, limit)
    if pace <= room:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            keys.INTEL_HISTORY_WEIGHT_PER_MIN.name,
            f"intel.history.weight_per_min must be at most {room}: the share of the weight pool "
            "(rate.ip_weight_fraction of 2400) less the reserve of the hub's urgent reads "
            "(book.max_symbols snapshots of book.snapshot_limit levels and 90 more)",
        )
    ]


def _book_keys(values: Mapping[str, object]) -> list[ConfigIssue]:""",
)
print("ok")
