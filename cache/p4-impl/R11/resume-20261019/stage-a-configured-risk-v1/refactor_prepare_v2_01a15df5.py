"""Text-only candidate generator repair; never imports project code."""

from pathlib import Path

base = Path(__file__).resolve().parent
path = base / "prepare_candidates_01a15df5_v2.py"
text = path.read_text(encoding="utf-8")
start = text.index("source = source[:start] + '''def _make_configuration_reader")
marker = "''' + source[stop:]"
stop = text.index(marker, start) + len(marker)
text = text[:start] + 'source = source[:start] + (BASE / "configuration-reader-v2.py").read_text(encoding="utf-8") + source[stop:]' + text[stop:]
text = text.replace('"from collections.abc import Callable\\nfrom dataclasses import dataclass"', '"from collections.abc import Callable, Mapping\\nfrom dataclasses import dataclass"')
text = text.replace('"from trader_domain.order_book import BookState\\nfrom trader_domain.paper_config import _same_risk_native"', '"from trader_domain.order_book import BookState\\nfrom trader_domain.paper_config import PaperRiskSelection, _same_risk_native"')
anchor = 'source = edit_once(source, "if TYPE_CHECKING:\\n    from collections.abc import Callable\\n\\n", "if TYPE_CHECKING:\\n")'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\nsource = edit_once(source, "if TYPE_CHECKING:\\n", "if TYPE_CHECKING:\\n    from trader.risk.paper_config import _NativePaperConfigLoad\\n")')
path.write_text(text, encoding="utf-8")
