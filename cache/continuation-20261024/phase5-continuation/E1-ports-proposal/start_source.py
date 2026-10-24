from pathlib import Path
import hashlib
import json
import re

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
paths=["src/trader_domain/venue_models.py","src/trader_domain/venue_ports.py","tests/unit/execution/test_venue_models.py","tests/unit/execution/test_venue_ports.py"]
assert all(not (WT/p).exists() for p in paths), "new paths must be absent before this first authoring"
out=HERE/"source-preimages.json"
assert not out.exists()
deps=["src/trader_domain/contract_family.py","src/trader_domain/venues.py","src/trader_domain/exchange_models.py","src/trader_domain/risk_intent.py","src/trader_domain/risk_verdict.py","src/trader_domain/risk_inputs.py","src/trader_domain/risk_records.py","src/trader_domain/guard_wire.py","src/trader_domain/exec_ids.py"]
pins={p:hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in deps}
out.write_text(json.dumps({"claim":"7a2d2e25f4b3a4bf9fbed6479fe756116bc87866","canonical":"2d0f6fc2","sync":"71470 EXIT0/up9/down0/conflicts0","new_paths":{p:{"existed":False} for p in paths},"stable_dependency_pins":pins},indent=2,sort_keys=True)+"\n")
print("PREIMAGES",hashlib.sha256(out.read_bytes()).hexdigest())
need={"ContractVenue","VenueId","InstrumentKey","RiskBook","LeverageCap","MarginPreference","Side","OrderType","TimeInForce","WorkingType","OrderKind","OrderStatus","AlgoStatus","MarginType","QuantityUnit"}
for rel in deps:
    lines=(WT/rel).read_text(encoding="utf-8").splitlines()
    for i,line in enumerate(lines):
        m=re.match(r"class (\w+)",line)
        if m and m[1] in need:
            stop=next((j for j in range(i+1,len(lines)) if lines[j].startswith("class ") or lines[j].startswith("@dataclass") or lines[j].startswith("def ")),min(i+55,len(lines)))
            print(rel, i+1)
            print("\n".join(f"{j+1}: {lines[j]}" for j in range(i,min(stop,i+70))))
