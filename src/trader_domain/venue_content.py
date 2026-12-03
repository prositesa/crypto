"""Original Core content with absent additive execution metadata kept byte-compatible.

The financial content remains dataclasses.asdict. Only the new absent
CoreFill/CoreFillAudit.execution_times field is omitted from their original
content locations; known metadata and all other None fields remain bound.
This projection neither hashes nor evaluates financial facts.
"""

from dataclasses import asdict

from trader_domain.venue_core import CoreFill, CoreFillAudit, CoreOrder, CoreSnapshot


def _order_content(order: CoreOrder) -> dict[str, object]:
    record: dict[str, object] = asdict(order)
    record["fills"] = tuple(core_content(fill) for fill in order.fills)
    return record


def core_content(value: CoreFill | CoreFillAudit | CoreSnapshot) -> dict[str, object]:
    """Delegate original asdict, omitting only new absent typed execution metadata."""
    record: dict[str, object] = asdict(value)
    if isinstance(value, CoreSnapshot):
        record["fills"] = tuple(core_content(fill) for fill in value.fills)
        record["fill_audits"] = tuple(core_content(audit) for audit in value.fill_audits)
        record["orders"] = tuple(_order_content(order) for order in value.orders)
    elif value.execution_times is None:
        record.pop("execution_times")
    return record
