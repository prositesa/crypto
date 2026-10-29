"""Independent verifier mutants for P10-2-OP2 round 2 (head 33799a53b).

Applied to a scratch tree (git archive of HEAD), never the worktree; each touched file is
restored and its sha256 checked against the pristine bytes after each mutant.
usage: python vmut.py <tree> <out.jsonl> [ids...]
"""

import ast
import hashlib
import json
import os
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
PROPS = "tests/unit/risk/test_engine_limit_properties.py::"
K = [
    "tests/unit/risk/test_op2_guards.py",
    "tests/unit/risk/test_op2_fast_budget.py",
    PROPS + "test_op2_a_fast_approval_risks_at_most_half_of_the_normal_one",
    PROPS + "test_op2_a_size_factor_below_one_never_enlarges_an_approval",
    PROPS + "test_op2_lower_bound_metamorphic_more_true_depth_never_shrinks_an_approval",
    PROPS + "test_op2_the_kept_leverage_never_breaks_the_liquidation_rule_or_exceeds_l_hi",
    PROPS + "test_op2_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget",
    "tests/unit/risk/test_r11_context_v2.py",
]
B = [
    "tests/unit/risk/test_verify_gates.py",
    "tests/unit/risk/test_verify_independence.py",
    "tests/unit/risk/test_engine_gates.py",
    "tests/unit/risk/test_engine_mutation_guards.py",
    "tests/unit/risk/test_engine_aggregate.py",
    "tests/unit/risk/test_engine_gate_properties.py",
    "tests/unit/risk/test_intent_schema.py",
]

MUTANTS: list[dict] = [
    {"id": "C0", "plan": "control", "edits": []},
    # ---- finding 1 (blocker): one depth rule for gate, size and verifier
    {
        "id": "V1",
        "plan": "engine size: sample used whenever within the price age (round-1 rule)",
        "edits": [
            (
                EVAL,
                "            and depth_sample_counts(sample, now, settings)\n"
                "            and _within(now, sample.as_of_utc_ns, age)\n",
                "            and _within(now, sample.as_of_utc_ns, age)\n",
            )
        ],
    },
    {
        "id": "V2",
        "plan": "engine size: band dropped (snapshot age kept)",
        "edits": [
            (
                EVAL,
                "            and depth_sample_counts(sample, now, settings)\n",
                "            and _within(now, sample.as_of_utc_ns, settings.depth_snapshot_max_age_ns)\n",
            )
        ],
    },
    {
        "id": "V3",
        "plan": "engine size: snapshot age dropped (band kept)",
        "edits": [
            (
                EVAL,
                "            and depth_sample_counts(sample, now, settings)\n",
                "            and sample.band_fraction <= DEPTH_BAND_FRACTION\n",
            )
        ],
    },
    {
        "id": "V4",
        "plan": "verifier depth: gate rule never applied with facts beside",
        "edits": [(VERIFY, "                not rival\n", "                True\n")],
    },
    {
        "id": "V5",
        "plan": "verifier depth: band dropped",
        "edits": [
            (
                VERIFY,
                "                    and _f(sample.band_fraction) <= _DEPTH_BAND\n",
                "                    and True\n",
            )
        ],
    },
    {
        "id": "V6",
        "plan": "verifier depth: snapshot age dropped",
        "edits": [
            (
                VERIFY,
                "                    self._fresh(sample.as_of_utc_ns, snapshot)\n",
                "                    True\n",
            )
        ],
    },
    {
        "id": "V7",
        "plan": "verifier depth: rival only when BOTH sides carry facts (any -> all)",
        "edits": [
            (
                VERIFY,
                "rival = facts.bid_depth is not None or facts.ask_depth is not None",
                "rival = facts.bid_depth is not None and facts.ask_depth is not None",
            )
        ],
    },
    # ---- finding 2 (major): warm pairs
    {
        "id": "V8",
        "plan": "engine quality: warm pair facts not read",
        "edits": [
            (
                EVAL,
                "                        or depth_facts_count(\n"
                "                            market.liquidity, self.inputs.now_utc_ns, self.settings\n"
                "                        )\n",
                "",
            )
        ],
    },
    {
        "id": "V9",
        "plan": "verifier quality: warm pair facts refused",
        "edits": [
            (
                VERIFY,
                "                    _require(\n                        _facts_fresh(\n                            market,\n",
                "                    _require(\n                        False and _facts_fresh(\n                            market,\n",
            )
        ],
    },
    {
        "id": "V10",
        "plan": "engine quality: admissible source checked for the sample path only",
        "edits": [
            (
                EVAL,
                "                    admissible\n                    and (\n                        (\n"
                "                            depth is not None\n",
                "                    (\n                        (\n"
                "                            admissible and depth is not None\n",
            )
        ],
    },
    {
        "id": "V11",
        "plan": "verifier quality: warm pair facts accepted without the freshness check",
        "edits": [
            (
                VERIFY,
                "                    _require(\n                        _facts_fresh(\n                            market,\n",
                "                    _require(\n                        True or _facts_fresh(\n                            market,\n",
            )
        ],
    },
    # ---- findings 3 and 8 (major): FAST class from the authority kind
    {
        "id": "V12",
        "plan": "engine: class in force read from the record",
        "edits": [
            (
                INTENT,
                "        return BudgetClass.NORMAL if kind is None else BUDGET_CLASS_OF[kind]\n",
                "        return self.budget_class or BudgetClass.NORMAL\n",
            )
        ],
    },
    {
        "id": "V13",
        "plan": "verifier: class read from the record",
        "edits": [
            (
                VERIFY,
                "    return kind is not None and kind.value in _FAST_AUTHORITIES\n",
                "    return intent.budget_class is not None and intent.budget_class.value == 'FAST'\n",
            )
        ],
    },
    {
        "id": "V14",
        "plan": "verifier: lab's assumed arming not FAST",
        "edits": [
            (
                VERIFY,
                '_FAST_AUTHORITIES = frozenset({"ARMING", "LAB_ASSUMED_ARMED"})',
                '_FAST_AUTHORITIES = frozenset({"ARMING"})',
            )
        ],
    },
    {
        "id": "V15",
        "plan": "engine+verifier coordinated fail-open: unrecorded class reads NORMAL in both",
        "edits": [
            (
                INTENT,
                "        return self.derived_budget_class is BudgetClass.FAST\n",
                "        return self.derived_budget_class is BudgetClass.FAST and self.budget_class is not None\n",
            ),
            (
                VERIFY,
                "    return kind is not None and kind.value in _FAST_AUTHORITIES\n",
                "    return kind is not None and kind.value in _FAST_AUTHORITIES and intent.budget_class is not None\n",
            ),
        ],
    },
    {
        "id": "V16",
        "plan": "engine+verifier: unknown fast limits read as no limit for an unrecorded class",
        "edits": [
            (
                EVAL,
                "        if (\n            limits is None\n            or use is None\n",
                "        if limits is None and self.intent.budget_class is None:\n            return\n        if (\n            limits is None\n            or use is None\n",
            ),
            (
                VERIFY,
                "        if not _fast_class(self.intent):\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
                "        if not _fast_class(self.intent) or (self.policy.fast_limits is None and self.intent.budget_class is None):\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
            ),
        ],
    },
    # ---- finding 4 (major): verifier-only loosenings R1..R9
    {
        "id": "R1",
        "plan": "verifier only: FAST share skipped",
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
        "plan": "verifier only: open-trade gate <=",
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
        "plan": "verifier only: fast day cap <=",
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
        "plan": "verifier only: _fast_day never called (entry and protection)",
        "edits": [
            (
                VERIFY,
                "        self._fast_day()\n        if intent.action is not IntentAction.ADD",
                "        if intent.action is not IntentAction.ADD",
            ),
            (
                VERIFY,
                "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck",
                "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck",
            ),
        ],
    },
    {
        "id": "R3c",
        "plan": "verifier only: _fast_day returns at once",
        "edits": [
            (
                VERIFY,
                "        if not _fast_class(self.intent):\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
                "        return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
            )
        ],
    },
    {
        "id": "R4",
        "plan": "verifier only: recorded size factor ignored",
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
        "plan": "verifier only: any FAST new trade skips _lowest",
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
        "plan": "verifier only: lower bound aged by the price age alone",
        "edits": [
            (
                VERIFY,
                "_require(self._fresh(fact.as_of_utc_ns, age) and self._fresh(fact.as_of_utc_ns, own))",
                "_require(self._fresh(fact.as_of_utc_ns, age))",
            ),
            (
                VERIFY,
                "        if age is None or age < 0 or not 0 <= now - fact.as_of_utc_ns <= age:\n",
                "        if age is None or age < 0:\n",
            ),
        ],
    },
    {
        "id": "R7",
        "plan": "verifier only: aggregate FAST budget not tightened",
        "edits": [
            (
                VERIFY,
                "            if _fast_class(self.intent) and own is not None:\n",
                "            if False:\n",
            )
        ],
    },
    {
        "id": "R8",
        "plan": "verifier only: guard fast latch ignored for a FAST-class intent",
        "edits": [
            (
                VERIFY,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            )
        ],
    },
    {
        "id": "R9",
        "plan": "verifier only: FAST facts freshness not checked",
        "edits": [
            (
                VERIFY,
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))\n",
                "",
            )
        ],
    },
    # ---- finding 5 (major): the FAST class ORed into _fast
    {
        "id": "R12",
        "plan": "engine+verifier: fast latches on policy.fast only",
        "edits": [
            (
                EVAL,
                "        if _fast(self.intent, self.policy):\n            self.require(",
                "        if self.policy.fast:\n            self.require(",
            ),
            (
                VERIFY,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            ),
        ],
    },
    {
        "id": "R13",
        "plan": "engine+verifier: fast headroom on policy.fast only",
        "edits": [
            (EVAL, "                is_fast=_fast(self.intent, self.policy),", "                is_fast=self.policy.fast,"),
            (
                EVAL,
                "            not _fast(self.intent, self.policy) or _up(fast_charge) <= headroom.fast_headroom_usd,",
                "            not self.policy.fast or _up(fast_charge) <= headroom.fast_headroom_usd,",
            ),
            (
                VERIFY,
                "        if policy.fast or _fast_class(self.intent):\n            _require(",
                "        if policy.fast:\n            _require(",
            ),
            (
                VERIFY,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(\n                w + funding",
                "        if self.policy.fast:\n            _require(\n                w + funding",
            ),
        ],
    },
    {
        "id": "R15",
        "plan": "engine+verifier: aggregate candidate fast=policy.fast",
        "edits": [
            (EVAL, "                    fast=_fast(self.intent, self.policy),", "                    fast=self.policy.fast,"),
            (
                VERIFY,
                "        if self.policy.fast or _fast_class(self.intent):\n            fast = _known(context.fast)",
                "        if self.policy.fast:\n            fast = _known(context.fast)",
            ),
        ],
    },
    {
        "id": "R27",
        "plan": "engine: _fast returns policy.fast",
        "edits": [(EVAL, "    return policy.fast or intent.fast_budget\n", "    return policy.fast\n")],
    },
    # ---- finding 6 (major): aggregate call site
    {
        "id": "R14",
        "plan": "engine+verifier: aggregate FAST budget untightened at decide's call site",
        "edits": [
            (
                EVAL,
                "                else fast_budget_within(context.fast, self.intent, self.policy.fast_limits),",
                "                else context.fast,",
            ),
            (VERIFY, "            if _fast_class(self.intent) and own is not None:\n", "            if False:\n"),
        ],
    },
    # ---- finding 7 (major): FAST day for widening, day-start equity
    {
        "id": "R28",
        "plan": "engine+verifier: a FAST widening escapes the FAST gates",
        "edits": [
            (
                EVAL,
                "        if not self.intent.fast_budget:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
                "        if not self.intent.fast_budget or self.intent.action is IntentAction.MOVE_PROTECTION:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
            ),
            (
                VERIFY,
                "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck",
                "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck",
            ),
        ],
    },
    {
        "id": "R17",
        "plan": "engine+verifier: fast cap on equity now",
        "edits": [
            (
                EVAL,
                "            < cap * Fraction(use.day_start_equity_usd),",
                "            < cap * Fraction(self.state.ledger.equity),",
            ),
            (
                VERIFY,
                "_require(loss < cap * _f(use.day_start_equity_usd))",
                "_require(loss < cap * _f(self.state.ledger.equity))",
            ),
        ],
    },
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(tree: Path, name: str, tests: list[str]) -> tuple[int, str, list[str]]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{tree / 'src'};{tree};{SHIM}"
    done = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
         f"--basetemp={tree.parent / 'pt' / name}",
         "--deselect",
         "tests/unit/risk/test_r11_context_v2.py::"
         "test_fresh_child_executes_stored_only_context_with_private_bytecode_and_code_proof",
         *tests],
        cwd=tree, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    summary = lines[-1] if lines else done.stderr.strip()[-300:]
    failed = [line for line in lines if line.startswith(("FAILED", "ERROR"))]
    return done.returncode, summary, failed[:3]


def main() -> int:
    tree, out = Path(sys.argv[1]), Path(sys.argv[2])
    wanted = set(sys.argv[3:])
    for mutant in MUTANTS:
        if wanted and mutant["id"] not in wanted:
            continue
        touched: dict[Path, bytes] = {}
        try:
            for rel, old, new in mutant["edits"]:
                path = tree / rel
                if path not in touched:
                    touched[path] = path.read_bytes()
                text = path.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise SystemExit(f"{mutant['id']}: anchor x{text.count(old)} in {rel}: {old[:70]!r}")
                text = text.replace(old, new)
                ast.parse(text)
                path.write_text(text, encoding="utf-8", newline="\n")
            started = time.time()
            row: dict = {"id": mutant["id"], "plan": mutant["plan"]}
            rc, summary, failed = run(tree, f"{mutant['id']}-K", K)
            row["K"] = {"rc": rc, "summary": summary, "failed": failed}
            if rc == 0:
                rc_b, sum_b, fail_b = run(tree, f"{mutant['id']}-B", B)
                row["B"] = {"rc": rc_b, "summary": sum_b, "failed": fail_b}
                killed = rc_b != 0
            else:
                killed = True
            row["verdict"] = "CONTROL" if mutant["id"] == "C0" else ("KILLED" if killed else "SURVIVED")
            row["seconds"] = round(time.time() - started, 1)
            print(json.dumps(row), flush=True)
            with out.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")
        finally:
            for path, data in touched.items():
                path.write_bytes(data)
                if sha(path.read_bytes()) != sha(data):
                    raise SystemExit(f"restore failed for {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
