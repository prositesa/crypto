"""P10-2-OP2 adversarial review (test strength): the reviewer's own mutants.

Each mutant is applied to a SCRATCH COPY (``<evidence>/mtree``, a copy of the worktree plus the
review's kill-test file), never the worktree; each touched file is restored from its pristine
bytes and its sha256 checked against the worktree file after every mutant.

Per mutant three runs:
  A: the slice's own tests (the OP2 file, the four OP2 properties, the P4 goldens, the pins);
  B: only when A survives: a broader set of existing risk tests (aggregate, mutation guards,
     verifier independence and gates, engine gates, v2 context, determinism, recheck, limit set);
  K: the review's kill tests (test_op2_review_kills.py), which must fail.

usage: python mutate_review.py <worktree> <evidence_dir> [mutant ids...]
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = (
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/mut/P4-23/shim"
)
EVAL = "src/trader_domain/risk_evaluate.py"
VERIFY = "src/trader_domain/risk_verify.py"
INTENT = "src/trader_domain/risk_intent.py"
INPUTS = "src/trader_domain/risk_inputs.py"
TERMS = "src/trader/risk/inputs.py"
KILLS = "tests/unit/risk/test_op2_review_kills.py"
PROPS = "tests/unit/risk/test_engine_limit_properties.py::"
STAGE_A = [
    "tests/unit/risk/test_op2_fast_budget.py",
    PROPS + "test_op2_a_fast_approval_risks_at_most_half_of_the_normal_one",
    PROPS + "test_op2_a_size_factor_below_one_never_enlarges_an_approval",
    PROPS + "test_op2_lower_bound_metamorphic_more_true_depth_never_shrinks_an_approval",
    PROPS + "test_op2_the_kept_leverage_never_breaks_the_liquidation_rule_or_exceeds_l_hi",
    "tests/unit/risk/test_r10_record_golden.py",
    "tests/unit/risk/test_r10_replay_context.py",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_reason_codes.py",
    "tests/unit/risk/test_intent_schema.py",
]
STAGE_B = [
    "tests/unit/risk/test_engine_aggregate.py",
    "tests/unit/risk/test_engine_mutation_guards.py",
    "tests/unit/risk/test_verify_independence.py",
    "tests/unit/risk/test_verify_gates.py",
    "tests/unit/risk/test_engine_gates.py",
]
"""Per surviving mutant (the full broad set took 532 s per run on this laptop; the r11 v2
context, determinism, recheck and limit-set files run once over the survivors combined)."""

MUTANTS: list[dict[str, object]] = [
    {"id": "C0", "plan": "CONTROL: no edit", "edits": []},
    # --- verifier only (the engine is intact) ---
    {
        "id": "R1",
        "plan": "verifier only: the FAST share of the normal risk skipped",
        "edits": [
            (
                VERIFY,
                "            factors.append(_f(_known(self.policy.fast_limits).risk_fraction_of_normal))",
                "            pass",
            )
        ],
    },
    {
        "id": "R2",
        "plan": "verifier only: the open-trade gate off by one (<=)",
        "edits": [
            (
                VERIFY,
                "_require(use.open_trades < limits.max_open_positions)",
                "_require(use.open_trades <= limits.max_open_positions)",
            )
        ],
    },
    {
        "id": "R3",
        "plan": "verifier only: the fast day cap off by one (<=)",
        "edits": [
            (
                VERIFY,
                "_require(loss < cap * _f(use.day_start_equity_usd))",
                "_require(loss <= cap * _f(use.day_start_equity_usd))",
            )
        ],
    },
    {
        "id": "R3b",
        "plan": "verifier only: the fast day check never called",
        "edits": [
            (
                VERIFY,
                "        self._fast_day()\n        if intent.action is not IntentAction.ADD",
                "        if intent.action is not IntentAction.ADD",
            ),
            (VERIFY, "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck", "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck"),
        ],
    },
    {
        "id": "R4",
        "plan": "verifier only: the recorded size factor ignored",
        "edits": [
            (
                VERIFY,
                "factors.append(registered if recorded is None else min(registered, _f(recorded)))",
                "factors.append(registered)",
            )
        ],
    },
    {
        "id": "R5",
        "plan": "verifier only: any FAST new trade skips the lowest-leverage check (no L_cur match)",
        "edits": [
            (
                VERIFY,
                "            and facts.leverage_in_force.get(self.spec.symbol) == self.leverage\n",
                "            and facts is not None\n",
            )
        ],
    },
    {
        "id": "R6",
        "plan": "verifier only: a lower bound aged by the price age alone",
        "edits": [
            (
                VERIFY,
                "_require(self._fresh(fact.as_of_utc_ns, age) and self._fresh(fact.as_of_utc_ns, own))",
                "_require(self._fresh(fact.as_of_utc_ns, age))",
            )
        ],
    },
    {
        "id": "R7",
        "plan": "verifier only: the aggregate FAST budget not tightened by the fast limits",
        "edits": [
            (
                VERIFY,
                "            if self.intent.fast_budget and own is not None:\n",
                "            if False:\n",
            )
        ],
    },
    {
        "id": "R8",
        "plan": "verifier only: the guard fast latch ignored for a FAST-class intent",
        "edits": [
            (
                VERIFY,
                "        if self.policy.fast or self.intent.fast_budget:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            )
        ],
    },
    {
        "id": "R9",
        "plan": "verifier only: the FAST facts' freshness not checked",
        "edits": [
            (
                VERIFY,
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))\n",
                "",
            )
        ],
    },
    # --- engine (and the verifier mirror where the verifier would otherwise refuse) ---
    {
        "id": "R10",
        "plan": "engine: one fresh side's DepthFact opens the gate (all -> any)",
        "edits": [
            (
                EVAL,
                "or all(self.depth_fact_fresh(fact) for fact in (facts.bid_depth, facts.ask_depth))",
                "or any(self.depth_fact_fresh(fact) for fact in (facts.bid_depth, facts.ask_depth))",
            )
        ],
    },
    {
        "id": "R11",
        "plan": "engine+verifier: a DepthFact not aged by the price age",
        "edits": [
            (
                EVAL,
                "limit is not None and 0 <= now - fact.as_of_utc_ns <= min(limit, age)",
                "limit is not None and 0 <= now - fact.as_of_utc_ns <= limit",
            ),
            (
                VERIFY,
                "_require(self._fresh(fact.as_of_utc_ns, age) and self._fresh(fact.as_of_utc_ns, own))",
                "_require(self._fresh(fact.as_of_utc_ns, own))",
            ),
        ],
    },
    {
        "id": "R12",
        "plan": "engine+verifier: the guard fast latches apply to a P4 fast policy only",
        "edits": [
            (EVAL, "        if _fast(self.intent, self.policy):\n            self.require(", "        if self.policy.fast:\n            self.require("),
            (
                VERIFY,
                "        if self.policy.fast or self.intent.fast_budget:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            ),
        ],
    },
    {
        "id": "R13",
        "plan": "engine+verifier: a FAST-class entry not charged to the fast headroom",
        "edits": [
            (EVAL, "                is_fast=_fast(self.intent, self.policy),", "                is_fast=self.policy.fast,"),
            (
                EVAL,
                "            not _fast(self.intent, self.policy) or _up(fast_charge) <= headroom.fast_headroom_usd,",
                "            not self.policy.fast or _up(fast_charge) <= headroom.fast_headroom_usd,",
            ),
            (VERIFY, "        if policy.fast or self.intent.fast_budget:\n            _require(", "        if policy.fast:\n            _require("),
            (
                VERIFY,
                "        if self.policy.fast or self.intent.fast_budget:\n            _require(\n                w + funding",
                "        if self.policy.fast:\n            _require(\n                w + funding",
            ),
        ],
    },
    {
        "id": "R14",
        "plan": "engine+verifier: decide() passes the aggregate FAST budget untightened (call site)",
        "edits": [
            (
                EVAL,
                "                else fast_budget_within(context.fast, self.intent, self.policy.fast_limits),",
                "                else context.fast,",
            ),
            (VERIFY, "            if self.intent.fast_budget and own is not None:\n", "            if False:\n"),
        ],
    },
    {
        "id": "R15",
        "plan": "engine+verifier: a FAST-class aggregate candidate is not a fast candidate",
        "edits": [
            (EVAL, "                    fast=_fast(self.intent, self.policy),", "                    fast=self.policy.fast,"),
            (
                VERIFY,
                "        if self.policy.fast or self.intent.fast_budget:\n            fast = _known(context.fast)",
                "        if self.policy.fast:\n            fast = _known(context.fast)",
            ),
        ],
    },
    {
        "id": "R16",
        "plan": "intent: not_after equal to the authority's valid_until refused (> to >=)",
        "edits": [(INTENT, "            and self.not_after_utc_ns > until", "            and self.not_after_utc_ns >= until")],
    },
    {
        "id": "R17",
        "plan": "engine+verifier: the fast cap on the equity now instead of the day-start equity",
        "edits": [
            (EVAL, "            < cap * Fraction(use.day_start_equity_usd),", "            < cap * Fraction(self.state.ledger.equity),"),
            (VERIFY, "_require(loss < cap * _f(use.day_start_equity_usd))", "_require(loss < cap * _f(self.state.ledger.equity))"),
        ],
    },
    {
        "id": "R18",
        "plan": "the partial-depth age never enters the policy hash",
        "edits": [(EVAL, "        if self.partial_depth_max_age_ns is not None:\n            fields[", "        if False:\n            fields[")],
    },
    {
        "id": "R19",
        "plan": "PolicyTerms drops the fast limits on the way to the policy",
        "edits": [(TERMS, "            fast_limits=self.fast_limits,\n        )", "            fast_limits=None,\n        )")],
    },
    {
        "id": "R20",
        "plan": "untrusted input: a negative FAST day loss accepted",
        "edits": [(INPUTS, "    day_loss_usd: NotNegative\n    day_start_equity_usd: NotNegative", "    day_loss_usd: Number\n    day_start_equity_usd: NotNegative")],
    },
    {
        "id": "R21",
        "plan": "engine: the FAST daily cap checked for a new trade only (ADD escapes)",
        "edits": [
            (
                EVAL,
                "        if self.intent.action in NEW_TRADE_ACTIONS:\n            self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)\n",
                "        if self.intent.action in NEW_TRADE_ACTIONS:\n            self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)\n        else:\n            return\n",
            )
        ],
    },
    {
        "id": "R22",
        "plan": "engine+verifier: the fast day on a UTC+3 local clock",
        "edits": [
            (
                EVAL,
                "    return use.day_loss_usd if use.as_of_utc_ns // DAY_NS == now_utc_ns // DAY_NS else _ZERO",
                "    return use.day_loss_usd if (use.as_of_utc_ns + 3 * 3_600_000_000_000) // DAY_NS == (now_utc_ns + 3 * 3_600_000_000_000) // DAY_NS else _ZERO",
            ),
            (
                VERIFY,
                "        same_day = use.as_of_utc_ns // _NS_PER_DAY == now // _NS_PER_DAY",
                "        same_day = (use.as_of_utc_ns + 3 * 3_600_000_000_000) // _NS_PER_DAY == (now + 3 * 3_600_000_000_000) // _NS_PER_DAY",
            ),
        ],
    },
    {
        "id": "R23",
        "plan": "engine: the FAST share also applied to a P4 fast policy (policy.fast)",
        "edits": [
            (
                EVAL,
                "        if intent.fast_budget:\n            # OP2 item 3",
                "        if _fast(intent, policy):\n            # OP2 item 3",
            )
        ],
    },
    {
        "id": "R24",
        "plan": "engine: L_cur kept whenever it is feasible, whatever its size (no [L*, L_hi] window)",
        "edits": [
            (
                EVAL,
                "        if (\n            current is None\n            or not best.leverage <= current <= highest\n            or kept is None\n            or kept.quantity != best.quantity\n        ):\n            return best",
                "        if current is None or kept is None:\n            return best",
            )
        ],
    },
    {
        "id": "R25",
        "plan": "engine+verifier: the FAST facts aged by the price age instead of the account age",
        "edits": [
            (
                EVAL,
                "            or not self.fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns)",
                "            or not self.fresh(use.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)",
            ),
            (
                VERIFY,
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))\n",
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_price_age_ns))\n",
            ),
        ],
    },
    {
        "id": "R26",
        "plan": "engine: a missing side's DepthFact counts as fresh",
        "edits": [(EVAL, "        if fact is None:\n            return False\n        settings = self.settings", "        if fact is None:\n            return True\n        settings = self.settings")],
    },
    {
        "id": "R27",
        "plan": "engine: a FAST-class intent's recorded class ignored for the guard and gates (_fast = policy.fast)",
        "edits": [(EVAL, "    return policy.fast or intent.fast_budget\n", "    return policy.fast\n")],
    },
    {
        "id": "R28",
        "plan": "engine+verifier: a FAST-class protection widening escapes the FAST day",
        "edits": [
            (
                EVAL,
                "        if not self.intent.fast_budget:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
                "        if not self.intent.fast_budget or self.intent.action is IntentAction.MOVE_PROTECTION:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
            ),
            (VERIFY, "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck", "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck"),
        ],
    },
    {
        "id": "R29",
        "plan": "engine: the L_hi bound of the kept leverage dropped (EQUIVALENCE probe)",
        "edits": [(EVAL, "            or not best.leverage <= current <= highest\n", "            or not best.leverage <= current\n")],
    },
    {
        "id": "R30",
        "plan": "engine: the L* bound of the kept leverage dropped (EQUIVALENCE probe)",
        "edits": [(EVAL, "            or not best.leverage <= current <= highest\n", "            or not current <= highest\n")],
    },
    {
        "id": "R31",
        "plan": "engine: the same-size check of the kept leverage dropped (EQUIVALENCE probe)",
        "edits": [(EVAL, "            or kept is None\n            or kept.quantity != best.quantity\n", "            or kept is None\n")],
    },
    {
        "id": "R33",
        "plan": "untrusted input: a negative open FAST trade count accepted",
        "edits": [(INPUTS, "    open_trades: Count\n    day_loss_usd: NotNegative", "    open_trades: StrictInt\n    day_loss_usd: NotNegative")],
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(tree: Path, evidence: Path, name: str, tests: list[str]) -> tuple[int, str, list[str]]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{tree / 'src'};{tree};{SHIM}"
    done = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
         f"--basetemp={evidence / 'pt' / name}", *tests],
        cwd=tree, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    summary = lines[-1] if lines else done.stderr.strip()[-300:]
    failed = [line for line in lines if line.startswith("FAILED") or line.startswith("ERROR")]
    return done.returncode, summary, failed[:6]


def main() -> int:
    worktree, evidence = Path(sys.argv[1]), Path(sys.argv[2])
    konly = "--konly" in sys.argv[3:]
    wanted = set(sys.argv[3:]) - {"--konly"}
    tree = evidence / "mtree"
    if not tree.exists():
        for name in ("src", "tests", "docs"):
            shutil.copytree(worktree / name, tree / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(worktree / "pyproject.toml", tree / "pyproject.toml")
    shutil.copy2(evidence / "test_op2_review_kills.py", tree / KILLS)
    results = []
    for mutant in MUTANTS:
        if wanted and mutant["id"] not in wanted:
            continue
        touched: dict[Path, tuple[bytes, str]] = {}
        try:
            for rel, old, new in mutant["edits"]:  # type: ignore[misc]
                path = tree / rel
                if path not in touched:
                    touched[path] = (path.read_bytes(), sha(path))
                text = path.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise SystemExit(f"{mutant['id']}: anchor not found once in {rel}: {old[:80]!r}")
                path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            started = time.time()
            row: dict[str, object] = {"id": mutant["id"], "plan": mutant["plan"]}
            if konly:
                code_k, sum_k, fail_k = run(tree, evidence, f"{mutant['id']}-K2", [KILLS])
                row["K"] = {"rc": code_k, "summary": sum_k, "failed": fail_k}
                row["review_kill_tests"] = "KILLED" if code_k != 0 else "SURVIVED"
                results.append(row)
                print(json.dumps(row), flush=True)
                continue
            code_a, sum_a, fail_a = run(tree, evidence, f"{mutant['id']}-A", STAGE_A)
            row["A"] = {"rc": code_a, "summary": sum_a, "failed": fail_a}
            if code_a == 0 and mutant["id"] != "C0":
                code_b, sum_b, fail_b = run(tree, evidence, f"{mutant['id']}-B", STAGE_B)
                row["B"] = {"rc": code_b, "summary": sum_b, "failed": fail_b}
            elif mutant["id"] == "C0":
                code_b = 0
                row["B"] = {"rc": 0, "summary": "see the C0 broad control: 812 passed", "failed": []}
            else:
                code_b = 1
            code_k, sum_k, fail_k = run(tree, evidence, f"{mutant['id']}-K", [KILLS])
            row["K"] = {"rc": code_k, "summary": sum_k, "failed": fail_k}
            existing_killed = code_a != 0 or code_b != 0
            row["existing_suite"] = "KILLED" if existing_killed else "SURVIVED"
            row["review_kill_tests"] = "KILLED" if code_k != 0 else "SURVIVED"
            row["seconds"] = round(time.time() - started, 1)
            results.append(row)
            print(json.dumps(row), flush=True)
        finally:
            for path, (data, digest) in touched.items():
                path.write_bytes(data)
                if sha(path) != digest:
                    raise SystemExit(f"restore failed for {path}")
                if sha(worktree / path.relative_to(tree)) != digest:
                    raise SystemExit(f"scratch copy differs from the worktree for {path}")
    name = (
        "results-"
        + ("konly-" if konly else "")
        + ("-".join(sorted(wanted)) if wanted else "all")
        + ".json"
    )
    (evidence / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
