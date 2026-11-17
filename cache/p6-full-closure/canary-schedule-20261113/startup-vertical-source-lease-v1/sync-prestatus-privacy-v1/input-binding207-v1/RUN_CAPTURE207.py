"""Prepared capture207 wrapper. Requires Root's pinned PG206-terminal/AFTER release."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

P = Path(__file__).parent
R = Path("C:/Users/NSDAA/CRYPTO")
F = R / ".cache/p56-sync-prestatus-cut207-c2a3"
P206 = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1/formal-v2"
E = P.parent
HEAD = "c2a3e78c6dfb3c6cc12811e27e8f2815c8f8362c"
TREE = "51fd0c2a1f18844531e71af71469d5be4ed912fe"
INDEX = "6e05f873344c41b587129ba950725ce9c51da7c64b3a481cbc733096f6a4cc67"
CONTRACT_SHA = "e32610a8c6536322e22d5aa1f3339920930239e30f0581ce96c5c95c8ae9f7c0"
LEASE_SHA = "726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5"
PINS = {
    P / "DELEGATED_INPUTS.py": "07f9e77fa536bac33c9430876af3181858ff39ad26bbad733903f8ed6761b9d6",
    P / "driver/TAIL_ONLY207.py": "ca9b0072ac28781b66b4ac7579194abf84e05f98c9fadde737587745bbbd2934",
    P / "root-independent-review-v1/RESULT.json": "f03fa2ae2c212ff3d7086a63db06530f96592c486beed0030500a1efaec4fea1",
    P / "TAIL_CONTRACT207.json": CONTRACT_SHA,
    P206 / "STATIC_INPUT_LEASE.json": LEASE_SHA,
    E / "cut207-source-c2a3-v1/RAW.json": "5790bdf2c6ad1aeb6d641c8d346e25aa8621a83b395ae658b7df0fb6e758f865",
    E / "reader-preflight207-v1/RESULT.json": "6ddcf6cc2cd0c6cd525efddfbde34a5d78a782921f84a420bc56c207bbd6b076",
    P / "GIT_DELEGATION207.json": "4884cd8a3b6fd92413d3e526c7f62b52529b3346cc5c5cd606743d3c56a816c6",
}
INPUT_NAMES = ("scripts/sync_state.py", "tests/unit/scaffold/test_sync_state.py", "pyproject.toml", ".gitattributes")
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "PYTHONDONTWRITEBYTECODE": "1"}


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, data):
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))


def pinned_json(reference, boundary):
    path = Path(reference["path"])
    require(path.is_absolute() and path.is_relative_to(boundary) and ".." not in path.parts and path.suffix == ".json", "unowned release evidence")
    raw = path.read_bytes()
    require(digest(raw) == reference["sha256"], "release evidence changed")
    return json.loads(raw)


def git(*args):
    require(args[0] in {"rev-parse", "ls-files"}, "nonmetadata source check")
    return subprocess.run(["git", "--no-optional-locks", "-C", str(F), *args], env=ENV, capture_output=True, check=True).stdout


def source_and_tools():
    require(git("rev-parse", "HEAD", "HEAD^{tree}").decode("ascii").splitlines() == [HEAD, TREE], "source moved")
    index = git("ls-files", "--stage", "-z")
    require(digest(index) == INDEX, "index moved")
    held = {str(path): digest(path.read_bytes()) for path in PINS}
    require(held == {str(path): value for path, value in PINS.items()}, "pinned tool/contract/evidence changed")
    raw_rows = json.loads((E / "cut207-source-c2a3-v1/RAW.json").read_text(encoding="utf-8"))
    expected = {row["path"]: row["sha256"] for row in raw_rows if row["path"] in INPUT_NAMES}
    require(set(expected) == set(INPUT_NAMES), "missing recorded source input")
    actual = {name: digest(F.joinpath(*name.split("/")).read_bytes()) for name in INPUT_NAMES}
    require(actual == expected, "capture source/config input bytes moved")
    return {"head": HEAD, "tree": TREE, "index_sha256": INDEX, "tool_pins": held, "source_inputs": actual}


def released(path, expected_sha, label):
    release = pinned_json({"path":str(path),"sha256":expected_sha}, P)
    require(release.get("status") == "ROOT_RELEASE_CAPTURE207_AFTER_PG206_TERMINAL_AND_AFTER", "Root terminal/AFTER release required")
    require(release.get("label") == label and release.get("source") == {"head":HEAD,"tree":TREE}, "release source/label differs")
    require(release.get("contract_sha256") == CONTRACT_SHA, "release contract differs")
    require(release.get("wrapper_sha256") == digest(Path(__file__).read_bytes()), "release wrapper differs")
    terminal = pinned_json(release["pg206_terminal"], P206)
    require(type(terminal.get("exit")) is int and type(terminal.get("ended_utc_ns")) is int, "PG206 is not terminal")
    require(terminal.get("source_before_after_equal") is True and terminal.get("after_errors") == [], "PG206 source terminal proof incomplete")
    require(terminal.get("source", {}).get("head") == "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3"
            and terminal.get("source", {}).get("tree") == "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823", "PG206 terminal source differs")
    after = release["pg206_after_input"]
    require(after.get("qualified_by_root") is True, "Root AFTER qualification required")
    pinned_json(after, P206)
    # AFTER's schema/interpretation stays with Root; this release only schedules
    # a fresh207 capture. No PG206 acceptance becomes207 acceptance.
    return release


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--label")
    parser.add_argument("--release", type=Path)
    parser.add_argument("--release-sha256")
    args = parser.parse_args()
    require(args.execute and args.release and args.release_sha256 and args.label, "PREPARED ONLY: explicit Root release required")
    require(re.fullmatch(r"[A-Za-z0-9_-]+", args.label), "unsupported label")
    release = released(args.release, args.release_sha256, args.label)
    before = source_and_tools()
    folder = P / "capture" / args.label
    folder.mkdir(parents=True, exist_ok=False)
    output = folder / "INPUT_BEFORE207.json"
    command = ["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(P / "driver/TAIL_ONLY207.py"),
               "--execute", "--worktree", str(F), "--output", str(output),
               "--contract", str(P / "TAIL_CONTRACT207.json"), "--contract-sha256", CONTRACT_SHA]
    record = {"status":"CAPTURE_STARTED_NOT_QUALIFIED","command":command,"source":before,
              "release_sha256":args.release_sha256,"exit":None,"primary_error":None,"after_errors":[],
              "no_206_acceptance_inherited":True,"bytecode_immutable":False}
    save(folder / "BEFORE.json", before)
    save(folder / "START.json", record)
    process = None
    try:
        with (folder / "capture.stdout").open("wb") as stdout, (folder / "capture.stderr").open("wb") as stderr:
            process = subprocess.Popen(command, stdout=stdout, stderr=stderr, env=ENV)
            save(folder / "PROCESS.json", {"pid":process.pid})
            record["exit"] = process.wait()
    except BaseException as error:
        record["primary_error"] = {"type":type(error).__name__,"message":str(error)}
    finally:
        if process is not None and record["exit"] is None:
            try:
                record["exit"] = process.wait()
            except BaseException as error:
                record["after_errors"].append({"wait":type(error).__name__,"message":str(error)})
        try:
            after = source_and_tools()
            require(after == before, "source/tool before-after mismatch")
            require(released(args.release, args.release_sha256, args.label) == release, "release changed")
            save(folder / "AFTER.json", after)
            record["source_tools_before_after_equal"] = True
        except BaseException as error:
            record["after_errors"].append({"type":type(error).__name__,"message":str(error)})
        record["logs"] = {}
        for name in ("capture.stdout","capture.stderr"):
            try:
                path = folder / name
                if path.exists():
                    record["logs"][name] = digest(path.read_bytes())
            except OSError as error:
                record["after_errors"].append({"artifact":name,"error":str(error)})
        if record["exit"] == 0 and record["primary_error"] is None and not record["after_errors"]:
            try:
                require(output.is_file(), "capture output missing")
                record["input_capture_sha256"] = digest(output.read_bytes())
                record["status"] = "CAPTURE_COMPLETE_AWAITING_ROOT_INPUT_QUALIFICATION"
            except (OSError, RuntimeError) as error:
                record["after_errors"].append({"capture_output":str(error)})
        save(folder / "RESULT.json", record)
    print(json.dumps({"status":record["status"],"exit":record["exit"],"result":str(folder / "RESULT.json")}))
    return 0 if record["status"] == "CAPTURE_COMPLETE_AWAITING_ROOT_INPUT_QUALIFICATION" else 1


if __name__ == "__main__":
    raise SystemExit(main())
