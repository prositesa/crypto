"""Adds model=, contract_value= and venue_terms= to the R4 test calls (one-off, P4 AMENDMENT 5)."""

import ast
import sys
from pathlib import Path

FUNCS = {"liquidation_price", "cost_to_open", "funding_estimate"}


def model_expr(source: str) -> str:
    if source == "None":
        return "USDM"
    return f"binance_model({source})" if not source.startswith("Decimal(") else "COINM"


def process(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def pos(lineno: int, col: int) -> int:
        return offsets[lineno - 1] + len(lines[lineno - 1].encode("utf-8")[:col].decode("utf-8"))

    tree = ast.parse(text)
    inserts: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        name = node.func.id
        if name not in FUNCS:
            continue
        keywords = {kw.arg: kw for kw in node.keywords}
        if "model" in keywords:
            continue
        cs = keywords["contract_size"]
        cs_source = ast.get_source_segment(text, cs.value)
        assert cs_source is not None
        anchor = keywords["quantity"] if name == "cost_to_open" else keywords["side"]
        if name == "cost_to_open":
            anchor = keywords["quantity"]
        inserts.append((pos(anchor.lineno, anchor.col_offset), f"model={model_expr(cs_source)}, "))
        if name in {"liquidation_price", "funding_estimate"}:
            end = pos(cs.value.end_lineno, cs.value.end_col_offset)  # type: ignore[arg-type]
            inserts.append((end, ", contract_value=None"))
        if name == "liquidation_price":
            cross = keywords["cross"]
            end = pos(cross.value.end_lineno, cross.value.end_col_offset)  # type: ignore[arg-type]
            inserts.append((end, ", venue_terms=None"))
    for at, piece in sorted(inserts, reverse=True):
        text = text[:at] + piece + text[at:]
    path.write_text(text, encoding="utf-8")
    print(path, len(inserts))


for argument in sys.argv[1:]:
    process(Path(argument))
