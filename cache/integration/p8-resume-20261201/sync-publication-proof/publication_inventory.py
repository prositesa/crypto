"""Bounded public P8 metadata comparison; never fetch Git blob payloads."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
ACCEPTED = CANON / ".cache/integration/sync-retired-worktree-20261201/scripts/sync_state.py"
EXPECTED = "ebe28fd74005fe04bc40e2f6398eced19b772d258ff97d6e119d94700a1d7a40"
METADATA = {".json", ".md", ".txt", ".patch", ".diff", ".log", ".sha256", ".csv", ".yaml", ".yml", ".toml", ".py", ".sh", ".go", ".cpp", ".hpp", ".c", ".h"}
METADATA_NAMES = {".gitignore", "CACHEDIR.TAG", "LLAMA_CPP_VERSION", "LICENSE", "NOTICE"}
LABEL = re.compile(r"(?:^|[-_])P0?8(?:[-_]|$)", re.IGNORECASE)
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
P8_SOURCE = Path("C:/Users/NSDAA/Documents/Codex/2026-12-01/test3/crypto")
FOREIGN_MEMORY = {"claude-memory/project_ai-trader-desktop.md", "claude-memory/project_pr-workflow.md"}


def local_path(state_path: str) -> Path:
    if state_path.startswith("cache/"):
        return CANON / ".cache" / Path(state_path).relative_to("cache")
    if state_path.startswith("claude-memory/"):
        return MEMORY / Path(state_path).relative_to("claude-memory")
    raise RuntimeError("unsupported explicit metadata scope")


def utc() -> str:
    return datetime.now(UTC).isoformat()


def api(endpoint: str) -> object:
    done = subprocess.run(["gh", "api", endpoint], check=True, capture_output=True)
    return json.loads(done.stdout)


def remote_ref() -> str:
    return str(api("repos/prositesa/crypto/git/ref/heads/sync-state")["object"]["sha"])


def branch_head() -> str:
    return str(api("repos/prositesa/crypto/git/ref/heads/claude/p08-lane")["object"]["sha"])


def source_head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=P8_SOURCE, check=True, capture_output=True, text=True).stdout.strip()


def tree(oid: str, *, recursive: bool = False) -> list[dict]:
    suffix = "?recursive=1" if recursive else ""
    result = api(f"repos/prositesa/crypto/git/trees/{oid}{suffix}")
    if result.get("truncated"):
        raise RuntimeError("bounded tree metadata was truncated")
    return result["tree"]


def child(oid: str, name: str) -> str:
    matches = [row for row in tree(oid) if row["path"] == name and row["type"] == "tree"]
    if len(matches) != 1:
        raise RuntimeError(f"missing or ambiguous ancestor tree: {name}")
    return matches[0]["sha"]


def policy():
    assert hashlib.sha256(ACCEPTED.read_bytes()).hexdigest() == EXPECTED
    spec = importlib.util.spec_from_file_location("accepted_sync_publication_policy", ACCEPTED)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def protected(name: str) -> bool:
    value = name.lower()
    return value.startswith("bootstrap") or "credential" in value or value.endswith((".blob", ".jsonl"))


def public_bytes(path: Path, rules) -> tuple[bytes | None, str | None]:
    if protected(path.name):
        return None, "protected/transcript name"
    reason = rules.name_reason(path.name)
    if reason:
        return None, reason
    if path.suffix.lower() not in METADATA and path.name not in METADATA_NAMES:
        return None, "outside metadata suffix scope"
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        return None, "nonregular"
    if before.st_size > rules.MAX_FILE_BYTES:
        return None, "too large"
    data = path.read_bytes()
    after = path.lstat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        return None, "changed during read"
    if reason := rules.content_reason(data, assignments=True):
        return None, reason
    return data, None


def completed(folder: Path, kind: str, rules) -> bool:
    names = ("result.json", "diagnostic.json", "diagnostic.process.json", "source.json")
    for name in names:
        path = folder / name
        if not path.is_file():
            continue
        data, reason = public_bytes(path, rules)
        if reason:
            continue
        try:
            value = json.loads(data)
        except (ValueError, TypeError):
            continue
        if isinstance(value.get("exit"), int) or value.get("terminal") is True:
            return True
        if value.get("state") == "TERMINAL" or value.get("status") in {"NOT_REQUIRED", "REFUSED"}:
            return True
    return False


def local_snapshot(rules, extras: list[str]):
    integration = CANON / ".cache/integration"
    folders = [(integration / "p8-resume-20261201", "cache/integration/p8-resume-20261201")]
    pending = []
    for kind in ("qualifications", "diagnostics"):
        parent = integration / kind
        for path in sorted(parent.iterdir()):
            if not path.is_dir() or path.is_symlink() or not LABEL.search(path.name):
                continue
            state_path = f"cache/integration/{kind}/{path.name}"
            if completed(path, kind, rules):
                folders.append((path, state_path))
            else:
                pending.append({"path": state_path, "reason": "not proven terminal; excluded from completed set"})
    rows = []
    excluded = []
    explicit = [(integration / "sync-retired-worktree-handoff-01a2302b.md", "cache/integration/sync-retired-worktree-handoff-01a2302b.md"), (integration / "sync-retired-worktree-review-20261201.json", "cache/integration/sync-retired-worktree-review-20261201.json")]
    explicit += [(local_path(name), name) for name in extras]
    for leg in ("XA", "XB"):
        label = f"QUAL-SYNC-RETIRE-7E5D-{leg}"
        explicit += [(integration / "qualifications" / label / "result.json", f"cache/integration/qualifications/{label}/result.json"), (integration / "receipts" / (label + ".json"), f"cache/integration/receipts/{label}.json")]
    explicit.append((integration / "diagnostics/DIAG-SYNC-RETIRE-BASE-76066-XB/diagnostic.json", "cache/integration/diagnostics/DIAG-SYNC-RETIRE-BASE-76066-XB/diagnostic.json"))
    # Include all metadata of our three known completed retirement runs, rather
    # than treating the earlier result/receipt sample as complete publication.
    for kind, label in (
        ("qualifications", "QUAL-SYNC-RETIRE-7E5D-XA"),
        ("qualifications", "QUAL-SYNC-RETIRE-7E5D-XB"),
        ("diagnostics", "DIAG-SYNC-RETIRE-BASE-76066-XB"),
    ):
        folder = integration / kind / label
        assert completed(folder, kind, rules)
        folders.append((folder, f"cache/integration/{kind}/{label}"))
    receipts = integration / "receipts"
    retirement_labels = ("QUAL-SYNC-RETIRE-7E5D-XA", "QUAL-SYNC-RETIRE-7E5D-XB")
    receipt_paths = [path for path in sorted(receipts.iterdir()) if path.is_file() and (LABEL.search(path.name) or any(path.name == label + ".json" or path.name.startswith(label + ".") for label in retirement_labels))]
    receipt_labels = {}
    for path in receipt_paths:
        if path.suffix != ".json":
            continue
        data, reason = public_bytes(path, rules)
        if reason:
            continue
        try:
            value = json.loads(data)
        except (ValueError, TypeError):
            continue
        if "state" in value or "exit" in value:
            receipt_labels[path.name[:-5]] = value.get("state") == "TERMINAL" or isinstance(value.get("exit"), int)
    for path in receipt_paths:
        label = next((name for name in sorted(receipt_labels, key=len, reverse=True) if path.name == name + ".json" or path.name.startswith(name + ".")), None)
        if label is not None and receipt_labels[label]:
            explicit.append((path, "cache/integration/receipts/" + path.name))
        else:
            pending.append({"path":"cache/integration/receipts/" + path.name,"reason":"receipt not proven terminal; excluded from completed set"})

    def add(path: Path, state_path: str):
        try:
            data, reason = public_bytes(path, rules)
        except OSError as error:
            excluded.append({"path": state_path, "reason": type(error).__name__})
            return
        if reason:
            excluded.append({"path": state_path, "reason": reason})
            return
        oid = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        info = path.lstat()
        rows.append({"path": state_path, "oid": oid, "bytes": len(data), "mtime_ns": info.st_mtime_ns})

    for root, prefix in folders:
        stack = [(root, prefix)]
        while stack:
            current, state_path = stack.pop()
            with os.scandir(current) as entries:
                for entry in sorted(entries, key=lambda item: item.name):
                    path = Path(entry.path)
                    key = f"{state_path}/{entry.name}"
                    if entry.is_dir(follow_symlinks=False):
                        reason = rules.dir_reason(entry.name, top_of_cache=False)
                        if reason or path.with_name(path.name + ".zip").is_file():
                            excluded.append({"path": key + "/", "reason": reason or "extracted archive copy"})
                        else:
                            stack.append((path, key))
                    else:
                        add(path, key)
    for path, state_path in explicit:
        add(path, state_path)
    unique = {row["path"]: row for row in rows}
    return sorted(unique.values(), key=lambda row: row["path"]), folders, excluded, pending


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra-paths", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--verify-frozen", action="store_true")
    args = parser.parse_args()
    rules = policy()
    extras = json.loads(args.extra_paths.read_text(encoding="utf-8")) if args.extra_paths else []
    observed = utc()
    if args.verify_frozen:
        saved_raw, reason = public_bytes(args.output, rules)
        assert reason is None
        saved = json.loads(saved_raw)
        assert saved.get("frozen") is True
        local = [{key: row[key] for key in ("path", "oid", "bytes", "mtime_ns")} for row in saved["rows"]]
        manifest_path = "cache/" + args.output.relative_to(CANON / ".cache").as_posix()
        local.append({"path":manifest_path,"oid":hashlib.sha1(f"blob {len(saved_raw)}\0".encode() + saved_raw).hexdigest(),"bytes":len(saved_raw),"mtime_ns":args.output.stat().st_mtime_ns})
        excluded, pending = saved["excluded"], saved["not_proven_terminal"]
    else:
        if args.output.exists():
            assert json.loads(args.output.read_text(encoding="utf-8")).get("frozen") is not True
        local, folders, excluded, pending = local_snapshot(rules, extras)
    source_before = source_head()
    branch_before = branch_head()
    pinned = remote_ref()
    root = api(f"repos/prositesa/crypto/git/commits/{pinned}")["tree"]["sha"]
    integration_oid = child(child(root, "cache"), "integration")
    integration = {row["path"]: row for row in tree(integration_oid)}
    remote = {}
    grouped = {}
    for row in local:
        if row["path"].startswith("claude-memory/"):
            continue
        rest = row["path"].removeprefix("cache/integration/")
        first, separator, tail = rest.partition("/")
        grouped.setdefault(first, []).append((tail if separator else "", row["path"]))
    for first, targets in grouped.items():
        head = integration.get(first)
        if head is None:
            continue
        if head["type"] == "blob":
            remote[f"cache/integration/{first}"] = head
            continue
        if first in {"qualifications", "diagnostics", "receipts"}:
            direct = {row["path"]: row for row in tree(head["sha"])}
            nested = {}
            for tail, full in targets:
                name, sep, remainder = tail.partition("/")
                item = direct.get(name)
                if not item:
                    continue
                if not sep:
                    remote[full] = item
                elif item["type"] == "tree":
                    nested.setdefault(name, item["sha"])
            for name, oid in nested.items():
                for item in tree(oid, recursive=True):
                    if item["type"] == "blob":
                        remote[f"cache/integration/{first}/{name}/{item['path']}"] = item
        else:
            for item in tree(head["sha"], recursive=True):
                if item["type"] == "blob":
                    remote[f"cache/integration/{first}/{item['path']}"] = item
    memory_targets = [row for row in local if row["path"].startswith("claude-memory/")]
    if memory_targets:
        memory_tree = {row["path"]: row for row in tree(child(root, "claude-memory"))}
        for row in memory_targets:
            item = memory_tree.get(row["path"].removeprefix("claude-memory/"))
            if item and item["type"] == "blob":
                remote[row["path"]] = item
    for row in local:
        match = remote.get(row["path"])
        row["remote_oid"] = match.get("sha") if match else None
        row["remote_bytes"] = match.get("size") if match else None
        row["snapshot_status"] = "MATCH" if match and row["oid"] == match["sha"] and row["bytes"] == match.get("size") else "MISSING" if match is None else "DIFFERS"
        path = local_path(row["path"])
        current, reason = public_bytes(path, rules)
        row["current_status"] = "UNCHANGED" if reason is None and hashlib.sha1(f"blob {len(current)}\0".encode() + current).hexdigest() == row["oid"] else "CHANGED_OR_UNAVAILABLE"
    reread = remote_ref()
    branch_after = branch_head()
    source_after = source_head()
    foreign_rows = [row for row in local if row["path"] in FOREIGN_MEMORY]
    local = [row for row in local if row["path"] not in FOREIGN_MEMORY]
    result = {"format":"p8.publication-inventory.v1", "owner":"Root01a2302b/sync_retirement_execution", "observed_utc":observed, "completed_utc":utc(), "frozen":args.freeze, "remote_ref":pinned, "remote_ref_after":reread, "remote_ref_unchanged":pinned == reread, "source_branch":{"ref":"refs/heads/claude/p08-lane", "local_before":source_before, "local_after":source_after, "remote_before":branch_before, "remote_after":branch_after, "stable_public_head":source_before == source_after == branch_before == branch_after}, "scope":"public metadata/source evidence under p8-resume-20261201 plus proven-terminal P8 qualification/diagnostic records, P8 receipts, all metadata of the three explicit completed PR253 retirement runs and their receipts, and explicit related records; binary Git objects, model blob names and partial downloads are outside this metadata scope", "blob_payloads_fetched":False, "archives_or_weights_read":False, "rows":local, "excluded":excluded, "not_proven_terminal":pending}
    result["foreign_scope"] = {"reason":"Shared project/workflow memory may continue changing under other owners; these observations are separate from the owned publication target and never establish all-global-current", "rows":foreign_rows if not args.verify_frozen else saved.get("foreign_scope",{}).get("rows",[]), "current_rechecked":not args.verify_frozen}
    if not args.verify_frozen:
        if args.freeze:
            assert pinned == reread and result["source_branch"]["stable_public_head"]
            assert all(row["current_status"] == "UNCHANGED" for row in local)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    counts = {key:sum(row["snapshot_status"] == key for row in local) for key in ("MATCH", "MISSING", "DIFFERS")}
    verification_checks = None
    if args.verify_frozen:
        frozen_source = saved["source_branch"]
        frozen_head = frozen_source["local_before"]
        verification_checks = {
            "remote_ref_unchanged": pinned == reread,
            "source_is_stable_public": result["source_branch"]["stable_public_head"],
            "source_matches_frozen_head": frozen_source["stable_public_head"] is True and all(head == frozen_head for head in (source_before, source_after, branch_before, branch_after)),
            "local_rows_unchanged": all(row["current_status"] == "UNCHANGED" for row in local),
            "all_rows_published": all(row["snapshot_status"] == "MATCH" for row in local),
        }
    print(json.dumps({"output":str(args.output), "read_only":args.verify_frozen, "frozen":args.freeze or args.verify_frozen, "remote_ref":pinned, "remote_ref_unchanged":pinned == reread, "source_branch":result["source_branch"], "verification_checks":verification_checks, "rows":len(local), "counts":counts, "current_changed":sum(row["current_status"] != "UNCHANGED" for row in local), "excluded":len(excluded), "not_terminal":pending, "remaining":[row for row in local if row["snapshot_status"] != "MATCH" or row["current_status"] != "UNCHANGED"], "foreign_scope":result["foreign_scope"]}))
    if verification_checks is not None and not all(verification_checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
