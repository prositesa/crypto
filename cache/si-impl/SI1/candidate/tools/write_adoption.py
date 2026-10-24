"""SB-SI1: write candidate/adoption.json, what adopting this cache draft would need.

It pins every candidate file (sha256 and line count), names the tracked paths adoption writes,
the one stub that must NOT be adopted, the SAFE_BOX review rule, the plan interpretations a
reviewer must confirm, the code gaps, the dependencies, the gates and the evidence collected.
Run: C:/Python314/python.exe -I write_adoption.py
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
TREE = CANDIDATE / "tree"
STUB = "src/trader_safebox/data/allowlist/kraken.json"
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
SI2_KRAKEN_SHA256 = "e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def evidence() -> dict[str, object]:
    found: dict[str, object] = {}
    base = CANDIDATE / "evidence"
    for path in sorted(base.rglob("*")):
        if path.is_file():
            relative = path.relative_to(CANDIDATE).as_posix()
            found[relative] = sha(path.read_bytes())
    return found


def verification() -> dict[str, object]:
    """The observed numbers of evidence/verification.json (written by collect_evidence.py)."""
    path = CANDIDATE / "evidence" / "verification.json"
    record = json.loads(path.read_bytes())
    runs = {}
    for run in record["runs"]:
        observed = run.get("linux") or run.get("summary") or run.get("tool") or run.get("status")
        runs[run["what"]] = {"observed": observed, "verdict": run.get("verdict"),
                             "log": run["log"], "sha256": run.get("sha256")}  # fmt: skip
    return {"record": "evidence/verification.json", "sha256": sha(path.read_bytes()),
            "overlay": record["overlay"], "runs": runs, "mutations": record["mutations"]}  # fmt: skip


def main() -> int:
    files = {}
    for path in sorted(TREE.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            relative = path.relative_to(TREE).as_posix()
            data = path.read_bytes()
            files[relative] = {"sha256": sha(data), "lines": data.count(b"\n")}
    record = {
        "task": "SB-SI1 (si-design task SI1: the guard kernel, pure GR-1)",
        "status": "CACHE_DRAFT_NOT_ADOPTED",
        "author": "Claude 85437152 (workflow engineer subagent), laptop, 2026-10-23",
        "class": "SAFE_BOX (si-design 4.9): every byte of src/trader_safebox/** and tests/safebox/**",
        "review_rule": [
            "SAFE_BOX: two reviewers from two vendors other than the author's (the author is "
            "Anthropic Claude) plus his approval (si-design 4.9; HANDOFF constraints).",
            "Open conflict recorded in the take-over map: plan law 5 (si-design 5.1) says that "
            "before GO LIVE safe-box files follow the normal lead flow; the user's two-vendor rule "
            "is stricter. Until it is settled this draft stays in .cache and is adopted only after "
            "that review. Gemini needs repository access before it can be the second vendor.",
            "The SI pipeline's SIZE flag (SAFE_BOX bundles over 200 changed lines are split) "
            "binds bundles after GO LIVE; the reviewers may still ask for a per-module split.",
        ],
        "adopt_paths": sorted(p for p in files if p not in {STUB}),
        "do_not_adopt": {
            STUB: "SI2 INTERFACE STUB (constants.F_V only) so the frozen Kraken pin can run here. "
            "Adoption takes SB-SI2's data/allowlist/kraken.json instead; precondition: its "
            "constants block holds F_V \"0.0010\" (6.D) under the key path constants.F_V that "
            "rules.kraken_f_v reads, and SI2's MANIFEST row replaces this stub's row.",
        },
        "tracked_files_changed": {
            MANIFEST: "rows ADDED only (candidate/manifest-rows.toml; the full draft is "
            "candidate/tree/" + MANIFEST + "); no existing row, kind or lock row changes.",
        },
        "tracked_files_not_changed": [
            "src/trader_safebox/codes.py", "src/trader_safebox/wire.py",
            "tests/safebox/frozen/test_boundary.py (INVARIANT)", "pyproject.toml (AR-SB contracts)",
            "src/trader_domain/guard_wire.py", "tests/architecture/rules/scope*.py",
            "deps/locks/safebox.lock",
        ],
        "frozen_kinds": {
            "tests/safebox/frozen/test_guard_properties.py": "INVARIANT (header '# FROZEN: invariant'; "
            "property file 1 of 4.9): after adoption, changing or removing an existing node is LOCKED",
        },
        "closure": "stdlib allow-list only (decimal, fractions, dataclasses, enum, typing, types, "
        "collections.abc, itertools, math, json) plus trader_safebox itself; no I/O, no clock read",
        "interpretations_for_review": [
            "Inverse X_pos charges 2 f_v (entry and exit) besides a and the coin PnL valued at the "
            "exit: the plan's own QR2-15 golden fixes X = 19.80 for 15 BTCUSD from 80,000 to 79,200; "
            "linear X_pos charges the exit fee only (plan text). Conservative.",
            "The QR2-15 coin-pool golden is printed rounded: K_p = C x max(0, I - S_low) x (1 + a) "
            "= 0.0025 x 800 x 1.002 = 2.004 exactly, so A_v = 19.80 + 2.004 = 21.804, asserted at "
            "the plan's two decimals (21.80); X_pos = -19.8 and inverse W (2.6602 at n 2, so "
            "19.9515... at n 15, the plan's 'W 19.95') are exact. HANDOFF's 'paper producer debt' "
            "line (W 19.95151516, K 2.004) states the same exact figures; nothing here rounds "
            "K down.",
            "An ADD: G6 and G6F judge W of all legs under the one declared stop (plan); G9, G9g "
            "and G10 add only the new leg's W to A_v, which already holds the held legs' X_pos.",
            "A position with partial cover at S*_pos: the covered part realises at S*_pos, the "
            "rest counts its pro-rata share of isolated margin + liquidation fee (W to S for 10 s "
            "after a growing fill). A partial stop never moves S*_pos.",
            "VALID_STOP's 'on the loss side of the guard's mark' binds a NEW stop (replace_stop); an "
            "acknowledged stop keeps counting after the mark moves through it, and X_pos then uses "
            "the mark (GR-1 X_pos text; B1 (c) closes it after 15 s).",
            "Snapshot rule codes: G4 mark side STOP_SIDE / STOP_SIDE_MARK; G15 flat state "
            "SETTING / SETTING_NOT_FLAT; STOP_SIDE_RACE and SETTING_RACE are not produced.",
            "Per-venue latches fire on that venue's own fresh, non-estimated terms; the total and "
            "fast-total latches need every venue fresh, no estimate and no venue without snapshot.",
            "G12 liquidity: with no fresh book (ask and bid at most 3 s old) the spread cannot be "
            "judged and the entry is refused LIQUIDITY (race), fail closed.",
            "ΔK of an inverse long entry is added to every coin pool of the venue (no instrument-to-"
            "pool map in the view yet); conservative.",
            "An amend of a pending entry is judged as a new entry beside its old pending W "
            "(double counted until sbox replaces the pending record); conservative.",
            "The frozen pin f_v[KRAKEN] x 10,000 >= venue.kraken.fee_max_taker_bps uses kr-design's "
            "shipped default 10 (:1124) because the core key does not exist yet; an additive test "
            "reading config/settings once KR adds it is a later SAFE_BOX step.",
            "B4 LIQ_BUFFER is not among SI1's public names, but SI1 lists the mutation 'B4 measured "
            "against the declared S instead of S*_pos' (QR2-07); its pure arithmetic is therefore "
            "here (cover.b4_breached: LP less than B x abs(entry - S*_pos) beyond S*_pos, never "
            "when S*_pos is at or beyond the entry; cover.b4_stop: S' = entry -/+ abs(entry - LP) "
            "/ (B + 1), rounded to the tick toward the entry, only when tighter than S*_pos; "
            "cover.b4_mark_through). SI6's backstop runs it (two reads >= 10 s apart, the lock, the "
            "placement, the attribution).",
            "The plan mutation 'HWM fed from margin balance or E_mark' is M18: E_mark per pool is "
            "the margin balance (wallet + uPnL at the mark), so one mutant covers both words.",
        ],
        "code_gaps_need_append_only_codes": {
            "note": "codes.py is append-only and SAFE_BOX; each new code also needs its "
            "trader_domain.guard_wire twin (parity test) and a GLOSSARY line. Until then:",
            "KRAKEN FX latch (|1-p| >= B or p older than 120 s)": "VIEW_STALE (race)",
            "KRAKEN Unified Wallet rule": "VIEW_STALE (race)",
            "a product switch OFF or a segment NOT_READY (FV4, G3)": "not in SI1; FV4 owns it",
            "a product that is not built (SI AMENDMENT FV)": "ALLOWLIST (categorical)",
            "the MANUAL book's 20 risk-increasing orders an hour": "RATE (race)",
        },
        "seams_left_for_later_tasks": {
            "FV1/FV4": "CeilingView.product_switches and readiness per (venue, family, segment) "
            "for G3; the envelope's declared family (ENVELOPE_MISMATCH on disagreement)",
            "FV11": "the per-product Effect rows (rules._EFFECT_BY_PRODUCT; today only the futures "
            "families) and G-P7/G-P8 for spot, stock and margin pools",
            "SI2": "G1 (rows, schemas, protect_forms, OWN_CLIENT_ID_RE) and the normalisation of a "
            "venue request into rules.GuardRequest / cover.Conditional",
            "SI5": "G13 rate buckets, CANCEL_UNKNOWN / CANCEL_TERMINAL, the clock estimator, the "
            "published-facts store that resolves an envelope to rules.CitedFacts",
            "SI6": "the guard view (rules.VenueView from sbox's own reads), GuardFacts publishing, "
            "the permission reads, B1-B4 orchestration (B3's arithmetic is accounting.b3_trim; B4's is cover.b4_breached, b4_stop and b4_mark_through), "
            "the Kraken flow classification and fee measurement (G6K's input)",
            "SI7": "his class-H numbers stored in sbox (liquidity, slippage caps) behind CeilingView",
        },
        "dependencies": [
            "SI0 is done (wire, codes, MANIFEST, frozen boundary).",
            "CeilingView.f_v[KRAKEN] is read from SI2's kraken.json: adopt with or after SB-SI2.",
            "Slot: after SI0, worktree-eligible (new files only, plus MANIFEST rows); must land "
            "before SI6.",
        ],
        "authored_at": {
            "path": ".claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI1/ "
            "(git-ignored, never tracked)",
            "why": "the task names C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI1/ (the base checkout's "
            "cache, mirrored by sync-state); this worktree session's PreToolUse hook refuses "
            "writes to the base checkout, as SB-SI2 recorded (its adoption note A-8). Same "
            "layout; the lead mirrors the folder to the base path (a plain copy: the tools find "
            "the worktree by name and must then be run from the worktree copy or given that path).",
        },
        "si2_crosscheck": {
            "file": ".claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI2/candidate/"
            "src/trader_safebox/data/allowlist/kraken.json",
            "sha256_at_check": SI2_KRAKEN_SHA256,
            "result": "the two guard test files pass with SB-SI2's kraken.json in place of the stub "
            "(evidence/runs/si2-crosscheck-1072c980.log): its constants.F_V is \"0.0010\", the key path "
            "rules.kraken_f_v reads; SI2's file was still under work, so re-run at adoption.",
        },
        "adoption_steps": [
            "1. SAFE_BOX review: two reviewers from two vendors other than Anthropic, then his "
            "approval in chat; record it in docs/spec/readme-answers.md in the adoption commit.",
            "2. Settle the open rule conflict first (plan law 5, si-design 5.1: normal lead flow "
            "before GO LIVE, against his two-vendor rule); Gemini needs repository access to be "
            "a second vendor.",
            "3. Adopt with or after SB-SI2: take SI2's data/allowlist/kraken.json (never this stub) "
            "and SI2's MANIFEST row for it; drop the stub's row from manifest-rows.toml.",
            "4. Copy the adopt_paths to the same tracked paths on the adoption base; regenerate the "
            "MANIFEST rows there (make_scratch.py's draft procedure: rows ADDED in path order, no "
            "existing row, kind or [[lock]] row changed); test_guard_properties.py is INVARIANT.",
            "5. Lead (not this engineer): add tests/safebox/test_guard_rules.py and "
            "tests/safebox/frozen/test_guard_properties.py to ARM64_SPOT_TESTS in "
            "scripts/linux_gate.py for gate (b); ledger unchanged (no new failure expected).",
            "6. Gates: linux_gate.py gate --label SI1 (ledger-exact) and linux_gate.py arm64 "
            "--label SI1, both GREEN; the verifier re-runs mutations.json twice (72 KILLED each).",
            "7. No codes.py, wire.py, guard_wire.py, test_boundary.py, pyproject or lock change is "
            "needed; the code gaps listed below wait for append-only codes in a later SAFE_BOX step.",
        ],
        "verification": verification(),
        "superseded_evidence": "mutation passes final-1 (scratch-2d28a576) and final-2 "
        "(scratch-964c2b73), 68 of 68 KILLED each on catalogue 92d314f4..., ran before B4's "
        "arithmetic and M69-M72 were added (cover.py and test_guard_rules.py changed); kept under "
        "evidence/superseded/ for the record, not counted. The counted passes are final-3 and "
        "final-4 on scratch-1072c980.",
        "gates_after_adoption": [
            "C:/Python314/python.exe -I scripts/linux_gate.py gate --label SI1 (ledger-exact)",
            "C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label SI1 (task marked "
            "arm64); proposal for the lead: add tests/safebox/test_guard_rules.py and "
            "tests/safebox/frozen/test_guard_properties.py to ARM64_SPOT_TESTS in scripts/"
            "linux_gate.py (not this engineer's file). Measured on x64 Windows (no ARM run was "
            "made; the laptop ran other gates at the time): test_guard_rules.py 110 tests in 1.39 s, "
            "test_guard_properties.py 17 tests in 17.23 s, slowest single test 3.68 s "
            "(evidence/runs/win-guard-durations-1072c980.log); "
            "the SI lane's ARM rule stands (300 s per subprocess, no retry, RED stays RED)",
            "the mutation list (.cache/si-impl/SI1/mutations.json) re-run twice by the verifier",
        ],
        "files": files,
        "evidence": evidence(),
    }
    (CANDIDATE / "adoption.json").write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(len(files), "files pinned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
