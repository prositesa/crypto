"""Reviewer mutants for P10-1-readings: the behaviours the amendment marks CONFIRMED (as built).

Usage: mutate.py <group> [ids...]   group = trigger | scanner. Each mutant edits one file of the
scratch tree, runs its tests, and restores the file byte-exact (checked by sha256).
"""

import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import runpt  # noqa: E402

TREE = runpt.SCR
PE = "src/trader_domain/plan_eval.py"
PV = "src/trader_domain/plan_vocab.py"
AR = "src/trader_domain/arming.py"
RG = "src/trader_domain/regime_v1.py"
BS = "src/trader_domain/btc_state.py"
SR = "src/trader_domain/scan_rank.py"
SU = "src/trader_domain/surge.py"
SF = "src/trader_domain/scan_features.py"
TRIG = ["tests/unit/trigger"]
DIGEST = "--deselect=tests/unit/trigger/test_plan_vocab.py::test_the_kind_table_is_pinned_append_only"

MUTANTS: list[dict[str, object]] = [
    # ---------------- trigger group: plan_eval ----------------
    dict(id="P01-btc-age-default-2h", g="trigger", why="LR-4 70 s", f=PE,
         old="    btc_state_max_age_ms: int = 70_000\n", new="    btc_state_max_age_ms: int = 7_200_000\n"),
    dict(id="P02-s1s2-pred-age-2h", g="trigger", why="LR-4 S1/S2 predicates at 70 s", f=PE,
         old="        if kind in _BTC_STATE_KINDS:\n            return self.btc_state_max_age_ms\n", new=""),
    dict(id="P03-g6-age-2h", g="trigger", why="LR-4 G6 at 70 s", f=PE,
         old="    token = tape.state(key, now, context.params.btc_state_max_age_ms)",
         new="    token = tape.state(key, now, context.params.state_max_age_ms)"),
    dict(id="P04-no-shock-both", g="trigger", why="LR-4 SHOCK_BOTH", f=PE,
         old="    return SHOCK_BOTH if down_latched and up_latched else state", new="    return state"),
    dict(id="P05-shock-both-up-only", g="trigger", why="LR-4 latches", f=PE,
         old="        SHOCK_BOTH: (True, True),", new="        SHOCK_BOTH: (False, True),"),
    dict(id="P06-g6-unknown-passes", g="trigger", why="LR-4 G6 skips on UNKNOWN", f=PE,
         old="        return SkipCode.G6_BTC_UNKNOWN\n    down, up = latches",
         new="        return None\n    down, up = latches"),
    dict(id="P07-normal-not-a-reading", g="trigger", why="LR-4 closed list", f=PE,
         old='        "NORMAL": (False, False),\n', new=""),
    dict(id="P08-s2-age-2h", g="trigger", why="LR-4 S2 at 70 s", f=PE,
         old="_BTC_STATE_KINDS: Final = frozenset({PredicateKind.BTC_SHOCK, PredicateKind.BTC_CALM})",
         new="_BTC_STATE_KINDS: Final = frozenset({PredicateKind.BTC_SHOCK})"),
    dict(id="P09-reduce-skips-clock", g="trigger", why="R-7 reduce passes clock and G4", f=PE,
         old="    if not entry:\n        return next((code for holds, code in clock_checks if not holds), None)",
         new="    if not entry:\n        return None"),
    dict(id="P10-reduce-waits-data", g="trigger", why="R-7 reduce never waits for data", f=PE,
         old="    if not entry:\n", new="    if False:\n"),
    dict(id="P11-suspend-keeps-edge", g="trigger", why="R-5 edge memory UNKNOWN", f=PE,
         old="held = replace(state, previous=Tri.UNKNOWN, crosses=pass_.memories())",
         new="held = replace(state, crosses=pass_.memories())"),
    dict(id="P12-suspend-uses-arm", g="trigger", why="R-5 ARM value not used", f=PE,
         old="held = replace(state, previous=Tri.UNKNOWN, crosses=pass_.memories())",
         new=("held = replace(state, previous=Tri.UNKNOWN, crosses=pass_.memories(), arm_until_ms="
              "(pass_.now + spec.arm_window_s * MS_PER_S) if arm is Tri.TRUE else state.arm_until_ms)")),
    dict(id="P13-gap-strict", g="trigger", why="R-2 gap at E of side forgets", f=PE,
         old="stream.last_gap_ms is not None and stream.last_gap_ms >= found[0]",
         new="stream.last_gap_ms is not None and stream.last_gap_ms > found[0]"),
    dict(id="P14-late-obs-counts", g="trigger", why="R-2 late observation", f=PE,
         old="            if seen_ms > self.now or side == 0:", new="            if side == 0:"),
    dict(id="P15-two-gaps-lose-side", g="trigger", why="R-2 two gaps keep first side", f=PE,
         old="            before = memory.side_before_gap if memory.after_gap else memory.side",
         new="            before = memory.side"),
    dict(id="P16-mean-baseline", g="trigger", why="LR-1 median", f=PE,
         old="        median = (baseline[_MEDIAN_PAIR[0]] + baseline[_MEDIAN_PAIR[1]]) / 2",
         new="        median = sum(baseline, Fraction(0)) / len(baseline)"),
    dict(id="P17-baseline-shift-older", g="trigger", why="LR-1 60 bars immediately before", f=PE,
         old="bars[-count - BASELINE_BARS : -count]", new="bars[-count - BASELINE_BARS - 1 : -count - 1]"),
    dict(id="P18-upper-median", g="trigger", why="LR-1 even median", f=PE,
         old="_MEDIAN_PAIR: Final = (BASELINE_BARS // 2 - 1, BASELINE_BARS // 2)",
         new="_MEDIAN_PAIR: Final = (BASELINE_BARS // 2, BASELINE_BARS // 2)"),
    dict(id="P19-retention-no-margin", g="trigger", why="LR-7 item 8 4 h + 1 h", f=PE,
         old="RETENTION_MS: Final = 18_000_000", new="RETENTION_MS: Final = 14_400_000"),
    dict(id="P20-c5-end-inclusive", g="trigger", why="LR-7 item 1 calendar end exclusive", f=PE,
         old="window.start_ms <= self.now < window.end_ms", new="window.start_ms <= self.now <= window.end_ms"),
    dict(id="P21-unit-mismatch-compared", g="trigger", why="LR-7 item 4 other mismatches UNKNOWN", f=PE,
         old="        if found is None or found.unit is not pred.unit:", new="        if found is None:"),
    dict(id="P22-baseline-59-bars", g="trigger", why="LR-1 60 bars", f=PE,
         old="        if len(bars) < count + BASELINE_BARS:", new="        if len(bars) < count + BASELINE_BARS - 1:"),
    # ---------------- trigger group: plan_vocab ----------------
    dict(id="V01-rule-authority-plan", g="trigger", why="LR-7 item 7", f=PV,
         old="        PlanOrigin.RULE: AuthorityKind.ARMING,", new="        PlanOrigin.RULE: AuthorityKind.PLAN,"),
    dict(id="V02-lab-accepted", g="trigger", why="LR-7 item 7 LAB refused", f=PV,
         old="            plan.authority is _AUTHORITY_OF_ORIGIN[plan.origin],",
         new="            plan.authority in {_AUTHORITY_OF_ORIGIN[plan.origin], AuthorityKind.LAB_ASSUMED_ARMED},"),
    dict(id="V03-s9-everywhere", g="trigger", why="LR-7 item 2 S9 gate only", f=PV, extra=[DIGEST],
         old=("            blocks=frozenset({Block.INVALIDATION}),\n            not_blocks=_EVERY_BLOCK,\n"
              "        ),\n        PredicateKind.BREADTH"),
         new="            not_blocks=_EVERY_BLOCK,\n        ),\n        PredicateKind.BREADTH"),
    dict(id="V04-s11-in-trigger", g="trigger", why="LR-7 item 2 S11 ARM/INVALIDATION", f=PV, extra=[DIGEST],
         old="            blocks=frozenset({Block.ARM, Block.INVALIDATION}),\n            low=_ZERO,",
         new="            low=_ZERO,"),
    dict(id="V05-s1-ref-optional", g="trigger", why="LR-7 item 3 S1 needs a ref", f=PV, extra=[DIGEST],
         old=("            scope=KindScope.MARKET,\n            ref=_REQ,\n            not_blocks=_EVERY_BLOCK,\n"
              "            refs=frozenset(B2_SHOCK_REFS),"),
         new=("            scope=KindScope.MARKET,\n            ref=_OPT,\n            not_blocks=_EVERY_BLOCK,\n"
              "            refs=frozenset(B2_SHOCK_REFS),")),
    dict(id="V06-c5-not-refused", g="trigger", why="LR-7 item 1 C5 IS 0 accepted", f=PV, extra=[DIGEST],
         old="            scope=KindScope.CLOCK,\n            not_blocks=_EVERY_BLOCK,\n        ),\n        PredicateKind.SESSION_STATE",
         new="            scope=KindScope.CLOCK,\n        ),\n        PredicateKind.SESSION_STATE"),
    dict(id="V07-c6-pinned-early", g="trigger", why="LR-2 C6 refused until pinned", f=PV, extra=[DIGEST],
         old='PredicateKind.SESSION_STATE: KindRule("C6", _C, _DATA, _IS_OPS, _STATE_UNIT, ref=_REQ),',
         new='PredicateKind.SESSION_STATE: KindRule("C6", _C, _DATA, _IS_OPS, _STATE_UNIT, ref=_REQ, refs=frozenset({"REGULAR", "UNKNOWN"})),'),
    dict(id="V08-s8-pinned-early", g="trigger", why="LR-2 S8 stays refused", f=PV, extra=[DIGEST],
         old='            "S8", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT, ref=_REQ\n',
         new='            "S8", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT, ref=_REQ, refs=frozenset(REGIME_REFS)\n'),
    # ---------------- trigger group: arming ----------------
    dict(id="A01-disarmed-lapses", g="trigger", why="LR-7 item 6 DISARMED never lapses", f=AR,
         old=("        if entry.state is ArmState.DISARMED:\n            return NotCovered(CoverageMiss.DISARMED)\n"
              "        valid_ms = min(entry.valid_minutes * MS_PER_MIN, params.max_valid_ms)\n"
              "        until = sheet.decided_at_exch_ms + valid_ms\n        if now_exch_ms >= until:\n            continue\n"),
         new=("        valid_ms = min(entry.valid_minutes * MS_PER_MIN, params.max_valid_ms)\n"
              "        until = sheet.decided_at_exch_ms + valid_ms\n        if now_exch_ms >= until:\n            continue\n"
              "        if entry.state is ArmState.DISARMED:\n            return NotCovered(CoverageMiss.DISARMED)\n")),
    dict(id="A02-disarm-all-untimed", g="trigger", why="LR-7 item 6 disarm_all time-ordered", f=AR,
         old="            later.disarm_all and later.decided_at_exch_ms >= sheet.decided_at_exch_ms",
         new="            later.disarm_all"),
    dict(id="A03-disarm-all-strict", g="trigger", why="LR-7 item 6 same-time disarm_all", f=AR,
         old="later.decided_at_exch_ms >= sheet.decided_at_exch_ms", new="later.decided_at_exch_ms > sheet.decided_at_exch_ms"),
    # ---------------- scanner group ----------------
    dict(id="R01-every-exit-a-flip", g="scanner", why="LR-8 (a) EVENT/THIN never flips", f=RG,
         old="        exits = (*track.exits, close_ms) if track.group in FLIP_GROUPS else track.exits",
         new="        exits = (*track.exits, close_ms)"),
    dict(id="R02-lock-at-3", g="scanner", why="LR-8 (a) more than 3", f=RG,
         old="    if not locked and any(len(track.exits) > params.max_flips for track in current.tracks):",
         new="    if not locked and any(len(track.exits) >= params.max_flips for track in current.tracks):"),
    dict(id="R03-unlock-keeps-exits", g="scanner", why="LR-8 (a) counts restart at unlock", f=RG,
         old=("            locked_until_ms=None,\n            tracks=tuple(replace(track, exits=()) for track in current.tracks),\n"),
         new="            locked_until_ms=None,\n"),
    dict(id="R04-exit-without-evidence", g="scanner", why="LR-8 (b) exit-evidence rule", f=RG,
         old="    covered = evidence is None or track.basis <= evidence", new="    covered = True"),
    dict(id="R05-insufficient-unknown", g="scanner", why="LR-8 (a) scope: INSUFFICIENT_DATA branch", f=RG, nox=True,
         old="    primary = state.primary\n    if reason is not RegimeReason.OK and primary not in CONSERVATIVE_GROUPS:",
         new=("    primary = state.primary\n    if reason is RegimeReason.INSUFFICIENT_DATA:\n        return RegimeGroup.UNKNOWN\n"
              "    if reason is not RegimeReason.OK and primary not in CONSERVATIVE_GROUPS:")),
    dict(id="R06-collapse-both-unknown", g="scanner", why="LR-8 (a) as an over-broad implementer", f=RG, nox=True,
         old="    if reason is not RegimeReason.OK and primary not in CONSERVATIVE_GROUPS:",
         new="    if reason is not RegimeReason.OK:"),
    dict(id="R07-lock-freezes-all", g="scanner", why="LR-8 (a) conservative groups run in a lock", f=RG,
         old="        frozen = locked and track.group not in CONSERVATIVE_GROUPS", new="        frozen = locked"),
    dict(id="R08-flip-window-inclusive", g="scanner", why="LR-8 (a) 7-day window boundary", f=RG,
         old="exits=tuple(t for t in moved.exits if t > horizon)", new="exits=tuple(t for t in moved.exits if t >= horizon)"),
    dict(id="R09-lock-only-unknown", g="scanner", why="LR-8 (a) decision itself (expected to break today's lock test)", f=RG, nox=True,
         old="    primary = state.primary\n    if reason is not RegimeReason.OK and primary not in CONSERVATIVE_GROUPS:",
         new=("    primary = state.primary\n    if reason is RegimeReason.REGIME_UNSTABLE:\n        return RegimeGroup.UNKNOWN\n"
              "    if reason is not RegimeReason.OK and primary not in CONSERVATIVE_GROUPS:")),
    dict(id="B01-warm-1440-returns", g="scanner", why="LR-8 (c) 1439 returns", f=BS,
         old="        returns = self._params.sigma_min_bars - 1\n", new="        returns = self._params.sigma_min_bars\n"),
    dict(id="B02-retain-1x", g="scanner", why="LR-8 (c) late bars within 2 x 1440", f=BS,
         old="RETAIN_FACTOR: Final = 2", new="RETAIN_FACTOR: Final = 1"),
    dict(id="B03-gap-restarts", g="scanner", why="LR-8 (c) gap skips, no restart", f=BS,
         old="            if square is not None:\n                self._push_square(opened, square)\n            self._trim()",
         new=("            if square is not None:\n                self._push_square(opened, square)\n            else:\n"
              "                self._window.clear()\n                self._weighted = Decimal(0)\n            self._trim()")),
    dict(id="B04-no-clamp", g="scanner", why="LR-8 (f) readers clamp", f=BS,
         old='        now = max(_whole(now_ms, "now_ms"), self._last_mid_ms)', new='        now = _whole(now_ms, "now_ms")'),
    dict(id="K01-per-day-none", g="scanner", why="LR-8 (d) per_day 12", f=SR,
         old="DEFAULT_PER_DAY: Final = 12", new="DEFAULT_PER_DAY: Final = None"),
    dict(id="K02-per-day-ignores-sent", g="scanner", why="LR-8 (d) per-day cap", f=SR,
         old="        budget = max(0, min(budget, config.per_day - sent_today))",
         new="        budget = max(0, min(budget, config.per_day))"),
    dict(id="U01-detect-invented", g="scanner", why="LR-8 (e) undetected move has no detect_ms", f=SU,
         old="        detect_ms=context.detect_ms if detected else None,", new="        detect_ms=context.detect_ms,"),
    dict(id="F01-no-clamp-features", g="scanner", why="LR-8 (f) readers clamp", f=SF,
         old='        now = max(_whole(now_ms, "now_ms"), self._event_ms)', new='        now = _whole(now_ms, "now_ms")'),
    # ---------------- second batch ----------------
    dict(id="P23-p2-stale-level-read", g="trigger", why="LR-5 ages keep applying to level reads (P2)", f=PE,
         old=("        last = self.fresh_last(stream, pred.source)\n        if last is None:\n            return Tri.UNKNOWN\n"
              "        value = Fraction(pred.value)\n        if pred.kind is PredicateKind.PRICE_LEVEL:"),
         new=("        last = stream.at_or_before(self.now)\n        if last is None:\n            return Tri.UNKNOWN\n"
              "        value = Fraction(pred.value)\n        if pred.kind is PredicateKind.PRICE_LEVEL:")),
    dict(id="P24-p3-reference-aged", g="trigger", why="LR-5 'P3's endpoints' read literally (R-3 says no age)", f=PE,
         old="        reference = stream.at_or_before(self.now - pred.window_s * MS_PER_S)\n        if reference is None:",
         new=("        reference = stream.at_or_before(self.now - pred.window_s * MS_PER_S)\n"
              "        if reference is None or (self.now - pred.window_s * MS_PER_S) - reference[0] > self.params.source_age_ms(pred.source):")),
    dict(id="P25-advance-no-age-check", g="trigger", why="LR-5 decision itself in advance() (expected to break today's pins)", f=PE, nox=True,
         old="        if memory.after_gap or memory.side == 0 or self.fresh_last(stream, pred.source) is None:",
         new="        if memory.after_gap or memory.side == 0:"),
    dict(id="V09-s11-market-condition", g="trigger", why="LR-6 decision itself (which pins flip)", f=PV, nox=True,
         old="        if pred.rule.group in MARKET_GROUPS or pred.kind in DATA_PRICE_KINDS\n",
         new="        if pred.rule.group in MARKET_GROUPS or pred.kind in DATA_PRICE_KINDS or pred.rule.grade in LABELLED_GRADES\n"),
    dict(id="P26-empty-calendar-unknown", g="trigger", why="LR-7 item 1 decision itself (which pins flip)", f=PE, nox=True,
         old="        inside = any(window.start_ms <= self.now < window.end_ms for window in self.calendar)",
         new=("        if not self.calendar:\n            return Tri.UNKNOWN\n"
              "        inside = any(window.start_ms <= self.now < window.end_ms for window in self.calendar)")),
    dict(id="P27-late-obs-in-log", g="trigger", why="R-2 a late observation never counts as a cross", f=PE,
         old="        if not self.log_es or exch_ms >= self.log_es[-1]:", new="        if True:"),
    dict(id="P28-c5-start-exclusive", g="trigger", why="LR-7 item 1 calendar start inclusive", f=PE,
         old="window.start_ms <= self.now < window.end_ms", new="window.start_ms < self.now < window.end_ms"),
    dict(id="P29-first-memory-no-fresh", g="trigger", why="LR-5/LR-3 decision itself in first_memory() (which pins flip)", f=PE, nox=True,
         old="        known = side != 0 and fresh and not gapped", new="        known = side != 0 and not gapped"),
    dict(id="R10-formula-tag", g="scanner", why="LR-8 (a) FORMULA_TAG bump pinned?", f=RG,
         old='FORMULA_TAG: Final = "regime_v1.labels.2"', new='FORMULA_TAG: Final = "regime_v1.labels.1"'),
]

SCAN_TESTS = {
    RG: ["tests/unit/scanner/test_regime_v1.py", "tests/unit/scanner/test_scanner_properties.py",
         "tests/unit/scanner/test_scanner_goldens.py", "tests/unit/scanner/test_scanner_canaries.py"],
    BS: ["tests/unit/scanner/test_btc_state.py", "tests/unit/scanner/test_scanner_properties.py",
         "tests/unit/scanner/test_scanner_goldens.py", "tests/unit/scanner/test_scanner_canaries.py"],
    SR: ["tests/unit/scanner/test_scan_rank.py", "tests/unit/scanner/test_scanner_properties.py",
         "tests/unit/scanner/test_scanner_goldens.py", "tests/unit/scanner/test_scanner_canaries.py"],
    SU: ["tests/unit/scanner/test_surge.py", "tests/unit/scanner/test_scanner_properties.py",
         "tests/unit/scanner/test_scanner_goldens.py", "tests/unit/scanner/test_scanner_canaries.py"],
    SF: ["tests/unit/scanner"],
}


def sha(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main() -> None:
    group = sys.argv[1]
    wanted = set(sys.argv[2:])
    out_path = os.path.join(runpt.ROOT, f"results-{group}{os.environ.get('RV_TAG', '')}.jsonl")
    for m in MUTANTS:
        if m["g"] != group or (wanted and m["id"] not in wanted):
            continue
        tree = os.environ.get("RV_TREE") or (TREE if group == "trigger" else os.path.join(runpt.ROOT, "tree2"))
        path = os.path.join(tree, str(m["f"]))
        with open(path, "rb") as handle:
            original = handle.read()
        before = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        count = text.count(str(m["old"]))
        if count != 1:
            row = {"id": m["id"], "verdict": f"NOT-APPLIED (old found {count}x)"}
        else:
            mutated = text.replace(str(m["old"]), str(m["new"]))
            try:
                with open(path, "wb") as handle:
                    handle.write(mutated.encode("utf-8"))
                tests = TRIG if m["g"] == "trigger" else SCAN_TESTS[str(m["f"])]
                args = [*tests, *(m.get("extra") or [])]
                if not m.get("nox"):
                    args.append("-x")
                rc, out, dt = runpt.run(str(m["id"]), args, tree=tree)
            finally:
                with open(path, "wb") as handle:
                    handle.write(original)
            assert sha(path) == before, "restore failed"
            failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)
            summary = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
            row = {
                "id": m["id"], "why": m["why"], "file": m["f"], "rc": rc,
                "verdict": "KILLED" if rc != 0 else "SURVIVED",
                "killed_by": failed[:12], "summary": summary[-1:] if summary else out[-400:],
                "wall_s": round(dt, 1),
            }
        print(json.dumps(row), flush=True)
        with open(out_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
