"""Selective explicit-path publication proof; run only after root's final sync."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
APPROVED_MEMORY = {
    MEMORY / "MEMORY.md": "claude-memory/MEMORY.md",
    MEMORY / "project_ai-trader-desktop.md": "claude-memory/project_ai-trader-desktop.md",
}
FORBIDDEN = {".git", ".aws", ".ssh", ".gnupg", ".azure", ".venv", ".codex", ".claude",
             "secrets", "credentials"}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT,
        capture_output=True, check=True, timeout=30,
    ).stdout


def metadata(raw: bytes | None) -> dict[str, object] | None:
    return None if raw is None else {"bytes": len(raw), "sha256": sha(raw)}


def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate input JSON key")
        result[key] = value
    return result


def allowed(item: object) -> tuple[Path, str, str]:
    if not isinstance(item, dict) or set(item) != {"localPath", "referenceKind", "gitPath"}:
        raise ValueError("each entry requires exactly localPath/referenceKind/gitPath")
    local, kind, remote = item["localPath"], item["referenceKind"], item["gitPath"]
    if not all(isinstance(value, str) and value for value in (local, kind, remote)):
        raise ValueError("entry values must be nonempty strings")
    if kind not in {"main", "sync-state"}:
        raise ValueError("referenceKind must be main or sync-state")
    posix = PurePosixPath(remote)
    if posix.is_absolute() or str(posix) != remote or any(x in {".", ".."} for x in posix.parts):
        raise ValueError("gitPath must be an exact relative POSIX path")
    if "\\" in remote or ":" in remote or "\x00" in remote:
        raise ValueError("invalid gitPath")
    path = Path(local)
    if not path.is_absolute():
        path = ROOT / path
    resolved = path.resolve(strict=False)
    for approved, mapping in APPROVED_MEMORY.items():
        if path == approved:
            if resolved != approved or kind != "sync-state" or remote != mapping:
                raise ValueError("approved memory path/mapping changed")
            if path.is_symlink() or path.is_junction():
                raise ValueError("linked memory input refused")
            return path, kind, remote
    relative = resolved.relative_to(ROOT)
    lowered = [x.casefold() for x in relative.parts]
    name = resolved.name.casefold()
    if any(x in FORBIDDEN for x in lowered) or name.startswith((".env", "credentials.", "secrets.")):
        raise ValueError("credential/private path refused")
    if resolved.suffix.casefold() in {".pem", ".key", ".p12", ".pfx"}:
        raise ValueError("key material path refused")
    cursor = path
    while cursor != ROOT and cursor.is_relative_to(ROOT):
        if cursor.is_symlink() or cursor.is_junction():
            raise ValueError("linked input path refused")
        cursor = cursor.parent
    if path != resolved:
        raise ValueError("localPath must be canonical, without aliases or parent traversal")
    if kind == "main":
        mapping = relative.as_posix()
        if relative.parts[0] in {".cache", "_wf"}:
            raise ValueError("ignored project state belongs to sync-state")
    elif relative.parts[:2] == (".cache", "sync-router"):
        mapping = "router/" + Path(*relative.parts[2:]).as_posix()
    elif relative.parts[0] == ".cache":
        mapping = "cache/" + Path(*relative.parts[1:]).as_posix()
    elif relative.parts[0] == "_wf":
        mapping = "wf/" + Path(*relative.parts[1:]).as_posix()
    else:
        raise ValueError("ordinary project source belongs to main")
    if remote != mapping:
        raise ValueError("gitPath differs from existing synchronizer mapping")
    return resolved, kind, remote


def local_bytes(path: Path) -> bytes:
    if not path.is_file() or path.is_symlink() or path.is_junction():
        raise ValueError("local file missing or not regular; never treated as empty")
    return path.read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="explicit JSON list inside project")
    parser.add_argument("--label", required=True, help="new exclusive receipt basename")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", args.label):
        raise ValueError("invalid receipt label")
    output = HERE / (args.label + ".json")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        rows: list[dict[str, object]] = []
        heads: dict[str, str] = {}
        error = None
        input_meta = None
        try:
            input_path = Path(args.input)
            if not input_path.is_absolute():
                input_path = ROOT / input_path
            source = input_path.resolve(strict=True)
            relative_input = source.relative_to(ROOT)
            if source != input_path or source.suffix != ".json":
                raise ValueError("input list must be canonical project JSON")
            if (any(x.casefold() in FORBIDDEN for x in relative_input.parts)
                    or source.name.casefold().startswith((".env", "credentials.", "secrets."))):
                raise ValueError("credential/private input-list path refused")
            if source.is_symlink() or source.is_junction():
                raise ValueError("input list must be a regular project JSON file")
            raw = source.read_bytes()
            input_meta = {"path": str(source), **metadata(raw)}
            entries = json.loads(raw, object_pairs_hook=unique_keys)
            if not isinstance(entries, list) or not 1 <= len(entries) <= 64:
                raise ValueError("input must be a nonempty explicit list of at most64paths")
            # Pin each remote ref once. Every subsequent object read uses these immutable SHAs.
            for kind in ("main", "sync-state"):
                commit = git("rev-parse", "--verify", f"refs/remotes/origin/{kind}^{{commit}}").decode().strip()
                if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
                    raise ValueError("reference did not resolve to a commit")
                heads[kind] = commit
            seen = set()
            for item in entries:
                row: dict[str, object] = {"input": item, "exact": False}
                before = after = remote_raw = None
                faults = []
                try:
                    path, kind, remote_path = allowed(item)
                    identity = (str(path), kind, remote_path)
                    if identity in seen:
                        raise ValueError("duplicate explicit proof entry")
                    seen.add(identity)
                    row["pinnedGitObject"] = heads[kind] + ":" + remote_path
                    try:
                        before = local_bytes(path)
                    except (OSError, ValueError) as exc:
                        faults.append({"stage": "local_before", "type": type(exc).__name__, "message": str(exc)})
                    try:
                        if git("cat-file", "-t", str(row["pinnedGitObject"])).strip() != b"blob":
                            raise ValueError("remote object is not a blob")
                        remote_raw = git("show", str(row["pinnedGitObject"]))
                    except (subprocess.SubprocessError, ValueError) as exc:
                        faults.append({"stage": "git_blob", "type": type(exc).__name__, "message": str(exc)})
                    try:
                        after = local_bytes(path)
                    except (OSError, ValueError) as exc:
                        faults.append({"stage": "local_after", "type": type(exc).__name__, "message": str(exc)})
                    row["exact"] = (not faults and before is not None and remote_raw is not None
                                    and before == after == remote_raw)
                except (OSError, ValueError) as exc:
                    faults.append({"stage": "explicit_path_validation", "type": type(exc).__name__, "message": str(exc)})
                row.update({"localBefore": metadata(before), "localAfter": metadata(after),
                            "remoteBlob": metadata(remote_raw), "errors": faults,
                            "localUnchanged": before is not None and before == after})
                rows.append(row)
            if source.read_bytes() != raw:
                raise ValueError("explicit input list changed during verification")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        complete = error is None and bool(rows) and all(row["exact"] for row in rows)
        receipt = {"schema": "explicit-checkpoint-publication-v1", "utc": datetime.now(timezone.utc).isoformat(),
                   "helper_sha256": sha(Path(__file__).read_bytes()), "input": input_meta,
                   "referenceHeads": heads, "objects": rows, "error": error, "allExact": complete,
                   "scope": "Only supplied paths; immutable locally known origin refs; no fetch/sync/tests/home scan; old proofs not rerun"}
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(output), "referenceHeads": heads, "count": len(rows),
                      "allExact": complete, "error": error}))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
