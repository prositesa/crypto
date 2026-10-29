"""P9-0-merge round 2 mutants: replayable old/new text, each run against WHOLE test files.

Usage: python mutate.py <tree> <group> [ids...]
<tree> is a scratch copy of the head (``git archive HEAD | tar -x``), never the worktree.
<group> is one of: rec, cfg, moj. Each mutant edits one file of <tree>, runs its whole test
files, then restores the file byte-exact (checked by sha256). One JSON row per mutant goes to
stdout and to results-<group>.jsonl next to this script (old and new text included). A baseline
row (no mutation) runs first and must pass.

M1-M7 are the round-1 engineer's mutants, written out here with their exact text (the round-1
table held only a description). R20, B01-B06 and E01-E04 are the reviewer's survivors, with
the reviewer's exact text (review-test-strength/mutate.py). K1-K2 and J1-J5 guard the new
tripwire MOJ-1.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM = (
    r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f"
    r"\.cache\claude-85437152\mut\P4-23\shim"
)
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
BT = r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\pt\P9-0-merge-r2-mut"
BS = chr(92)

BK = "src/trader/config/brain_keys.py"
BR = "src/trader_domain/brain_records.py"
TR = "tests/unit/brain/test_records.py"
TB = "tests/unit/config/test_brain_keys.py"
KEYS = "src/trader/config/keys.py"
CTX = "tests/unit/brain/test_brain_context.py"
MOJ = "tests/architecture/rules/mojibake.py"

REC = ["tests/unit/brain/test_records.py"]
CFG = [
    "tests/unit/config/test_brain_keys.py",
    "tests/unit/config/test_defaults.py",
    "tests/unit/config/test_export_and_scan.py",
    "tests/unit/config/test_properties.py",
]
MOJ_TESTS = ["tests/unit/boundary/test_mojibake_rule.py", "tests/architecture/test_source_text.py"]

SECTION = chr(0xA7)
DAMAGED_SECTION = chr(0x622) + chr(0xA7)
E_ACUTE = chr(0xE9)
ARABIC = "".join(chr(c) for c in (0x627, 0x644, 0x639, 0x631, 0x628, 0x64A, 0x629))


def escaped(word: str) -> str:
    return "".join(f"{BS}u{ord(ch):04x}" for ch in word)


def cp1256(word: str) -> str:
    return word.encode("utf-8").decode("cp1256")


MUTANTS: list[dict[str, object]] = [
    # ---- round-1 engineer's mutants, exact text (re-run on whole files) ----
    dict(id="M1-verify-drops-last", g="rec", f=BR, t=REC,
         old="        expected = entry.record_hash\n    return tuple(entries)\n",
         new="        expected = entry.record_hash\n    return tuple(entries[:-1])\n"),
    dict(id="M2-verify-reorders", g="rec", f=BR, t=REC,
         old="        expected = entry.record_hash\n    return tuple(entries)\n",
         new="        expected = entry.record_hash\n    return tuple(reversed(entries))\n"),
    dict(id="M3-corpus-gains-ai-dispatch", g="rec", f=TR, t=REC,
         old="    for record in list(SAMPLES.values())[:LEGACY_KIND_COUNT]:\n",
         new="    for record in list(SAMPLES.values())[:LEGACY_KIND_COUNT + 1]:\n"),
    dict(id="M4-pack-1h-48-to-47", g="cfg", f=BK, t=CFG,
         old="            (Timeframe.H1, 48),\n", new="            (Timeframe.H1, 47),\n"),
    dict(id="M5-ollama-week-none-to-0", g="cfg", f=BK, t=CFG,
         old="    (2, 10, 24, None),\n", new="    (2, 10, 24, 0),\n"),
    dict(id="M6-model-key-seeded", g="cfg", f=BK, t=CFG,
         old="            default=unset(),\n            source=(\n",
         new=('            default=with_default("m1") if (p, role) == (ProviderId.CLAUDE_CLI, "final")'
              " else unset(),\n            source=(\n")),
    dict(id="M7-pool-min-ok-row-dropped", g="cfg", f=TB, t=CFG,
         old='    "ensemble.pool.min_ok": 1,\n', new=""),
    # ---- the reviewer's survivors ----
    dict(id="R20-verify-skips-replayed-line", g="rec", f=BR, t=REC,
         old=("        entry = read_entry(line, position=position)\n"
              "        if entry.prev_hash != expected:\n"),
         new=("        entry = read_entry(line, position=position)\n"
              "        if entries and entry.record_hash == entries[-1].record_hash:\n"
              "            continue\n"
              "        if entry.prev_hash != expected:\n")),
    dict(id="B01-max-concurrent-high-6-to-7", g="cfg", f=BK, t=CFG,
         old='_integer("ai.max_concurrent_calls", 3, 1, 6)',
         new='_integer("ai.max_concurrent_calls", 3, 1, 7)'),
    dict(id="B02-retention-low-30-to-1", g="cfg", f=BK, t=CFG,
         old='_integer("ai.journal.pack_retention_days", 365, 30, 3650)',
         new='_integer("ai.journal.pack_retention_days", 365, 1, 3650)'),
    dict(id="B03-min-gap-high-3600-to-7200", g="cfg", f=BK, t=CFG,
         old="            0,\n            3600,\n        )\n        for p in _PROVIDERS\n",
         new="            0,\n            7200,\n        )\n        for p in _PROVIDERS\n"),
    dict(id="B04-max-parallel-high-1-to-2", g="cfg", f=BK, t=CFG,
         old='_integer(f"budget.{p.value}.max_parallel", 1, 1, 1)',
         new='_integer(f"budget.{p.value}.max_parallel", 1, 1, 2)'),
    dict(id="B05-cadence-low-300-to-60", g="cfg", f=BK, t=CFG,
         old='_integer("ai.early.cadence_s", 900, 300, 86400)',
         new='_integer("ai.early.cadence_s", 900, 60, 86400)'),
    dict(id="B06-call-cap-low-0-to-1", g="cfg", f=BK, t=CFG,
         old="            value,\n            0,\n            1050 if",
         new="            value,\n            1,\n            1050 if"),
    dict(id="E01-model-annotation-plain-str", g="cfg", f=BK, t=CFG,
         old="            annotation=ModelId,\n", new="            annotation=StrictStr,\n"),
    dict(id="E02-symbols-max-8-to-9", g="cfg", f=BK, t=CFG,
         old="Field(min_length=1, max_length=8)", new="Field(min_length=1, max_length=9)"),
    dict(id="E03-symbol-pattern-min-2-to-1", g="cfg", f=BK, t=CFG,
         old='pattern=r"^[A-Z0-9]{2,32}$"', new='pattern=r"^[A-Z0-9]{1,32}$"'),
    dict(id="E04-horizons-max-3-to-2", g="cfg", f=BK, t=CFG,
         old="Field(min_length=1, max_length=3)", new="Field(min_length=1, max_length=2)"),
    # ---- the new tripwire MOJ-1: the damage it exists for ----
    dict(id="K1-keys-citation-damaged-again", g="moj", f=KEYS, t=MOJ_TESTS,
         old=f"# M{SECTION}84: twenty phases.", new=f"# M{DAMAGED_SECTION}84: twenty phases."),
    dict(id="K2-context-suffixes-damaged-again", g="moj", f=CTX, t=MOJ_TESTS,
         old=f'"{escaped(E_ACUTE)}", "e{BS}u0301", "{escaped(ARABIC)}"',
         new=f'"{cp1256(E_ACUTE)}", "e{BS}u0301", "{cp1256(ARABIC)}"'),
    # ---- the rule itself ----
    dict(id="J1-cp1256-dropped", g="moj", f=MOJ, t=MOJ_TESTS,
         old='CODEPAGES: Final = ("cp1256", "cp1252")', new='CODEPAGES: Final = ("cp1252",)'),
    dict(id="J2-line-numbers-from-zero", g="moj", f=MOJ, t=MOJ_TESTS,
         old="enumerate(text.splitlines(), 1)", new="enumerate(text.splitlines())"),
    dict(id="J3-only-first-codepage-kept", g="moj", f=MOJ, t=MOJ_TESTS,
         old='{codepage}")\n    return forms\n',
         new='{codepage}")\n            break\n    return forms\n'),
    dict(id="J4-section-sign-unguarded", g="moj", f=MOJ, t=MOJ_TESTS,
         old=f'GUARDED: Final = "{BS}u00a7{BS}u2014', new=f'GUARDED: Final = "{BS}u2014'),
    dict(id="J5-form-only-at-line-start", g="moj", f=MOJ, t=MOJ_TESTS,
         old="        if form in line\n", new="        if line.startswith(form)\n"),
]


def sha(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def run(tree: str, tag: str, args: list[str]) -> tuple[int, str, float]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([os.path.join(tree, "src"), tree, SHIM])
    env.pop("PYTHONHOME", None)
    tmp = os.path.join(BT, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = tmp
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={BT}{BS}{tag}", *args]
    start = time.monotonic()
    proc = subprocess.run(
        cmd, cwd=tree, env=env, capture_output=True, text=True, encoding="utf-8", timeout=3600
    )
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def summary_of(out: str) -> str:
    lines = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
    return lines[-1] if lines else out[-600:]


def main() -> None:
    tree, group, *wanted = sys.argv[1:]
    out_path = os.path.join(HERE, f"results-{group}.jsonl")
    chosen = [m for m in MUTANTS if m["g"] == group and (not wanted or m["id"] in wanted)]
    tests = sorted({t for m in chosen for t in m["t"]})  # type: ignore[attr-defined]
    rc, out, dt = run(tree, f"{group}-baseline", tests)
    rows: list[dict[str, object]] = [
        {"id": f"BASELINE-{group}", "tests": tests, "rc": rc, "summary": summary_of(out),
         "verdict": "GREEN" if rc == 0 else "RED", "wall_s": round(dt, 1)}
    ]
    print(json.dumps(rows[0]), flush=True)
    if rc != 0:
        print(out[-3000:])
        sys.exit("baseline is not green; no mutant is meaningful")
    for m in chosen:
        path = os.path.join(tree, str(m["f"]))
        with open(path, "rb") as handle:
            original = handle.read()
        before = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        count = text.count(str(m["old"]))
        if count != 1:
            row: dict[str, object] = {"id": m["id"], "verdict": f"NOT-APPLIED (old found {count}x)"}
        else:
            try:
                with open(path, "wb") as handle:
                    handle.write(text.replace(str(m["old"]), str(m["new"])).encode("utf-8"))
                rc, out, dt = run(tree, str(m["id"]), [*m["t"]])  # type: ignore[misc]
            finally:
                with open(path, "wb") as handle:
                    handle.write(original)
            assert sha(path) == before, "restore failed"
            failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)
            row = {
                "id": m["id"], "file": m["f"], "tests": m["t"],
                "old": m["old"], "new": m["new"], "rc": rc,
                "verdict": "KILLED" if rc != 0 else "SURVIVED",
                "n_failed": len(failed), "killed_by": failed[:20],
                "summary": summary_of(out), "restored_byte_exact": True, "wall_s": round(dt, 1),
            }
        rows.append(row)
        print(json.dumps({"id": row["id"], "verdict": row["verdict"],
                          "summary": row.get("summary")}), flush=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
