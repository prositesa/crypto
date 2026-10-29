"""P10-2-OP2 mutation driver (L12): every mutant is applied to a SCRATCH COPY of the worktree
(never the worktree itself), the named tests run against the copy, the file is restored from the
pristine bytes and its sha256 checked against the worktree; a mutant is KILLED when the run fails.

usage: python mutate.py <worktree> <scratch_dir> [mutant ids...]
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
OP2 = "tests/unit/risk/test_op2_fast_budget.py"
PROPS = "tests/unit/risk/test_engine_limit_properties.py"
EVAL = "src/trader_domain/risk_evaluate.py"
VERIFY = "src/trader_domain/risk_verify.py"
INTENT = "src/trader_domain/risk_intent.py"

MUTANTS: list[dict[str, object]] = [
    {
        "id": "M0",
        "plan": "CONTROL: no edit; the tests every mutant names must pass on the copy",
        "edits": [],
        "tests": [
            OP2,
            PROPS + "::test_op2_lower_bound_metamorphic_more_true_depth_never_shrinks_an_approval",
            "tests/unit/risk/test_r10_record_golden.py",
        ],
    },
    {
        "id": "M1",
        "plan": "the fast factor skipped (engine and verifier)",
        "edits": [
            (
                EVAL,
                "            factors.append(_present(policy.fast_limits).risk_fraction_of_normal)",
                "            pass",
            ),
            (
                VERIFY,
                "            factors.append(_f(_known(self.policy.fast_limits).risk_fraction_of_normal))",
                "            pass",
            ),
        ],
        "tests": [OP2 + "::test_item3_a_fast_entry_takes_the_fast_share_of_the_normal_risk"],
    },
    {
        "id": "M2",
        "plan": "the count gate off by one (> against >=)",
        "edits": [
            (
                EVAL,
                "self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)",
                "self.require(use.open_trades <= limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)",
            ),
            (
                VERIFY,
                "_require(use.open_trades < limits.max_open_positions)",
                "_require(use.open_trades <= limits.max_open_positions)",
            ),
        ],
        "tests": [OP2 + "::test_item4_a_new_fast_trade_needs_room_under_the_open_trade_limit"],
    },
    {
        "id": "M3",
        "plan": "the daily cap on the host clock (the intent's creation stamp)",
        "edits": [
            (
                EVAL,
                "Fraction(fast_day_loss(use, self.inputs.now_utc_ns))",
                "Fraction(fast_day_loss(use, self.intent.created_utc_ns))",
            ),
            (
                VERIFY,
                "        now = self.inputs.now_utc_ns\n        _require(now - use.as_of_utc_ns >= 0)",
                "        now = self.intent.created_utc_ns\n        _require(now - use.as_of_utc_ns >= 0 or True)",
            ),
        ],
        "tests": [OP2 + "::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock"],
    },
    {
        "id": "M3b",
        "plan": "the daily cap on the read's own day (never released at midnight)",
        "edits": [
            (
                EVAL,
                "Fraction(fast_day_loss(use, self.inputs.now_utc_ns))",
                "Fraction(fast_day_loss(use, use.as_of_utc_ns))",
            ),
            (
                VERIFY,
                "        same_day = use.as_of_utc_ns // _NS_PER_DAY == now // _NS_PER_DAY",
                "        same_day = True",
            ),
        ],
        "tests": [OP2 + "::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock"],
    },
    {
        "id": "M4",
        "plan": "a lower bound treated as exact-and-larger (extrapolated to the band)",
        "edits": [
            (
                EVAL,
                "        return fact.value_usd\n",
                "        return fact.value_usd if fact.exact else fact.value_usd * 50 / fact.coverage_bps\n",
            ),
            (
                VERIFY,
                "        return _f(fact.value_usd)\n",
                "        return _f(fact.value_usd) * (1 if fact.exact else Fraction(50, fact.coverage_bps))\n",
            ),
        ],
        "tests": [
            OP2 + "::test_item5_a_lower_bound_feeds_the_depth_cap_unchanged",
            PROPS + "::test_op2_lower_bound_metamorphic_more_true_depth_never_shrinks_an_approval",
        ],
    },
    {
        "id": "M5",
        "plan": "L_cur accepted above L_hi",
        "edits": [
            (
                EVAL,
                "        current = self.facts.leverage_in_force.get(self.spec.symbol)\n",
                "        current = self.facts.leverage_in_force.get(self.spec.symbol)\n"
                "        if current is not None and best.leverage <= current:\n"
                "            return replace(best, leverage=current)\n",
            ),
        ],
        "tests": [OP2 + "::test_item6_a_leverage_above_l_hi_is_never_kept"],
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
        "tests": [OP2 + "::test_item1_a_malformed_or_disagreeing_recorded_field_is_refused"],
    },
    {
        "id": "M7",
        "plan": "FAST budget applied to a REDUCE",
        "edits": [
            (
                EVAL,
                "        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)\n",
                "        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)\n"
                "        if intent.fast_budget and (inputs.fast_use is None or policy is None or policy.fast_limits is None or inputs.fast_use.open_trades >= policy.fast_limits.max_open_positions):\n"
                "            codes = (*codes, RiskCode.FAST_DAILY_LOSS)\n",
            ),
        ],
        "tests": [
            OP2
            + "::test_item4_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget"
        ],
    },
    {
        "id": "M8",
        "plan": "the recorded size factor ignored (registered factor only)",
        "edits": [
            (
                EVAL,
                "                else min(authority.size_factor, intent.authority_size_factor)",
                "                else authority.size_factor",
            ),
            (
                VERIFY,
                "factors.append(registered if recorded is None else min(registered, _f(recorded)))",
                "factors.append(registered)",
            ),
        ],
        "tests": [OP2 + "::test_item3_the_size_factor_is_the_smaller_of_the_registered_and_the_recorded"],
    },
    {
        "id": "M8b",
        "plan": "the recorded size factor raises the registered one (max)",
        "edits": [
            (
                EVAL,
                "                else min(authority.size_factor, intent.authority_size_factor)",
                "                else max(authority.size_factor, intent.authority_size_factor)",
            ),
            (
                VERIFY,
                "factors.append(registered if recorded is None else min(registered, _f(recorded)))",
                "factors.append(registered if recorded is None else max(registered, _f(recorded)))",
            ),
        ],
        "tests": [OP2 + "::test_item3_the_size_factor_is_the_smaller_of_the_registered_and_the_recorded"],
    },
    {
        "id": "M9",
        "plan": "the fast cap reads only the fast key (working limit and ceiling dropped)",
        "edits": [
            (
                EVAL,
                "    return min(Fraction(limits.daily_loss_fraction), Fraction(state.working.fast), Fraction(his))",
                "    return Fraction(limits.daily_loss_fraction)",
            ),
            (
                VERIFY,
                "        cap = min(_f(limits.daily_loss_fraction), _f(self.state.working.fast), _f(ceiling))",
                "        cap = _f(limits.daily_loss_fraction)",
            ),
        ],
        "tests": [
            OP2
            + "::test_item4_the_fast_cap_is_the_smallest_of_the_key_the_working_limit_and_his_ceiling"
        ],
    },
    {
        "id": "M10",
        "plan": "a lower bound aged as a depth snapshot (partial-depth age ignored)",
        "edits": [
            (
                EVAL,
                "            settings.depth_snapshot_max_age_ns if fact.exact else settings.partial_depth_max_age_ns\n        )\n        return self.fresh(",
                "            settings.depth_snapshot_max_age_ns\n        )\n        return self.fresh(",
            ),
            (
                EVAL,
                "            settings.depth_snapshot_max_age_ns if fact.exact else settings.partial_depth_max_age_ns\n        )\n        _require(",
                "            settings.depth_snapshot_max_age_ns\n        )\n        _require(",
            ),
            (
                VERIFY,
                "        own = gates.depth_snapshot_max_age_ns if fact.exact else gates.partial_depth_max_age_ns",
                "        own = gates.depth_snapshot_max_age_ns",
            ),
        ],
        "tests": [OP2 + "::test_item5_a_depth_fact_counts_while_fresh_by_its_own_age"],
    },
    {
        "id": "M11",
        "plan": "the budget class not checked against the authority kind",
        "edits": [
            (
                INTENT,
                "            kind is None or BUDGET_CLASS_OF[kind] is not self.budget_class\n",
                "            False\n",
            ),
        ],
        "tests": [OP2 + "::test_item1_core_derives_the_budget_class_from_the_authority_kind"],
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
        "tests": [OP2 + "::test_item1_the_recorded_fields_are_not_inputs_of_the_intent_id"],
    },
    {
        "id": "M13",
        "plan": "an absent recorded field written into the dump (P4 bytes change)",
        "edits": [
            (
                INTENT,
                "    lineage_id: LineageId | None = Field(default=None, exclude_if=_absent)",
                "    lineage_id: LineageId | None = Field(default=None)",
            ),
        ],
        "tests": [
            OP2 + "::test_item1_an_intent_without_the_block_dumps_exactly_its_phase_4_members",
            "tests/unit/risk/test_r10_record_golden.py",
        ],
    },
    {
        "id": "M14",
        "plan": "the open-trade limit applied to an ADD",
        "edits": [
            (
                EVAL,
                "        if self.intent.action in NEW_TRADE_ACTIONS:\n            self.require(use.open_trades",
                "        if True:\n            self.require(use.open_trades",
            ),
        ],
        "tests": [OP2 + "::test_item4_only_a_new_trade_is_counted"],
    },
    {
        "id": "M15",
        "plan": "unknown fast limits read as no limit (fail open)",
        "edits": [
            (
                EVAL,
                "        if (\n            limits is None\n            or use is None\n            or ceiling is None\n",
                "        if limits is None:\n            return\n        if (\n            use is None\n            or ceiling is None\n",
            ),
            (
                EVAL,
                "            factors.append(_present(policy.fast_limits).risk_fraction_of_normal)",
                "            factors.append(policy.fast_limits.risk_fraction_of_normal if policy.fast_limits else _ONE)",
            ),
            (
                VERIFY,
                "        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
                "        if self.policy.fast_limits is None:\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        _require(self._fresh(",
            ),
            (
                VERIFY,
                "        if not self.intent.fast_budget:\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
                "        if not self.intent.fast_budget or self.policy.fast_limits is None:\n            return\n        limits, use = _known(self.policy.fast_limits), _known(self.inputs.fast_use)\n        ceiling",
            ),
            (
                VERIFY,
                "            factors.append(_f(_known(self.policy.fast_limits).risk_fraction_of_normal))",
                "            factors.append(_f(self.policy.fast_limits.risk_fraction_of_normal) if self.policy.fast_limits else Fraction(1))",
            ),
        ],
        "tests": [OP2 + "::test_item4_unknown_fast_limits_or_ceiling_refuse_a_fast_entry"],
    },
    {
        "id": "M16",
        "plan": "the aggregate FAST budget read looser than the fast limits (no tightening)",
        "edits": [
            (
                EVAL,
                "    if not intent.fast_budget or limits is None:\n        return budget\n",
                "    return budget\n",
            ),
        ],
        "tests": [OP2 + "::test_item4_the_aggregate_fast_budget_is_never_looser_than_the_fast_limits"],
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    worktree, scratch = Path(sys.argv[1]), Path(sys.argv[2])
    wanted = set(sys.argv[3:])
    tree = scratch / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    for name in ("src", "tests", "docs"):
        shutil.copytree(
            worktree / name, tree / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    shutil.copy2(worktree / "pyproject.toml", tree / "pyproject.toml")
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{tree / 'src'};{tree};{SHIM}"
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
                    raise SystemExit(f"{mutant['id']}: anchor not found once in {rel}: {old[:70]!r}")
                path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            started = time.time()
            run = subprocess.run(
                [
                    PY,
                    "-m",
                    "pytest",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    f"--basetemp={scratch / 'pt' / str(mutant['id'])}",
                    *mutant["tests"],  # type: ignore[misc]
                ],
                cwd=tree,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            lines = run.stdout.strip().splitlines()
            killed = run.returncode != 0
            results.append(
                {
                    "id": mutant["id"],
                    "plan": mutant["plan"],
                    "verdict": "KILLED" if killed else "SURVIVED",
                    "returncode": run.returncode,
                    "summary": lines[-1] if lines else run.stderr.strip()[-300:],
                    "killed_by": [line for line in lines if line.startswith("FAILED")][:4],
                    "seconds": round(time.time() - started, 1),
                }
            )
            print(json.dumps(results[-1]), flush=True)
        finally:
            for path, (data, digest) in touched.items():
                path.write_bytes(data)
                if sha(path) != digest:
                    raise SystemExit(f"restore failed for {path}")
                if sha(worktree / path.relative_to(tree)) != digest:
                    raise SystemExit(f"scratch copy differs from the worktree for {path}")
    (scratch / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    control = [item for item in results if item["id"] == "M0"]
    mutants = [item for item in results if item["id"] != "M0"]
    ok = all(item["verdict"] == "SURVIVED" for item in control)
    return 0 if ok and all(item["verdict"] == "KILLED" for item in mutants) else 1


if __name__ == "__main__":
    raise SystemExit(main())
