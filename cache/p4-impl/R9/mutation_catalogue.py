"""Build concrete, hash-pinned R9 mutants from a frozen test snapshot, never from live edits."""

from __future__ import annotations

import ast
import hashlib
import io
import json
from pathlib import Path
import tokenize


FILES = (
    "src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_ceilings.py",
    "src/trader_domain/risk_verify.py", "src/trader_domain/risk_book.py",
    "src/trader_domain/risk_money.py", "src/trader_domain/risk_sizing.py",
    "src/trader_domain/risk_verdict.py",
)
ENGINE, FENCES, VERIFY, BOOK, MONEY, SIZING, VERDICT = FILES
ENGINE_TESTS = [
    "tests/unit/risk/test_engine_rules.py",
    "tests/unit/risk/test_families.py", "tests/unit/risk/test_verify_independence.py",
    "tests/unit/risk/test_engine_book_caps.py", "tests/unit/risk/test_engine_budget_caps.py",
    "tests/unit/risk/test_engine_execution_caps.py",
    "tests/unit/risk/test_engine_budget_controls.py", "tests/unit/risk/test_engine_boundaries.py",
    "tests/unit/risk/test_engine_mutation_guards.py", "tests/unit/risk/test_engine_final_controls.py",
]
FENCE_TESTS = ["tests/unit/risk/test_ceilings.py"]
RULES = "tests/unit/risk/test_engine_rules.py"
FAMILY = "tests/unit/risk/test_families.py"
INDEPENDENT = "tests/unit/risk/test_verify_independence.py"
BOOK_CAPS = "tests/unit/risk/test_engine_book_caps.py"
BUDGET_CAPS = "tests/unit/risk/test_engine_budget_caps.py"
EXECUTION_CAPS = "tests/unit/risk/test_engine_execution_caps.py"
BUDGET_CONTROLS = "tests/unit/risk/test_engine_budget_controls.py"
BOUNDARIES = "tests/unit/risk/test_engine_boundaries.py"
GUARD_CONTROLS = "tests/unit/risk/test_engine_mutation_guards.py"
FINAL_CONTROLS = "tests/unit/risk/test_engine_final_controls.py"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(snapshot: Path) -> dict:
    sources = {name: (snapshot / name).read_text(encoding="utf-8") for name in FILES}
    original_hashes = {name: sha((snapshot / name).read_bytes()) for name in FILES}
    mutants, gaps = [], []

    def function(path: str, name: str) -> str:
        nodes = [node for node in ast.walk(ast.parse(sources[path]))
                 if isinstance(node, ast.FunctionDef) and node.name == name]
        if len(nodes) != 1:
            raise ValueError(f"Expected one function {path}:{name}; got {len(nodes)}")
        node = nodes[0]
        return "".join(sources[path].splitlines(keepends=True)[node.lineno - 1:node.end_lineno])

    def add(ident: str, description: str, path: str, old: str, new: str,
            tests: list[str] | None = None, requirement: str | None = None,
            scope: str | None = None, coverage_note: str | None = None) -> None:
        if scope is not None:
            block = function(path, scope)
            if block.count(old) != 1:
                gaps.append({"id": ident, "status": "anchor_mismatch", "path": path,
                             "scope": scope, "matches": block.count(old), "description": description})
                return
            old, new = block, block.replace(old, new, 1)
        matches = sources[path].count(old)
        if matches != 1 or old == new:
            gaps.append({"id": ident, "status": "anchor_mismatch", "path": path,
                         "matches": matches, "description": description})
            return
        changed = sources[path].replace(old, new, 1)
        try:
            ast.parse(changed)
        except SyntaxError as error:
            gaps.append({"id": ident, "status": "invalid_edit", "description": description,
                         "error": str(error)})
            return
        hashes = {**original_hashes, path: sha(changed.encode("utf-8"))}
        bundle = sha(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode())
        mutants.append({"id": ident, "requirement": requirement or ident,
            "description": description, "path": path, "old": old, "new": new,
            "old_matches": 1, "base_source_sha256": original_hashes[path],
            "mutant_source_sha256": hashes[path], "mutant_bundle_sha256": bundle,
            "tests": tests or ENGINE_TESTS, "coverage_status": "not_run",
            "coverage_note": coverage_note or
                "A passing baseline is required; a survivor remains a coverage gap until investigated."})

    cap_keys = (
        ("position", "max_position_notional_fraction"),
        ("underlying", "max_underlying_notional_fraction"),
        ("gross", "max_gross_exposure_fraction"), ("net", "max_net_exposure_fraction"),
        ("open-risk", "max_open_risk_fraction"), ("cluster", "max_cluster_risk_fraction"),
        ("position-stress", "max_position_stress_fraction"),
        ("total-stress", "max_stress_loss_fraction"), ("margin", "max_margin_fraction"),
        ("positions", "max_open_positions"),
    )
    for label, key in cap_keys:
        add(f"R9-M01-{label}", f"Drop the {label} cap from the engine intersection", ENGINE,
            "        for cap in caps:\n", "        for cap in caps:\n"
            f"            if cap.key == 'risk.limits.{key}':\n                continue\n", requirement="M01")
    for label, code in (("family", "LIMIT_FAMILY"), ("sector", "LIMIT_SECTOR"),
                        ("pool", "INSUFFICIENT_MARGIN")):
        add(f"R9-M01-{label}", f"Drop every {label} headroom row", ENGINE,
            "        for cap in caps:\n", "        for cap in caps:\n"
            f"            if cap.code is RiskCode.{code}:\n                continue\n", requirement="M01")
    add("R9-M01-cvar", "Drop the CVaR quantity cap", ENGINE,
        "if cvar < quantity:", "if False:", requirement="M01")
    add("R9-M01-exchange-quantity", "Drop LOT/MARKET quantity maxima", ENGINE,
        "if maximum < quantity:", "if False:", requirement="M01")
    add("R9-M01-stage", "Drop controlled-live allocation from E_base", BOOK,
        "return min(value, _down(cap))", "return value", requirement="M01")
    add("R9-M01-volume", "Drop the volume share cap", ENGINE,
        "(volume, RiskCode.VOLUME_TOO_LOW)", "(Fraction(10**80), RiskCode.VOLUME_TOO_LOW)", requirement="M01")
    add("R9-M01-depth", "Drop the visible depth share cap", ENGINE,
        "(depth, RiskCode.DEPTH_TOO_THIN)", "(Fraction(10**80), RiskCode.DEPTH_TOO_THIN)", requirement="M01")
    add("R9-M01-impact", "Drop the measured price-impact cap", ENGINE,
        "if impact > 0:", "if False:", requirement="M01")
    add("R9-M01-collateral", "Drop the separate A9 collateral allowance", ENGINE,
        "if not self.management and collateral * delta > 0:", "if False:", requirement="M01/A9")
    for label, old, new in (
        ("hard-risk", "per_trade_cap=min(limits.max_risk_per_trade_fraction, state.working.risk_per_trade)",
         "per_trade_cap=state.working.risk_per_trade"),
        ("working-risk", "per_trade_cap=min(limits.max_risk_per_trade_fraction, state.working.risk_per_trade)",
         "per_trade_cap=limits.max_risk_per_trade_fraction"),
        ("kelly", "kelly_cap=kelly", "kelly_cap=_ONE"),
        ("reentry-risk", "reentry_cap=None if reentry is None else reentry.risk_fraction", "reentry_cap=None"),
    ):
        add(f"R9-M01-{label}", f"Drop the {label} sizing budget", ENGINE,
            old, new, requirement="M01", scope="_risk_fraction")
    add("R9-M01-reentry-quantity", "Drop the previous-loss quantity ceiling", ENGINE,
        "if self.reentry is not None and self.reentry.quantity < quantity:", "if False:", requirement="M01")
    for label, term in (("daily", "case.daily_usd"), ("drawdown", "case.drawdown_usd"),
                        ("total", "case.total_usd"), ("fast-venue", "case.fast_venue_usd"),
                        ("fast-total", "case.fast_total_usd")):
        add(f"R9-M01-guard-{label}", f"Drop the {label} guard monetary headroom", FENCES,
            f"Fraction({term})", "Fraction(10**80)", FENCE_TESTS, requirement="M01/A8", scope="fence_headroom")
    add("R9-M01-guard-count", "Drop the global guard open-position ceiling", FENCES,
        "and count <= remaining", "and True", FENCE_TESTS, requirement="M01/A8", scope="fence_headroom")
    add("R9-M01-canary-count", "Drop the canary open-position ceiling", FENCES,
        "and (not case.canary_active or count <= canary)", "and True", FENCE_TESTS,
        requirement="M01/A8", scope="fence_headroom")

    # Every applicable inequality below gets its own concrete comparison mutant. Whole-function
    # anchors avoid accidentally changing an identical expression in a different decision step.
    boundary_scopes = {
        ENGINE: {"_state_codes", "_geometry_codes", "_instrument_context", "_guard_inputs",
                 "_add_risk_quantity", "_cost_context", "_caps", "_liquidity_quantity", "_liquidation",
                 "_fences", "_fence_leverage", "search", "_check_minimum", "_management_size",
                 "check_setting_change"},
        FENCES: {"fence_risk", "fence_headroom", "fence_leverage", "fence_gap"},
        BOOK: {"_room", "_net_room", "cap_headroom"},
    }
    op_names = {ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"), ast.Gt: (">", ">="), ast.GtE: (">=", ">")}
    boundary_index = 0
    for path, scopes in boundary_scopes.items():
        source, lines = sources[path], sources[path].splitlines(keepends=True)
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.FunctionDef) or node.name not in scopes:
                continue
            old_block = "".join(lines[node.lineno - 1:node.end_lineno])
            for compare in ast.walk(node):
                if not isinstance(compare, ast.Compare):
                    continue
                expression = ast.get_source_segment(source, compare) or ""
                tokens = [token for token in tokenize.generate_tokens(io.StringIO(expression).readline)
                          if token.type == tokenize.OP and token.string in {"<", "<=", ">", ">="}]
                if len(tokens) != sum(type(op) in op_names for op in compare.ops):
                    continue
                cursor = 0
                for op in compare.ops:
                    if type(op) not in op_names:
                        continue
                    expected, replacement = op_names[type(op)]
                    token, cursor = tokens[cursor], cursor + 1
                    expression_lines = expression.splitlines(keepends=True)
                    begin = sum(map(len, expression_lines[:token.start[0] - 1])) + token.start[1]
                    end = sum(map(len, expression_lines[:token.end[0] - 1])) + token.end[1]
                    if expression[begin:end] != expected or old_block.count(expression) != 1:
                        continue
                    changed_expression = expression[:begin] + replacement + expression[end:]
                    boundary_index += 1
                    add(f"R9-M02-{boundary_index:03}",
                        f"{node.name}: change {expected} to {replacement} at source line {compare.lineno}",
                        path, old_block, old_block.replace(expression, changed_expression, 1),
                        tests=FENCE_TESTS if path == FENCES else None, requirement="M02")

    # The independent call is deleted without changing any other sizing or model validation.
    for scope, label in (("answer", "entry"), ("_protection_answer", "management")):
        block = function(ENGINE, scope)
        tree = ast.parse(sources[ENGINE])
        owner = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == scope)
        call = next(n for n in ast.walk(owner) if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Name) and n.func.id == "_require"
                    and any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name)
                            and x.func.id == "verify_approval" for x in ast.walk(n)))
        old = ast.get_source_segment(sources[ENGINE], call)
        add(f"R9-M03-{label}", f"Remove independent verifier from {label}", ENGINE,
            block, block.replace(old, "_require(True)", 1), requirement="M03")
    add("R9-M04", "Round quantity budgets upward rather than downward", ENGINE,
        "(value / Fraction(quantum)).__floor__()", "(value / Fraction(quantum)).__ceil__()")
    block = function(ENGINE, "_instrument_context")
    owner = next(n for n in ast.walk(ast.parse(sources[ENGINE])) if isinstance(n, ast.FunctionDef) and n.name == "_instrument_context")
    assignment = next(n for n in ast.walk(owner) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Attribute) and t.attr == "step" for t in n.targets))
    assignment_text = ast.get_source_segment(sources[ENGINE], assignment)
    add("R9-M05", "Use decimal precision rather than actual stepSize (non-power-of-ten regression required)",
        ENGINE, block, block.replace(assignment_text,
            "self.step = Decimal(1).scaleb(spec.step.as_tuple().exponent)", 1))
    add("R9-M08", "Use total margin balance, including unrealised gains, for sizing", BOOK,
        "return min(pool.wallet_balance, pool.margin_balance)", "return pool.margin_balance",
        tests=["tests/unit/risk/test_book.py", *ENGINE_TESTS])
    add("R9-M14", "Prefer highest rather than lowest feasible leverage", ENGINE,
        "for leverage in levels:", "for leverage in reversed(levels):")
    add("R9-M15", "Invert liquidation distance buffer comparison", ENGINE,
        "and distance >= requirement", "and distance <= requirement")
    add("R9-M16", "Read last traded price where the mark is authoritative", ENGINE,
        "self.mark = mark.mark_price", "self.mark = _present(market.last_price)")
    gaps.append({"id": "R9-M19", "status": "superseded_by_amendment_8",
        "description": "The original cross-wallet estimate is void: all books now require ISOLATED.",
        "replacement_coverage": "R9-M101 separately attempts the forbidden CROSSED choice."})
    add("R9-M44", "Permit a losing ADD before sizing", ENGINE,
        "and add_on_loss_side(", "and False and add_on_loss_side(", scope="_geometry_codes")
    add("R9-M96-reduce-only", "Produce an entry marked reduce-only", ENGINE,
        "reduce_only=False,", "reduce_only=True,", scope="answer", requirement="M96")
    add("R9-M96-stop", "Omit the protective stop from an executable entry", ENGINE,
        "stop=StopPlan(", "stop=None if True else StopPlan(", scope="answer", requirement="M96")
    add("R9-reduction-market-read", "Read entry market facts on the protective branch", ENGINE,
        "if effect is IntentEffect.RISK_REDUCING:\n", "if effect is IntentEffect.RISK_REDUCING:\n        _ = inputs.markets\n")
    add("R9-first-code-only", "Lose all but the first technical/state/gate reason", ENGINE,
        "return catalogue_order(set(codes))", "return catalogue_order(set(codes))[:1]", scope="_early_codes")
    add("R9-M97", "Skip the complete engine fence", ENGINE,
        function(ENGINE, "_fences"), "    def _fences(self, quantity: Decimal, leverage: int) -> None:\n        return None\n")
    add("R9-M98", "Omit the required ceiling hash from entry provenance", ENGINE,
        "ceiling_set_sha256=self.ceiling.sha256,", "ceiling_set_sha256='',", scope="answer")
    add("R9-M99", "Use B rather than B+1 beyond the stop", FENCES,
        "(1 + Fraction(case.buffer_beyond_stop)) * distance", "Fraction(case.buffer_beyond_stop) * distance", FENCE_TESTS)
    for scope in ("fence_risk", "fence_headroom", "fence_gap"):
        add(f"R9-M100-{scope}", "Ignore the discount on guard monetary figures", FENCES,
            "Fraction(case.fence_margin)", "Fraction(0)", FENCE_TESTS, requirement="M100", scope=scope)
    add("R9-M101", "Choose CROSSED for an approved entry", ENGINE,
        "target_margin_type=MarginType.ISOLATED,", "target_margin_type=MarginType.CROSSED,", scope="answer")
    add("R9-M102", "Treat maintenance as zero in the GR-1 leverage denominator", FENCES,
        "buffered + Fraction(case.m_eff)", "buffered + Fraction(0)", FENCE_TESTS)
    add("R9-M103", "Drop the decreasing numerator of unified G7", FENCES,
        "(1 - buffered) / (buffered + Fraction(case.m_eff))", "1 / (buffered + Fraction(case.m_eff))", FENCE_TESTS)
    add("R9-M104", "Omit next funding from the GR-1 per-trade fence", FENCES,
        "Fraction(loss_usd) + Fraction(case.next_funding_usd)", "Fraction(loss_usd)", FENCE_TESTS)
    add("R9-M105", "Skip the joint margin-plus-fees gap budget", FENCES,
        "allowed=not case.gap_budget_on or exposure <= budget", "allowed=True", FENCE_TESTS)
    add("R9-M106", "Publish virtual gap headroom without subtracting posted and pending margin/fees", FENCES,
        "headroom_gap_usd=_money(total_budget - gap, up=False)", "headroom_gap_usd=_money(total_budget, up=False)", FENCE_TESTS)
    add("R9-M107", "Apply funding side after selecting max(predicted,last)", FENCES,
        "max(Fraction(0), sign * Fraction(case.predicted_rate), sign * Fraction(case.last_rate))",
        "max(Fraction(0), sign * max(Fraction(case.predicted_rate), Fraction(case.last_rate)))", FENCE_TESTS)
    add("R9-A9-collateral-in-cluster", "Count measured collateral in ordinary caps again", ENGINE,
        "if row.kind is ExposureKind.COLLATERAL:", "if False:", scope="_book_context")
    add("R9-A9-sign", "Constrain hedges and exempt additions by reversing the sign test", ENGINE,
        "collateral * delta > 0", "collateral * delta < 0", scope="_caps")
    add("R9-A9-zero-sign", "Apply the collateral cap when measured collateral delta is zero", ENGINE,
        "collateral * delta > 0", "collateral * delta >= 0", scope="_caps")
    add("R9-A9-hedge-delta", "Lose the held inverse hedge delta when removing COLLATERAL rows", ENGINE,
        "row = replace(row, delta=_away(delta * value))", "row = row", scope="_book_context")
    add("R9-ADD-whole-risk", "Budget only new quantity instead of the weighted whole ADD trade", ENGINE,
        "self.risk_quantity = self._add_risk_quantity()", "self.risk_quantity = self.risk_quantity")
    add("R9-G9-positive-X-credit", "Subtract a signed positive X from the post-change loss", ENGINE,
        "old_loss = max(Fraction(0), -Fraction(old.x_pos_usd))", "old_loss = Fraction(old.x_pos_usd)")
    add("R9-Q24-reserve-in-G6", "Charge coin-wallet K in G6 and fast as if it were own trade loss", ENGINE,
        "return _up(risk), _up(gap), frozenset(keys)",
        "return _up(risk + Fraction(self.reserved_collateral)), _up(gap), frozenset(keys)")
    add("R9-management-raw-stop", "Replace the raw management declaration with the rounded attachment", ENGINE,
        "self.stop = stop_toward_entry(self.raw_stop, side=self.side, tick=spec.tick)",
        "self.stop = stop_toward_entry(self.raw_stop, side=self.side, tick=spec.tick)\n        if self.management:\n            self.raw_stop = self.stop", scope="_instrument_context")

    # Deterministic positive controls establish the intended cap before an inequality oracle
    # may refuse arbitrary entries. The expensive full Hypothesis suite remains a gate check;
    # focused survivors need broader review and never become kills by inference.
    for item in mutants:
        ident, path = item["id"], item["path"]
        if ident.startswith("R9-M01-"):
            label = ident.removeprefix("R9-M01-")
            if label in {"underlying", "gross", "open-risk", "cluster", "family", "sector"}:
                item["tests"] = [BOOK_CAPS]
            elif label in {"position-stress", "total-stress", "margin", "cvar"}:
                item["tests"] = [BUDGET_CAPS]
            elif label in {"pool", "positions", "exchange-quantity", "stage", "volume", "depth", "impact"}:
                item["tests"] = [EXECUTION_CAPS]
            elif label in {"position", "net"}:
                item["tests"] = [RULES + "::test_binding_notional_caps_clip_before_independent_verification"]
            elif label == "collateral":
                item["tests"] = [FAMILY]
            elif label in {"hard-risk", "working-risk", "kelly", "reentry-risk", "reentry-quantity"}:
                item["tests"] = [BUDGET_CONTROLS]
            elif label.startswith("guard-") or label == "canary-count":
                item["tests"] = [*FENCE_TESTS, GUARD_CONTROLS]
            else:
                item["tests"] = [RULES, BUDGET_CAPS]
        elif ident.startswith("R9-M02-"):
            index = int(ident.removeprefix("R9-M02-"))
            if index == 51:
                item["tests"] = [BOUNDARIES + "::test_quantity_search_never_revisits_a_candidate_at_one_leverage"]
            elif index in {1, 2, 31}:
                item["tests"] = [BUDGET_CONTROLS]
            elif index == 35:
                item["tests"] = [EXECUTION_CAPS + "::test_fresh_measured_impact_can_only_lower_the_order_size"]
            elif index in {*range(22, 29), *range(46, 50), *range(62, 70)}:
                item["tests"] = [GUARD_CONTROLS, *FENCE_TESTS]
            elif path == BOOK:
                item["tests"] = ["tests/unit/risk/test_book.py", BOOK_CAPS, BOUNDARIES]
            else:
                item["tests"] = [BOUNDARIES, RULES, FAMILY]
        elif ident == "R9-M03-entry":
            item["tests"] = [RULES + "::test_indep01_a_double_sizing_defect_is_caught_before_approval"]
        elif ident == "R9-M03-management":
            item["tests"] = [FINAL_CONTROLS + "::test_management_verifier_catches_an_injected_producer_that_forgets_a_brake"]
        elif ident == "R9-M04":
            item["tests"] = [BOOK_CAPS, EXECUTION_CAPS]
        elif ident == "R9-M05":
            item["tests"] = [EXECUTION_CAPS]
        elif ident == "R9-M08":
            item["tests"] = ["tests/unit/risk/test_book.py"]
        elif ident == "R9-M14":
            item["tests"] = [RULES + "::test_joint_gap_and_leverage_search_picks_the_lowest_feasible_integer", BUDGET_CAPS]
        elif ident == "R9-M44":
            item["tests"] = [FINAL_CONTROLS]
        elif ident in {"R9-M15", "R9-ADD-whole-risk"} or ident.startswith("R9-A9-"):
            item["tests"] = [FAMILY]
        elif ident == "R9-M16":
            item["tests"] = [RULES, EXECUTION_CAPS]
        elif ident == "R9-reduction-market-read":
            item["tests"] = [RULES + "::test_protection_does_not_even_read_entry_fields"]
        elif ident == "R9-first-code-only":
            item["tests"] = [RULES + "::test_all_early_failures_are_reported_in_catalogue_order"]
        elif ident.startswith("R9-M96") or ident in {"R9-M98", "R9-M101"}:
            item["tests"] = [RULES + "::test_small_manual_entry_passes_full_chain_and_independent_verification"]
        elif ident == "R9-M97":
            item["tests"] = [FAMILY, BUDGET_CAPS]
        elif ident in {"R9-management-raw-stop", "R9-G9-positive-X-credit"}:
            item["tests"] = [FAMILY, RULES]
        elif ident == "R9-Q24-reserve-in-G6":
            item["tests"] = [INDEPENDENT + "::test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget"]

    ids = [item["id"] for item in mutants]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate mutant IDs")
    unique, seen, aliases = [], {}, []
    for item in mutants:
        digest = item["mutant_bundle_sha256"]
        if digest in seen:
            aliases.append({"id": item["id"], "same_source_as": seen[digest],
                            "requirement": item["requirement"],
                            "description": item["description"]})
        else:
            seen[digest] = item["id"]
            unique.append(item)
    mutants = unique
    return {"schema": 1, "status": "prepared_not_run", "source_sha256": original_hashes,
        "mutants": mutants, "planning_gaps": gaps, "source_aliases": aliases,
        "required_coverage_notes": [
            "No mutant is accepted as killed until a pinned baseline passes and its own unchanged test set fails with zero errors.",
            "Mutation acceptance remains incomplete while any survivor, target mismatch, missing test, runtime error or infrastructure error remains.",
            "The concrete M03 entry target needs the root's INDEP-01 injected-defect test in the captured test snapshot.",
            "M05 needs a non-power-of-ten quantity step; unchanged decimal-place-only examples cannot establish this requirement.",
            "Every cap-drop and comparison variant needs a meaningful boundary/counterexample, beyond an oracle that permits arbitrary rejections.",
        ]}
