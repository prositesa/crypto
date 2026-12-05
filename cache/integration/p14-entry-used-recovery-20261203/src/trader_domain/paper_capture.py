"""Original immutable market operands captured for one PAPER observation."""

from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import SymbolVerdict
from trader_domain.order_book import BookView
from trader_domain.paper_ports import PaperContractPrint

type CapturedMarketInputs = tuple[
    SymbolSnapshot | None,
    BookView | None,
    PaperContractPrint | None,
    SymbolVerdict | None,
]
