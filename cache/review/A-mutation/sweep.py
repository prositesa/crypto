"""Run every survivor against the broad set of tests of the whole T1-T7 area (no -x trick: first failure stops)."""

import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mut  # noqa: E402

DOMAIN = ["tests/unit/domain", "tests/unit/binance_market"]
WIRE = ["tests/unit/transport", "tests/contract/stream", "tests/unit/domain"]


def broad_for(path: str) -> list[str]:
    if "stream_seam" in path or "/transport/" in path:
        return WIRE
    return DOMAIN

results = [json.loads(line) for line in (mut.ROOT / "results.jsonl").read_text(encoding="utf-8").splitlines()]
latest: dict[str, dict] = {}
for row in results:
    latest[row["id"]] = row
survivors = [i for i, r in latest.items() if r["verdict"] == "SURVIVED"]
print("survivors:", survivors, flush=True)

definitions: dict[str, dict] = {}
for name in ("m_t1", "m_t2", "m_t3", "m_t4", "m_t5", "m_t6", "m_t7"):
    module = importlib.import_module(name)
    for item in module.MUTANTS:
        definitions[item["id"]] = item

out = mut.ROOT / "sweep.jsonl"
done = {json.loads(line)["id"] for line in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
for ident in survivors:
    if ident in done:
        continue
    item = dict(definitions[ident])
    item["tests"] = broad_for(item["file"])
    path = mut.WORK / item["file"]
    original = mut.apply(item)
    try:
        code, output = mut.run_pytest(item["tests"])
    finally:
        path.write_text(original, encoding="utf-8", newline="")
    verdict, first = mut.classify(code, output)
    record = {"id": ident, "verdict": verdict, "first_failure": first}
    with out.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    print(f"{ident:6} {verdict:9} {first[:160]}", flush=True)
