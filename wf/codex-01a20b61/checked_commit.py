"""Fail-fast owned commit/push orchestration; never reset or discard a failed stage."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


def checked(repo, arguments, runner=subprocess.run):
    return runner(
        ["git", "-C", str(repo), *arguments],
        check=True, capture_output=True,
    )


def pipeline(repo, message, files, destination=None, runner=subprocess.run, *, expected_head=None, preflight=None):
    if expected_head is not None:
        actual = checked(repo, ["rev-parse", "HEAD"], runner).stdout.decode().strip()
        if actual != expected_head:
            raise RuntimeError("Source HEAD moved before the checked commit")
    if preflight is not None:
        if expected_head is None:
            raise RuntimeError("A preflight requires an exact expected HEAD")
        runner(
            [sys.executable, "-I", str(preflight), "--repo", str(repo), "--head", expected_head],
            check=True, capture_output=True,
        )
    names = checked(repo, ["diff", "--cached", "--name-only", "-z"], runner).stdout
    staged = set(names.decode("utf-8").split("\0")) - {""}
    if not staged.issubset(set(files)):
        raise RuntimeError("Preserve staged paths outside the explicit owned file list")
    checked(repo, ["diff", "--check"], runner)
    checked(repo, ["add", "--", *files], runner)
    checked(repo, ["diff", "--cached", "--check"], runner)
    names = checked(repo, ["diff", "--cached", "--name-only", "-z"], runner).stdout
    staged = set(names.decode("utf-8").split("\0")) - {""}
    if not staged or not staged.issubset(set(files)):
        raise RuntimeError("Expected only explicit owned staged paths")
    if any(name.startswith(("src/", "tests/", "deploy/", "scripts/")) for name in staged) and "docs/HANDOFF.md" not in staged:
        raise RuntimeError("A source/result commit needs current HANDOFF evidence in the same commit")
    if destination in {"main", "HEAD:main", "HEAD:refs/heads/main"} and any(not name.startswith("docs/") for name in staged):
        raise RuntimeError("This coordination shortcut permits docs only on main")
    checked(repo, ["commit", "-m", message], runner)
    if destination is not None:
        if destination.startswith("-") or any(char.isspace() for char in destination):
            raise RuntimeError("Unexpected explicit push destination")
        checked(repo, ["push", "origin", destination], runner)


def self_test():
    files = ["docs/HANDOFF.md", "docs/fixture.txt"]
    for failing in (["diff", "--check"], ["diff", "--cached", "--check"], ["commit", "-m", "probe"]):
        calls = []

        def fake(argv, *, check, capture_output):
            operation = argv[3:]
            calls.append(operation)
            if operation == failing:
                if check:
                    raise subprocess.CalledProcessError(1, argv)
                return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"")
            output = b"docs/HANDOFF.md\0docs/fixture.txt\0" if "--name-only" in operation else b""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr=b"")

        try:
            pipeline(Path("declared-tool-test"), "probe", files, "HEAD:main", fake)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("A native failure did not stop the dependent commit/push")
        if any(call[:1] == ["push"] for call in calls):
            raise AssertionError("Push ran after a failed native step")
        if failing[:1] != ["commit"] and any(call[:1] == ["commit"] for call in calls):
            raise AssertionError("Commit ran after failed proof/whitespace validation")
    calls = []

    def failed_proof(argv, *, check, capture_output):
        calls.append(argv)
        if argv[0] != "git":
            raise subprocess.CalledProcessError(19, argv, output=b"declared proof failed")
        return subprocess.CompletedProcess(argv, 0, stdout=b"declared-head\n", stderr=b"")

    try:
        pipeline(Path("declared-tool-only"), "probe", files, "HEAD:main", failed_proof,
                 expected_head="declared-head", preflight=Path("declared-proof.py"))
    except subprocess.CalledProcessError as error:
        assert error.returncode == 19
    else:
        raise AssertionError("Failed external proof did not stop the pipeline")
    if any(argv[0] == "git" and argv[3:4] in (["add"], ["commit"], ["push"]) for argv in calls):
        raise AssertionError("A mutation ran after failed external proof")
    print(json.dumps({"workflow_only": True, "product_code_imported": False, "failure_barriers": 4, "status": "GREEN"}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--message")
    parser.add_argument("--push")
    parser.add_argument("--expected-head")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.repo is None or not args.message or not args.files or not args.expected_head:
        parser.error("repo/message/expected-head and explicit owned paths are required")
    repo = args.repo.resolve(strict=True)
    common = checked(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"]).stdout.decode().strip()
    if Path(common).resolve() != Path("C:/Users/NSDAA/CRYPTO/.git").resolve():
        raise RuntimeError("Expected this session's canonical CRYPTO repository")
    if any(Path(name).is_absolute() or ".." in Path(name).parts or ".git" in Path(name).parts for name in args.files):
        raise RuntimeError("Expected explicit repository-relative owned paths")
    pipeline(repo, args.message, args.files, args.push,
             expected_head=args.expected_head, preflight=args.preflight)
    print(json.dumps({"status": "COMMITTED", "head": checked(repo, ["rev-parse", "HEAD"]).stdout.decode().strip()}))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(json.dumps({"status": "REFUSED_DEPENDENT_STEPS_STOPPED", "exit": error.returncode, "operation": error.cmd[3:4]}))
        sys.exit(error.returncode)
