"""Reviewer's own LE1/LE2 mutants (adversarial test-strength review of a06a5a563).

Each entry: (id, category, title, relative file, [(old, new), ...]). Every old text must occur
exactly once in the pristine file.
"""

S = "src/trader_domain/"
A = S + "learn_adapt.py"
R = S + "learn_records.py"
T = S + "learn_stats.py"
Q = S + "learn_seq.py"
V = S + "learn_view.py"

OWN: list[tuple[str, str, str, str, list[tuple[str, str]]]] = [
    # ---------------- learn_adapt: refusals ----------------
    ("A01", "refusal", "human-restore exception granted to any proposer kind", A, [(
        'p.proposer.kind == "HUMAN"',
        'p.proposer.kind in ("HUMAN", "CODE", "AI")',
    )]),
    ("A02", "refusal", "human-restore exception granted to any change kind", A, [(
        "and p.kind in (ChangeKind.UNDO, ChangeKind.RESTORE)",
        "and True",
    )]),
    ("A03", "ordering", "effect before the manifest's own time accepted", A, [(
        "p.effect_ns < current.created_utc_ns",
        "False",
    )]),
    ("A04", "ordering", "cooldown ending before the effect accepted", A, [(
        "or p.cooldown_until_ns < p.effect_ns",
        "or False",
    )]),
    ("A05", "ordering", "probation ending before the effect accepted", A, [(
        "or p.probation_until_ns < p.effect_ns",
        "or False",
    )]),
    ("A06", "boundary", "regime recovery may jump two levels (0 -> 1)", A, [(
        "if Fraction(payload.new) - Fraction(payload.old) > Fraction(1, 2):",
        "if Fraction(payload.new) - Fraction(payload.old) > Fraction(1):",
    )]),
    ("A07", "boundary", "symbol throttle expiring AT the effect time accepted", A, [(
        "if payload.until_ns <= p.effect_ns or",
        "if payload.until_ns < p.effect_ns or",
    )]),
    ("A08", "boundary", "symbol throttle of exactly 14 days refused", A, [(
        "payload.until_ns - p.effect_ns > SYMBOL_MAX_NS",
        "payload.until_ns - p.effect_ns >= SYMBOL_MAX_NS",
    )]),
    ("A09", "boundary", "same-expiry symbol tighten treated as shortened", A, [(
        "and payload.until_ns < found.until_ns",
        "and payload.until_ns <= found.until_ns",
    )]),
    ("A10", "boundary", "predicted frequency of exactly +50 percent refused", A, [(
        "and Fraction(after) > Fraction(before) * Fraction(3, 2)",
        "and Fraction(after) >= Fraction(before) * Fraction(3, 2)",
    )]),
    ("A11", "boundary", "step of exactly 20 percent relative refused", A, [(
        "delta > abs(Fraction(payload.old)) / 5",
        "delta >= abs(Fraction(payload.old)) / 5",
    )]),
    ("A12", "untrusted", "stale parameter old value accepted", A, [(
        "or current.value != payload.old",
        "or False",
    )]),
    ("A13", "refusal", "new rule version id equal to the old accepted", A, [(
        "or payload.new_rule_version_id == payload.rule_version_id",
        "or False",
    )]),
    ("A14", "refusal", "new version label equal to the old accepted", A, [(
        "or payload.new_version_label == version.version_label",
        "or False",
    )]),
    ("A15", "refusal", "a parameter step does not put the lineage on half-size probation", A, [(
        "if x.cell.lineage_id == lineage and x.state in (RuleState.ACTIVE, RuleState.PROBATION)",
        "if False",
    )]),
    ("A16", "untrusted", "champion version of another lineage accepted", A, [(
        "if version is None or version.lineage_id != payload.lineage_id:",
        "if version is None:",
    )]),
    ("A17", "untrusted", "multiplier query with a family other than the cell's accepted", A, [(
        "if query.cell.family is not query.family:",
        "if False:",
    )]),
    ("A18", "direction", "lowering a raise-TIGHTEN parameter classified TIGHTEN (not LOOSEN)", A, [(
        "            Direction.LOOSEN\n"
        "            if spec.direction_when_raised is Direction.TIGHTEN\n"
        "            else Direction.TIGHTEN",
        "            Direction.TIGHTEN",
    )]),
    ("A19", "direction", "lowering a NEUTRAL parameter classified TIGHTEN", A, [(
        "elif p.new > p.old or spec.direction_when_raised is Direction.NEUTRAL:",
        "elif p.new > p.old:",
    )]),
    ("A20", "refusal", "ParamSpec with MIXED direction accepted", A, [(
        "if self.direction_when_raised is Direction.MIXED:",
        "if False:",
    )]),
    ("A21", "refusal", "ParamSpec default off its grid accepted", A, [(
        "if self.lo > self.hi or not self.contains(self.default):",
        "if self.lo > self.hi:",
    )]),
    ("A22", "direction", "PROBATION entry from non-ACTIVE no longer forced LOOSEN", A, [(
        "if checked.new_state is RuleState.PROBATION and checked.old_state is not RuleState.ACTIVE:",
        "if False:",
    )]),
    ("A23", "direction", "same-factor demotion (PROBATION->THROTTLED, OFF->RETIRED) not TIGHTEN", A, [(
        "and checked.new <= checked.old",
        "and checked.new < checked.old",
    )]),
    ("A24", "refusal", "retired lineage resurrected by a state change", A, [(
        "if found.state is RuleState.RETIRED and payload.new_state is not RuleState.RETIRED:",
        "if False:",
    )]),
    ("A25", "ordering", "unsorted symbol throttles accepted in a manifest", A, [(
        "!= tuple(sorted(x.symbol for x in self.symbol_throttles))",
        "!= tuple(x.symbol for x in self.symbol_throttles)",
    )]),
    ("A26", "ordering", "symbol update stops sorting the throttle map", A, [(
        "return tuple(sorted((*others, changed), key=lambda x: x.symbol))",
        "return (*others, changed)",
    )]),
    ("A27", "untrusted", "duplicate manifest bindings accepted", A, [(
        "            if len(set(key)) != len(key):\n",
        "            if False:\n",
    )]),
    ("A28", "untrusted", "a manifest that names itself as parent accepted", A, [(
        "            or self.parent_ads_id == self.adapt_set_id\n",
        "",
    )]),
    ("A29", "idempotence", "duplicate change ids in a manifest accepted", A, [(
        "len(set(self.change_ids)) != len(self.change_ids)",
        "False",
    )]),
    ("A30", "idempotence", "re-applied change identity not refused (expected equivalent)", A, [(
        "if change_id in current.change_ids:",
        "if False:",
    )]),
    ("A31", "untrusted", "evidence window end before start accepted", A, [(
        "if self.window_end_ns < self.window_start_ns:",
        "if False:",
    )]),
    ("A32", "untrusted", "AI proposal without provider/model/CLI/episode accepted", A, [(
        'if self.kind == "AI" and any(x is None for x in ai):',
        "if False:",
    )]),
    ("A33", "untrusted", "stale cell factor old value accepted", A, [(
        '        or (found.m_state if payload.field == "STATE" else found.m_regime) != payload.old\n',
        "",
    )]),
    ("A34", "untrusted", "stale execution factor old value accepted", A, [(
        "if found is None or found.m != payload.old:",
        "if found is None:",
    )]),
    ("A35", "untrusted", "stale reference slot old value accepted", A, [(
        "if getattr(current, slot) != payload.old:",
        "if False:",
    )]),
    ("A36", "untrusted", "champion change from a non-incumbent old version accepted", A, [(
        "if incumbent is None or incumbent.rule_version_id != old:",
        "if incumbent is None:",
    )]),
    ("A37", "untrusted", "only-STATE-carries-states check removed from CellChange", A, [(
        '        if (self.field == "STATE") != (self.new_state is not None) or (self.field == "STATE") != (\n'
        "            self.old_state is not None\n"
        "        ):\n",
        "        if False:\n",
    )]),
    ("A38", "untrusted", "challenger versions unsorted or repeated accepted", A, [(
        "if self.rule_version_ids != tuple(sorted(set(self.rule_version_ids))):",
        "if False:",
    )]),
    ("V01", "untrusted", "ManifestView accepts a non-native book", V, [(
        "if type(self.book) is not RiskBook:",
        "if False:",
    )]),
    # ---------------- learn_records ----------------
    ("R01", "boundary", "SLIPPAGE fires at exactly the allowed excess", R, [(
        "            > Fraction(f.model_slippage_r) * (1 + Fraction(p.slip_excess_fraction))",
        "            >= Fraction(f.model_slippage_r) * (1 + Fraction(p.slip_excess_fraction))",
    )]),
    ("R02", "boundary", "STOP_TOO_TIGHT fires at exactly stop_min_atr", R, [(
        "f.stop_distance_atr < p.stop_min_atr",
        "f.stop_distance_atr <= p.stop_min_atr",
    )]),
    ("R03", "boundary", "OVERTRADING fires at exactly the allowed excess", R, [(
        "            > Fraction(f.baseline_trade_count) * (1 + Fraction(p.overtrading_excess_fraction))",
        "            >= Fraction(f.baseline_trade_count) * (1 + Fraction(p.overtrading_excess_fraction))",
    )]),
    ("R04", "boundary", "LATE_ENTRY fires at exactly the allowed extension", R, [(
        "else f.late_entry_extension_r > p.late_entry_extension_r",
        "else f.late_entry_extension_r >= p.late_entry_extension_r",
    )]),
    ("R05", "boundary", "STOP_TOO_WIDE fires at exactly stop_max_atr", R, [(
        "f.stop_distance_atr > p.stop_max_atr",
        "f.stop_distance_atr >= p.stop_max_atr",
    )]),
    ("R06", "refusal", "quality-flagged example may stay in learning", R, [(
        "            or bool(self.outcome.quality_flags)\n",
        "",
    )]),
    ("R07", "refusal", "FAIL/UNKNOWN dq verdict example may stay in learning", R, [(
        "or (self.context.dq_verdict not in (VerdictStatus.PASS, VerdictStatus.WARN))",
        "or False",
    )]),
    ("R08", "refusal", "missing fee facts example may stay in learning", R, [(
        "            or data.fees is None\n",
        "",
    )]),
    ("R09", "refusal", "missing observed ledger example may stay in learning", R, [(
        "            or data.observed_net_pnl is None\n",
        "",
    )]),
    ("R10", "refusal", "automated example with both or neither plan ids accepted", R, [(
        "if self.origin is not TrainingOrigin.MANUAL and (self.plan_id is None)",
        "if False and (self.plan_id is None)",
    )]),
    ("R11", "refusal", "multiplier chain without m_learn accepted", R, [(
        ' or "m_learn" not in names',
        "",
    )]),
    ("R12", "refusal", "brain probability vector not summing to 100 accepted", R, [(
        "!= PERCENT_TOTAL:",
        "!= PERCENT_TOTAL and False:",
    )]),
    ("R13", "refusal", "a brain role repeated in one example accepted", R, [(
        "if len(set(roles)) != len(roles):",
        "if False:",
    )]),
    ("R14", "untrusted", "frozen plan entry/stop not bound to the shortfall input", R, [(
        "            self.plan.planned_entry != data.planned_entry\n"
        "            or self.plan.planned_stop != data.planned_stop\n",
        "            False\n",
    )]),
    ("R15", "untrusted", "recorded shortfall not bound to its execution inputs", R, [(
        "if self.outcome.shortfall != shortfall(data):",
        "if False:",
    )]),
    ("R16", "untrusted", "instrument margin model / side not bound to the execution", R, [(
        "            margin_model_of(identity.key.segment) is not data.margin_model\n"
        "            or identity.side is not data.side\n",
        "            False\n",
    )]),
    ("R17", "refusal", "long with stop above entry accepted", R, [(
        "if self.side is PositionDirection.LONG and self.planned_stop >= self.planned_entry:",
        "if False:",
    )]),
    ("R18", "refusal", "linear contract multiplier other than one accepted", R, [(
        "if self.margin_model not in (MarginModel.BINANCE_COINM, MarginModel.OKX_SWAP) and (",
        "if False and (",
    )]),
    ("R19", "untrusted", "non-normalized ExactRatio accepted", R, [(
        "if (fraction.numerator, fraction.denominator) != (self.numerator, self.denominator):",
        "if False:",
    )]),
    ("R20", "untrusted", "Shortfall with economic net not equal to its terms accepted", R, [(
        "if self.economic_net_r is None or self.economic_net_r.fraction() != exact:",
        "if self.economic_net_r is None:",
    )]),
    ("R21", "untrusted", "Shortfall settlement difference not checked", R, [(
        "        elif self.settlement_difference_r is None or self.settlement_difference_r.fraction() != (\n"
        "            self.observed_net_r.fraction() - self.economic_net_r.fraction()\n"
        "        ):\n",
        "        elif self.settlement_difference_r is None:\n",
    )]),
    ("R22", "untrusted", "expected regime UNKNOWN scored as WRONG_REGIME", R, [(
        "if f.expected_regime in (None, RegimeGroup.UNKNOWN)",
        "if f.expected_regime is None",
    )]),
    ("R23", "untrusted", "observed regime UNKNOWN scored as WRONG_REGIME", R, [(
        "        or f.observed_regime is RegimeGroup.UNKNOWN\n",
        "",
    )]),
    ("R24", "refusal", "autopsy policy with stop_min > stop_max accepted", R, [(
        "if self.stop_min_atr > self.stop_max_atr:",
        "if False:",
    )]),
    ("R25", "refusal", "short with stop below entry accepted", R, [(
        "if self.side is PositionDirection.SHORT and self.planned_stop <= self.planned_entry:",
        "if False:",
    )]),
    # ---------------- learn_stats ----------------
    ("S01", "boundary", "design effect floor at 1 removed", T, [(
        "return quantize(max(D(1), g / (g - 1) * (n - 1) / n * numerator / denominator))",
        "return quantize(g / (g - 1) * (n - 1) / n * numerator / denominator)",
    )]),
    ("S02", "boundary", "HAC factor floor at 1 removed", T, [(
        "return quantize(max(D(1), estimate / gamma0))",
        "return quantize(estimate / gamma0)",
    )]),
    ("S03", "boundary", "DL n0 lower clamp removed", T, [(
        "min(maximum, max(minimum, within_variance / tau))",
        "min(maximum, within_variance / tau)",
    )]),
    ("S04", "boundary", "DL n0 upper clamp removed for tau > 0", T, [(
        "min(maximum, max(minimum, within_variance / tau))",
        "max(minimum, within_variance / tau)",
    )]),
    ("S05", "untrusted", "DL non-positive cell variance no longer falls back", T, [(
        " or any(value <= 0 for value in variance)",
        "",
    )]),
    ("S06", "boundary", "window eviction includes the exact window edge", T, [(
        "while self.queue and self.queue[0].at_ns < now_ns - self.window_ns:",
        "while self.queue and self.queue[0].at_ns <= now_ns - self.window_ns:",
    )]),
    ("S07", "boundary", "capacity check ignores an oldest item exactly at the window edge", T, [(
        "self.queue[0].at_ns >= now_ns - self.window_ns",
        "self.queue[0].at_ns > now_ns - self.window_ns",
    )]),
    ("S08", "ordering", "exchange time regression in advance() accepted", T, [(
        "if self.now_ns is not None and now_ns < self.now_ns:",
        "if False:",
    )]),
    ("S09", "untrusted", "negative Kish weights accepted", T, [(
        "if any(value < 0 for value in values):",
        "if False:",
    )]),
    ("S10", "untrusted", "normal_cdf tails swapped (untested public function)", T, [(
        "return quantize(tail if z < 0 else 1 - tail)",
        "return quantize(1 - tail if z < 0 else tail)",
    )]),
    ("S11", "untrusted", "Wilson successes > total accepted", T, [(
        "if successes > total or z <= 0:",
        "if z <= 0:",
    )]),
    ("S12", "ordering", "long window starts decaying (all-history window)", T, [(
        "factor=D(1) if window.window_ns is None else factor,",
        "factor=factor,",
    )]),
    # ---------------- learn_seq ----------------
    ("Q01", "boundary", "CUSUM alarms at score == h", Q, [(
        "return quantize(self.score) > quantize(self.h)",
        "return quantize(self.score) >= quantize(self.h)",
    )]),
    ("Q02", "untrusted", "CUSUM clipped-increment state bound removed", Q, [(
        "if self.score > maximum_score:",
        "if False:",
    )]),
    ("Q03", "untrusted", "EB log-e equation check removed (nonzero observations)", Q, [(
        "if abs(self.log_e - expected) > tolerance:",
        "if False:",
    )]),
    ("Q04", "boundary", "CUSUM sigma_ref floor 0.5R removed at registration", Q, [(
        "sigma = max(_HALF, sigma_ref)",
        "sigma = sigma_ref",
    )]),
    ("Q05", "refusal", "infeasible ARL0 target accepted by h_for_arl0", Q, [(
        "if k <= 0 or target <= siegmund_arl(-k, D(0)):",
        "if k <= 0:",
    )]),
    ("Q06", "boundary", "e-LOND threshold rounded down (overspends alpha)", Q, [(
        "return exact_threshold.quantize(OUTPUT_QUANTUM, rounding=ROUND_CEILING)",
        "return exact_threshold.quantize(OUTPUT_QUANTUM, rounding=ROUND_FLOOR)",
    )]),
    ("Q07", "untrusted", "EB bounded-sum state checks removed", Q, [(
        "                    self.residual_square_sum > self.observations + tolerance\n"
        "                    or not 0 < self.weight_sum <= D(self.observations) * self.lambda_cap + tolerance\n"
        "                    or not 0 <= self.weighted_x <= self.weight_sum + tolerance\n"
        "                    or not 0 < self.last_lambda <= self.lambda_cap\n",
        "                    False\n",
    )]),
    ("Q08", "untrusted", "upper CUSUM uses mu_ref instead of mu_bad as reference", Q, [(
        "mu_bad if upper else mu_ref, sigma, k, h, upper,",
        "mu_ref, sigma, k, h, upper,",
    )]),
    ("Q09", "untrusted", "mixture n_needed with sd 0 no longer unknown", Q, [(
        "if mu <= 0 or sd == 0:",
        "if mu <= 0:",
    )]),
    ("Q10", "boundary", "EB crossed uses strict inequality (expected near-equivalent)", Q, [(
        "return quantize(self.log_e) >= quantize(_ln_inverse(level, 1))",
        "return quantize(self.log_e) > quantize(_ln_inverse(level, 1))",
    )]),
    ("Q11", "boundary", "increment clip band floored at h = 15 (only the THROTTLE h is tested)", Q, [(
        "band = self.sigma_ref * self.h * CUSUM_CLIP_RATIO",
        "band = self.sigma_ref * max(self.h, D(15)) * CUSUM_CLIP_RATIO",
    )]),
    ("S13", "ordering", "batch build sorts by time only, not by (time, source)", T, [(
        "for item in sorted(observations, key=lambda item: (item.at_ns, item.sample_ref)):",
        "for item in sorted(observations, key=lambda item: item.at_ns):",
    )]),
]
