"""LE2 readonly adaptation projection (L0); no runtime admission or policy writer."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import AdaptationSet, CellBinding, CellKey, m_learn_of
from trader_domain.risk_intent import RiskBook


class AdaptView(Protocol):
    def multiplier(
        self, cell: CellKey, symbol: str, family: ContractFamily, tercile: int, *, now_ns: int
    ) -> Decimal | None: ...

    def version(self, lineage: str, book: RiskBook) -> str | None: ...

    def state(self, cell: CellKey) -> CellBinding | None: ...


@dataclass(frozen=True, slots=True)
class ManifestView:
    """Caller binds a book explicitly; a PAPER candidate cannot masquerade as LIVE data."""

    manifest: AdaptationSet
    book: RiskBook

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook:
            raise TypeError("view book must be a native RiskBook")
        object.__setattr__(self, "manifest", AdaptationSet.model_validate(self.manifest))

    def multiplier(
        self, cell: CellKey, symbol: str, family: ContractFamily, tercile: int, *, now_ns: int
    ) -> Decimal | None:
        return m_learn_of(self.manifest, cell, symbol, family, tercile, now_ns=now_ns)

    def version(self, lineage: str, book: RiskBook) -> str | None:
        if type(book) is not RiskBook or type(lineage) is not str:
            raise TypeError("version lookup uses native lineage and book")
        if book is not self.book:
            return None
        checked = AdaptationSet.model_validate(self.manifest)
        return next((x.rule_version_id for x in checked.champions if x.lineage_id == lineage), None)

    def state(self, cell: CellKey) -> CellBinding | None:
        checked_cell = CellKey.model_validate(cell)
        checked = AdaptationSet.model_validate(self.manifest)
        return next((x for x in checked.cells if x.cell == checked_cell), None)
