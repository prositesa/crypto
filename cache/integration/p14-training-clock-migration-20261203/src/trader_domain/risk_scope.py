"""ScopeKind leaf vocabulary; the risk_book public import remains a re-export."""

from enum import StrEnum


class ScopeKind(StrEnum):
    """The layer a metric is computed on (P4 AMENDMENT 5)."""

    VENUE = "VENUE"
    AGGREGATE = "AGGREGATE"


# Keep the historical public import/pickle identity after the definition moves.
ScopeKind.__module__ = "trader_domain.risk_book"
