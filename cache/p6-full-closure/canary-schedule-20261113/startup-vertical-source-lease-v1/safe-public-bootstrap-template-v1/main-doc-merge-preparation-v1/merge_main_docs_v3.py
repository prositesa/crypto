"""Root-reviewed execution only; preserve partial-worktree missing-document WIP."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import re
import stat
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-public-bootstrap-template"
E = Path(__file__).parent / "driver-v2-evidence"
META = Path(__file__).parent / "METADATA.json"
B = "89c25c105dfc522bcfb793ab805070f270f18345"
M = "534302c05573c085b86f78b4ba46bd2aa327ba3b"
S = "0a063a6629feb3bd5148e29b2c4b449602d4a766"
BRANCH = "refs/heads/codex/p6-public-bootstrap-template"
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
META_SHA = "c9cb97771e6a02dd247c6d7a67f597b3bd57febdf682c3d3f9db00385e482e31"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
ENV.pop("GIT_INDEX_FILE", None)
ENV.pop("GIT_WORK_TREE", None)
ENV.pop("GIT_DIR", None)


def git(*args, env=None, payload=None):
    return subprocess.run(
        ["git", "-C", str(W), *args], input=payload, env=ENV if env is None else env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    ).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def oid(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def save(name, value):
    p = E / name
    p.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def tree(ref, *, safe):
    rows = {}
    for record in git("ls-tree", "-r", "-z", ref).rstrip(b"\0").split(b"\0"):
        fields, raw = record.split(b"\t", 1)
        mode, kind, value = fields.decode("ascii").split()
        name = raw.decode("utf-8")
        assert mode in ("100644", "100755") and kind == "blob"
        assert name not in rows and re.fullmatch(r"[0-9a-f]{40}", value)
        if safe:
            assert value != DENIED and name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml"
        rows[name] = {"mode": mode, "kind": kind, "oid": value}
    return rows


def index(raw):
    rows = {}
    for record in raw.rstrip(b"\0").split(b"\0"):
        fields, name = record.split(b"\t", 1)
        mode, value, stage = fields.decode("ascii").split()
        name = name.decode("utf-8")
        assert stage == "0" and name not in rows and value != DENIED
        assert name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml"
        rows[name] = {"mode": mode, "kind": "blob", "oid": value}
    return rows


def differences(left, right):
    return sorted(p for p in left.keys() | right.keys() if left.get(p) != right.get(p))


def remote(name):
    rows = git("ls-remote", "--refs", "origin", name).decode("ascii").splitlines()
    assert len(rows) == 1
    value, ref = rows[0].split("\t")
    assert ref == name
    return value


def physical_state(name, expected):
    assert name in DOCS + ["docs/HANDOFF.md"]
    path = W.joinpath(*name.split("/"))
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        assert name in DOCS, "HANDOFF must remain present"
        return {"state": "PREEXISTING_PRESERVED_MISSING_WIP", "bytes": None,
                "git_blob": expected[name]["oid"]}
    assert not stat.S_ISLNK(mode) and stat.S_ISREG(mode)
    value = path.read_bytes()
    assert oid(value) == expected[name]["oid"], name + " has uncommitted bytes"
    return {"state": "PRESENT_PINNED", "bytes": value, "git_blob": oid(value)}


def snapshot(expected):
    return {name: physical_state(name, expected) for name in DOCS + ["docs/HANDOFF.md"]}


def serialise(states):
    return {name: {"state": item["state"], "git_blob": item["git_blob"],
                   "bytes": None if item["bytes"] is None else len(item["bytes"]),
                   "sha256": None if item["bytes"] is None else sha(item["bytes"])}
            for name, item in states.items()}


def verify_final(before, expected):
    current = snapshot(expected)
    for name, previous in before.items():
        if previous["bytes"] is None:
            assert current[name]["bytes"] is None
            assert current[name]["state"] == "PREEXISTING_PRESERVED_MISSING_WIP"
        elif name == "docs/HANDOFF.md":
            assert current[name] == previous
        else:
            assert current[name]["state"] == "PRESENT_PINNED"
    return current


def refs():
    assert git("rev-parse", "HEAD").decode().strip() == B
    assert git("symbolic-ref", "HEAD").decode().strip() == BRANCH
    assert git("rev-parse", "refs/heads/main").decode().strip() == M
    assert git("rev-parse", "refs/remotes/origin/main").decode().strip() == M
    assert remote("refs/heads/main") == M
    assert remote(BRANCH) == B


if sys.argv != [sys.argv[0], "--execute-reviewed-merge"]:
    raise SystemExit("Prepared only; Root must review and explicitly execute this driver.")

assert sha(META.read_bytes()) == META_SHA
Q = json.loads(META.read_text(encoding="utf-8"))
E.mkdir(exist_ok=False)
DOCS = Q["docs"]
assert DOCS == ["AGENTS.md", "docs/spec/readme-answers.md", "docs/evidence/phase-5/report.md", "docs/spec/mistakes-ledger.md"]
assert Q["branch"] == B and Q["main"] == M and Q["source"] == S
refs()
for revision in (B, M, S):
    # Main's denied object is metadata only; never materialize its tree.
    assert tree(revision, safe=revision != M) == Q["tables"][revision]
assert differences(Q["tables"][B], Q["tables"][S]) == ["docs/HANDOFF.md"]
assert differences(Q["expected"], Q["tables"][B]) == sorted(DOCS)
assert differences(Q["expected"], Q["tables"][M]) == Q["expected_diff_main"]
assert index(git("ls-files", "--stage", "-z")) == Q["tables"][B]
before = snapshot(Q["tables"][B])
flags_before = git("ls-files", "-v", "-z", "--", *DOCS, "docs/HANDOFF.md")
flag_rows = flags_before.rstrip(b"\0").split(b"\0")
assert len(flag_rows) == len(DOCS) + 1
assert {row[2:].decode("utf-8") for row in flag_rows} == set(DOCS + ["docs/HANDOFF.md"])
assert all(row.startswith(b"H ") for row in flag_rows)
index_path = Path(git("rev-parse", "--git-path", "index").decode().strip())
if not index_path.is_absolute():
    index_path = W / index_path
assert index_path.resolve().is_relative_to(R.resolve())
ordinary_index_before = index_path.read_bytes()
new = {}
for name in DOCS:
    row = Q["tables"][M][name]
    assert row["oid"] != DENIED and row["mode"] == "100644"
    new[name] = git("cat-file", "blob", row["oid"])
    assert oid(new[name]) == row["oid"]

backup = E / "execution-before"
backup.mkdir(exist_ok=False)
for name, item in before.items():
    if item["bytes"] is not None:
        path = backup / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(item["bytes"])
(backup / "ordinary.index").write_bytes(ordinary_index_before)
(backup / "named-flags.z").write_bytes(flags_before)
save("BEFORE_PHYSICAL.json", serialise(before))
index_before = git("ls-files", "--stage", "-z")
(backup / "index-stage.z").write_bytes(index_before)
save("EXECUTION_START.json", {"at": datetime.datetime.now(datetime.UTC).isoformat(), "branch": B, "main": M,
     "index_sha256": sha(index_before), "before": serialise(before), "ordinary_index_sha256": sha(ordinary_index_before), "state": "PREPARED_NO_REF_CHANGE_PRESERVED_MISSING_WIP"})

isolated = E / "execution-isolated.index"
assert not isolated.exists()
isolated_env = {**ENV, "GIT_INDEX_FILE": str(isolated)}
git("read-tree", B, env=isolated_env)
for name in DOCS:
    row = Q["tables"][M][name]
    git("update-index", "--cacheinfo", row["mode"], row["oid"], name, env=isolated_env)
assert index(git("ls-files", "--stage", "-z", env=isolated_env)) == Q["expected"]
merged_tree = git("write-tree", env=isolated_env).decode().strip()
assert merged_tree == Q["expected_tree"]
message = ("Merge main documentation into PR203 safe public template\n\n"
           "Preserve current main workflow and P5 status documents; retain reviewed PR203 HANDOFF, safe template and test.\n"
           "Full host gate remains source-specific on 0a063; current private PG and final merge acceptance remain separate.\n")
commit = git("commit-tree", merged_tree, "-p", B, "-p", M, payload=message.encode()).decode().strip()
assert git("show", "-s", "--format=%P", commit).decode().strip() == B + " " + M
assert tree(commit, safe=True) == Q["expected"]
save("PREPARED_COMMIT.json", {"commit": commit, "tree": merged_tree, "parents": [B, M], "state": "OBJECT_ONLY_NO_REF_CHANGE"})

# A race or dirty named file stops before any overwrite; original bytes/index stay archived.
refs()
assert git("ls-files", "--stage", "-z") == index_before
assert index_path.read_bytes() == ordinary_index_before
assert git("ls-files", "-v", "-z", "--", *DOCS, "docs/HANDOFF.md") == flags_before
assert snapshot(Q["tables"][B]) == before
try:
    for name in DOCS:
        path = W.joinpath(*name.split("/"))
        assert physical_state(name, Q["tables"][B]) == before[name]
        if before[name]["bytes"] is not None:
            path.write_bytes(new[name])
        # Absent tracked docs remain absent: this is preserved preexisting WIP,
        # never a new deletion, cleanup, rehydration, or clean-worktree assertion.
    for name in DOCS:
        row = Q["tables"][M][name]
        git("update-index", "--cacheinfo", row["mode"], row["oid"], name)
    assert index(git("ls-files", "--stage", "-z")) == Q["expected"]
    after_physical = verify_final(before, Q["expected"])
    assert git("ls-files", "-v", "-z", "--", *DOCS, "docs/HANDOFF.md") == flags_before
    refs()
    git("update-ref", BRANCH, commit, B)
    assert git("rev-parse", "HEAD").decode().strip() == commit
    assert git("rev-parse", "refs/heads/main").decode().strip() == M
    assert git("rev-parse", "refs/remotes/origin/main").decode().strip() == M
    assert remote("refs/heads/main") == M
    git("-c", "pack.window=0", "push", "--no-thin", "origin", commit + ":" + BRANCH)
    assert remote(BRANCH) == commit
    assert remote("refs/heads/main") == M
    assert tree(commit, safe=True) == Q["expected"]
    assert index(git("ls-files", "--stage", "-z")) == Q["expected"]
    after_physical = verify_final(before, Q["expected"])
    assert git("ls-files", "-v", "-z", "--", *DOCS, "docs/HANDOFF.md") == flags_before
    assert git("rev-parse", "refs/heads/main").decode().strip() == M
    assert git("rev-parse", "refs/remotes/origin/main").decode().strip() == M
    save("EXECUTION_RESULT.json", {"state": "ORDINARY_TWO_PARENT_BRANCH_MERGE_PUSH_REMOTE_VERIFIED_PRESERVED_PARTIAL_WORKTREE", "commit": commit,
         "tree": merged_tree, "parents": [B, M], "main_held": M, "named_physical": serialise(after_physical), "HF_held": True,
         "worktree_clean_claim": False, "missing_docs": "PREEXISTING_PRESERVED_MISSING_WIP",
         "source0a_non_doc_metadata_held": True, "full_phase5_6": "OPEN", "no_test_replay": True})
except BaseException as error:
    save("EXECUTION_FAILURE.json", {"state": "STOPPED_PRESERVE_PARTIAL_NO_AUTOMATIC_ROLLBACK", "type": type(error).__name__,
         "detail": str(error), "prepared_commit": commit, "backup": str(backup),
         "next": "Root inspect exact named bytes/index/ref before resuming; do not overwrite or rerun blindly."})
    raise
