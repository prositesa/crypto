"""PR207 metadata-only reader preparation; no pre-gate, tests, status or blob reads."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = Path(__file__).parent
F = R / ".cache/p56-sync-prestatus-cut207-26e"
E = B / "sync-prestatus-privacy-v1"
SOURCE = "34324696eb8c6ef037863ff17c610078d63f221a"
EXPECTED = {"AGENTS.md", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md",
            "scripts/sync_state.py", "tests/unit/scaffold/test_sync_state.py"}
HISTORY_ALLOWED = EXPECTED | {"docs/spec/readme-answers.md"}
PREPARATION = B / "router-target-selector-formal7-preparation-v1/formal-v2"
HELPER = PREPARATION / "reader-preflight-v1/READER_PREFLIGHT.py"
HELPER_SHA = "0c79d0e16325104cde656bcbe574ee21eb9ac1ee160a01e31cb32cd17dc996fe"
TOOLS = {R / "_wf/claude-85437152/pregate.py": "42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9",
         R / "_wf/claude-85437152/self_oracle_guard.py": "d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58"}
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "PYTHONDONTWRITEBYTECODE": "1"}
CALLS = []


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(name, data):
    (P / name).write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def git(*args):
    need(args[0] in {"rev-parse", "merge-base", "ls-files", "rev-list", "ls-tree", "diff", "log", "ls-remote"}, "not metadata allowlist")
    need(not any(arg in {"-l", "--long", "--numstat", "--stat"} for arg in args), "size/body option forbidden")
    q = subprocess.run(["git", "--no-optional-locks", "-C", str(F), *args], env=ENV, capture_output=True)
    ordinal = len(CALLS) + 1
    (P / f"command-{ordinal:03d}.stdout").write_bytes(q.stdout)
    (P / f"command-{ordinal:03d}.stderr").write_bytes(q.stderr)
    CALLS.append({"argv": list(args), "exit": q.returncode, "stdout_sha256": digest(q.stdout), "stderr_sha256": digest(q.stderr)})
    need(q.returncode == 0, "metadata command failed")
    return q.stdout


def context():
    head, origin, tree = git("rev-parse", "HEAD", "origin/main", "HEAD^{tree}").decode("ascii").splitlines()
    base = git("merge-base", "origin/main", "HEAD").decode("ascii").strip()
    remote = git("ls-remote", "--refs", "origin", "refs/heads/main").decode("ascii").strip().split("\t")
    need(len(remote) == 2 and remote[1] == "refs/heads/main" and remote[0] == origin, "actual origin/main differs from tracking ref")
    raw_index = git("ls-files", "--stage", "-z")
    return {"head": head, "origin_main": origin, "merge_base": base, "tree": tree,
            "index_sha256": digest(raw_index)}, raw_index


result = {"status": "HOLD", "commands": CALLS, "PG_executed": False, "tests_executed": False,
          "status_or_blob_reader_executed": False, "physical_RAW_repeated": False}
before = None
try:
    helper_raw = HELPER.read_bytes()
    need(digest(helper_raw) == HELPER_SHA, "reused pure parser source changed")
    ns = {"__name__": "pr207_metadata_parsers", "__file__": str(HELPER)}
    exec(compile(helper_raw, str(HELPER), "exec"), ns)
    tool_before = {str(path): digest(path.read_bytes()) for path in TOOLS}
    need(tool_before == {str(path): value for path, value in TOOLS.items()}, "original42/d01 pins changed")
    before, raw_index = context()
    need(before["head"] == SOURCE, "unexpected source HEAD")
    frozen = json.loads((E / "current26e-preparation-v1/CUT_RESULT.json").read_text(encoding="utf-8"))
    need(before["tree"] == frozen["tree"] and before["index_sha256"] == frozen["index_sha256"], "saved cut identity differs")
    need(digest((E / "current26e-preparation-v1/RAW.json").read_bytes()) == frozen["raw_sha256"], "saved RAW receipt changed")
    index = ns["tree_rows"](raw_index, index=True)
    raw_revisions = git("rev-list", "--parents", before["merge_base"] + ".." + SOURCE)
    need(raw_revisions and raw_revisions.endswith(b"\n"), "truncated revisions")
    revisions = [row.split() for row in raw_revisions.decode("ascii").splitlines()]
    need(len({row[0] for row in revisions}) == len(revisions), "duplicate revisions")
    closure = {SOURCE, before["merge_base"]}
    for row in revisions:
        need(len(row) >= 2, "unexpected root revision")
        closure.update(ns["oid"](oid) for oid in row)
    maps = {}; tree_receipts = []
    for ref in sorted(closure):
        raw = git("ls-tree", "-r", "-z", ref)
        maps[ref] = ns["tree_rows"](raw)
        tree_receipts.append({"commit": ref, "count": len(maps[ref]), "metadata_sha256": digest(raw)})
    current, base = maps[SOURCE], maps[before["merge_base"]]
    need(current == index and len(current) == 2487, "current tree/index not frozen2487")
    need(set(current) == set(base), "current/base file universe differs")
    changed = sorted(path for path in current if current[path] != base[path])
    need(set(changed) == EXPECTED, "actual207 change set outside own claim")
    per_parent = []
    for row in revisions:
        for parent in row[1:]:
            old, new = maps[parent], maps[row[0]]
            need(set(old) == set(new), "history adds/deletes require separate proof")
            paths = sorted(path for path in new if old[path] != new[path])
            need(set(paths) <= HISTORY_ALLOWED and all(old[path][0] == new[path][0] for path in paths), "history mode/scope change")
            per_parent.append({"commit": row[0], "parent": parent, "changed": paths, "topology": "M_ONLY_NO_RENAME_CANDIDATES"})
    # Only after every commit/parent tree is safe and all edges are M-only.
    raw_diff = git("diff", "--no-renames", "--raw", "-z", "--no-abbrev", before["merge_base"], SOURCE)
    original_diff = git("diff", "--raw", "-z", "--no-abbrev", before["merge_base"], SOURCE)
    diff_rows = ns["raw_changes"](raw_diff)
    need(ns["raw_changes"](original_diff) == diff_rows, "default diff differs")
    need({row[5] for row in diff_rows} == EXPECTED and len(diff_rows) == len(EXPECTED), "diff set mismatch")
    raw_log = git("log", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=", before["merge_base"] + ".." + SOURCE)
    default_log = git("log", "--raw", "-z", "--no-abbrev", "--format=", before["merge_base"] + ".." + SOURCE)
    original_log = git("log", "--raw", "--no-abbrev", "--format=", before["merge_base"] + ".." + SOURCE)
    history = ns["raw_changes"](raw_log)
    need(ns["raw_changes"](default_log) == history and ns["original_log_rows"](original_log) == history, "original history parser differs")
    need(all(row[5] in HISTORY_ALLOWED for row in history), "unowned historical path")
    names = git("diff", "--name-only", "--diff-filter=AMR", before["merge_base"], SOURCE)
    need(set(ns["original_names"](names)) == EXPECTED, "actual original name set mismatch")
    historical_ids = {row[i] for row in history for i in (2, 3)} | {base[path][1] for path in changed}
    all_safe_ids = {value[1] for mapping in maps.values() for value in mapping.values()}
    need(historical_ids <= all_safe_ids, "unmapped historical batch ID")
    compare206 = json.loads((PREPARATION / "reader-preflight-v1/CURRENT_CONTRACT.json").read_text(encoding="utf-8"))
    raw206 = git("ls-tree", "-r", "-z", compare206["head"])
    map206 = ns["tree_rows"](raw206)
    source206 = sorted(path for path in map206 if path in base and map206[path] != base[path])
    allsrc = sorted(path for path in current if path.startswith("src/"))
    need(all(current[p] == map206[p] for p in allsrc), "207 differs from206 in editable source")
    config_names = sorted(path for path in current if path == "pyproject.toml" or path.startswith("deps/") and path.endswith((".lock", ".toml"))
                          or Path(path).name in {"mypy.ini", ".mypy.ini", "ruff.toml", ".ruff.toml", "sitecustomize.py", "usercustomize.py"})
    comparison = {path: {"207": current[path][1], "206": map206.get(path, (None,None))[1], "equal": current[path] == map206.get(path)} for path in config_names}
    need(all(item["equal"] for item in comparison.values()), "tracked delegated config differs")
    py207 = [path for path in changed if path.endswith(".py")]
    py206 = [path for path in source206 if path.endswith(".py")]
    def ancestors(paths):
        values = set()
        for named in paths:
            parent = Path(named).parent
            while parent != Path("."):
                values.add(parent.as_posix()); parent = parent.parent
        return sorted(values)
    needed_dirs207, needed_dirs206 = ancestors(py207), ancestors(py206)
    after, index_after = context()
    need(before == after and raw_index == index_after, "metadata context changed")
    need(HELPER.read_bytes() == helper_raw, "pure helper source changed")
    need({str(path): digest(path.read_bytes()) for path in TOOLS} == tool_before, "42/d01 changed")
    result.update(status="METADATA_READER_ELIGIBLE_ONLY_NOT_PG_OR_INPUT_RELEASE", context_before=before, context_after=after,
                  reused_parser_sha256=HELPER_SHA, original_tool_pins=tool_before, changed_paths=changed, python_inputs=py207,
                  range_commits=revisions, parent_edges=per_parent, tree_closure=tree_receipts,
                  historical_batch_ids=sorted(historical_ids), history_rows=len(history),
                  current_cut_RAW={"path": str(E / "current26e-preparation-v1/RAW.json"), "sha256": frozen["raw_sha256"], "count":2487},
                  comparison206={"contract_source": compare206["head"], "contract_tree": compare206["tree"],
                                 "python_inputs":py206,"same_editable_src_entries":len(allsrc),
                                 "config_metadata":comparison,"config_ancestors207":needed_dirs207,
                                 "config_ancestors206":needed_dirs206,"same_config_ancestors":needed_dirs207==needed_dirs206,
                                 "startup_roots":"Same external paths by producer definition; worktree-local root changes to207. Physical/startup/package acceptance is NOT inherited.",
                                 "roles":"metadata/git_delegation/frozen/windows_input/reader_admission all must bind207; only existing source207 RAW and this metadata are prepared."},
                  recommendation="UNCHANGED42_CANDIDATE: protected history is absent for207 actual base/range; do not choose private e642 solely for old-history7. HOLD until207-specific delegated inputs, Git delegation and reader admission are reviewed.",
                  limitations=["No PG/Linux/sync", "No delegated package/startup/config cache physical qualification", "No input acceptance inherited from206", "No new untracked/reparse physical inventory; saved RAW is reused", "No default patch/textconv/attribute reader admission yet"])
except BaseException as error:
    result["error"] = {"type": type(error).__name__, "message": str(error)}
finally:
    save("RESULT.json", result)
print(json.dumps({"status":result["status"],"error":result.get("error"),"commands":len(CALLS)}))
if result["status"] == "HOLD":
    raise SystemExit(1)
