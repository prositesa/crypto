import sys, json
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
B = h.BASE
M = [
  ("M11 flip subkeys-v1/mutation-run0001/source/pyproject.toml (single-pin group; byte-identical twin in authenticated-payload-v1/mutation-run0001)", "subkeys",
   dict(overlay=h.flip(B / "subkeys-v1/mutation-run0001/source/pyproject.toml"))),
  ("M12 flip subkeys-v1/mutation-run0001/source/src/trader_safebox/__init__.py (twin elsewhere)", "subkeys",
   dict(overlay=h.flip(B / "subkeys-v1/mutation-run0001/source/src/trader_safebox/__init__.py"))),
  ("M13 flip vault-contract-v1/runs/run0001/pytest.ini (group of 6; twin in another part)", "vault-contract",
   dict(overlay=h.flip(B / "vault-contract-v1/runs/run0001/pytest.ini"))),
  ("M14 write one byte into the EMPTY keyintake-v1/mutation-run0001/stderr.txt (an empty twin exists in another part)", "keyintake",
   dict(overlay=h.flip(B / "keyintake-v1/mutation-run0001/stderr.txt"))),
]
res = []
for label, part, kw in M:
    p = next(iter(kw["overlay"]))
    r = h.run_part(part, **kw); r["mutant"] = label
    r["outcome"] = "KILLED" if r["verdict"] != "ALL_CLOSURE_AND_SOURCE_PINS_MATCH" else "SURVIVED"
    res.append(r)
    print(f"{r['outcome']:8s} {label}\n         equal={r['evidence_equal']} different={r['different']} missing={r['missing']} problems={r['problems'][:1]}", flush=True)
Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
