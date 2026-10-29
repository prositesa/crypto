"""P10-2-OP2 review round 2 mutation driver (L12).

Every mutant is applied to a SCRATCH COPY (<out>/tree, a copy of the worktree's src, tests, docs
and pyproject.toml), never the worktree; each touched file is restored from its pristine bytes
and its sha256 checked against the worktree file after every mutant.

Per mutant: run K (the OP2 example files, the OP2 properties and the v1 AST pin, -x). A mutant is
KILLED when K fails. A survivor of K also runs B (the broader P4 risk files touched by OP2, -x).
The control C0 runs K and B and must pass both.

N* are the round-2 mutants (the review's fixes); R* the review's own mutants re-run against the
new tests (anchors moved to the new code where the code moved); M* the slice's original plan
mutants.

usage: python mutate_r2.py <worktree> <out_dir> [mutant ids...]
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
REPLAY = "src/trader_domain/risk_replay.py"
TERMS = "src/trader/risk/inputs.py"
PROPS = "tests/unit/risk/test_engine_limit_properties.py::"
STAGE_K = [
    "tests/unit/risk/test_op2_guards.py",
    "tests/unit/risk/test_op2_fast_budget.py",
    PROPS + "test_op2_a_fast_approval_risks_at_most_half_of_the_normal_one",
    PROPS + "test_op2_a_size_factor_below_one_never_enlarges_an_approval",
    PROPS + "test_op2_lower_bound_metamorphic_more_true_depth_never_shrinks_an_approval",
    PROPS + "test_op2_the_kept_leverage_never_breaks_the_liquidation_rule_or_exceeds_l_hi",
    PROPS + "test_op2_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget",
    "tests/unit/risk/test_r11_context_v2.py::test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline",
    "tests/unit/risk/test_verify_gates.py::test_unjudged_depth_gate_age_is_independent_of_longer_economic_age",
]
STAGE_B = [
    "tests/unit/risk/test_engine_gates.py",
    "tests/unit/risk/test_verify_gates.py",
    "tests/unit/risk/test_verify_independence.py",
    "tests/unit/risk/test_engine_mutation_guards.py",
    "tests/unit/risk/test_engine_aggregate.py",
    "tests/unit/risk/test_r10_record_golden.py",
    "tests/unit/risk/test_r10_replay_context.py",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_intent_schema.py",
]

E = EVAL
V = VERIFY
MUTANTS: list[dict[str, object]] = [
    {"id": "C0", "plan": "CONTROL: no edit", "edits": []},
    # --- round 2: the depth source (finding 1) ---
    {
        "id": "N1",
        "plan": "engine size: a sample within the price age sets the cap (the round-1 rule)",
        "edits": [(E, "            and depth_sample_counts(sample, now, settings)\n", "")],
    },
    {
        "id": "N2",
        "plan": "engine size: the sample's band not checked (snapshot and price age kept)",
        "edits": [
            (
                E,
                "            and depth_sample_counts(sample, now, settings)\n",
                "            and _within(now, sample.as_of_utc_ns, settings.depth_snapshot_max_age_ns)\n",
            )
        ],
    },
    {
        "id": "N3",
        "plan": "engine size: the sample's snapshot age not checked (band and price age kept)",
        "edits": [
            (
                E,
                "            and depth_sample_counts(sample, now, settings)\n",
                "            and sample.band_fraction <= DEPTH_BAND_FRACTION\n",
            )
        ],
    },
    {
        "id": "N4",
        "plan": "engine size: the sample's price age not checked (gate rule only)",
        "edits": [(E, "            and _within(now, sample.as_of_utc_ns, age)\n", "")],
    },
    {
        "id": "N5",
        "plan": "verifier depth: the sample's snapshot age not checked",
        "edits": [(V, "                    self._fresh(sample.as_of_utc_ns, snapshot)\n                    and _f(sample.band_fraction) <= _DEPTH_BAND\n", "                    _f(sample.band_fraction) <= _DEPTH_BAND\n")],
    },
    {
        "id": "N6",
        "plan": "verifier depth: the sample's band not checked",
        "edits": [(V, "                    and _f(sample.band_fraction) <= _DEPTH_BAND\n", "")],
    },
    {
        "id": "N19",
        "plan": "verifier depth: the gate rule never applied (P4's price age even with facts beside)",
        "edits": [
            (V, "        rival = facts.bid_depth is not None or facts.ask_depth is not None\n", "        rival = False\n")
        ],
    },
    {
        "id": "N20",
        "plan": "verifier depth: the gate rule applied without facts too (P4 economic age changed)",
        "edits": [
            (V, "        rival = facts.bid_depth is not None or facts.ask_depth is not None\n", "        rival = True\n")
        ],
    },
    {
        "id": "N15",        "plan": "verifier depth: the facts of both sides not required (only the side taken)",
        "edits": [
            (V, "        _require(_facts_fresh(market, self.inputs.now_utc_ns, snapshot, partial))\n", "")
        ],
    },
    {
        "id": "N16",
        "plan": "verifier: a missing side's fact counts as fresh",
        "edits": [
            (
                V,
                "        if fact is None:\n            return False\n        age = snapshot_age",
                "        if fact is None:\n            continue\n        age = snapshot_age",
            )
        ],
    },
    {
        "id": "N17",
        "plan": "engine: one side's fresh fact stands for both (all -> any; was R10)",
        "edits": [(E, "    return all(\n        depth_fact_counts(", "    return any(\n        depth_fact_counts(")],
    },
    # --- round 2: warm pairs (finding 2) ---
    {
        "id": "N7",
        "plan": "engine quality: a warm pair's facts not read (a sample required again)",
        "edits": [
            (
                E,
                "                        or depth_facts_count(\n                            market.liquidity, self.inputs.now_utc_ns, self.settings\n                        )\n",
                "                        or False\n",
            )
        ],
    },
    {
        "id": "N8",
        "plan": "verifier quality: a warm pair's facts refused (a sample required again)",
        "edits": [
            (
                V,
                "                else:\n                    _require(\n                        _facts_fresh(\n",
                "                else:\n                    _require(\n                        False and _facts_fresh(\n",
            )
        ],
    },
    {
        "id": "N9",
        "plan": "verifier quality: a warm pair's facts accepted unchecked (EXPECTED MASKED for the candidate by the verifier's depth check)",
        "edits": [
            (
                V,
                "                else:\n                    _require(\n                        _facts_fresh(\n",
                "                else:\n                    _require(\n                        True or _facts_fresh(\n",
            )
        ],
    },
    # --- round 2: K38 derived class (findings 3 and 13) ---
    {
        "id": "N10",
        "plan": "engine: the FAST class read from the record (the round-1 rule)",
        "edits": [
            (
                INTENT,
                "        return self.derived_budget_class is BudgetClass.FAST",
                "        return self.budget_class is BudgetClass.FAST",
            )
        ],
    },
    {
        "id": "N11",
        "plan": "verifier: the FAST class read from the record",
        "edits": [
            (
                V,
                "    return kind is not None and kind.value in _FAST_AUTHORITIES",
                "    return intent.budget_class is not None and intent.budget_class.value == 'FAST'",
            )
        ],
    },
    {
        "id": "N11b",
        "plan": "verifier: the lab's assumed arming is not FAST",
        "edits": [
            (
                V,
                '_FAST_AUTHORITIES = frozenset({"ARMING", "LAB_ASSUMED_ARMED"})',
                '_FAST_AUTHORITIES = frozenset({"ARMING"})',
            )
        ],
    },
    # --- round 2: a zero limit closes the fast path (finding 4) ---
    {
        "id": "N12",
        "plan": "engine: a zero fast limit refuses only new trades",
        "edits": [
            (
                E,
                "        if self.intent.action in NEW_TRADE_ACTIONS or limits.max_open_positions == 0:",
                "        if self.intent.action in NEW_TRADE_ACTIONS:",
            )
        ],
    },
    {
        "id": "N13",
        "plan": "verifier: a zero fast limit refuses only new trades",
        "edits": [(V, "        _require(limits.max_open_positions > 0)\n", "")],
    },
    # --- round 2: v1 context (finding 5) ---
    {
        "id": "N14",
        "plan": "v1 capture stores a policy with FAST limits (guard removed)",
        "edits": [
            (
                REPLAY,
                '        if policy.fast_limits is not None or (\n            policy.gate_policy is not None\n            and policy.gate_policy.partial_depth_max_age_ns is not None\n        ):\n            raise ValueError("v1 cannot store the FAST limits or the partial-depth age; use v2")\n',
                "",
            )
        ],
    },
    # --- round 2: the kept leverage (last finding) ---
    {
        "id": "N18",
        "plan": "engine: the same-size check of the kept leverage dropped (any feasible L_cur kept; was R31/R24)",
        "edits": [
            (
                E,
                "        if kept is None or kept.quantity != best.quantity:",
                "        if kept is None:",
            )
        ],
    },
    # --- the review's own mutants, re-run (anchors moved where the code moved) ---
    {
        "id": "R1",
        "plan": "verifier only: the FAST share of the normal risk skipped",
        "edits": [
            (
                V,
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
                V,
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
                V,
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
                V,
                "        self._fast_day()\n        if intent.action is not IntentAction.ADD",
                "        if intent.action is not IntentAction.ADD",
            ),
            (
                V,
                "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck",
                "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck",
            ),
        ],
    },
    {
        "id": "R4",
        "plan": "verifier only: the recorded size factor ignored",
        "edits": [
            (
                V,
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
                V,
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
                V,
                "_require(self._fresh(fact.as_of_utc_ns, age) and self._fresh(fact.as_of_utc_ns, own))",
                "_require(self._fresh(fact.as_of_utc_ns, age))",
            ),
            (
                V,
                "        age = snapshot_age if fact.exact else partial_age\n",
                "        age = snapshot_age\n",
            ),
        ],
    },
    {
        "id": "R7",
        "plan": "verifier only: the aggregate FAST budget not tightened by the fast limits",
        "edits": [(V, "            if _fast_class(self.intent) and own is not None:\n", "            if False:\n")],
    },
    {
        "id": "R8",
        "plan": "verifier only: the guard fast latch ignored for a FAST-class intent",
        "edits": [
            (
                V,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            )
        ],
    },
    {
        "id": "R9",
        "plan": "verifier only: the FAST facts' freshness not checked",
        "edits": [
            (
                V,
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))\n",
                "",
            )
        ],
    },
    {
        "id": "R11",
        "plan": "engine+verifier: a DepthFact not aged by the price age",
        "edits": [
            (E, "            and depth_fact_counts(fact, now, settings)\n            and _within(now, fact.as_of_utc_ns, age),\n", "            and depth_fact_counts(fact, now, settings),\n"),
            (
                V,
                "_require(self._fresh(fact.as_of_utc_ns, age) and self._fresh(fact.as_of_utc_ns, own))",
                "_require(self._fresh(fact.as_of_utc_ns, own))",
            ),
        ],
    },
    {
        "id": "R12",
        "plan": "engine+verifier: the guard fast latches apply to a P4 fast policy only",
        "edits": [
            (E, "        if _fast(self.intent, self.policy):\n            self.require(", "        if self.policy.fast:\n            self.require("),
            (
                V,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
                "        if self.policy.fast:\n            _require(not guard.fast_latch_total and not facts.fast_latch)",
            ),
        ],
    },
    {
        "id": "R13",
        "plan": "engine+verifier: a FAST-class entry not charged to the fast headroom",
        "edits": [
            (E, "                is_fast=_fast(self.intent, self.policy),", "                is_fast=self.policy.fast,"),
            (
                E,
                "            not _fast(self.intent, self.policy) or _up(fast_charge) <= headroom.fast_headroom_usd,",
                "            not self.policy.fast or _up(fast_charge) <= headroom.fast_headroom_usd,",
            ),
            (V, "        if policy.fast or _fast_class(self.intent):\n            _require(", "        if policy.fast:\n            _require("),
            (
                V,
                "        if self.policy.fast or _fast_class(self.intent):\n            _require(\n                w + funding",
                "        if self.policy.fast:\n            _require(\n                w + funding",
            ),
        ],
    },
    {
        "id": "R14",
        "plan": "engine+verifier: decide() passes the aggregate FAST budget untightened (call site)",
        "edits": [
            (
                E,
                "                else fast_budget_within(context.fast, self.intent, self.policy.fast_limits),",
                "                else context.fast,",
            ),
            (V, "            if _fast_class(self.intent) and own is not None:\n", "            if False:\n"),
        ],
    },
    {
        "id": "R15",
        "plan": "engine+verifier: a FAST-class aggregate candidate is not a fast candidate",
        "edits": [
            (E, "                    fast=_fast(self.intent, self.policy),", "                    fast=self.policy.fast,"),
            (
                V,
                "        if self.policy.fast or _fast_class(self.intent):\n            fast = _known(context.fast)",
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
            (E, "            < cap * Fraction(use.day_start_equity_usd),", "            < cap * Fraction(self.state.ledger.equity),"),
            (V, "_require(loss < cap * _f(use.day_start_equity_usd))", "_require(loss < cap * _f(self.state.ledger.equity))"),
        ],
    },
    {
        "id": "R18",
        "plan": "the partial-depth age never enters the policy hash",
        "edits": [(E, "        if self.partial_depth_max_age_ns is not None:\n            fields[", "        if False:\n            fields[")],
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
        "plan": "engine: the FAST daily cap checked for a new trade only (a widening escapes)",
        "edits": [
            (
                E,
                "            self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)\n        try:",
                "            self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)\n        if self.intent.action not in NEW_TRADE_ACTIONS:\n            return\n        try:",
            )
        ],
    },
    {
        "id": "R22",
        "plan": "engine+verifier: the fast day on a UTC+3 local clock",
        "edits": [
            (
                E,
                "    return use.day_loss_usd if use.as_of_utc_ns // DAY_NS == now_utc_ns // DAY_NS else _ZERO",
                "    return use.day_loss_usd if (use.as_of_utc_ns + 3 * 3_600_000_000_000) // DAY_NS == (now_utc_ns + 3 * 3_600_000_000_000) // DAY_NS else _ZERO",
            ),
            (
                V,
                "        same_day = use.as_of_utc_ns // _NS_PER_DAY == now // _NS_PER_DAY",
                "        same_day = (use.as_of_utc_ns + 3 * 3_600_000_000_000) // _NS_PER_DAY == (now + 3 * 3_600_000_000_000) // _NS_PER_DAY",
            ),
        ],
    },
    {
        "id": "R23",
        "plan": "engine: the FAST share also applied to a P4 fast policy (policy.fast)",
        "edits": [(E, "        if intent.fast_budget:\n            # OP2 item 3", "        if _fast(intent, policy):\n            # OP2 item 3")],
    },
    {
        "id": "R25",
        "plan": "engine+verifier: the FAST facts aged by the price age instead of the account age",
        "edits": [
            (
                E,
                "            or not self.fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns)",
                "            or not self.fresh(use.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)",
            ),
            (
                V,
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))\n",
                "        _require(self._fresh(use.as_of_utc_ns, self.policy.book_terms.max_price_age_ns))\n",
            ),
        ],
    },
    {
        "id": "R26",
        "plan": "engine: a missing side's DepthFact counts as fresh",
        "edits": [(E, "    if fact is None:\n        return False\n    age = settings", "    if fact is None:\n        return True\n    age = settings")],
    },
    {
        "id": "R27",
        "plan": "engine: the FAST class ignored for the guard and gates (_fast = policy.fast)",
        "edits": [(E, "    return policy.fast or intent.fast_budget\n", "    return policy.fast\n")],
    },
    {
        "id": "R28",
        "plan": "engine+verifier: a FAST-class protection widening escapes the FAST gates",
        "edits": [
            (
                E,
                "        if not self.intent.fast_budget:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
                "        if not self.intent.fast_budget or self.intent.action is IntentAction.MOVE_PROTECTION:\n            return\n        limits, use, ceiling = self.policy.fast_limits",
            ),
            (V, "        self._fences(phi, next_payment)\n        self._fast_day()\n\n\nclass _MinimumCheck", "        self._fences(phi, next_payment)\n\n\nclass _MinimumCheck"),
        ],
    },
    {
        "id": "R33",
        "plan": "untrusted input: a negative open FAST trade count accepted",
        "edits": [(INPUTS, "    open_trades: Count\n    day_loss_usd: NotNegative", "    open_trades: StrictInt\n    day_loss_usd: NotNegative")],
    },
    # --- the slice's original plan mutants, re-run ---
    {
        "id": "M1",
        "plan": "the fast factor skipped (engine and verifier)",
        "edits": [
            (E, "            factors.append(_present(policy.fast_limits).risk_fraction_of_normal)", "            pass"),
            (V, "            factors.append(_f(_known(self.policy.fast_limits).risk_fraction_of_normal))", "            pass"),
        ],
    },
    {
        "id": "M2",
        "plan": "the count gate off by one (> against >=)",
        "edits": [
            (
                E,
                "self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)",
                "self.require(use.open_trades <= limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)",
            ),
            (V, "_require(use.open_trades < limits.max_open_positions)", "_require(use.open_trades <= limits.max_open_positions)"),
        ],
    },
    {
        "id": "M3",
        "plan": "the daily cap on the host clock (the intent's creation stamp)",
        "edits": [
            (E, "Fraction(fast_day_loss(use, self.inputs.now_utc_ns))", "Fraction(fast_day_loss(use, self.intent.created_utc_ns))"),
            (
                V,
                "        now = self.inputs.now_utc_ns\n        _require(now - use.as_of_utc_ns >= 0)",
                "        now = self.intent.created_utc_ns\n        _require(now - use.as_of_utc_ns >= 0 or True)",
            ),
        ],
    },
    {
        "id": "M3b",
        "plan": "the daily cap on the read's own day (never released at midnight)",
        "edits": [
            (E, "Fraction(fast_day_loss(use, self.inputs.now_utc_ns))", "Fraction(fast_day_loss(use, use.as_of_utc_ns))"),
            (V, "        same_day = use.as_of_utc_ns // _NS_PER_DAY == now // _NS_PER_DAY", "        same_day = True"),
        ],
    },
    {
        "id": "M4",
        "plan": "a lower bound treated as exact-and-larger (extrapolated to the band)",
        "edits": [
            (E, "        return fact.value_usd\n", "        return fact.value_usd if fact.exact else fact.value_usd * 50 / fact.coverage_bps\n"),
            (V, "        return _f(fact.value_usd)\n", "        return _f(fact.value_usd) * (1 if fact.exact else Fraction(50, fact.coverage_bps))\n"),
        ],
    },
    {
        "id": "M5",
        "plan": "L_cur accepted above L_hi",
        "edits": [
            (
                E,
                "        current = self.facts.leverage_in_force.get(self.spec.symbol)\n",
                "        current = self.facts.leverage_in_force.get(self.spec.symbol)\n"
                "        if current is not None and best.leverage <= current:\n"
                "            return replace(best, leverage=current)\n",
            ),
        ],
    },
    {
        "id": "M6",
        "plan": "authority_size_factor > 1 accepted",
        "edits": [
            (
                INTENT,
                "    authority_size_factor: ShareText | None = Field(default=None, exclude_if=_absent)",
                "    authority_size_factor: RecordedRatio | None = Field(default=None, exclude_if=_absent)",
            ),
        ],
    },
    {
        "id": "M7",
        "plan": "FAST budget applied to a REDUCE",
        "edits": [
            (
                E,
                "        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)\n",
                "        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)\n"
                "        if intent.fast_budget and (inputs.fast_use is None or policy is None or policy.fast_limits is None or inputs.fast_use.open_trades >= policy.fast_limits.max_open_positions):\n"
                "            codes = (*codes, RiskCode.FAST_DAILY_LOSS)\n",
            ),
        ],
    },
    {
        "id": "M8",
        "plan": "the recorded size factor ignored (registered factor only)",
        "edits": [
            (E, "                else min(authority.size_factor, intent.authority_size_factor)", "                else authority.size_factor"),
            (V, "factors.append(registered if recorded is None else min(registered, _f(recorded)))", "factors.append(registered)"),
        ],
    },
    {
        "id": "M8b",
        "plan": "the recorded size factor raises the registered one (max)",
        "edits": [
            (E, "                else min(authority.size_factor, intent.authority_size_factor)", "                else max(authority.size_factor, intent.authority_size_factor)"),
            (
                V,
                "factors.append(registered if recorded is None else min(registered, _f(recorded)))",
                "factors.append(registered if recorded is None else max(registered, _f(recorded)))",
            ),
        ],
    },
    {
        "id": "M9",
        "plan": "the fast cap reads only the fast key (working limit and ceiling dropped)",
        "edits": [
            (E, "    return min(Fraction(limits.daily_loss_fraction), Fraction(state.working.fast), Fraction(his))", "    return Fraction(limits.daily_loss_fraction)"),
            (V, "        cap = min(_f(limits.daily_loss_fraction), _f(self.state.working.fast), _f(ceiling))", "        cap = _f(limits.daily_loss_fraction)"),
        ],
    },
    {
        "id": "M10",
        "plan": "a lower bound aged as a depth snapshot (partial-depth age ignored)",
        "edits": [
            (
                E,
                "    age = settings.depth_snapshot_max_age_ns if fact.exact else settings.partial_depth_max_age_ns\n",
                "    age = settings.depth_snapshot_max_age_ns\n",
            ),
            (V, "        own = snapshot if fact.exact else partial\n", "        own = snapshot\n"),
            (V, "        age = snapshot_age if fact.exact else partial_age\n", "        age = snapshot_age\n"),
        ],
    },
    {
        "id": "M11",
        "plan": "the budget class not checked against the authority kind",
        "edits": [(INTENT, "            kind is None or BUDGET_CLASS_OF[kind] is not self.budget_class\n", "            False\n")],
    },
    {
        "id": "M12",
        "plan": "a recorded field made an input of the ti_ id",
        "edits": [
            (
                INTENT,
                "    @property\n    def intent_key(self) -> IntentKey:\n        \"\"\"The inputs of the intent id (GLOSSARY 2.13).\"\"\"\n        return IntentKey(\n            strategy_version_id=self.strategy_version_id,\n",
                "    @property\n    def intent_key(self) -> IntentKey:\n        \"\"\"The inputs of the intent id (GLOSSARY 2.13).\"\"\"\n        return IntentKey(\n            strategy_version_id=self.strategy_version_id if self.plan_id is None else self.strategy_version_id[:-1] + ('0' if self.strategy_version_id[-1] != '0' else '1'),\n",
            ),
        ],
    },
    {
        "id": "M13",
        "plan": "an absent recorded field written into the dump (P4 bytes change)",
        "edits": [(INTENT, "    lineage_id: LineageId | None = Field(default=None, exclude_if=_absent)", "    lineage_id: LineageId | None = Field(default=None)")],
    },
    {
        "id": "M14",
        "plan": "the open-trade limit applied to an ADD",
        "edits": [
            (
                E,
                "        if self.intent.action in NEW_TRADE_ACTIONS or limits.max_open_positions == 0:\n            self.require(use.open_trades",
                "        if True:\n            self.require(use.open_trades",
            ),
        ],
    },
    {
        "id": "M15",
        "plan": "unknown fast limits read as no limit (fail open)",
        "edits": [
            (
                E,
                "        if (\n            limits is None\n            or use is None\n            or ceiling is None\n",
                "        if limits is None:\n            return\n        if (\n            use is None\n            or ceiling is None\n",
            ),
            (
                E,
                "            factors.append(_present(policy.fast_limits).risk_fraction_of_normal)",
                "            factors.append(policy.fast_limits.risk_fraction_of_normal if policy.fast_limits else _ONE)",
            ),
            (
                V,
                "        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
                "        if self.policy.fast_limits is None:\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
            ),
            (
                V,
                "        if not _fast_class(self.intent):\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
                "        if not _fast_class(self.intent) or self.policy.fast_limits is None:\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
            ),
            (
                V,
                "            factors.append(_f(_known(self.policy.fast_limits).risk_fraction_of_normal))",
                "            factors.append(_f(self.policy.fast_limits.risk_fraction_of_normal) if self.policy.fast_limits else Fraction(1))",
            ),
        ],
    },
    {
        "id": "M16",
        "plan": "the aggregate FAST budget read looser than the fast limits (no tightening)",
        "edits": [(E, "    if not intent.fast_budget or limits is None:\n        return budget\n", "    return budget\n")],
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(tree: Path, out: Path, name: str, tests: list[str]) -> tuple[int, str, list[str]]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{tree / 'src'};{tree};{SHIM}"
    temp = out / "tmp"
    temp.mkdir(exist_ok=True)
    env["TMP"] = env["TEMP"] = str(temp)
    done = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
         f"--basetemp={out / 'pt' / name}", *tests],
        cwd=tree, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    summary = lines[-1] if lines else done.stderr.strip()[-300:]
    failed = [line for line in lines if line.startswith(("FAILED", "ERROR"))]
    return done.returncode, summary, failed[:4]


def main() -> int:
    worktree, out = Path(sys.argv[1]), Path(sys.argv[2])
    wanted = set(sys.argv[3:])
    tree = out / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    for name in ("src", "tests", "docs"):
        shutil.copytree(worktree / name, tree / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(worktree / "pyproject.toml", tree / "pyproject.toml")
    for mutant in MUTANTS:
        for rel, old, _ in mutant["edits"]:  # type: ignore[misc]
            count = (tree / rel).read_text(encoding="utf-8").count(old)
            if count != 1:
                raise SystemExit(f"{mutant['id']}: anchor found {count} times in {rel}: {old[:90]!r}")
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
                path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            started = time.time()
            row: dict[str, object] = {"id": mutant["id"], "plan": mutant["plan"]}
            try:
                for path in touched:
                    compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except SyntaxError as error:
                row["verdict"] = f"INVALID (syntax: {error.msg})"
                results.append(row)
                print(json.dumps(row), flush=True)
                continue
            code_k, sum_k, fail_k = run(tree, out, f"{mutant['id']}-K", STAGE_K)
            row["K"] = {"rc": code_k, "summary": sum_k, "failed": fail_k}
            code_b = 1
            if code_k == 0:
                code_b, sum_b, fail_b = run(tree, out, f"{mutant['id']}-B", STAGE_B)
                row["B"] = {"rc": code_b, "summary": sum_b, "failed": fail_b}
            if mutant["id"] == "C0":
                row["verdict"] = "CONTROL PASSES" if code_k == 0 and code_b == 0 else "CONTROL FAILED"
            else:
                row["verdict"] = "KILLED" if code_k != 0 or code_b != 0 else "SURVIVED"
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
    name = "results-" + ("-".join(sorted(wanted)) if wanted else "all") + ".json"
    (out / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
