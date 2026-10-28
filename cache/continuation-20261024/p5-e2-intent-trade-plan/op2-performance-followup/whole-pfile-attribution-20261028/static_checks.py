"""Meaningful pure-Python helper controls only; no pytest/Docker/project imports."""
import ast
import cProfile
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FILES, exact_code_rows, inventory, packet, require, save, sha, statistics_counts, valid_statistics

def main():
    here = Path(__file__).resolve().parent
    bundle, payload = packet(here)
    for name in FILES:
        ast.parse((here / name).read_text(encoding="utf-8"), filename=name)
    text = "  - during generate phase (1.23 seconds):\n    - 100 passing, 0 failing, and 4 invalid test cases\n"
    entries = [{"nodeid": n, "text": text} for n in payload["selectors"]]
    require(valid_statistics(entries, payload["selectors"]), "seven actual stats accepted")
    require(not valid_statistics(entries[:-1], payload["selectors"]), "missing stats refused")
    require(not valid_statistics([{**r, "text": r["text"].replace("100 passing", "99 passing")} for r in entries], payload["selectors"]), "99 valid refused")
    require(not valid_statistics([{**r, "text": r["text"].replace("0 failing", "1 failing")} for r in entries], payload["selectors"]), "failing stats refused")
    require(not valid_statistics([{**r, "text": r["text"].replace("generate", "reuse")} for r in entries], payload["selectors"]), "reuse not generate100")
    # Same flat function name, different code objects: exact identity distinguishes them.
    one, two = {}, {}
    exec(compile("def same_name():\n    return 1\n", "one.py", "exec"), one)
    exec(compile("def same_name():\n    return 2\n", "two.py", "exec"), two)
    profile = cProfile.Profile()
    profile.runcall(one["same_name"])
    require(len(exact_code_rows(profile, one["same_name"].__code__)) == 1, "actual code observed")
    require(not exact_code_rows(profile, two["same_name"].__code__), "same-name wrapper not inner evidence")
    fixture = here / "static-inventory-fixture"
    fixture.mkdir(exist_ok=False)
    (fixture / "p.py").write_text("pass\n", encoding="utf-8")
    before = inventory(fixture)
    (fixture / "extra.py").write_text("pass\n", encoding="utf-8")
    require(inventory(fixture) != before, "extra source refused")
    (fixture / "p.py").write_text("raise ValueError\n", encoding="utf-8")
    require(inventory(fixture)["p.py"] != before["p.py"], "source edit detected")
    report = {"status": "STATIC_CONTROLS_PASS_NO_NATIVE", "bundle_sha256": sha(here / "bundle.json"), "payload_sha256": sha(here / "payload.json"), "statistics_controls": {"positive": 1, "negative": 4}, "true_code_identity_controls": {"positive": 1, "negative": 1}, "inventory_controls": {"extra_file": True, "byte_change": True}, "helpers_ast_parse": len(FILES), "native_pytest_runs": 0, "Docker_calls": 0, "project_imports": 0, "acceptance": False}
    save(here / "static-selfchecks.json", report)
    print(json.dumps(report))

if __name__ == "__main__":
    main()
