"""Build the confirmation batch of the surviving mutants (review of MV0/MV1).

C:/Python314/python.exe -I .cache/review-MV/mut/tools/gen_confirm.py ID [ID ...]

For each surviving ID it writes:
* K-<ID>: the same edits, judged by the killing check the review proposes
  (check_survivors.py <name>; exit 0 on the clean copy, non-zero when the check catches it);
* FULL: every surviving edit applied AT ONCE, judged by the WHOLE suite (tests/, leg B, no
  maxfail), so that no test outside the first, narrower selection kills one of them;
* B05-THOROUGH: B05 under the ``thorough`` Hypothesis profile (10000 examples) of the forty-digit
  property, the strongest run the tree defines.
"""

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gen_batch as g  # noqa: E402

CHECKS = {"B05": "b05", "E09": "e09", "E10": "e10", "E15": "e15", "E22": "e22", "G01": "g01",
          "G02": "g02", "G05": "g05", "C14": "c14", "C01": "c01", "C12": "c12"}
CHECK = ["/opt/venv/bin/python", "-I", "/src/_wf/mutation/check_survivors.py"]


def main() -> int:
    g._appends()
    every = {m["id"]: m for m in [*g.MV0, *g.MV1, *g.PLANTED]}
    wanted = sys.argv[1:]
    mutants: list[dict] = []
    for mid in wanted:
        if mid in CHECKS:
            mutants.append({"id": f"K-{mid}", "what": f"proposed check for {mid}",
                            "edits": every[mid]["edits"], "cmd": [*CHECK, CHECKS[mid]]})
    if "B05" in wanted:
        mutants.append({
            "id": "B05-THOROUGH", "what": "B05 under HYPOTHESIS_PROFILE=thorough",
            "edits": every["B05"]["edits"],
            "cmd": ["env", "HYPOTHESIS_PROFILE=thorough", "/opt/venv/bin/python", "-m", "pytest",
                    "-q", "-p", "no:cacheprovider", "tests/unit/domain/test_contract_segments.py",
                    "-k", "forty_digits"],
        })
    full_edits = [edit for mid in wanted for edit in every[mid]["edits"]]
    mutants.append({"id": "FULL", "what": "every survivor at once, the whole suite",
                    "edits": full_edits, "tests": ["tests"], "maxfail": 100000})
    g.check([m for m in mutants if m["id"] != "FULL"])
    out = g.OUT / "confirm.json"
    out.write_text(json.dumps({"timeout_s": 3600, "mutants": mutants}, indent=1,
                              ensure_ascii=False), encoding="utf-8")
    shutil.copy2(HERE / "check_survivors.py", g.OUT / "check_survivors.py")
    shutil.copy2(HERE / "driver.py", g.OUT / "driver.py")
    print(f"{len(mutants)} confirmation runs written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
