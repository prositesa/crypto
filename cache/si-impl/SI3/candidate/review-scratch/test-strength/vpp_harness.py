"""Reviewer (test strength) for SB-SI3-CONS: a virtual-overlay harness around
tools/verify_part_pins.py. Read-only toward the part folders and the engineer's tools: the
verifier source runs in a private namespace with its own __file__ (paths resolve exactly as in
the engineer's run); only the helpers sha, load, tree_files and candidate are wrapped so a
mutation (bytes replaced, file deleted, file added) exists in memory only. main() (which writes
part-pins.json) is never called."""

import hashlib
import json
import os
from pathlib import Path

TOOL = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate/tools/verify_part_pins.py")
SRC = TOOL.read_bytes()
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-vault-key-20261021")


def norm(p: object) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(p))))


def fresh(overlay=None, deleted=None, added=None, handoff_text=None) -> dict:
    overlay = overlay or {}
    deleted = deleted or set()
    added = added or {}
    ns: dict = {"__name__": "vpp_review", "__file__": str(TOOL)}
    exec(compile(SRC, str(TOOL), "exec"), ns)
    real_tree_files = ns["tree_files"]
    real_candidate = ns["candidate"]

    def read(p):
        k = norm(p)
        if k in deleted:
            raise FileNotFoundError(str(p))
        if k in overlay:
            return overlay[k]
        if k in added:
            return added[k]
        return Path(p).read_bytes()

    def sha(p):
        return hashlib.sha256(read(p)).hexdigest()

    def load(p):
        return json.loads(read(p))

    def tree_files(tree):
        out = {q.relative_to(tree).as_posix(): sha(q) for q in sorted(Path(tree).rglob("*"))
               if q.is_file() and norm(q) not in deleted}
        prefix = norm(tree) + os.sep
        for k, data in added.items():
            if k.startswith(prefix):
                out[Path(k[len(prefix):]).as_posix()] = hashlib.sha256(data).hexdigest()
        return out

    def candidate(base, relative):
        rel = relative.replace("\\", "/")
        if rel.startswith("/") or ":" in rel:
            return None
        joined = norm(os.path.join(str(base), rel))
        if joined in deleted:
            return None
        if joined in added:
            return Path(joined)
        return real_candidate(base, relative)

    ns.update(sha=sha, load=load, tree_files=tree_files, candidate=candidate)
    if handoff_text is not None:
        ns["HANDOFF_LINES"] = handoff_text.splitlines()
    return ns


def run_part(name, **kw):
    ns = fresh(**kw)
    spec = next(s for s in ns["PARTS"] if s["name"].startswith(name))
    r = ns["check_part"](spec)
    ep = r["evidence_pins"]
    return {"verdict": r["verdict"], "problems": r["problems"][:4],
            "evidence_equal": ep["equal"], "different": len(ep["different"]),
            "missing": len(ep["missing_in_cache"]), "preimages": ep["tracked_preimages_count"]}


def flip(path):
    data = bytearray(Path(path).read_bytes())
    if not data:
        return {norm(path): b"x"}
    data[len(data) // 2] ^= 0x01
    return {norm(path): bytes(data)}


def resolution(name):
    """Re-trace (instrumented copy of check_part section D) which file each evidence pin was
    compared with: returns [(doc, json_path, relative, chosen_base, target)]."""
    ns = fresh()
    spec = next(s for s in ns["PARTS"] if s["name"].startswith(name))
    part_dir = ns["BASE"] / spec["dir"]
    closure_paths = [part_dir / r for _, r, _ in spec["docs"] if (part_dir / r).is_file()]
    role_paths = {role: part_dir / r for role, r, _ in spec["docs"]}
    source_groups = {(role_paths[role], "/" + key.replace(".", "/"))
                     for role, key, _ in spec["source_pins"] if not key.startswith("@")}
    queue = list(closure_paths)
    followed = []
    rows = []
    bases_cache = None
    while queue:
        doc_path = queue.pop(0)
        groups = {}
        for json_path, relative, digest in ns["walk_pins"](ns["load"](doc_path)):
            if ns["HEX"].match(digest) and ns["looks_like_path"](relative):
                group = json_path if json_path.endswith("#") else json_path.rsplit("/", 1)[0]
                groups.setdefault(group, []).append((json_path.rstrip("#"), relative, digest))
        for group, items in groups.items():
            if (doc_path, group) in source_groups:
                continue
            plain = [doc_path.parent, part_dir, ns["BASE"], ns["CRYPTO"]]

            def score(base, sample):
                found = [(ns["candidate"](base, r), h) for _, r, h in sample]
                return (sum(1 for f, h in found if f is not None and ns["sha"](f) == h),
                        sum(1 for f, _ in found if f is not None))
            best = None
            for base in plain:
                if score(base, items)[0] == len(items):
                    best = base
                    break
            if best is None:
                if bases_cache is None:
                    bases_cache = ns["search_bases"](part_dir, part_dir) + ns["ALL_PART_BASES"]
                sample = items[:25]
                ranked = sorted(((score(b, sample), -i, b) for i, b in enumerate(plain + bases_cache)),
                                reverse=True)
                best = ranked[0][2] if ranked and ranked[0][0][1] > 0 else None
            for json_path, relative, digest in items:
                target = None if best is None else ns["candidate"](best, relative)
                rows.append({"doc": str(doc_path), "json": json_path, "relative": relative,
                             "digest": digest, "group": group, "group_size": len(items),
                             "base": None if best is None else str(best),
                             "target": None if target is None else str(target)})
                if (target is not None and target.suffix == ".json" and target not in followed
                        and doc_path in closure_paths and ns["sha"](target) == digest):
                    try:
                        nested = ns["load"](target)
                    except ValueError:
                        nested = None
                    if isinstance(nested, dict) and nested and all(
                            isinstance(v, str) and ns["HEX"].match(v) for v in nested.values()):
                        followed.append(target)
                        queue.append(target)
    return rows
