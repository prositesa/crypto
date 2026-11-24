"""Verify TLS4 then exact contextual join over the frozen35, without checkout writes."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
P = C / ".cache/p7-claude-provider/continuation-20261124"
D35 = P / "activation-pipeline-source"
TLS = P / "activation-tls-initialization"
JOIN = P / "activation-tls-pipeline-join"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/tls-join-v2"
HEAD = "14997b33720e5d29772d8706671a775ccb4f5d4b"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


def declared_bytes(directory, row):
    expected = row.get("target_sha256", row.get("sha256"))
    matches = [p.read_bytes() for prefix in ("source", "candidate")
               if (p := directory / prefix / row["path"]).is_file()
               and sha(p.read_bytes()) == expected]
    if not matches or any(raw != matches[0] for raw in matches):
        raise RuntimeError("No exact declared source: " + row["path"])
    return matches[0]


def exact_join(base, patch):
    results, path, hunks, active = {}, None, None, None
    for line in patch.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            path = line.split()[3].decode().removeprefix("b/")
            hunks = results[path] = []
            active = None
        elif line.startswith(b"@@ "):
            match = re.match(rb"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if match is None or hunks is None:
                raise RuntimeError("Malformed source hunk")
            start = int(match[1])
            count = int(match[2] or b"1")
            active = [max(start - 1, 0), count, [], []]
            hunks.append(active)
        elif active is not None:
            if line.startswith(b" "):
                active[2].append(line[1:])
                active[3].append(line[1:])
            elif line.startswith(b"-"):
                active[2].append(line[1:])
            elif line.startswith(b"+"):
                active[3].append(line[1:])
            else:
                raise RuntimeError("Unexpected source patch line")
    joined = {}
    for path, hunks in results.items():
        source = base[path].splitlines(keepends=True)
        output, cursor = [], 0
        for start, count, before, after in hunks:
            if len(before) != count or start < cursor or source[start:start + count] != before:
                raise RuntimeError("JOIN_BASE context differs: " + path)
            output.extend(source[cursor:start])
            output.extend(after)
            cursor = start + count
        output.extend(source[cursor:])
        joined[path] = b"".join(output)
    return joined


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("Claimed source moved")
    if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Preserve current checkout edits")
    if O.exists():
        raise RuntimeError("Preserve previous TLS preparation")
    raw35 = (D35 / "source-package.json").read_bytes()
    raw43 = (JOIN / "source-package.json").read_bytes()
    if sha(raw35) != "408bc34037dad163ef004e84f6af671147d3edae659d08d985fbe17bc22f134e" or sha(raw43) != "3eeb50e757ca5c9d15b420752a67790ced5ee5212adbd82a84b21837ac8baf0f":
        raise RuntimeError("Source package differs")
    p35, p43 = json.loads(raw35), json.loads(raw43)
    tls = json.loads((TLS / "MANIFEST.json").read_bytes())
    if sha(Path(tls["patch"]["path"]).read_bytes()) != "f19bed2cc07fa8b12bd584a91a0de7c4f3edb3ed2c2b6f1bef3964ca333528c8":
        raise RuntimeError("TLS4 patch differs")
    join_patch = (JOIN / "ACTIVATION_TLS_PIPELINE_JOIN.full-index.patch").read_bytes()
    if sha(join_patch) != "c5a1208ac08ca2cddd3fc2fdf0473c2b6c82d8c7edddda9d35ca00572048c012":
        raise RuntimeError("Contextual join differs")
    base = {r["path"]: declared_bytes(D35, r) for r in p35["paths"]}
    for row in tls["files"]:
        if row["path"] in base:
            raise RuntimeError("TLS4 is not additive to frozen35")
        base[row["path"]] = declared_bytes(TLS, row)
    reference = {r["path"]: declared_bytes(JOIN, r) for r in p43["paths"]}
    for row in p43["paths"]:
        if row["path"] not in base:
            base[row["path"]] = b"" if row["new_file"] else git("show", p43["base"] + ":" + row["path"])
    joined = exact_join(base, join_patch)
    for path, raw in reference.items():
        if joined.get(path, base[path]) != raw:
            raise RuntimeError("TLS4 then exact join is not the reference43: " + path)
    O.mkdir(parents=True)
    rows = []
    for path, target in reference.items():
        check = subprocess.run(["git", "-C", str(W), "show", HEAD + ":" + path],
                               capture_output=True, env=ENV)
        if check.returncode == 0:
            current = check.stdout
        elif check.returncode == 128:
            current = base[path]
        else:
            check.check_returncode()
        before = current
        if current == base[path]:
            result, status = target, "EXACT_TLS4_THEN_JOIN"
        elif target == base[path]:
            result, status = current, "CURRENT_BYTES_UNCHANGED_BY_JOIN"
        else:
            scratch = O / "merge-inputs" / path
            scratch.parent.mkdir(parents=True, exist_ok=True)
            names = []
            for suffix, raw in (("current", current), ("base", base[path]), ("incoming", target)):
                name = scratch.with_name(scratch.name + "." + suffix)
                name.write_bytes(raw)
                names.append(str(name))
            merge = subprocess.run(["git", "merge-file", "--stdout", "--diff3", "-L", "current", "-L", "frozen35-plus-TLS4", "-L", "contextual-join", *names], capture_output=True, env=ENV)
            if merge.returncode not in (0, 1):
                raise RuntimeError("Contextual merge refused")
            result = merge.stdout
            status = "CONFLICT" if merge.returncode else "THREE_WAY_CONTEXTUAL_JOIN"
        output = O / "source" / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(result)
        rows.append({"path": path, "base_sha256": sha(base[path]), "current_sha256": sha(before),
                     "target_sha256": sha(target), "proposed_sha256": sha(result),
                     "existed_at_head": check.returncode == 0, "status": status})
    record = {"status": "TLS4_THEN_EXACT_CONTEXTUAL_JOIN_CACHE_ONLY", "head": HEAD,
              "files": rows, "join_paths": sorted(joined), "source_package_sha256": sha(raw43),
              "checkout_modified": False, "runtime_launched": False}
    (O / "preparation.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
    print(json.dumps({"status": record["status"], "paths": len(rows),
                      "conflicts": [r["path"] for r in rows if r["status"] == "CONFLICT"]}))


if __name__ == "__main__":
    main()
