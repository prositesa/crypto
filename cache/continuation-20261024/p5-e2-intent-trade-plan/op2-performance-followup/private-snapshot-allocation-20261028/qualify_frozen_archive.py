"""Qualify the retained completed Git export after the preserved HANDOFF line-ending refusal.
No Git export, source write, Docker or test execution. Fixed branch/head/archive only.
"""
import hashlib
import json
import os
import stat
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
ROOT = Path("C:/Users/NSDAA/CRYPTO").resolve()
HERE = Path(__file__).resolve().parent
TREE = Path("C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO").resolve()
HEAD = "3b13f7be9db898dde5c4efc4bc596c92f260a693"
BASE_HEAD = "ff40f758481fa3abe65de02d781b06c1ad171148"
BASE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-COLD-FIXTURES-FIRST-SOURCE-20261028"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-PRIVATE-SNAPSHOT-ALLOCATION-SOURCE-20261028"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
def require(value, message):
    if not value:
        raise ValueError(message)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def load(path):
    return json.loads(path.read_text(encoding="utf-8"))
def git(*args):
    return subprocess.check_output(["git", *args], cwd=TREE, env=ENV)
def state():
    require(git("rev-parse", "HEAD").decode().strip() == HEAD, "HEAD changed")
    require(git("branch", "--show-current").decode().strip() == "codex/p5-e2-cold-fixtures", "branch changed")
    require(Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve() == ROOT / ".git", "foreign common Git")
    require(not git("status", "--porcelain", "--untracked-files=no").strip(), "tracked worktree dirty")
def source_inventory():
    pins = {}
    dirs = 0
    for current, directories, files in os.walk(ARCHIVE / "source", followlinks=False):
        dirs += 1
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in files:
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "source special file")
            pins[path.relative_to(ARCHIVE / "source").as_posix()] = sha(path.read_bytes())
    return pins, dirs
state()
require(sha((ROOT / ".cache/continuation-20261024/freeze_managed_source_v3.py").read_bytes()) == "357e8217cc91e966e424db59b7b28c3a48a7580bbcc5c49b01463bdd83fd5873", "shared freezer changed")
require(sha((BASE / "manifest.json").read_bytes()) == "a815e156078188de3cdfa0cbe4f423aa6c029f97b866bd2632712d41bfd8b780", "base manifest changed")
base = load(BASE / "manifest.json")
require(base["head"] == BASE_HEAD and len(base["files"]) == 1579, "base identity")
require(set(git("diff", "--name-only", BASE_HEAD, HEAD).decode().splitlines()) == {"src/trader_domain/exec_machine.py", "docs/HANDOFF.md"}, "unexpected committed changes")
pins = dict(base["files"])
pins["src/trader_domain/exec_machine.py"] = "8b46aea9f19d8e4b60385bf83b150fb38e317e2fedff45d0ca59e4e3007499e0"
doc_blob = git("show", HEAD + ":docs/HANDOFF.md")
pins["docs/HANDOFF.md"] = sha(doc_blob)
working_before = {name: sha((TREE / name).read_bytes()) for name in pins}
require(all(working_before[name] == digest for name, digest in pins.items() if name != "docs/HANDOFF.md"), "runtime/test worktree differs from exact committed pins")
require((TREE / "docs/HANDOFF.md").read_bytes().replace(b"\r\n", b"\n") == doc_blob, "HANDOFF normalization is not byte-exact")
zip_before = sha((ARCHIVE / "source.zip").read_bytes())
with zipfile.ZipFile(ARCHIVE / "source.zip") as package:
    entries = [e for e in package.infolist() if not e.is_dir()]
    require(len(entries) == 1579 and {e.filename for e in entries} == set(pins), "ZIP inventory differs")
    for entry in entries:
        require(not PurePosixPath(entry.filename).is_absolute() and ".." not in PurePosixPath(entry.filename).parts and "\\" not in entry.filename, "unsafe ZIP entry")
        require(sha(package.read(entry)) == pins[entry.filename], "ZIP member differs: " + entry.filename)
actual, directories = source_inventory()
require(actual == pins, "frozen source inventory differs")
owned = load(HERE / "owned-pins.json")
require(len(owned) == 12 and all(pins[name] == digest == working_before[name] for name, digest in owned.items()), "owned pins differ")
state()
require(working_before == {name: sha((TREE / name).read_bytes()) for name in pins}, "raw worktree changed in qualification window")
require(zip_before == sha((ARCHIVE / "source.zip").read_bytes()), "ZIP changed in qualification window")
require(source_inventory() == (pins, directories), "source changed in qualification window")
require(not (ARCHIVE / "manifest.json").exists(), "never replace an existing manifest")
record = {"head": HEAD, "files": pins, "archive_sha256": zip_before, "original_worktree": str(TREE), "qualified_owned_pins": owned,
          "qualification": "RETAINED_EXPORT_QUALIFIED_IN_NEW_EXACT_RAW_BEFORE_AFTER_WINDOW", "source_and_worktree_before_after_held": True,
          "directories_including_root": directories, "qualifier_sha256": sha(Path(__file__).read_bytes()),
          "first_export_attempt": "REFUSED_NOT_RELABELED_GREEN; freeze-export-refusal-v1.json retained",
          "first_freezer_sha256": sha((HERE / "freeze_source.py").read_bytes()),
          "doc_representation": {"raw_worktree_sha256": working_before["docs/HANDOFF.md"], "committed_LF_sha256": pins["docs/HANDOFF.md"], "normalized_exact": True}}
(ARCHIVE / "manifest.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
report = {"status": "FROZEN_SOURCE_READY_NATIVE_NOT_RUN", "head": HEAD, "files": 1579, "directories_including_root": directories,
          "archive": str(ARCHIVE), "ZIP_sha256": zip_before, "manifest_sha256": sha((ARCHIVE / "manifest.json").read_bytes()),
          "qualifier_sha256": sha(Path(__file__).read_bytes()), "all_owned12_and_full1579_source_ZIP_raw_worktree_before_after_held": True,
          "retained_export_reused_no_reexport": True, "first_refusal_sha256": sha((HERE / "freeze-export-refusal-v1.json").read_bytes()), "native_runs": 0}
require(not (HERE / "freeze-qualified.json").exists(), "never overwrite qualification")
(HERE / "freeze-qualified.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report), flush=True)
