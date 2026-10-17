"""Review probe (read-only): L0 risk models that carry a symbol but no listing segment."""
import importlib
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from pydantic import BaseModel  # noqa: E402

for path in sorted((ROOT / "src/trader_domain").glob("risk_*.py")) + [ROOT / "src/trader_domain/venue_liquidation.py"]:
    module = importlib.import_module(f"trader_domain.{path.stem}")
    for name, obj in inspect.getmembers(module, inspect.isclass):
        if obj.__module__ != module.__name__ or not issubclass(obj, BaseModel):
            continue
        fields = set(obj.model_fields)
        if "symbol" in fields and not ({"venue", "segment", "key"} & fields):
            print(f"{path.name}:{name} fields with symbol, no segment: {sorted(fields)[:8]}...")
