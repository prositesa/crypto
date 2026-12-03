"""Original Core content with absent additive execution metadata kept byte-compatible.

The financial content remains dataclasses.asdict. Only the new absent
CoreFill/CoreFillAudit.execution_times, CoreIncome.funding_settlement and
CoreSnapshot.genesis_utc_ns fields are omitted only at their original typed
locations when absent. Known metadata and every other None field remain bound.
This projection neither hashes nor evaluates financial facts.
"""

from dataclasses import asdict

from trader_domain.venue_core import CoreFill, CoreFillAudit, CoreIncome, CoreOrder, CoreSnapshot


def _order_content(order: CoreOrder) -> dict[str, object]:
    record: dict[str, object] = asdict(order)
    record["fills"] = tuple(core_content(fill) for fill in order.fills)
    return record


def core_content(value: CoreFill | CoreFillAudit | CoreIncome | CoreSnapshot) -> dict[str, object]:
    """Delegate original asdict, omitting only the named absent additive metadata."""
    record: dict[str, object] = asdict(value)
    if isinstance(value, CoreSnapshot):
        record["fills"] = tuple(core_content(fill) for fill in value.fills)
        record["fill_audits"] = tuple(core_content(audit) for audit in value.fill_audits)
        record["orders"] = tuple(_order_content(order) for order in value.orders)
        record["income"] = tuple(core_content(income) for income in value.income)
        if value.genesis_utc_ns is None:
            record.pop("genesis_utc_ns")
    elif isinstance(value, CoreIncome):
        if value.funding_settlement is None:
            record.pop("funding_settlement")
    elif value.execution_times is None:
        record.pop("execution_times")
    return record
