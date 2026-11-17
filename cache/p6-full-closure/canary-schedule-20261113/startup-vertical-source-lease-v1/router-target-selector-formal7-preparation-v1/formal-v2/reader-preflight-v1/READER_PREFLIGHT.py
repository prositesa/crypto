"""Metadata subcheck for the original PR206 pre-gate reader closure.

This is not a pre-gate, a physical-source proof, or standalone reader admission.
It emits metadata only; Git's default rename machinery may inspect object
contents, after every endpoint and parent tree has been screened.  No explicit
blob-output command is used.  A reviewed current-source contract and
--execute are required by the CLI.  Inert controls inject a fake Git runner.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess

P = Path(__file__).parent
R = Path("C:/Users/NSDAA/CRYPTO")
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
ORIGINAL_PROVER = "e5a24516baa48d5e15f7ba9ae020652cce7d1995adc1c5f48b47b01d4aa053c6"
SOURCE3 = frozenset({
    "scripts/linux_gate.py",
    "tests/unit/scaffold/test_linux_gate.py",
    "tests/unit/scaffold/test_linux_gate_router.py",
})
DOCUMENTS = frozenset({
    "AGENTS.md", "docs/HANDOFF.md", "docs/spec/readme-answers.md",
    "docs/spec/mistakes-ledger.md", "docs/evidence/phase-5/report.md",
})


class Refusal(RuntimeError):
    pass


def need(condition, reason):
    if not condition:
        raise Refusal(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def oid(value):
    need(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value), "invalid immutable OID")
    return value


def name(value):
    # Original42 consumes line/tab records and literal Git pathspecs.
    need(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_./-]+", value), "unsupported name")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved |= {prefix + str(i) for prefix in ("COM", "LPT") for i in range(1, 10)}
    for part in value.split("/"):
        need(part not in ("", ".", "..") and not part.endswith((".", " "))
             and part.split(".", 1)[0].upper() not in reserved, "ambiguous name")
    need(value.rsplit("/", 1)[-1].casefold() != "bootstrap.toml", "protected name")
    return value


def tree_rows(raw, *, index=False):
    need(isinstance(raw, bytes) and raw and raw.endswith(b"\0") and b"\0\0" not in raw, "incomplete tree/index metadata")
    rows, folded = {}, set()
    for record in raw[:-1].split(b"\0"):
        try:
            header, raw_name = record.split(b"\t", 1)
            first, second, third = header.decode("ascii").split()
            mode, kind, object_id = (first, "blob", second) if index else (first, second, third)
            path = name(raw_name.decode("utf-8"))
        except (ValueError, UnicodeError) as error:
            raise Refusal("malformed tree/index metadata") from error
        need(not index or third == "0", "index is not stage zero")
        oid(object_id)
        need(mode in ("100644", "100755") and kind == "blob", "unsupported object type")
        need(object_id != DENIED, "protected object")
        need(path not in rows and path.casefold() not in folded, "ambiguous tree path")
        rows[path] = (mode, object_id)
        folded.add(path.casefold())
    return rows


def change_header(header, path):
    need(header.startswith(b":"), "missing raw header")
    try:
        fields = header[1:].decode("ascii").split()
    except UnicodeError as error:
        raise Refusal("non-ASCII raw header") from error
    need(len(fields) == 5, "unsupported raw header")
    old_mode, new_mode, old_oid, new_oid, status_code = fields
    name(path)
    oid(old_oid)
    oid(new_oid)
    need(old_oid != DENIED and new_oid != DENIED, "protected history object")
    need(old_mode == new_mode and old_mode in ("100644", "100755") and status_code == "M",
         "non-M history needs separate qualification")
    return old_mode, new_mode, old_oid, new_oid, status_code, path


def raw_changes(raw):
    if not raw:
        return []
    need(raw.endswith(b"\0"), "truncated raw changes")
    tokens, rows, offset = raw.split(b"\0"), [], 0
    while offset < len(tokens) - 1:
        header = tokens[offset].lstrip(b"\n")
        offset += 1
        need(offset < len(tokens) - 1, "missing raw path")
        try:
            path = tokens[offset].decode("utf-8")
        except UnicodeError as error:
            raise Refusal("invalid raw path encoding") from error
        offset += 1
        rows.append(change_header(header, path))
    return rows


def original_log_rows(raw):
    rows = []
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError as error:
        raise Refusal("non-ASCII original log metadata") from error
    for line in lines:
        if not line:
            continue
        need(line.count("\t") == 1, "unexpected original log record")
        header, path = line.split("\t")
        rows.append(change_header(header.encode("ascii"), path))
    return rows


def original_names(raw):
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError as error:
        raise Refusal("non-ASCII original diff names") from error
    need(not raw or raw.endswith(b"\n"), "truncated original diff names")
    result = [name(line) for line in lines]
    need(len(result) == len(set(result)), "duplicate original diff name")
    return result


def validate_contract(contract):
    need(isinstance(contract, dict), "contract is not an object")
    for key in ("head", "tree", "origin_main", "merge_base"):
        oid(contract[key])
    need(type(contract["count"]) is int and contract["count"] > 0, "invalid count")
    expected = contract["expected_changed_paths"]
    documents = contract["qualified_document_paths"]
    need(isinstance(expected, list) and len(expected) == len(set(expected)), "invalid changed paths")
    need(isinstance(documents, list) and len(documents) == len(set(documents)), "invalid qualified documents")
    need(set(documents) <= DOCUMENTS, "unqualified document nomination")
    need(SOURCE3 <= set(expected) and "docs/HANDOFF.md" in expected, "source3/HANDOFF missing")
    need(set(expected) <= SOURCE3 | set(documents), "changed path outside claimed scope")
    for path in expected + documents:
        name(path)
    return set(expected), SOURCE3 | set(documents)


def context(git):
    head = oid(git("rev-parse", "HEAD").decode("ascii").strip())
    origin = oid(git("rev-parse", "origin/main").decode("ascii").strip())
    base = oid(git("merge-base", origin, head).decode("ascii").strip())
    tree = oid(git("rev-parse", head + "^{tree}").decode("ascii").strip())
    raw_index = git("ls-files", "--stage", "-z")
    index = tree_rows(raw_index, index=True)
    return {"head": head, "origin_main": origin, "merge_base": base, "tree": tree,
            "index_sha256": digest(raw_index), "index": index}


def evaluate(git, contract):
    result = {"status": "HOLD", "primary_error": None, "finalization_errors": [],
              "tree_closure": [], "raw_records": {}, "standalone_C0": False,
              "limitations": ["No physical RAW/untracked/reparse proof", "No external tool/config/plugin/Rsrc proof",
                              "No PG or original845 permission; default Git rename readers are screened, not independently attested"]}
    before = None
    try:
        expected, history_allowed = validate_contract(contract)
        before = context(git)
        need(all(before[key] == contract[key] for key in ("head", "tree", "origin_main", "merge_base")), "source/default context differs")
        head, base = before["head"], before["merge_base"]
        range_name = base + ".." + head
        raw_commits = git("rev-list", "--parents", range_name)
        need(raw_commits and raw_commits.endswith(b"\n"), "truncated revision metadata")
        try:
            commit_lines = raw_commits.decode("ascii").splitlines()
        except UnicodeError as error:
            raise Refusal("invalid revision metadata") from error
        closure = {head, base}
        seen_commits = set()
        for line in commit_lines:
            fields = line.split()
            need(fields, "empty revision row")
            need(fields[0] not in seen_commits, "duplicate revision row")
            seen_commits.add(fields[0])
            closure.update(oid(value) for value in fields)
        need(head in seen_commits, "source HEAD absent from revision range")
        trees = {}
        # Crucial order: every range and parent tree is screened before Git may
        # perform rename detection for either original default diff/log call.
        for ref in sorted(closure):
            raw = git("ls-tree", "-r", "-z", ref)
            trees[ref] = tree_rows(raw)
            result["tree_closure"].append({"commit": ref, "count": len(trees[ref]), "metadata_sha256": digest(raw)})
        current, baseline = trees[head], trees[base]
        need(len(current) == contract["count"] and set(current) == set(baseline), "current/base universe changed")
        need(before["index"] == current, "index is not source HEAD")
        actual = {path for path in current if current[path] != baseline[path]}
        need(actual == expected, "actual changed set differs from reviewed contract")
        no_rename_diff = git("diff", "--no-renames", "--raw", "-z", "--no-abbrev", base, head)
        default_diff = git("diff", "--raw", "-z", "--no-abbrev", base, head)
        diff_rows = raw_changes(no_rename_diff)
        need(raw_changes(default_diff) == diff_rows, "default diff changes rename/read scope")
        need(len(diff_rows) == len(expected) and {row[5] for row in diff_rows} == expected, "raw diff differs from changed set")
        for old_mode, new_mode, old_oid, new_oid, _, path in diff_rows:
            need(baseline[path] == (old_mode, old_oid) and current[path] == (new_mode, new_oid), "raw diff endpoint mismatch")
        no_rename_log = git("log", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=", range_name)
        default_log = git("log", "--raw", "-z", "--no-abbrev", "--format=", range_name)
        original_log = git("log", "--raw", "--no-abbrev", "--format=", range_name)
        history = raw_changes(no_rename_log)
        need(raw_changes(default_log) == history and original_log_rows(original_log) == history,
             "original/default history changes read scope")
        need(all(row[5] in history_allowed for row in history), "unowned history path")
        diff_names = git("diff", "--name-only", "--diff-filter=AMR", base, head)
        need(set(original_names(diff_names)) == expected, "original name parser differs")
        result["raw_records"] = {key: {"sha256": digest(raw), "bytes": len(raw)} for key, raw in {
            "rev_list": raw_commits, "diff_no_renames": no_rename_diff, "diff_default": default_diff,
            "log_no_renames": no_rename_log, "log_default_z": default_log,
            "log_original": original_log, "diff_original_names": diff_names,
        }.items()}
        result.update({"source": {key: before[key] for key in ("head", "tree", "origin_main", "merge_base")},
                       "count": len(current), "changed": sorted(actual), "history_rows": len(history)})
    except (Refusal, KeyError, ValueError, TypeError, UnicodeError, OSError, subprocess.CalledProcessError) as error:
        result["primary_error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        if before is not None:
            try:
                after = context(git)
                result["context_before"] = {key: value for key, value in before.items() if key != "index"}
                result["context_after"] = {key: value for key, value in after.items() if key != "index"}
                need(after == before, "HEAD/origin/base/tree/index changed during metadata qualification")
            except (Refusal, KeyError, ValueError, TypeError, UnicodeError, OSError, subprocess.CalledProcessError) as error:
                result["finalization_errors"].append({"type": type(error).__name__, "message": str(error)})
    if result["primary_error"] is None and not result["finalization_errors"] and before is not None:
        result["status"] = "METADATA_ELIGIBLE_ONLY_NOT_C0_OR_PG"
    return result


class MetadataGit:
    def __init__(self, worktree, output):
        self.worktree = str(worktree)
        self.output = output
        self.calls = []

    def __call__(self, *args):
        # No show, cat-file, status, config, checkout or worktree operation.
        need(args[0] in {"rev-parse", "merge-base", "ls-files", "rev-list", "ls-tree", "diff", "log"}, "not a metadata command")
        process = subprocess.run(["git", "-C", self.worktree, *args],
                                 env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ordinal = len(self.calls) + 1
        (self.output / f"metadata-{ordinal:03d}.stdout").write_bytes(process.stdout)
        (self.output / f"metadata-{ordinal:03d}.stderr").write_bytes(process.stderr)
        self.calls.append({"argv": list(args), "exit": process.returncode,
                           "stdout_sha256": digest(process.stdout), "stderr_sha256": digest(process.stderr)})
        need(process.returncode == 0, "metadata Git command failed")
        return process.stdout


def read_contract(path):
    need(path.is_absolute() and path.is_relative_to(P), "contract must be in this reviewed preparation directory")
    relative = path.relative_to(P)
    leaf = P
    for part in relative.parts:
        name(part)
        leaf = leaf / part
        info = leaf.lstat()
        need(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse contract")
    need(relative.parts and stat.S_ISREG(info.st_mode), "contract is not a regular file")
    raw = path.read_bytes()
    contract = json.loads(raw)
    need(contract.get("status") == "REVIEWED_CURRENT_METADATA_CONTRACT"
         and contract.get("helper_sha256") == digest(Path(__file__).read_bytes())
         and contract.get("original_prover_sha256") == ORIGINAL_PROVER, "contract/helper review missing")
    validate_contract(contract)
    return contract, raw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--worktree", type=Path)
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--label")
    args = parser.parse_args()
    if not args.execute:
        raise SystemExit("PREPARATION ONLY: --execute plus reviewed current contract required")
    need(args.worktree is not None and args.worktree.is_absolute()
         and args.worktree.parent == R / ".claude/worktrees", "unsupported source worktree")
    name(args.worktree.name)
    need(args.contract is not None and args.label is not None and re.fullmatch(r"[A-Za-z0-9_-]+", args.label), "missing contract/label")
    contract, contract_raw = read_contract(args.contract)
    helper_before = Path(__file__).read_bytes()
    output = P / "results" / args.label
    output.mkdir(parents=True, exist_ok=False)
    runner = MetadataGit(args.worktree, output)
    result = evaluate(runner, contract)
    try:
        contract_after, raw_after = read_contract(args.contract)
        need(raw_after == contract_raw and contract_after == contract, "contract changed during qualification")
        need(Path(__file__).read_bytes() == helper_before, "helper changed during qualification")
    except (Refusal, KeyError, ValueError, TypeError, UnicodeError, OSError) as error:
        result["finalization_errors"].append({"type": type(error).__name__, "message": str(error)})
        result["status"] = "HOLD"
    result["helper_sha256"] = digest(helper_before)
    result["contract_sha256"] = digest(contract_raw)
    result["original_prover_sha256"] = ORIGINAL_PROVER
    result["calls"] = runner.calls
    (output / "RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": result["status"], "result": str(output / "RESULT.json")}))
    return 0 if result["status"] == "METADATA_ELIGIBLE_ONLY_NOT_C0_OR_PG" else 1


if __name__ == "__main__":
    raise SystemExit(main())
