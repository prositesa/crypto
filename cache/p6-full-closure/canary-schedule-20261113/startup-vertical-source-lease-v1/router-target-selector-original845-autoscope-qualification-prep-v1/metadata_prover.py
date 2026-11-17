"""PREPARED ONLY. Metadata eligibility; never runs/copies original845/42 or tests."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys

DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], env=ENV, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identifier(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise RuntimeError("HOLD expected immutable OID")
    return value


def safe_name(name):
    # The unmodified42 parser uses line/tab records and literal Git pathspecs.
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
        raise RuntimeError("HOLD unsupported name or wildcard")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved.update("COM" + str(i) for i in range(1, 10))
    reserved.update("LPT" + str(i) for i in range(1, 10))
    for part in name.split("/"):
        if part in ("", ".", "..") or part.endswith(".") or part.split(".", 1)[0].upper() in reserved:
            raise RuntimeError("HOLD ambiguous path")
    if name.rsplit("/", 1)[-1].casefold() == "bootstrap.toml":
        raise RuntimeError("HOLD protected name")
    return name


def rows(wt, ref):
    raw = git(wt, "ls-tree", "-r", "-z", identifier(ref))
    if not raw or not raw.endswith(b"\0"):
        raise RuntimeError("HOLD incomplete tree metadata")
    result, folded = {}, set()
    for record in raw[:-1].split(b"\0"):
        header, path = record.split(b"\t", 1)
        mode, kind, oid = header.decode("ascii").split()
        name = safe_name(path.decode("utf-8"))
        identifier(oid)
        if mode not in ("100644", "100755") or kind != "blob" or oid == DENIED:
            raise RuntimeError("HOLD protected or unsupported object")
        if name in result or name.casefold() in folded:
            raise RuntimeError("HOLD ambiguous tree name")
        result[name] = (mode, oid)
        folded.add(name.casefold())
    return result


def raw_changes(wt, *args):
    raw = git(wt, *args)
    if raw and not raw.endswith(b"\0"):
        raise RuntimeError("HOLD truncated raw changes")
    tokens, parsed, offset = raw.split(b"\0"), [], 0
    while offset < len(tokens) - 1:
        header = tokens[offset].lstrip(b"\n")
        offset += 1
        if not header.startswith(b":") or offset >= len(tokens) - 1:
            raise RuntimeError("HOLD incomplete history metadata")
        fields = header[1:].decode("ascii").split()
        name = safe_name(tokens[offset].decode("utf-8"))
        offset += 1
        # This route qualifies only actual four-path M-only206 history. Any
        # rename candidate or other topology needs a new proof, never exclusion.
        if len(fields) != 5 or fields[4] != "M" or fields[0] != fields[1]:
            raise RuntimeError("HOLD non-M history requires separate rename proof")
        for oid in fields[2:4]:
            identifier(oid)
            if oid == DENIED:
                raise RuntimeError("HOLD protected historical object")
        parsed.append((*fields, name))
    return raw, parsed


def qualify(wt, contract):
    head = identifier(git(wt, "rev-parse", "HEAD").decode().strip())
    origin = identifier(git(wt, "rev-parse", "origin/main").decode().strip())
    base = identifier(git(wt, "merge-base", origin, head).decode().strip())
    tree = identifier(git(wt, "rev-parse", head + "^{tree}").decode().strip())
    if (head, origin, base, tree) != tuple(contract[k] for k in ("head", "origin_main", "merge_base", "tree")):
        raise RuntimeError("HOLD actual default/source differs from frozen contract")
    current, baseline = rows(wt, head), rows(wt, base)
    if len(current) != contract["count"] or set(current) != set(baseline):
        raise RuntimeError("HOLD current/base file universe changed")
    expected = sorted(name for name in current if current[name] != baseline[name])
    if expected != sorted(contract["expected_changed_paths"]) or len(expected) != 4 or "docs/HANDOFF.md" not in expected:
        raise RuntimeError("HOLD not exact owned source3 plus HANDOFF")
    diff_raw, changed = raw_changes(wt, "diff", "--no-renames", "--raw", "-z", "--no-abbrev", base, head)
    if sorted(r[5] for r in changed) != expected:
        raise RuntimeError("HOLD changed set mismatch")
    for old_mode, new_mode, old_oid, new_oid, _status, name in changed:
        if baseline[name] != (old_mode, old_oid) or current[name] != (new_mode, new_oid):
            raise RuntimeError("HOLD changed-row identity mismatch")
    history_raw, history = raw_changes(wt, "log", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=", base + ".." + head)
    # All range commit trees and immediate parent trees cover objects a default
    # rename detector could inspect, even beyond changed_sha's selected paths.
    commits = git(wt, "rev-list", "--parents", base + ".." + head).decode().splitlines()
    closure = {head, base}
    for line in commits:
        closure.update(identifier(value) for value in line.split())
    for ref in closure:
        rows(wt, ref)
    for row in history:
        if row[5] not in expected:
            raise RuntimeError("HOLD unaccounted history path")
    # Match complete current stage0 index before any future status/body reading.
    stage_raw = git(wt, "ls-files", "--stage", "-z")
    index = {}
    for entry in stage_raw.rstrip(b"\0").split(b"\0"):
        fields, path = entry.split(b"\t", 1)
        mode, oid, stage = fields.decode().split()
        name = safe_name(path.decode("utf-8"))
        if stage != "0" or oid == DENIED or name in index:
            raise RuntimeError("HOLD unsupported current index")
        index[name] = (mode, oid)
    if index != current:
        raise RuntimeError("HOLD index is not frozenHEAD")
    return {"head": head, "origin_main": origin, "merge_base": base, "tree": tree,
            "count": len(current), "changed": expected, "history_rows": len(history),
            "tree_closure": sorted(closure), "history_sha256": sha(history_raw),
            "diff_sha256": sha(diff_raw), "stage_sha256": sha(stage_raw),
            "state": "METADATA_ELIGIBILITY_ONLY_NOT_PG_OR_PHYSICAL_QUALIFICATION"}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Prepared future metadata prover: WORKTREE CONTRACT.json")
    contract = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result = qualify(sys.argv[1], contract)
    # Metadata success never substitutes for actualfullPG or original845's
    # immutablephysical receipt. Root must qualify the actualreceipt schema.
    result["next_required"] = "Root exact actualFULLPG receipt/source qualification and fullphysical-before proof, then unchanged845/42 sibling invocation"
    print(json.dumps(result, indent=2))
