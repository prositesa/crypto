"""MERGE-1 mutation driver (host side): back up, replace the exact text, run the named tests in
leg B, restore, check the hash. Any file left mutated by an interrupted run is restored first.

Usage: C:/Python314/python.exe -I .cache/merge-brain/mutate.py [ID ...]
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUPS = ROOT / ".cache" / "merge-brain" / "mutation-backups"
LOGS = ROOT / ".cache" / "merge-brain" / "mutation-logs"
GATE = [sys.executable, "-I", str(ROOT / "scripts" / "linux_gate.py")]

REGISTRY = "src/trader/config/registry.py"
RISK_ROW = (
    '        note="user-owned hard limits: M§10, M§25, M§38; RULES-PRECEDENCE resolved 2",\n'
    "        human_rows_only=True,\n"
)
PROMO_ROW = (
    '        note="user-owned promotion criteria: M§38, M§53; RULES-PRECEDENCE void rows 1 and 4",\n'
    "        human_rows_only=True,\n"
)
OWN_ENCODER_OLD = '    return canonical_bytes(plain(value)).decode("ascii")\n'


def own_encoder(separators: str) -> str:
    return (
        "    import json  # noqa: PLC0415 - mutation\n\n"
        f"    return json.dumps(plain(value), sort_keys=True, separators={separators}, "
        "ensure_ascii=True)\n"
    )


def contract_block(contract_id: str) -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(
        r"\[\[tool\.importlinter\.contracts\]\]\nid = \"" + re.escape(contract_id) + r"\"\n"
        r"(?:(?!\[\[tool\.importlinter\.contracts\]\]|# ---|# END).*\n)*",
        text,
    )
    assert match, contract_id
    return match.group(0)


MUTATIONS = {
    "i-a": {
        "what": "risk.limits. dropped from the merged human-only set (human_rows_only removed)",
        "file": REGISTRY,
        "edits": [(RISK_ROW, RISK_ROW.split("\n")[0] + "\n", 1)],
        "tests": [
            "tests/unit/config/test_registry.py::test_every_human_only_namespace_is_class_h_and_never_reached_by_an_ai",
            "tests/unit/config/test_loader_fail_closed.py::test_every_human_only_namespace_refuses_a_row_of_another_actor",
            "tests/unit/config/test_risk_keys.py::test_k3_ai_and_system_rows_of_a_hard_limit_are_refused_and_a_human_row_is_accepted",
        ],
    },
    "i-b": {
        "what": "promo. dropped from the merged human-only set (human_rows_only removed)",
        "file": REGISTRY,
        "edits": [(PROMO_ROW, PROMO_ROW.split("\n")[0] + "\n", 1)],
        "tests": [
            "tests/unit/config/test_registry.py::test_every_human_only_namespace_is_class_h_and_never_reached_by_an_ai",
            "tests/unit/config/test_registry.py::test_the_promotion_namespace_is_the_users_with_no_tool_and_human_rows_only",
            "tests/unit/config/test_loader_fail_closed.py::test_only_the_user_may_write_a_promotion_key",
            "tests/unit/config/test_loader_fail_closed.py::test_every_human_only_namespace_refuses_a_row_of_another_actor",
        ],
    },
    "ii-a": {
        "what": "risk_records defines its own encoder again, separators (', ', ':')",
        "file": "src/trader_domain/risk_records.py",
        "edits": [(OWN_ENCODER_OLD, own_encoder('(", ", ":")'), 1)],
        "tests": ["tests/unit/risk/test_one_encoder.py", "tests/unit/risk/test_records.py"],
    },
    "ii-b": {
        "what": "risk_records defines its own encoder again, same separators (same bytes)",
        "file": "src/trader_domain/risk_records.py",
        "edits": [(OWN_ENCODER_OLD, own_encoder('(",", ":")'), 1)],
        "tests": ["tests/unit/risk/test_one_encoder.py", "tests/unit/risk/test_records.py"],
    },
    "iii-a": {
        "what": "a log-loss name back in brain_calibration.py: the variable losses: list[float]",
        "file": "src/trader_domain/brain_calibration.py",
        "edits": [
            ("log_scores: list[float] = []", "losses: list[float] = []", 1),
            ("log_scores.append(", "losses.append(", 1),
            ("table[group] = log_scores", "table[group] = losses", 1),
        ],
        "tests": [
            "tests/architecture/test_tripwires.py::test_no_float_in_a_money_field",
            "tests/unit/brain/test_calibration.py",
        ],
    },
    "iii-b": {
        "what": "a log-loss name back in brain_calibration.py: the function _loss_table",
        "file": "src/trader_domain/brain_calibration.py",
        "edits": [("_log_score_table(", "_loss_table(", 3)],
        "tests": [
            "tests/architecture/test_tripwires.py::test_no_float_in_a_money_field",
            "tests/unit/brain/test_calibration.py",
        ],
    },
    "iv-a": {
        "what": "contract AR-MV-INDEP dropped from pyproject.toml",
        "file": "pyproject.toml",
        "edits": "contract:AR-MV-INDEP",
        "tests": [
            "tests/architecture/test_import_contracts.py",
            "tests/architecture/test_import_contracts_mv.py",
        ],
    },
    "iv-b": {
        "what": "contract AR-P-04-RISK dropped from pyproject.toml",
        "file": "pyproject.toml",
        "edits": "contract:AR-P-04-RISK",
        "tests": ["tests/architecture/test_import_contracts.py"],
    },
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore_leftovers() -> None:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    for meta in sorted(BACKUPS.glob("*.json")):
        info = json.loads(meta.read_text(encoding="utf-8"))
        target = ROOT / info["file"]
        target.write_bytes((BACKUPS / info["backup"]).read_bytes())
        assert sha(target) == info["sha256"], info
        print(f"restored leftover {info['file']}")
        (BACKUPS / info["backup"]).unlink()
        meta.unlink()


def run(mutation_id: str) -> dict[str, object]:
    spec = MUTATIONS[mutation_id]
    target = ROOT / spec["file"]
    original = target.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    backup = BACKUPS / f"{mutation_id}.bak"
    meta = BACKUPS / f"{mutation_id}.json"
    backup.write_bytes(original)
    meta.write_text(
        json.dumps({"file": spec["file"], "backup": backup.name, "sha256": digest}),
        encoding="utf-8",
    )
    text = original.decode("utf-8")
    edits = spec["edits"]
    if isinstance(edits, str):
        block = contract_block(edits.split(":", 1)[1])
        edits = [(block, "", 1)]
    for old, new, count in edits:
        assert text.count(old) == count, (mutation_id, old[:60], text.count(old))
        text = text.replace(old, new)
    try:
        target.write_bytes(text.encode("utf-8"))
        command = [*GATE, "pytest", "--leg", "B", "--label", "MERGE-1-mutation", "--", *spec["tests"]]
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        output = done.stdout + done.stderr
    finally:
        target.write_bytes(original)
        assert sha(target) == digest, mutation_id
        backup.unlink()
        meta.unlink()
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / f"{mutation_id}.log").write_text(output, encoding="utf-8")
    failed = sorted({line.split("failed: ", 1)[1].strip()
                     for line in output.splitlines() if "  - failed: " in line})  # fmt: skip
    errors = sorted({line.strip() for line in output.splitlines()
                     if line.startswith("  - ") and "failed: " not in line})  # fmt: skip
    return {"id": mutation_id, "what": spec["what"], "exit": done.returncode,
            "killed": done.returncode != 0 and bool(failed), "failed": failed,
            "other": errors}  # fmt: skip


def main() -> int:
    restore_leftovers()
    ids = sys.argv[1:] or list(MUTATIONS)
    results = [run(mutation_id) for mutation_id in ids]
    out = ROOT / ".cache" / "merge-brain" / "mutations.json"
    previous = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    previous.update({result["id"]: result for result in results})
    out.write_text(json.dumps(previous, indent=1), encoding="utf-8")
    for result in results:
        print(json.dumps(result))
    return 0 if all(result["killed"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
