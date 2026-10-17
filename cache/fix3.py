from pathlib import Path
p = Path('src/trader/admin/ctl/market.py')
s = p.read_text(encoding='utf-8')
s = s.replace("from trader_domain.market_models import BookTopBatch, Listing\n", "")
s = s.replace("from typing import Final\n", "from typing import TYPE_CHECKING, Final\n", 1)
anchor = "GROUP: Final = \"market\""
s = s.replace(anchor, "if TYPE_CHECKING:\n    from trader_domain.market_models import BookTopBatch, Listing\n\n" + anchor, 1)
p.write_text(s, encoding='utf-8', newline='\n')
