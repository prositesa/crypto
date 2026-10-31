"""Prepared official ARM IR17 first-target10. ROOT alone executes once.

No checkout/sync/source edit or remote call is performed by preparation. At
execution the immutable official runner owns all SSH, one router lock, venv,
run cleanup and strict report. This script never retries BUSY or opens keys.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from pathlib import Path

assert sys.flags.isolated == 1 and sys.dont_write_bytecode is True

HERE = Path(__file__).resolve().parent
FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/token-repair")
VALIDATION_COPY = Path("C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO")
HEAD = "4953d9b2d38a9502e846601499ea42a0acb554a8"
ZIP_SHA = "ceb5452be72874375d8f2517b40235e37dc8c72078d49c849cb063a0f5aa1789"
MANIFEST_SHA = "f396bff27bb7786c19c25cd5da0e29e875ac579e16d4fd130530b9a8262743f4"
SELECTORS_SHA = "322eef23626651c6639f11aaf2d6ba81426ecb682a99093613fa113b5f591414"
OFFICIAL_SHA = "d51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67"
LABEL = "P6-ARM-IR17-10-4953"
EXPECTED_COUNT = 10
EXPECTED_FILES = 2022


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight_selectors(source, packet):
    """Only AST/literals; no test import, pytest execution, dynamic collection."""
    assert packet["source_head"] == HEAD and packet["literal_cases"] == EXPECTED_COUNT
    assert packet["reserved_request_absent"] is True and packet["functions"] == 7
    seen = set()
    total = 0
    for row in packet["selectors"]:
        selector = row["selector"]
        assert type(selector) is str and selector not in seen
        seen.add(selector)
        parts = selector.split("::")
        assert len(parts) == 2 and re.fullmatch(r"tests/[A-Za-z0-9_/]+\.py", parts[0])
        assert re.fullmatch(r"test_[A-Za-z0-9_]+", parts[1])
        path = source / parts[0]
        assert sha(path) == row["file_sha256"]
        parsed = ast.parse(path.read_text(encoding="utf-8"), filename=parts[0])
        functions = [n for n in parsed.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == parts[1]]
        assert len(functions) == 1
        node = functions[0]
        assert hashlib.sha256(ast.dump(node, include_attributes=False).encode("utf-8")).hexdigest() == row["AST_sha256"]
        count = 1
        parameters = []
        for decoration in node.decorator_list:
            if isinstance(decoration, ast.Call) and ast.unparse(decoration.func) == "pytest.mark.parametrize":
                assert len(decoration.args) == 2 and not decoration.keywords
                names = ast.literal_eval(decoration.args[0]); values = ast.literal_eval(decoration.args[1])
                assert type(names) is str and type(values) is list and values
                assert "request" not in {name.strip() for name in names.split(",")}
                count *= len(values)
                parameters.append({"names":names,"literal_values":values})
        assert count == row["literal_cases"] and parameters == row["literal_parameters"]
        total += count
        for current in ast.walk(parsed):
            if isinstance(current, ast.Call) and isinstance(current.func, ast.Attribute) and current.func.attr == "parametrize":
                arg = current.args[0] if current.args else next(k.value for k in current.keywords if k.arg == "argnames")
                names = ast.literal_eval(arg)
                names = {name.strip() for name in names.split(",")} if type(names) is str else set(names)
                assert "request" not in names
    assert total == EXPECTED_COUNT and len(seen) == 7
    assert all("test_account_modules_enter_exact_closed25_context" not in item for item in seen)
    return [row["selector"] for row in packet["selectors"]]


def source_identity(repo, manifest):
    """Read-only Git/head/all tracked bytes and immutable frozen ZIP/manifest."""
    def git(*args):
        done = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False, encoding="utf-8", timeout=60)
        assert done.returncode == 0
        return done.stdout.strip()
    assert repo == VALIDATION_COPY.resolve(strict=True)
    assert git("rev-parse", "HEAD") == HEAD
    assert git("status", "--porcelain") == ""
    assert sha(FROZEN / "manifest.json") == MANIFEST_SHA and sha(FROZEN / "frozen.zip") == ZIP_SHA
    assert manifest["head"] == HEAD and manifest["file_count"] == len(manifest["files"]) == EXPECTED_FILES and manifest["all_git_blobs_match"] is True
    actual = subprocess.run(["git", "ls-files", "-z", "--cached"], cwd=repo, capture_output=True, check=False, timeout=60)
    assert actual.returncode == 0
    names = actual.stdout.decode("utf-8").split("\0")
    assert names[-1] == "" and len(names)-1 == EXPECTED_FILES and set(names[:-1]) == set(manifest["files"])
    for name, pin in manifest["files"].items():
        assert not name.startswith("/") and "\\" not in name and all(part not in {"", ".", ".."} for part in name.split("/"))
        path = repo / name
        assert stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink() and not path.is_junction()
        assert sha(path) == pin, name
    assert sha(repo / "scripts/linux_gate.py") == OFFICIAL_SHA
    return {"head":HEAD,"files":EXPECTED_FILES,"all_tracked_SHA_held":True,"clean_read_only_validation_copy":True,"ZIP_sha256":ZIP_SHA,"manifest_sha256":MANIFEST_SHA,"official_runner_sha256":OFFICIAL_SHA}


def expected_pack(gate, repo, manifest, selectors, evidence):
    names = gate.snapshot_files(repo)
    assert set(names) == set(manifest["files"]) and len(names) == EXPECTED_FILES
    refused = {name:gate.snapshot_refusal(name) for name in names if gate.snapshot_refusal(name) is not None}
    assert refused == {"deploy/router/bootstrap.toml":"secret name"}
    accepted = [name for name in names if name not in refused]
    job = gate.RouterJob("pytest", "B", tuple(selectors))
    key = gate.venv_key(repo)
    assert re.fullmatch(r"[0-9a-f]{64}", key)
    locks = tuple(gate.IMAGE_LOCKS)
    assert locks == ("requirements.lock", "requirements-dev.lock")
    measured = hashlib.sha256()
    for name in locks:
        measured.update(hashlib.sha256((repo/name).read_bytes()).digest())
    assert key == measured.hexdigest()
    document = gate.job_document(LABEL, job, venv=key)
    counts = gate.write_pack(repo, names, evidence / "expected-pack.tar.gz", document)
    directories = {"/".join(name.split("/")[:index]) for name in accepted for index in range(1, name.count("/")+1)}
    assert counts == {"files":2021,"directories":len(directories)+1,"skipped":0,"refused":{"secret name":1}}
    expected_members = {"work", "job.json", *("work/"+name for name in accepted), *("work/"+name for name in directories)}
    with tarfile.open(evidence / "expected-pack.tar.gz") as archive:
        members = archive.getmembers()
        assert len(members) == len(expected_members) and {member.name for member in members} == expected_members
        for member in members:
            if member.isdir():
                assert member.name == "work" or member.name.removeprefix("work/") in directories
                assert member.mode == 0o755
            else:
                assert member.isfile() and member.mode == 0o644
                stream = archive.extractfile(member); assert stream is not None
                raw = stream.read()
                if member.name == "job.json":
                    assert raw == json.dumps({**document,"files":2021}, indent=1).encode("utf-8")
                else:
                    assert hashlib.sha256(raw).hexdigest() == manifest["files"][member.name.removeprefix("work/")]
    return counts, document, key, refused


def qualify_summary(summary, exit_code, selectors, counts, key):
    """Pure DATA classification; focused target only, no Root/P0/phase acceptance."""
    reports = [step["report"] for step in summary.get("steps", {}).values() if "report" in step]
    steps = summary.get("steps", {})
    green = bool(
        type(exit_code) is int and exit_code == 0 and summary.get("verdict") == "GREEN"
        and summary.get("complete") is True and summary.get("label") == LABEL
        and summary.get("machine") == "aarch64" and summary.get("python") == "3.14.8"
        and summary.get("findings") == [] and summary.get("head") in {"unknown", HEAD}
        and summary.get("job") == {"mode":"pytest","leg":"B","args":selectors,"floor":1}
        and summary.get("policy") == {"mode":"strict","allowed_nonwindows_skips":[]}
        and summary.get("router", {}).get("host") == "trader@172.31.0.3"
        and summary.get("router", {}).get("removed") is True and summary.get("pack") == counts
        and set(steps) == {"snapshot", "venv", "tree-B", "install-B", "pytest-B"}
        and all(type(step.get("exit")) is int and step["exit"] == 0 for step in steps.values())
        and steps.get("venv", {}).get("key") == key
        and all(steps.get(name, {}).get("files") == 2021 and steps.get(name, {}).get("skipped") == 0 for name in ("snapshot", "tree-B"))
        and len(reports) == 1 and set(reports[0].get("outcomes", {})) == {"passed"}
        and type(reports[0]["outcomes"]["passed"]) is int and reports[0]["outcomes"]["passed"] == EXPECTED_COUNT
        and reports[0].get("deselected") == 0 and reports[0].get("failures") == []
        and reports[0].get("skips") == {} and reports[0].get("exit_status") == 0
    )
    return green


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    assert repo == VALIDATION_COPY.resolve(strict=True)
    evidence = HERE / "execution"
    evidence.mkdir()  # One run only; no overwrite/retry/duplicate RemoteRuns.
    result = {"state":"PREPARING","qualified":False,"phase_ready":False,"production_acceptance":False,"target_scope":"IR17 first ARM10, not whole phase","source_head":HEAD,"expected_cases":EXPECTED_COUNT,"actual_upload_archive_sha256":None,"actual_upload_archive_hash_claimed":False,"official_invocations":0}
    result_path = evidence / "result.json"
    def save():
        result_path.write_bytes((json.dumps(result, indent=2)+"\n").encode("utf-8"))
    save()
    completed = None
    started = time.perf_counter()
    try:
        assert sha(HERE / "selectors.json") == SELECTORS_SHA
        manifest = json.loads((FROZEN / "manifest.json").read_text(encoding="utf-8"))
        selectors = preflight_selectors(repo, json.loads((HERE / "selectors.json").read_text(encoding="utf-8")))
        result["source_before"] = source_identity(repo, manifest)
        instrumentation_before = {name:sha(HERE/name) for name in ("runner.py", "selectors.json")}
        assert sys.dont_write_bytecode is True
        spec = importlib.util.spec_from_file_location("p6_ir17_official_frozen_gate", repo / "scripts/linux_gate.py")
        assert spec and spec.loader
        gate = importlib.util.module_from_spec(spec); sys.modules[spec.name] = gate; spec.loader.exec_module(gate)
        assert gate.ROOT == repo
        link = gate.RouterLink.default()  # Construction only; immutable official runner owns real calls.
        assert link.target.host == "trader@172.31.0.3" and link.target.port == 22
        assert Path(link.ssh).as_posix().casefold() == "c:/windows/system32/openssh/ssh.exe"
        assert Path(link.scp).as_posix().casefold() == "c:/windows/system32/openssh/scp.exe"
        counts, document, key, refused = expected_pack(gate, repo, manifest, selectors, evidence)
        label_directory = repo / ".cache/linux-gate" / LABEL
        assert not label_directory.exists()
        argv = [sys.executable,"-I","-B",str(repo/"scripts/linux_gate.py"),"router-pytest","--leg","B","--label",LABEL,"--",*selectors]
        result.update(state="RUNNING",selectors=selectors,argv=argv,expected_pack_counts=counts,expected_pack_sha256=sha(evidence/"expected-pack.tar.gz"),expected_job=document,venv_key=key,refused=refused,public_target={"host":link.target.host,"port":22,"Windows_OpenSSH":True},instrumentation_before=instrumentation_before,official_invocations=1,source_basis="Root-prepared clean committed managed validation copy. Official linked-worktree head unknown remains unmodified; external real Git HEAD/all2022 SHA/ZIP before+after supplies source identity.",pack_caveat="This validates the expected pack/job/venv payload. Actual official upload archive hash is not retained or asserted; unchanged official snapshot/pack code and exact source before+after bind execution.")
        save(); print(json.dumps({"state":"RUNNING","head":HEAD,"cases":EXPECTED_COUNT,"label":LABEL}),flush=True)
        try:
            with (evidence/"official-router.log").open("w",encoding="utf-8",newline="\n") as stream:
                completed = subprocess.run(argv,cwd=repo,stdout=stream,stderr=subprocess.STDOUT,check=False)
        finally:
            try: result["source_after"] = source_identity(repo, manifest); result["source_before_after_held"] = result["source_before"] == result["source_after"]
            except BaseException as error: result["source_before_after_held"] = False; result["source_after_error_class"] = type(error).__name__
            result["instrumentation_after"] = {name:sha(HERE/name) for name in instrumentation_before}
            result["instrumentation_before_after_held"] = result["instrumentation_after"] == instrumentation_before
            save()
        runs = sorted(label_directory.glob("run-*/summary.json"))
        assert len(runs) <= 1
        summary = json.loads(runs[0].read_text(encoding="utf-8")) if runs else {}
        if runs:
            shutil.copytree(runs[0].parent,evidence/"official-results")
            for item in runs[0].parent.rglob("*"):
                if item.is_file(): assert sha(item) == sha(evidence/"official-results"/item.relative_to(runs[0].parent))
        execution_green = qualify_summary(summary,completed.returncode,selectors,counts,key)
        qualified = bool(execution_green and result["source_before_after_held"] is True and result["instrumentation_before_after_held"] is True)
        log = evidence/"official-router.log"
        result.update(state="QUALIFIED_EXTERNAL_SOURCE_FOCUSED_TARGET10" if qualified else "RED_OR_UNQUALIFIED_TARGET_PRESERVED_NO_RETRY",qualified=qualified,actual_official_execution_green=execution_green,exit=completed.returncode,seconds=time.perf_counter()-started,summary=summary,official_summary_unchanged=True,log_sha256=sha(log),busy_observed="router is busy:" in log.read_text(encoding="utf-8",errors="replace"),limits="Native aarch64 official test UID1000, synthetic protected-projection/kernel-lifecycle DATA. No Root/UID1001/HOME/1120/clock/provider/approval/canary/P0/wholephase/release/deployment claim; no model/credential access.")
        save();print(json.dumps({k:result[k] for k in ("state","qualified","exit","seconds","log_sha256")}),flush=True)
        return 0 if qualified else 1
    except BaseException as error:
        result.update(state="PRECHECK_OR_EXECUTION_UNQUALIFIED_PRESERVED_NO_RETRY",error_class=type(error).__name__,qualified=False,seconds=time.perf_counter()-started)
        if completed is not None: result["exit"] = completed.returncode
        save();print(json.dumps({"state":result["state"],"error_class":type(error).__name__,"qualified":False}),flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
