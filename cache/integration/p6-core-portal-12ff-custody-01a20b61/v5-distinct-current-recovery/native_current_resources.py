"""Read-only CURRENT restored context; no prefix or DATA effect primitive."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Same original assembled modules and held-FD seams.
from typing import Any

PREFIX_COUNT = 15


def observe(owner: Any, geometry: Any) -> dict[str, Any]:
    """Fresh all15 absence and recorded same-DATA restored/legacy metadata only."""
    probe = owner.probe
    probe.require(
        set(owner.expected["fixed_prefix_metadata_only"]) == set(probe.PREFIXES)
        and len(probe.PREFIXES) == PREFIX_COUNT,
        "RESTORED_CURRENT_PREFIX_SCOPE",
    )
    absent = {}
    for path in probe.PREFIXES:
        owner.fast()
        row = probe.stat_leaf(path)
        probe.require(row == {"state": "ABSENT"}, "RESTORED_CURRENT_PREFIX_NOT_ABSENT")
        absent[path] = row
    data = geometry.observe_restored_data(
        owner.core,
        owner.parents["/"],
        owner.parents["/data"],
        owner.expected["public_records"]["data_before"]["public"],
        active=owner.fast,
    )
    owner.fast()
    return {"prefixes_absent": absent, "restored_DATA": data}
