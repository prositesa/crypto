"""Round-2 LE1/LE2 mutation driver: scratch COPIES only, never the worktree.

usage: mutate_r2.py <worktree> <evidence dir> [ids...]

Mutants: the engineer's planned set (LE-0-extract/mutate.py), the reviewer's set
(LE-0-extract/review-strength/own_mutants.py; A22, A23 and A30 dropped because round 2 replaced
or removed their lines, A24 re-targeted), and N* mutants of every guard added or left untested.
Each mutant: copy, replace exact text (must occur exactly once), run tests/unit/learn with -x,
record KILLED (exit 1/2) or SURVIVED (exit 0), restore and verify the file hash.
"""

import concurrent.futures
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SLICE = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\LE-0-extract")
WORKTREE = Path(sys.argv[1])
EVIDENCE = Path(sys.argv[2])
ONLY = set(sys.argv[3:])
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
WORKERS = 4
PROFILE = "gate"
S = "src/trader_domain/"
A = S + "learn_adapt.py"
R = S + "learn_records.py"
T = S + "learn_stats.py"
Q = S + "learn_seq.py"
V = S + "learn_view.py"
SIZES = "tests/unit/learn/support/sizes.py"
STATIC = "tests/unit/learn/test_learn_static.py"

RETIRED_IDS = {"A22", "A23", "A30"}
RETARGET = {
    "A24": [("if found.state is RuleState.RETIRED:", "if False:")],
}

NEW: list[tuple[str, str, str, str, list[tuple[str, str]]]] = [
    # --- PLAN 5.4 table -----------------------------------------------------------------------
    ("N01", "5.4", "THROTTLED->ACTIVE row removed", A, [(
        "        (RuleState.THROTTLED, RuleState.ACTIVE): Direction.LOOSEN,\n", "")]),
    ("N02", "5.4", "OFF->THROTTLED added as a TIGHTEN row", A, [(
        "        (RuleState.OFF, RuleState.PROBATION): Direction.LOOSEN,\n",
        "        (RuleState.OFF, RuleState.PROBATION): Direction.LOOSEN,\n"
        "        (RuleState.OFF, RuleState.THROTTLED): Direction.TIGHTEN,\n")]),
    ("N03", "5.4", "OFF->PROBATION labelled TIGHTEN (recovery without a gate)", A, [(
        "        (RuleState.OFF, RuleState.PROBATION): Direction.LOOSEN,\n",
        "        (RuleState.OFF, RuleState.PROBATION): Direction.TIGHTEN,\n")]),
    ("N04", "5.4", "ACTIVE->THROTTLED labelled LOOSEN (TIGHTEN delayed)", A, [(
        "        (RuleState.ACTIVE, RuleState.THROTTLED): Direction.TIGHTEN,\n",
        "        (RuleState.ACTIVE, RuleState.THROTTLED): Direction.LOOSEN,\n")]),
    ("N05", "5.4", "unlisted state pair classified NEUTRAL", A, [(
        "return RULE_STATE_TRANSITIONS.get((checked.old_state, checked.new_state), Direction.LOOSEN)",
        "return RULE_STATE_TRANSITIONS.get((checked.old_state, checked.new_state), Direction.NEUTRAL)")]),
    ("N06", "5.4", "apply_change accepts any state pair", A, [(
        "if (found.state, payload.new_state) not in RULE_STATE_TRANSITIONS:", "if False:")]),
    ("N07", "5.4", "a state change may carry factors of other states", A, [(
        "                self.old != STATE_FACTOR[self.old_state] or self.new != STATE_FACTOR[self.new_state]",
        "                False")]),
    ("N08", "5.4", "PROBATION->RETIRED row removed", A, [(
        "        (RuleState.PROBATION, RuleState.RETIRED): Direction.TIGHTEN,\n", "")]),
    ("N09", "5.4", "stored state not compared (only the factor)", A, [(
        "if payload.new_state is None or found.state is not payload.old_state:",
        "if payload.new_state is None:")]),
    # --- L7 / L9 ---------------------------------------------------------------------------------
    ("N10", "L7", "shortening judged against any stored entry (in-force ignored)", A, [(
        "shortened = found is not None and in_force < 1 and payload.until_ns < found.until_ns",
        "shortened = found is not None and payload.until_ns < found.until_ns")]),
    ("N11", "L9", "promoted challenger kept in the challenger list", A, [(
        "        \"challengers\": _promoted_out(current, lineage, new),\n", "")]),
    ("N12", "L9", "the whole lineage challenger list dropped on promotion", A, [(
        "        elif remaining:\n", "        elif False:\n")]),
    ("N13", "L9", "an empty challenger list accepted", A, [(
        "tuple[RuleId, ...], Field(min_length=1, max_length=MAX_CHALLENGERS)",
        "tuple[RuleId, ...], Field(max_length=MAX_CHALLENGERS)")]),
    ("N14", "L9", "another lineage's challenger list edited on promotion", A, [(
        "if binding.lineage_id != lineage or remaining == binding.rule_version_ids:",
        "if remaining == binding.rule_version_ids:")]),
    # --- other learn_adapt refusals without a reviewer mutant ------------------------------------
    ("N15", "refusal", "MINOR version without a parent accepted (R-A14)", A, [(
        "if self.change_class == \"MINOR\" and self.parent_rule_version_id is None:", "if False:")]),
    ("N16", "refusal", "rule version may parent itself", A, [(
        "if self.parent_rule_version_id == self.rule_version_id:", "if False:")]),
    ("N17", "refusal", "repeated supported regimes accepted", A, [(
        "if len(set(self.supported_regimes)) != len(self.supported_regimes):", "if False:")]),
    ("N18", "refusal", "CODE/HUMAN may carry AI provenance", A, [(
        "if self.kind != \"AI\" and any(x is not None for x in ai):", "if False:")]),
    ("N19", "refusal", "evidence CS bounds reversed accepted", A, [(
        "            and self.cs_lower > self.cs_upper\n", "            and False\n")]),
    ("N20", "refusal", "excluded counts unsorted accepted", A, [(
        "if names != tuple(sorted(set(names))):\n            raise ValueError(\"excluded counts",
        "if False:\n            raise ValueError(\"excluded counts")]),
    ("N21", "ordering", "unsorted cells accepted", A, [(
        "            != tuple(sorted(x.cell.ordering_key() for x in self.cells))",
        "            != tuple(x.cell.ordering_key() for x in self.cells)")]),
    ("N22", "ordering", "unsorted champions accepted", A, [(
        "            != tuple(sorted(x.lineage_id for x in self.champions))",
        "            != tuple(x.lineage_id for x in self.champions)")]),
    ("N23", "ordering", "unsorted exec bindings accepted", A, [(
        "            != tuple(sorted((x.family.value, x.tercile) for x in self.m_exec))",
        "            != tuple((x.family.value, x.tercile) for x in self.m_exec)")]),
    ("N24", "refusal", "HOLD lets a gated LOOSEN through", A, [(
        "p.freeze is FreezeMode.HOLD and direction is not Direction.TIGHTEN",
        "p.freeze is FreezeMode.HOLD and direction is Direction.NEUTRAL")]),
    ("N25", "refusal", "duplicate version suppliers accepted for a parameter step", A, [(
        "    if len({x.name for x in checked_specs}) != len(checked_specs) or len(\n"
        "        {x.rule_version_id for x in checked_versions}\n"
        "    ) != len(checked_versions):\n",
        "    if False:\n")]),
    ("N26", "refusal", "duplicate version suppliers accepted for a champion change", A, [(
        "        if len({x.rule_version_id for x in checked}) != len(checked):\n", "        if False:\n")]),
    ("N27", "refusal", "a reference slot other than CHAMPION may name a lineage", A, [(
        "if (self.slot == \"CHAMPION\") != (self.lineage_id is not None):", "if False:")]),
    ("N28", "refusal", "foreign register values accepted", A, [(
        "if type(result) is not Direction:", "if False:")]),
    ("N29", "refusal", "one-sided frequency prediction accepted", A, [(
        "if (before is None) != (after is None) or (", "if (")]),
    ("N30", "refusal", "absent cell binding passes (only stale checked)", A, [(
        "        found is None\n        or (found.m_state", "        False\n        or (found is not None and (found.m_state")]),
    # --- learn_records -------------------------------------------------------------------------
    ("N31", "VWAP", "recorded VWAPs not bound to the legs", R, [(
        "        if self.entry_vwap.fraction() != fill_vwap(", "        if False and self.entry_vwap.fraction() != fill_vwap(")]),
    ("N32", "VWAP", "inverse VWAP taken as the arithmetic mean", R, [(
        "    if margin_model is MarginModel.BINANCE_COINM:\n", "    if False:\n")]),
    ("N33", "VWAP", "exit VWAP not checked", R, [(
        "or self.exit_vwap.fraction() != fill_vwap(data.margin_model, data.exits):",
        "or False:")]),
    ("N34", "VWAP", "empty-leg VWAP not refused explicitly", R, [(
        "    if not legs:\n        raise ValueError(\"a VWAP needs at least one fill\")\n", "")]),
    ("N35", "refusal", "risk unit positivity not checked in Shortfall", R, [(
        "if self.risk_unit.fraction() <= 0:", "if False:")]),
    ("N36", "refusal", "economic net present with missing cash accepted", R, [(
        "            if self.economic_net_r is not None or self.display_residual is not None:\n",
        "            if False:\n")]),
    ("N37", "refusal", "display residual not checked", R, [(
        "if self.display_residual is None or self.display_residual.fraction() != exact - display:",
        "if self.display_residual is None:")]),
    ("N38", "refusal", "settlement difference without both nets accepted", R, [(
        "            if self.settlement_difference_r is not None:\n", "            if False:\n")]),
    ("N39", "refusal", "FLAT shortfall accepted", R, [(
        "if self.side is PositionDirection.FLAT:", "if False:")]),
    ("N40", "refusal", "zero planned risk accepted", R, [(
        "if self.planned_entry == self.planned_stop:", "if False:")]),
    ("N41", "refusal", "repeated good-loss causes accepted", R, [(
        "if len(set(self.good_loss_causes)) != len(self.good_loss_causes):", "if False:")]),
    ("N42", "refusal", "C1 report catalogue order not checked", R, [(
        "if tuple(check.cause for check in self.checks) != C1_CODES:", "if False:")]),
    ("N43", "refusal", "trade identity venue not checked", R, [(
        "if venue_of(self.key.segment) is not self.venue or self.side is PositionDirection.FLAT:",
        "if self.side is PositionDirection.FLAT:")]),
    ("N44", "refusal", "incomplete probability vector accepted", R, [(
        "            if not all(x is None for x in parts):\n", "            if False:\n")]),
    ("N45", "refusal", "repeated multiplier names accepted", R, [(
        "if len(set(names)) != len(names) or \"m_learn\" not in names:", "if \"m_learn\" not in names:")]),
    ("N46", "refusal", "exact ratio integer bound removed", R, [(
        "    if value.bit_length() > MAX_RATIO_BITS:\n", "    if False:\n")]),
    ("N47", "refusal", "TrainingExample instrument margin model unbound (side kept)", R, [(
        "            margin_model_of(identity.key.segment) is not data.margin_model\n            or ",
        "            ")]),
    # --- learn_seq / learn_stats guards ---------------------------------------------------------
    ("N48", "refusal", "native CUSUM state with sigma_ref below 0.5 accepted", Q, [(
        "            self.sigma_ref < _HALF\n            or ", "            ")]),
    ("N49", "refusal", "EB sum_x above the observation count accepted", Q, [(
        "            not 0 <= self.sum_x <= self.observations\n            or ", "            ")]),
    ("N50", "refusal", "mixture search bound below one accepted", Q, [(
        "if maximum < 1 or sd < 0:", "if sd < 0:")]),
    ("N51", "refusal", "negative CUSUM threshold accepted by siegmund_arl", Q, [(
        "    if h < 0:\n        raise ValueError(\"CUSUM threshold cannot be negative\")\n", "")]),
    ("N52", "refusal", "EB test level outside (0, 1) accepted", Q, [(
        "        if not 0 < level < 1:\n            raise ValueError(\"EB test level lies strictly between0and1\")\n", "")]),
    ("N53", "refusal", "equal CUSUM means accepted at registration", Q, [(
        "            mu_bad >= mu_ref\n            or ", "            ")]),
    ("N54", "refusal", "cluster labels need not match the observations", T, [(
        "    if len(observations) != len(clusters) or any(\n", "    if False and any(\n")]),
    ("N55", "refusal", "DL prior bounds not checked", T, [(
        "        or not 0 < minimum <= fallback <= maximum\n", "")]),
    ("N56", "refusal", "Wilson z <= 0 accepted", T, [(
        "if successes > total or z <= 0:", "if successes > total:")]),
    # --- test support whose behaviour the findings asked for -----------------------------------
    ("N57", "profile", "world sizes read only the environment variable (round-1 rule)", SIZES, [(
        "    return world_sizes(settings.get_current_profile_name())",
        "    return world_sizes(__import__(\"os\").environ.get(\"HYPOTHESIS_PROFILE\"))")]),
    ("N58", "static", "the clock module dropped from the static rule", STATIC, [(
        "\"time\", ", "")]),
    ("N59", "static", "float names no longer refused", STATIC, [(
        "        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:\n", "        if False:\n")]),
]


def load(path: Path, name: str, attr: str) -> list:
    saved = sys.argv
    sys.argv = [str(path), str(EVIDENCE / "unused"), str(EVIDENCE / "unused")]
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.argv = saved
    return getattr(module, attr)


def mutants() -> list[tuple[str, str, str, str, list[tuple[str, str]]]]:
    eng = [(i, "planned", t, f, e) for i, t, f, e in load(SLICE / "mutate.py", "eng", "MUTATIONS")]
    own = []
    for ident, category, title, relative, edits in load(
        SLICE / "review-strength" / "own_mutants.py", "own", "OWN"
    ):
        if ident in RETIRED_IDS:
            continue
        own.append((ident, category, title, relative, RETARGET.get(ident, edits)))
    return [*eng, *own, *NEW]


def prepare(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    (root / "tests" / "unit").mkdir(parents=True)
    shutil.copy2(WORKTREE / "pyproject.toml", root / "pyproject.toml")
    shutil.copytree(WORKTREE / "src" / "trader_domain", root / "src" / "trader_domain")
    for name in ("__init__.py", "conftest.py"):
        shutil.copy2(WORKTREE / "tests" / name, root / "tests" / name)
    shutil.copy2(WORKTREE / "tests" / "unit" / "__init__.py", root / "tests" / "unit" / "__init__.py")
    shutil.copytree(WORKTREE / "tests" / "unit" / "learn", root / "tests" / "unit" / "learn")
    for cache in list(root.rglob("__pycache__")):
        shutil.rmtree(cache, ignore_errors=True)


def run_tests(root: Path, label: str, *, stop_first: bool) -> tuple[int, float, str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root), SHIM))
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["HYPOTHESIS_PROFILE"] = PROFILE
    args = [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={EVIDENCE / 'pt' / label}"]
    if stop_first:
        args.append("-x")
    started = time.perf_counter()
    done = subprocess.run(
        [*args, "tests/unit/learn"], cwd=root, env=env, capture_output=True, text=True,
        encoding="utf-8", check=False, timeout=2400,
    )
    elapsed = time.perf_counter() - started
    tail = "\n".join(done.stdout.strip().splitlines()[-6:])
    lines = [x for x in done.stdout.splitlines() if x.startswith(("FAILED", "ERROR"))]
    first = lines[0][:220] if lines else (tail.splitlines()[-1][:220] if tail else done.stderr[-220:])
    return done.returncode, elapsed, first, tail


def mutate_once(root: Path, item) -> dict:
    ident, category, title, relative, edits = item
    target = root / relative
    pristine = target.read_bytes()
    before = hashlib.sha256(pristine).hexdigest()
    text = pristine.decode("utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            return {"id": ident, "category": category, "title": title, "file": relative,
                    "result": f"INVALID(old text x{count})", "first": old[:100], "s": 0}
        text = text.replace(old, new)
    target.write_bytes(text.encode("utf-8"))
    try:
        code, elapsed, first, tail = run_tests(root, ident, stop_first=True)
    finally:
        target.write_bytes(pristine)
    if hashlib.sha256(target.read_bytes()).hexdigest() != before:
        raise SystemExit(f"{ident}: restore hash mismatch")
    result = {0: "SURVIVED", 1: "KILLED", 2: "KILLED(collection)"}.get(code, f"EXIT{code}")
    return {"id": ident, "category": category, "title": title, "file": relative,
            "result": result, "first": first, "tail": tail, "s": round(elapsed, 1)}


def worker(index: int, items: list) -> list[dict]:
    root = EVIDENCE / "roots" / f"mutroot{index}"
    prepare(root)
    out = []
    for item in items:
        row = mutate_once(root, item)
        print(row["id"], row["result"], row["first"][:140], flush=True)
        out.append(row)
    return out


def main() -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    items = mutants()
    if ONLY:
        items = [x for x in items if x[0] in ONLY]
    head_sha = subprocess.run(
        ["git", "-C", str(WORKTREE), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    root0 = EVIDENCE / "roots" / "baseline"
    prepare(root0)
    code, elapsed, first, tail = run_tests(root0, "baseline", stop_first=False)
    baseline = {"exit": code, "s": round(elapsed, 1), "tail": tail}
    print("baseline", code, tail.splitlines()[-1] if tail else "", flush=True)
    if code != 0:
        raise SystemExit("baseline failed:\n" + tail)
    chunks = [items[i::WORKERS] for i in range(WORKERS)]
    rows: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for future in [pool.submit(worker, i, chunk) for i, chunk in enumerate(chunks) if chunk]:
            rows.extend(future.result())
    order = {x[0]: n for n, x in enumerate(items)}
    rows.sort(key=lambda r: order[r["id"]])
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["result"]] = counts.get(r["result"], 0) + 1
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    suffix = ("-" + "-".join(sorted(ONLY))) if ONLY and len(ONLY) <= 4 else ("-subset" if ONLY else "")
    head = (
        f"# Round-2 mutations ({stamp}; Windows .venv; HYPOTHESIS_PROFILE={PROFILE}; scratch copies "
        f"of {WORKTREE} at {head_sha}; tests/unit/learn with -x)\n\n"
        f"Baseline: exit {baseline['exit']}, {baseline['s']} s: `{tail.splitlines()[-1] if tail else ''}`\n\n"
        f"Totals: {len(rows)} mutants; " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + "\n\n"
    )
    table = ["| Id | Category | Mutation | File | Result | First failing test / summary | s |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['id']} | {r['category']} | {r['title']} | {r['file']} | {r['result']} | "
                     f"{r['first'].replace('|', '/')} | {r['s']} |")
    (EVIDENCE / f"mutations{suffix}.md").write_text(head + "\n".join(table) + "\n", encoding="utf-8")
    (EVIDENCE / f"mutations{suffix}.json").write_text(
        json.dumps({"head": head_sha, "baseline": baseline, "rows": rows}, indent=1), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
