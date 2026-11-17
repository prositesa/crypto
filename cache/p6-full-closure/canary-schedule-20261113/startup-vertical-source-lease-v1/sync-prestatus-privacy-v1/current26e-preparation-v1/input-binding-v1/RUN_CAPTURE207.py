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
F = R / ".cache/p56-sync-prestatus-cut207-26e"
P206 = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1/formal-v2"
E = P.parent
HEAD = "34324696eb8c6ef037863ff17c610078d63f221a"
TREE = "e01dcd4a6e9c53efe274f7e83e5554478cdd8ebc"
INDEX = "791d33c3dcc73c9c0060f4d17920619b26db1d5960a7a7016e7eb127eeab2f3a"
CONTRACT_SHA = "f58adebeaa482834981a26d1d3473ebc1e4d967fb115cf22d96dd6f1ce4cf9b3"
LEASE_SHA = "726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5"
PINS = {
    P / "DELEGATED_INPUTS.py": "5d6e4a2d987ffad9d6f08a5aee9b1dbef3f1346fff0e0ea1d040804fbd8f235c",
    P / "driver/TAIL_ONLY207.py": "b35f68976df75ee99da58449a7ca93754ef5ac8ce82e07e025bdc120ba3ff888",
    P / "root-binding-review-v1/RESULT.json": "9c24215199cf23bedf7a4c1a058cd10628c2af18042ba94612189a930cb6c86c",
    P / "TAIL_CONTRACT207.json": CONTRACT_SHA,
    P206 / "STATIC_INPUT_LEASE.json": LEASE_SHA,
    E / "RAW.json": "79e911dfed61c25fbff4d91ee3c2154353ee45fda971c67897f62a4c7e173637",
    E / "RESULT.json": "c42415ca68acedde294e9d8c0317fe9d7c174869a46f63fce28fdb7ff0cb8751",
    P / "GIT_DELEGATION207.json": "a47bd637c9ba0c7f66f3f6508b36e3322631b96137a7da54f00d699703e0d975",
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
    raw_rows = json.loads((E / "RAW.json").read_text(encoding="utf-8"))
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
    require(terminal.get("source", {}).get("head") == "41a7dcedfafbb21a93f618e206925989a8153444"
            and terminal.get("source", {}).get("tree") == "b8a630efb05eee4eac333963ae540b37483fa6bd", "PG206 terminal source differs")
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
