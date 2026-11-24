"""Freeze/lock before the official DIAG CLI; archive all official logs before owned removal."""

import hashlib
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:/Users/NSDAA/CRYPTO")
AREA = pathlib.Path(__file__).resolve().parent
TOOL = ROOT / "_wf/claude-85437152/qualify.py"
LABEL, HEAD, EXPECTED_EXIT, EXPECTED_NODE, *SELECTORS = sys.argv[1:]
assert re.fullmatch(r"[0-9a-f]{40}", HEAD)
assert EXPECTED_EXIT in {"0", "1"}
assert SELECTORS and all(item.startswith("tests/") for item in SELECTORS)
spec = importlib.util.spec_from_file_location("page_owned_official_qualifier", TOOL)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.receipt.valid_label(LABEL)
source = ROOT / ".cache/integration/frozen" / LABEL
assert not source.exists() and not source.is_symlink() and not source.is_junction()
assert source.resolve().is_relative_to((ROOT / ".cache/integration/frozen").resolve())
driver_before = hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()


def git(*args: str, cwd: pathlib.Path = ROOT) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, encoding="utf-8").strip()


subprocess.run(["git", "worktree", "add", "--detach", str(source), HEAD], cwd=ROOT, check=True)
reason = "P6 page owned DIAG " + LABEL + " owner01a20b61"
subprocess.run(["git", "worktree", "lock", "--reason", reason, str(source)], cwd=ROOT, check=True)


def identity() -> dict[str, object]:
    assert git("rev-parse", "HEAD", cwd=source) == HEAD
    assert git("status", "--porcelain", cwd=source) == ""
    detached = subprocess.run(
        ["git", "symbolic-ref", "-q", "HEAD"], cwd=source, capture_output=True
    )
    assert detached.returncode == 1
    records = [row for row in git("worktree", "list", "--porcelain").split("\n\n") if row.strip()]
    mine = next(row for row in records if row.splitlines()[0] == "worktree " + source.as_posix())
    assert "locked " + reason in mine
    assert not [row for row in records if row.splitlines()[0].startswith("worktree " + source.as_posix() + "/")]
    assert not source.is_symlink() and not source.is_junction()
    return {"head": HEAD, "clean": True, "detached": True, "lock": mine, "nested": []}


before = identity()
(AREA / (LABEL + "-before.json")).write_text(json.dumps(before, indent=2) + "\n", encoding="utf-8")
result = subprocess.run(
    [sys.executable, "-I", str(TOOL), str(source), LABEL, "--leg", "B", "--target", "x86",
     "--base", "c46a6450e619cc48512f174d34df0f4f75681e34", "--diagnostic", "--", *SELECTORS],
    cwd=ROOT,
)
output = ROOT / ".cache/integration/diagnostics" / LABEL
meta = json.loads((output / "diagnostic.json").read_text(encoding="utf-8"))
process = json.loads((output / "diagnostic.process.json").read_text(encoding="utf-8"))
assert process["terminal"] is True
assert result.returncode == int(EXPECTED_EXIT) == meta["exit"]
assert meta["head"] == meta["head_after"] == HEAD
assert meta["status_before"] == meta["status_after"] == []
stdout = (output / "diagnostic.stdout.txt").read_text(encoding="utf-8")
summary = json.loads(next(line.removeprefix("LINUX-GATE-RESULT ") for line in stdout.splitlines()
                         if line.startswith("LINUX-GATE-RESULT ")))
report = summary["steps"]["pytest-B"]["report"]
if EXPECTED_EXIT == "1":
    assert [row["id"] for row in report["failures"]] == [EXPECTED_NODE]
else:
    assert report["outcomes"].get("passed", 0) > 0 and not report["failures"]
after = identity()
assert after == before
sidecars = list((source / ".cache/linux-gate" / LABEL).rglob("summary.json"))
assert len(sidecars) == 1
assert sidecars[0].is_file() and not sidecars[0].is_symlink() and not sidecars[0].is_junction()
assert sidecars[0].with_name("pytest-B.log").is_file()
assert json.loads(sidecars[0].read_text(encoding="utf-8"))["steps"]["pytest-B"]["report"] == report
archive, digest = module.archive_logs(output, source, LABEL)
assert identity() == before
assert hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest() == driver_before
receipt = {"label": LABEL, "head": HEAD, "expected_exit": int(EXPECTED_EXIT), "outcomes": report["outcomes"],
           "failures": report["failures"], "archive": str(archive), "archive_sha256": digest,
           "archive_byte_verified_by_official_helper": True, "before": before, "after": after,
           "driver_sha256": driver_before}
(AREA / (LABEL + "-receipt.json")).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
subprocess.run(["git", "worktree", "unlock", str(source)], cwd=ROOT, check=True)
subprocess.run(["git", "worktree", "remove", str(source)], cwd=ROOT, check=True)
assert not source.exists()
receipt["ordinary_owned_cleanup"] = True
(AREA / (LABEL + "-cleanup.json")).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt))
