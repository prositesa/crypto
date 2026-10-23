"""Cross-version runtime proof of the B7 CALL_ATTEMPT candidate (cache tool, no product change).

Runs one child process per tree (the clean preimage tree and the candidate tree), each importing
its own trader_domain.brain_records, and checks:

1. The 17 sample lines of the first vocabulary are byte-identical under both modules, with the
   pinned GOLDEN_TIP, and equal to the first 17 lines of the candidate's sample journal.
2. The preimage (old) reader refuses every CALL_ATTEMPT line as UNKNOWN_KIND at its position,
   never skipping it, and still reads the AI_CALL line of the attempt journal.
3. The candidate reader reads the old lines with the same record hashes.

Usage: python prove_cross_version.py <preimage-tree> <candidate-tree> <out.json>
(run with the project venv python; each child gets PYTHONPATH=<tree>/src;<tree>). With the
environment variable B7_VENV_SITE set to the venv's site-packages, each child runs on the venv's
base interpreter with -S and only that site-packages added (the venv emulation of round 2).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

GOLDEN_TIP = "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5"

CHILD = r"""
import json, sys
mode, payload = sys.argv[1], sys.argv[2]
from trader_domain import brain_records as m
from tests.unit.brain.record_builders import sample_records
out = {"module": m.__file__, "kinds": [k.value for k in m.RecordKind]}
lines, prev = [], m.GENESIS_HASH
for record in sample_records().values():
    entry = m.JournalEntry.seal(prev, record)
    lines.append(entry.line().hex())
    prev = entry.record_hash
out["v1_lines"], out["v1_tip"] = lines, prev
if mode == "candidate":
    import tests.unit.brain.test_records as t
    out["sample_lines"] = [line.hex() for line in t.LINES]
    out["attempt_lines"] = [line.hex() for line in t.ATTEMPT_LINES]
    old = [bytes.fromhex(h) for h in json.loads(open(payload, encoding="utf-8").read())["v1_lines"]]
    out["candidate_reads_old"] = [e.record_hash for e in m.verify_chain(old)]
if mode == "old-reader":
    data = json.loads(open(payload, encoding="utf-8").read())
    def outcome(call):
        try:
            value = call()
        except m.ChainError as error:
            return {"error": "ChainError", "position": error.position, "fault": error.fault.value}
        return {"ok": value}
    sample = [bytes.fromhex(h) for h in data["sample_lines"]]
    attempts = [bytes.fromhex(h) for h in data["attempt_lines"]]
    out["old_reads_sample_journal"] = outcome(lambda: len(m.verify_chain(sample)))
    out["old_reads_first_17"] = outcome(lambda: m.verify_chain(sample[:17])[-1].record_hash)
    out["old_reads_attempt_lines"] = [
        outcome(lambda line=line, i=i: m.read_entry(line, position=i).record.kind.value)
        for i, line in enumerate(attempts)
    ]
print("RESULT " + json.dumps(out))
"""


def child(tree: Path, mode: str, payload: Path) -> dict[str, object]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(tree / "src"), str(tree)])
    venv_site = os.environ.get("B7_VENV_SITE")
    boot = [] if venv_site is None else ["-S"]
    boot_code = "" if venv_site is None else f"import site; site.addsitedir({venv_site!r})"
    code = boot_code + CHILD
    done = subprocess.run(
        [sys.executable, *boot, "-c", code, mode, str(payload)],
        cwd=tree, env=env, capture_output=True, text=True, check=False, timeout=600,
    )
    marker = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    if done.returncode != 0 or len(marker) != 1:
        raise SystemExit(f"{mode} failed: {done.returncode}\n{done.stdout}\n{done.stderr}")
    return json.loads(marker[0][len("RESULT "):])


def main() -> int:
    pre, cand, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    scratch = out.with_suffix(".tmp.json")
    old = child(pre, "dump", out)  # payload unused in dump mode
    scratch.write_text(json.dumps(old), encoding="utf-8")
    new = child(cand, "candidate", scratch)
    scratch.write_text(json.dumps(new), encoding="utf-8")
    reader = child(pre, "old-reader", scratch)
    scratch.unlink()
    attempt_kinds = [bytes.fromhex(h) for h in new["attempt_lines"]]  # type: ignore[union-attr]
    checks = {
        "preimage_module_path": old["module"],
        "candidate_module_path": new["module"],
        "preimage_kinds": old["kinds"],
        "candidate_kinds": new["kinds"],
        "kinds_appended_only": new["kinds"][:-1] == old["kinds"]
        and new["kinds"][-1] == "CALL_ATTEMPT",
        "v1_lines_byte_identical": old["v1_lines"] == new["v1_lines"],
        "v1_lines_equal_candidate_sample_prefix": new["sample_lines"][:17] == old["v1_lines"],
        "v1_tip_preimage": old["v1_tip"],
        "v1_tip_candidate": new["v1_tip"],
        "v1_tip_is_golden": old["v1_tip"] == new["v1_tip"] == GOLDEN_TIP,
        "candidate_reads_old_lines_same_hashes": new["candidate_reads_old"][-1] == GOLDEN_TIP,
        "old_reader_on_candidate_sample_journal": reader["old_reads_sample_journal"],
        "old_reader_on_candidate_first_17": reader["old_reads_first_17"],
        "old_reader_on_attempt_lines": reader["old_reads_attempt_lines"],
        "attempt_line_count": len(attempt_kinds),
    }
    expected_old_reader = [
        {"error": "ChainError", "position": 0, "fault": "UNKNOWN_KIND"},
        {"ok": "AI_CALL"},
        *[
            {"error": "ChainError", "position": i, "fault": "UNKNOWN_KIND"}
            for i in range(2, 6)
        ],
    ]
    checks["old_reader_refuses_every_call_attempt_line"] = (
        reader["old_reads_attempt_lines"] == expected_old_reader
    )
    checks["old_reader_stops_at_line_17"] = reader["old_reads_sample_journal"] == {
        "error": "ChainError", "position": 17, "fault": "UNKNOWN_KIND"
    }
    checks["old_reader_first_17_tip_is_golden"] = reader["old_reads_first_17"] == {
        "ok": GOLDEN_TIP
    }
    verdict = all(
        checks[name] is True
        for name in (
            "kinds_appended_only",
            "v1_lines_byte_identical",
            "v1_lines_equal_candidate_sample_prefix",
            "v1_tip_is_golden",
            "candidate_reads_old_lines_same_hashes",
            "old_reader_refuses_every_call_attempt_line",
            "old_reader_stops_at_line_17",
            "old_reader_first_17_tip_is_golden",
        )
    )
    checks["verdict"] = "PASS" if verdict else "FAIL"
    out.write_text(json.dumps(checks, indent=1) + "\n", encoding="utf-8")
    print(checks["verdict"])
    return 0 if verdict else 1


if __name__ == "__main__":
    raise SystemExit(main())
