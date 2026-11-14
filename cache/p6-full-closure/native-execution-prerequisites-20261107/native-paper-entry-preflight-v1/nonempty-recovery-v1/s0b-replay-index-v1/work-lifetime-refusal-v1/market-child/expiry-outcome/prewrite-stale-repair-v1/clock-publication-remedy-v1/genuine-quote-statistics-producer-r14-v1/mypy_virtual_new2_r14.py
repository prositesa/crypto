
"""Original Mypy parser/build with exactly two read-only virtual file entries.

Only the installed tool's own FileSystemCache stat/listdir caches are seeded.
No product file, installed library or tool class/function is modified.
"""
from pathlib import Path
import hashlib
import json
import os
import sys
import time

from mypy import main as main_tool
from mypy import util as tool_util
from mypy.fscache import FileSystemCache

HERE = Path(__file__).parent
ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
assert len(sys.argv) == 4
LABEL, HEAD, TREE = sys.argv[1:]
freeze = json.loads((HERE / "SOURCE_FREEZE_PRETYPE_R1.json").read_text(encoding="utf-8"))
pins = {row["logical"]: row["sha256"] for row in freeze["files"]}
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, data):
    (HERE / name).write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))


def context():
    paths = [WORK / "pyproject.toml", WORK / "requirements.lock", WORK / "requirements-dev.lock"]
    for folder in ("src", "tests", "scripts", "tools"):
        paths.extend((WORK / folder).rglob("*.py"))
    paths.extend((WORK / "src").rglob("py.typed"))
    return {p.relative_to(WORK).as_posix(): sha(p) for p in paths}


for row in freeze["files"]:
    logical = row["logical"]
    assert sha(HERE / "candidate" / logical) == row["sha256"] == sha(Path(row["immutable_path"]))
    physical = WORK / logical
    if row["original_sha256"] is None:
        assert not physical.exists()
    else:
        assert sha(physical) == row["original_sha256"]

before = context()
args = ["--no-incremental", "--cache-dir", str(HERE / (LABEL + "-private-cache"))]
for row in sorted(freeze["files"], key=lambda row: row["logical"]):
    args.extend(("--shadow-file", str(WORK / row["logical"]), row["immutable_path"]))
args.extend(str(WORK / logical) for logical in sorted(pins))
cache = FileSystemCache()
virtual = []
for row in freeze["files"]:
    if row["original_sha256"] is not None:
        continue
    logical, immutable = WORK / row["logical"], Path(row["immutable_path"])
    assert not logical.exists()
    physical_stat = os.stat(immutable)
    variants = {str(logical), os.path.normpath(str(logical)), os.path.normcase(str(logical))}
    for name in variants:
        assert name not in cache.stat_or_none_cache
        cache.stat_or_none_cache[name] = physical_stat
    parent = os.path.normpath(str(logical.parent))
    entries = list(cache.listdir(parent))
    assert logical.name not in entries
    cache.listdir_cache[parent] = [*entries, logical.name]
    assert all(cache.samefile(name, str(logical)) for name in variants)
    virtual.append({"logical": row["logical"], "logical_path": str(logical),
                    "shadow": str(immutable), "sha256": row["sha256"],
                    "physical_absent": True, "stat_variants": sorted(variants)})
assert len(virtual) == 2
start = {
    "status": "CANONICAL_TOOL_API_SHADOW12_EXACT_VIRTUAL_NEW2",
    "argv_equivalent": ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", *args],
    "cwd": str(WORK), "virtual_new2": virtual, "context_before": before,
    "candidate_before": pins, "root_reported_head": HEAD, "root_reported_tree": TREE,
    "tool_source_pins": {name: sha(ROOT / ".venv/Lib/site-packages/mypy" / name)
                         for name in ("main.py", "fscache.py", "build.py", "find_sources.py")},
    "runtime": "UNRUN_NO_PRODUCT_IMPORTS",
}
write(LABEL + "_START.json", start)
code = 2
try:
    t0 = time.time()
    sources, options = main_tool.process_options(args, stdout=sys.stdout, stderr=sys.stderr, fscache=cache)
    options.fast_exit = False
    assert len(sources) == len(pins) == 12
    expected = {str(WORK / name): name[:-3].replace("/", ".") for name in pins}
    assert {source.path: source.module for source in sources} == expected
    qualification = []
    for row in virtual:
        path = row["logical_path"]
        assert not Path(path).exists()
        for source, shadow in options.shadow_file:
            if source == path:
                assert cache.samefile(path, source)
                assert sha(Path(shadow)) == row["sha256"]
                qualification.append({"logical": row["logical"], "module": expected[path],
                                      "samefile": True, "shadow_sha256": row["sha256"]})
                break
        else:
            raise AssertionError("exact new virtual path missing from canonical shadow map")
    write(LABEL + "_VIRTUAL_QUALIFICATION.json",
          {"status": "QUALIFIED_EXACT_TWO_TOOL_CACHE_ENTRIES_BEFORE_BUILD",
           "canonical_source_count": len(sources), "new2": qualification,
           "all_runtime_sources_unchanged": context() == before})
    result, messages, blockers = main_tool.run_build(
        sources, options, cache, t0, sys.stdout, sys.stderr
    )
    errors, notes, files = tool_util.count_stats(messages)
    code = (2 if blockers else 1) if messages and notes < len(messages) else 0
    formatter = tool_util.FancyFormatter(sys.stdout, sys.stderr, options.hide_error_codes,
                                         hide_success=bool(options.output))
    if options.error_summary:
        if errors:
            sys.stdout.write(formatter.format_error(
                errors, files, len(sources), blockers=blockers, use_color=options.color_output
            ) + "\n")
        else:
            sys.stdout.write(formatter.format_success(len(sources), options.color_output) + "\n")
except BaseException as error:
    write(LABEL + "_TOOL_EXCEPTION.json",
          {"type": type(error).__name__, "message": str(error),
           "status": "TOOL_ADAPTER_REFUSAL_NOT_SOURCE_ACCEPTANCE"})
    raise
finally:
    after = context()
    changed = {name: [before.get(name), after.get(name)] for name in before.keys() | after.keys()
               if before.get(name) != after.get(name)}
    candidate_after = {name: sha(HERE / "candidate" / name) for name in pins}
    delivery_after = {row["logical"]: sha(Path(row["immutable_path"])) for row in freeze["files"]}
    absent = all(not (WORK / row["logical"]).exists() for row in virtual)
    identity = pins == candidate_after == delivery_after and not changed and absent
    receipt = {"exit": code, "identity_qualified": identity, "before": pins,
               "after": candidate_after, "delivery_after": delivery_after,
               "context_files": len(before), "context_after": after,
               "live_context_changes": changed, "new2_still_physically_absent": absent,
               "root_reported_head": HEAD, "root_reported_tree": TREE,
               "runtime": "UNRUN", "phase5": "OPEN",
               "qualification": LABEL + "_VIRTUAL_QUALIFICATION.json"}
    write(LABEL + "_RESULT.json", receipt)
    print(json.dumps({"exit": code, "identity_qualified": identity, "context_files": len(before)}))
sys.exit(code or int(not identity))
