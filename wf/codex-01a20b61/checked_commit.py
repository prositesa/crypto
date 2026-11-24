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


def pipeline(repo, message, files, destination=None, runner=subprocess.run):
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
    print(json.dumps({"workflow_only": True, "product_code_imported": False, "failure_barriers": 3, "status": "GREEN"}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--message")
    parser.add_argument("--push")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.repo is None or not args.message or not args.files:
        parser.error("repo/message and explicit owned paths are required")
    repo = args.repo.resolve(strict=True)
    common = checked(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"]).stdout.decode().strip()
    if Path(common).resolve() != Path("C:/Users/NSDAA/CRYPTO/.git").resolve():
        raise RuntimeError("Expected this session's canonical CRYPTO repository")
    if any(Path(name).is_absolute() or ".." in Path(name).parts or ".git" in Path(name).parts for name in args.files):
        raise RuntimeError("Expected explicit repository-relative owned paths")
    pipeline(repo, args.message, args.files, args.push)
    print(json.dumps({"status": "COMMITTED", "head": checked(repo, ["rev-parse", "HEAD"]).stdout.decode().strip()}))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(json.dumps({"status": "REFUSED_DEPENDENT_STEPS_STOPPED", "exit": error.returncode, "operation": error.cmd[3:4]}))
        sys.exit(error.returncode)
