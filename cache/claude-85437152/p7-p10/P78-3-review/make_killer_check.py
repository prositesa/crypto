"""Turn the reviewer's surviving mutants into a run against the proposed killer tests."""

import json
import sys
from pathlib import Path

E = Path(sys.argv[1])
KILLERS = "tests/unit/brain/test_rv_killers.py"
# test_k_rsc1 fails on the head itself (it pins the module docstring), so it is left out here;
# its own check is the head run (2 failed) and the RSC1 mutant run (passes).
NOT_RSC1 = ["-k", "not rsc1"]
win = json.loads((E / "rv-mutants-windows.json").read_text(encoding="utf-8"))
lin = json.loads((E / "rv-mutants-linux.json").read_text(encoding="utf-8"))
res = json.loads((E / "rv-windows.json").read_text(encoding="utf-8"))
res_l = json.loads((E / "rv-linux.json").read_text(encoding="utf-8"))
which = sys.argv[2]
out = []
if which == "win":
    for mutant in win:
        if res[mutant["id"]]["status"] != "SURVIVED":
            continue
        out.append({**mutant, "id": mutant["id"] + "@killers", "tests": [*NOT_RSC1, KILLERS]})
    # The same uid mutants against the prep modules' own tests (not only the matrix).
    for mutant in win:
        if mutant["id"].startswith(("RP5", "RP6")):
            prep = ("tests/unit/brain/test_prep_claude.py" if "claude" in mutant["file"]
                    else "tests/unit/brain/test_prep_gemini.py")
            out.append({**mutant, "id": mutant["id"] + "@prep", "tests": [prep]})
        if mutant["id"].startswith("RL5"):
            out.append({**mutant, "id": mutant["id"] + "@parsers",
                        "tests": ["tests/unit/brain/test_cli_parsers.py"]})
else:
    for mutant in lin:
        if res_l[mutant["id"]]["status"] != "SURVIVED":
            continue
        out.append({**mutant, "id": mutant["id"] + "@killers", "tests": [*NOT_RSC1, KILLERS]})
    eng = json.loads((E / "engineer-mutants.json").read_text(encoding="utf-8"))
    out += [m for m in eng if m["id"] == "F3"]
print(json.dumps(out, indent=1, ensure_ascii=False))
