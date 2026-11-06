"""First six changed HYG2/cleanup cases through the original native x86 gate."""
from pathlib import Path
import hashlib
import json
import stat
import subprocess
import time

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-engine-async-composition"
HERE = Path(__file__).parent
TARGET = HERE / "native-x86-8158665df"
HEAD = "8158665df656b7cab80d836ff6e1b1cc4b9cfade"
LABEL = "P5-ENGINE-HYG2-FIRST6-8158665-X86"
IMAGE = "trader-linux-test:c4c2f8cdce5c"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*words):
    return subprocess.check_output(("git", *words), cwd=WORK)


def docker(*words):
    return subprocess.check_output(("docker", *words), encoding="utf-8").strip()


def main():
    manifest = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["head"] == HEAD and manifest["all_git_blobs_match"] is True
    assert manifest["worktree_status_at_freeze"] == ""
    index = hashlib.sha256(git("ls-files", "--stage", "-z")).hexdigest()
    manifest_pin = sha(TARGET / "manifest.json")
    selectors = (HERE / "affected-selectors.txt").read_text(encoding="utf-8").splitlines()
    assert len(selectors) == 5
    expected = set(manifest["files"])
    source = TARGET / "source"

    def identity():
        assert git("rev-parse", "HEAD").decode().strip() == HEAD
        assert not git("status", "--porcelain").strip()
        assert hashlib.sha256(git("ls-files", "--stage", "-z")).hexdigest() == index
        assert sha(TARGET / "manifest.json") == manifest_pin
        assert sha(TARGET / "frozen.zip") == manifest["archive_sha256"]
        for name, pin in manifest["files"].items():
            for base in (WORK, source):
                path = base / name
                info = path.lstat()
                assert stat.S_ISREG(info.st_mode) and not path.is_symlink()
                assert info.st_nlink == 1 and sha(path) == pin
        extras = []
        for path in source.rglob("*"):
            assert not path.is_symlink()
            if path.is_file():
                name = path.relative_to(source).as_posix()
                if name not in expected:
                    assert name.startswith(".cache/linux-gate/" + LABEL + "/")
                    extras.append(name)
        return extras

    before = identity()
    assert before == []
    assert docker("image", "inspect", IMAGE, "--format", "{{.Id}}") == IMAGE_ID
    assert len(docker("ps", "-q").splitlines()) <= 6
    own_filter = "label=trader.linux-gate.label=" + LABEL
    assert not docker("ps", "-aq", "--filter", own_filter)
    result_path = TARGET / "RESULT.json"
    raw = TARGET / "raw.log"
    assert not result_path.exists() and not raw.exists()
    command = ("C:/Python314/python.exe", "-I", "-B", str(source / "scripts/linux_gate.py"), "pytest", "--leg", "A", "--label", LABEL, "--", *selectors)
    result = {"state": "RUNNING", "source": HEAD, "files": manifest["file_count"], "archive_sha256": manifest["archive_sha256"], "manifest_sha256": manifest_pin, "before": before, "image_before": IMAGE_ID, "index_before": index, "selectors": selectors, "AST_expected_cases": 6, "all_git_blobs_match": True, "source_projection": "All committed Git and physical tracked bytes; only official own-label gate receipts are post-run extras, never source inputs.", "phase_accepted": False}
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"state": "RUNNING", "source": HEAD, "label": LABEL, "files": manifest["file_count"]}), flush=True)
    start = time.perf_counter()
    with raw.open("w", encoding="utf-8", newline="\n") as stream:
        done = subprocess.run(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT, check=False)
    checks = {}
    errors = []
    for name, operation in (("source_after", identity), ("image_after", lambda: docker("image", "inspect", IMAGE, "--format", "{{.Id}}")), ("owned_containers_after", lambda: docker("ps", "-aq", "--filter", own_filter))):
        try:
            checks[name] = operation()
        except BaseException as failure:
            errors.append({"stage": name, "class": type(failure).__name__})
    summaries = sorted((source / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
    summary = json.loads(summaries[-1].read_text(encoding="utf-8")) if summaries else {}
    report = summary.get("steps", {}).get("pytest-A", {}).get("report", {})
    qualified = (done.returncode == 0 and not errors and checks.get("image_after") == IMAGE_ID and checks.get("owned_containers_after") == "" and summary.get("verdict") == "GREEN" and summary.get("machine") == "x86_64" and summary.get("python") == "3.14.8" and report.get("outcomes") == {"passed": 6} and report.get("deselected") == 0 and report.get("failures") == [] and report.get("skips") == {} and summary.get("steps", {}).get("snapshot", {}).get("files") == manifest["file_count"] and summary.get("steps", {}).get("snapshot", {}).get("skipped") == 0)
    result.update(state="QUALIFIED_FOCUSED6_ONLY" if qualified else "RED_OR_UNQUALIFIED", exit=done.returncode, seconds=time.perf_counter() - start, checks=checks, errors=errors, summary=summary, log_sha256=sha(raw), qualified=qualified)
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("state", "exit", "seconds", "log_sha256", "qualified", "errors")}), flush=True)
    return 0 if qualified else 1


if __name__ == "__main__":
    raise SystemExit(main())
