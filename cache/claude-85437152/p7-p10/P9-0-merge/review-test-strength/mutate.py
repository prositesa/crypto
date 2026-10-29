"""Reviewer mutants for P9-0-merge (PR31 head 3b8b5c24a): the engineer's M1..M7 re-run, then own mutants.

Usage: mutate.py [ids...]. Each mutant edits one file of the scratch tree (a git archive of the head),
runs its tests, and restores the file byte-exact (checked by sha256). Never touches the worktree.
"""

import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import runpt  # noqa: E402

TREE = os.environ.get("RV_TREE") or runpt.SCR
BK = "src/trader/config/brain_keys.py"
BR = "src/trader_domain/brain_records.py"
TR = "tests/unit/brain/test_records.py"
RB = "tests/unit/brain/record_builders.py"
TB = "tests/unit/config/test_brain_keys.py"
EX = "config/settings/defaults.export.toml"
CFG = [
    "tests/unit/config/test_brain_keys.py",
    "tests/unit/config/test_defaults.py",
    "tests/unit/config/test_export_and_scan.py",
    "tests/unit/config/test_properties.py",
]
REC = ["tests/unit/brain/test_records.py"]
SLICE_TEST = (
    "tests/unit/config/test_brain_keys.py::"
    "test_brain_defaults_are_the_plan_literals_exported_and_only_models_and_local_week_unset"
)
_COPILOT_LINE = "            300 if p is ProviderId.COPILOT_CLI else 0 if p is ProviderId.OLLAMA else 20,\n"
_SKIPPED = (
    "        CycleSkippedRecord(\n"
    "            at_utc_ns=AT_NS,\n"
    "            cycle_id=CYCLE,\n"
    "            boundary_exch_ms=AS_OF_MS,\n"
    '            symbol="XAUUSDT",\n'
    '            reason_codes=("NTC.STALE_MARKET_DATA",),\n'
    "        ),\n"
)
_ABORTED = "        CycleAbortedRecord(at_utc_ns=AT_NS, cycle_id=CYCLE, reason=AbortReason.CRASH),\n"
_MCC_COMMENT = (
    "# ai.max_concurrent_calls: class H, AI reach NEVER; brain PLAN5.4 B7/B8 C8/C33; proposed "
    "defaults to be calibrated; HUMAN-owned call counts\n"
)

MUTANTS: list[dict[str, object]] = [
    # ---------------- the engineer's named mutants (re-run) ----------------
    dict(id="M1-verify-drops-last", g="named", f=BR, t=REC,
         old="        expected = entry.record_hash\n    return tuple(entries)\n",
         new="        expected = entry.record_hash\n    return tuple(entries[:-1])\n"),
    dict(id="M2-verify-reorders", g="named", f=BR, t=REC,
         old="        expected = entry.record_hash\n    return tuple(entries)\n",
         new="        expected = entry.record_hash\n    return tuple(reversed(entries))\n"),
    dict(id="M3-corpus-gains-ai-dispatch", g="named", f=TR, t=REC,
         old="    for record in list(SAMPLES.values())[:LEGACY_KIND_COUNT]:\n",
         new="    for record in list(SAMPLES.values())[:LEGACY_KIND_COUNT + 1]:\n"),
    dict(id="M4-pack-1h-48-to-47", g="named", f=BK, t=CFG,
         old="            (Timeframe.H1, 48),\n", new="            (Timeframe.H1, 47),\n"),
    dict(id="M5-ollama-week-none-to-0", g="named", f=BK, t=CFG,
         old="    (2, 10, 24, None),\n", new="    (2, 10, 24, 0),\n"),
    dict(id="M6-model-key-seeded", g="named", f=BK, t=CFG,
         old="            default=unset(),\n            source=(\n",
         new=('            default=with_default("m1") if (p, role) == (ProviderId.CLAUDE_CLI, "final")'
              " else unset(),\n            source=(\n")),
    dict(id="M7-pool-min-ok-row-dropped", g="named", f=TB, t=CFG,
         old='    "ensemble.pool.min_ok": 1,\n', new=""),
    # ---------------- own: brain defaults the slice's decision rows pin ----------------
    dict(id="R01-copilot-gap-300-to-20", g="own", f=BK, t=CFG, old=_COPILOT_LINE,
         new="            20 if p is ProviderId.COPILOT_CLI else 0 if p is ProviderId.OLLAMA else 20,\n"),
    dict(id="R02-ollama-gap-0-to-20", g="own", f=BK, t=CFG, old=_COPILOT_LINE,
         new="            300 if p is ProviderId.COPILOT_CLI else 20,\n"),
    dict(id="R03-ramp-default-false", g="own", f=BK, t=CFG,
         old='_boolean(f"budget.{p.value}.ramp", default=True)',
         new='_boolean(f"budget.{p.value}.ramp", default=False)'),
    dict(id="R04-symbols-reordered", g="own", f=BK, t=CFG,
         old='default=with_default(("BTCUSDT", "ETHUSDT", "XAUUSDT")),',
         new='default=with_default(("ETHUSDT", "BTCUSDT", "XAUUSDT")),'),
    dict(id="R05-horizons-900-3600", g="own", f=BK, t=CFG,
         old="default=with_default((3600, 14400)),", new="default=with_default((900, 3600)),"),
    dict(id="R06-max-concurrent-3-to-2", g="own", f=BK, t=CFG,
         old='_integer("ai.max_concurrent_calls", 3, 1, 6)',
         new='_integer("ai.max_concurrent_calls", 2, 1, 6)'),
    dict(id="R07-retention-365-to-366", g="own", f=BK, t=CFG,
         old='_integer("ai.journal.pack_retention_days", 365, 30, 3650)',
         new='_integer("ai.journal.pack_retention_days", 366, 30, 3650)'),
    dict(id="R08-early-enabled-true", g="own", f=BK, t=CFG,
         old='_boolean("ai.early.enabled", default=False)',
         new='_boolean("ai.early.enabled", default=True)'),
    dict(id="R09-kimi-day-60-to-61", g="own", f=BK, t=CFG,
         old="    (6, 20, 60, 300),\n    (2, 6, 12, 80),\n",
         new="    (6, 20, 61, 300),\n    (2, 6, 12, 80),\n"),
    dict(id="R10-retention-key-unregistered", g="own", f=BK, t=CFG,
         old="    AI_JOURNAL_PACK_RETENTION_DAYS,\n    *PACK_BAR_KEYS.values(),\n",
         new="    *PACK_BAR_KEYS.values(),\n"),
    dict(id="R11-extra-valued-brain-key", g="own", f=BK, t=CFG,
         old="    *PACK_BAR_KEYS.values(),\n)\n",
         new='    *PACK_BAR_KEYS.values(),\n    _integer("ai.pack.bars.1w", 4, 0, 200),\n)\n'),
    dict(id="R12-copilot-week-80-to-none", g="own", f=BK, t=CFG,
         old="    (2, 6, 12, 80),\n", new="    (2, 6, 12, None),\n"),
    # ---------------- own: the regenerated export ----------------
    dict(id="R13-export-pack-1d-31", g="own", f=EX, t=CFG,
         old='"ai.pack.bars.1d" = 30\n', new='"ai.pack.bars.1d" = 31\n'),
    dict(id="R14-export-ramp-true-as-1", g="own", f=EX, t=CFG,
         old='"budget.claude_cli.ramp" = true\n', new='"budget.claude_cli.ramp" = 1\n'),
    dict(id="R15-export-gains-model-row", g="own", f=EX, t=CFG,
         old='"ai.early.horizons_s" = [3600, 14400]\n',
         new='"ai.early.horizons_s" = [3600, 14400]\n"provider.claude_cli.models.final" = "m1"\n'),
    dict(id="R16-export-comment-dropped", g="own", f=EX, t=CFG, old=_MCC_COMMENT, new=""),
    # ---------------- own: the journal chain the fixed assertion guards ----------------
    dict(id="R17-legacy-corpus-order-swapped", g="own", f=RB, t=REC,
         old=_SKIPPED + _ABORTED, new=_ABORTED + _SKIPPED),
    dict(id="R18-verify-ignores-start", g="own", f=BR, t=REC,
         old="    entries: list[JournalEntry] = []\n    expected = start\n    for position, line in enumerate(lines):\n",
         new="    entries: list[JournalEntry] = []\n    expected = GENESIS_HASH\n    for position, line in enumerate(lines):\n"),
    dict(id="R19-verify-position-off-by-one", g="own", f=BR, t=REC,
         old='            raise ChainError(\n                position, ChainFault.LINK_BROKEN, "prev_hash is not the hash before it"\n',
         new='            raise ChainError(\n                position + 1, ChainFault.LINK_BROKEN, "prev_hash is not the hash before it"\n'),
    dict(id="R20-verify-skips-replayed-line", g="own", f=BR, t=REC,
         old=("        entry = read_entry(line, position=position)\n"
              "        if entry.prev_hash != expected:\n            raise ChainError(\n"
              '                position, ChainFault.LINK_BROKEN, "prev_hash is not the hash before it"\n'),
         new=("        entry = read_entry(line, position=position)\n"
              "        if entries and entry.record_hash == entries[-1].record_hash:\n            continue\n"
              "        if entry.prev_hash != expected:\n            raise ChainError(\n"
              '                position, ChainFault.LINK_BROKEN, "prev_hash is not the hash before it"\n')),
    dict(id="R21-kind-order-dispatch-finished-swapped", g="own", f=BR, t=REC,
         old='    AI_DISPATCH = "AI_DISPATCH"\n    CYCLE_FINISHED = "CYCLE_FINISHED"\n',
         new='    CYCLE_FINISHED = "CYCLE_FINISHED"\n    AI_DISPATCH = "AI_DISPATCH"\n'),
    # ---------------- own: plan ranges and refusals of the same PLAN5.4 rows ----------------
    dict(id="B01-max-concurrent-high-6-to-7", g="own", f=BK, t=CFG,
         old='_integer("ai.max_concurrent_calls", 3, 1, 6)',
         new='_integer("ai.max_concurrent_calls", 3, 1, 7)'),
    dict(id="B02-retention-low-30-to-1", g="own", f=BK, t=CFG,
         old='_integer("ai.journal.pack_retention_days", 365, 30, 3650)',
         new='_integer("ai.journal.pack_retention_days", 365, 1, 3650)'),
    dict(id="B03-min-gap-high-3600-to-7200", g="own", f=BK, t=CFG,
         old="            0,\n            3600,\n        )\n        for p in _PROVIDERS\n",
         new="            0,\n            7200,\n        )\n        for p in _PROVIDERS\n"),
    dict(id="B04-max-parallel-high-1-to-2", g="own", f=BK, t=CFG,
         old='_integer(f"budget.{p.value}.max_parallel", 1, 1, 1)',
         new='_integer(f"budget.{p.value}.max_parallel", 1, 1, 2)'),
    dict(id="B05-cadence-low-300-to-60", g="own", f=BK, t=CFG,
         old='_integer("ai.early.cadence_s", 900, 300, 86400)',
         new='_integer("ai.early.cadence_s", 900, 60, 86400)'),
    dict(id="B06-call-cap-low-0-to-1", g="own", f=BK, t=CFG,
         old="            value,\n            0,\n            1050 if",
         new="            value,\n            1,\n            1050 if"),
    dict(id="E01-model-annotation-plain-str", g="own", f=BK, t=CFG,
         old="            annotation=ModelId,\n", new="            annotation=StrictStr,\n"),
    dict(id="E02-symbols-max-8-to-9", g="own", f=BK, t=CFG,
         old="Field(min_length=1, max_length=8)", new="Field(min_length=1, max_length=9)"),
    dict(id="E03-symbol-pattern-min-2-to-1", g="own", f=BK, t=CFG,
         old='pattern=r"^[A-Z0-9]{2,32}$"', new='pattern=r"^[A-Z0-9]{1,32}$"'),
    dict(id="E04-horizons-max-3-to-2", g="own", f=BK, t=CFG,
         old="Field(min_length=1, max_length=3)", new="Field(min_length=1, max_length=2)"),
]


def sha(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main() -> None:
    wanted = set(sys.argv[1:])
    out_path = os.path.join(runpt.ROOT, f"results{os.environ.get('RV_TAG', '')}.jsonl")
    for m in MUTANTS:
        if wanted and m["id"] not in wanted:
            continue
        path = os.path.join(TREE, str(m["f"]))
        with open(path, "rb") as handle:
            original = handle.read()
        before = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        count = text.count(str(m["old"]))
        if count != 1:
            row: dict[str, object] = {"id": m["id"], "verdict": f"NOT-APPLIED (old found {count}x)"}
        else:
            mutated = text.replace(str(m["old"]), str(m["new"]))
            try:
                with open(path, "wb") as handle:
                    handle.write(mutated.encode("utf-8"))
                override = os.environ.get("RV_TESTS")
                args = override.split() if override else [*m["t"]]  # type: ignore[misc]
                rc, out, dt = runpt.run(str(m["id"]), args, tree=TREE)
            finally:
                with open(path, "wb") as handle:
                    handle.write(original)
            assert sha(path) == before, "restore failed"
            failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)
            summary = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
            row = {
                "id": m["id"], "group": m["g"], "file": m["f"], "rc": rc,
                "verdict": "KILLED" if rc != 0 else "SURVIVED",
                "slice_test_kills": SLICE_TEST in failed,
                "killed_by": failed[:15], "n_failed": len(failed),
                "summary": summary[-1:] if summary else out[-600:],
                "restored_byte_exact": True, "wall_s": round(dt, 1),
            }
        print(json.dumps(row), flush=True)
        with open(out_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
