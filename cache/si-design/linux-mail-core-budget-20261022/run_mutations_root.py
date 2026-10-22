"""Thirteen causal composition controls; fresh final source and functional FAIL required."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
folder = here / "mutation-run0001"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
inner = (here/'run_mutations_inner.py').read_text()
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'M01-hour-cap', 'before': 'HOURLY_LIMIT = 10', 'after': 'HOURLY_LIMIT = 11', 'tests': ['test_core_and_sictl_share_hourly_capacity[attempt0-10-CoreMailDecision.DEFER_HOUR]']}, {'id': 'M02-day-cap', 'before': 'DAILY_LIMIT = 100', 'after': 'DAILY_LIMIT = 101', 'tests': ['test_urgent_may_use_all_unspent_daily_capacity[100-CoreMailDecision.DEFER_DAY]']}, {'id': 'M03-urgent-reserve', 'before': 'URGENT_DAILY_RESERVE = 30', 'after': 'URGENT_DAILY_RESERVE = 0', 'tests': ['test_thirty_daily_slots_remain_reserved_for_urgent[70-0-CoreMailDecision.DEFER_RESERVED]']}, {'id': 'M04-condition-pair', 'before': 'and row.condition_key == attempt.condition_key', 'after': 'and True', 'tests': ['test_urgent_dedup_uses_both_template_and_condition[URGENT-different]']}, {'id': 'M05-template-pair', 'before': 'and row.template_id == attempt.template_id', 'after': 'and True', 'tests': ['test_urgent_dedup_uses_both_template_and_condition[OTHER-condition]']}, {'id': 'M06-hour-boundary', 'before': 'row.sent_utc_ns > now - HOUR_NS', 'after': 'row.sent_utc_ns >= now - HOUR_NS', 'tests': ['test_hour_boundary_is_open_on_left[0-CoreMailDecision.ALLOW]']}, {'id': 'M07-future-history', 'before': 'and row.sent_utc_ns <= now', 'after': 'and True', 'tests': ['test_even_expired_or_future_history_must_be_valid[108000000000001]']}, {'id': 'M08-expired-metadata', 'before': 'and _metadata(row.actor, row.urgent, row.template_id, row.condition_key)', 'after': 'and True', 'tests': ['test_expired_metadata_is_checked_before_window_filtering']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "mail-core-budget-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=mail-core-budget-mutants-01a16039", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--memory", "512m", "--user", "1000:1000",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly",
        "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "/control/run_mutations_inner.py"]
started = time.monotonic()
done = subprocess.run(argv, capture_output=True, timeout=120, check=False)
(folder / "stdout.txt").write_bytes(done.stdout)
(folder / "stderr.txt").write_bytes(done.stderr)
receipt = {"command": argv, "image": image, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "source_before": pins,
           "stdout_sha256": sha(folder / "stdout.txt"), "stderr_sha256": sha(folder / "stderr.txt"),
           "network": "none", "account_mounts": False, "root_repo_mount": False,
           "raw_hash_semantics": "literal subprocess bytes and decoded literal per-child byte streams"}
for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
    if line.startswith("MAIL_BUDGET_MUTATION_RESULT "):
        receipt["proof"] = json.loads(line.split(" ", 1)[1])
for row in receipt.get("proof", {}).get("rows", []):
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"]
        (folder / (row["id"] + "." + stream + ".txt")).write_bytes(raw)
after = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
assert after == pins
receipt["source_after"] = after
(folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "exit": done.returncode, "rows": len(receipt.get("proof", {}).get("rows", []))}), flush=True)
raise SystemExit(done.returncode)
