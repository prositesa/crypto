"""Pure data checks for the cached affected-ARM controller; no product imports."""
from pathlib import Path
import hashlib
import json
import stat
import xml.etree.ElementTree as ET

GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
NEW_TESTS = (
    "tests/unit/scanner/test_scan_features.py",
    "tests/unit/scanner/test_surge.py",
    "tests/unit/scanner/test_scan_rank.py",
    "tests/unit/scanner/test_scanner_canaries.py",
    "tests/unit/scanner/test_scanner_goldens.py",
    "tests/unit/scanner/test_scanner_properties.py",
    "tests/unit/brain/test_prep_claude.py",
    "tests/unit/brain/test_prep_gemini.py",
    "tests/unit/brain/test_output_check.py",
    "tests/unit/brain/test_prompts.py",
    "tests/unit/brain/test_catalog.py",
)
MANDATORY = ("snapshot", "install", "pip-check", "vp08-runtime", "vp08-dev", "ruff-src", "pytest-spot")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, document):
    Path(path).write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def read_pinned(path, pin):
    if sha(path) != pin:
        raise ValueError("pinned input changed: " + str(path))
    return json.loads(Path(path).read_text(encoding="utf-8"))


def valid_rel(name):
    p = Path(name)
    return type(name) is str and name and "\\" not in name and not p.is_absolute() and all(x not in {"", ".", ".."} for x in name.split("/")) and ":" not in name


def verify_tree(root, files, exact=False, ignore_root_cache=False):
    root = Path(root).resolve(strict=True)
    if type(files) is not dict or not files:
        raise ValueError("empty or invalid manifest files")
    for name, pin in files.items():
        if not valid_rel(name) or type(pin) is not str or len(pin) != 64:
            raise ValueError("invalid manifest entry")
        path = root / name
        for part in (path, *path.parents):
            if part == root.parent:
                break
            if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
                raise ValueError("linked source path: " + name)
        if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode) or sha(path) != pin:
            raise ValueError("source pin differs: " + name)
    ignored = []
    if exact:
        actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        ignored = sorted(n for n in actual - set(files) if ignore_root_cache and n.startswith(".cache/"))
        if actual - set(ignored) != set(files):
            raise ValueError("source file membership differs outside the official-pruned root cache")
    return {"files": len(files), "all_pins_exact": True, "strict_exact_membership": exact and not ignore_root_cache, "exact_noncache_membership": exact and ignore_root_cache, "ignored_root_cache_files": ignored}


def selectors(document, gate, files, head):
    if set(document) != {"schema", "head", "old_spot_files", "new_test_files", "justification"} or document["schema"] != 1:
        raise ValueError("selector schema differs")
    if document["head"] != head or document["old_spot_files"] != list(gate.ARM64_SPOT_TESTS) or document["new_test_files"] != list(NEW_TESTS):
        raise ValueError("selector identity, mandatory18 or new9 differs")
    if type(document["justification"]) is not str or not document["justification"].strip():
        raise ValueError("source-change justification required")
    chosen = [*document["old_spot_files"], *document["new_test_files"]]
    if len(chosen) != 29 or len(set(chosen)) != len(chosen) or any(not valid_rel(n) or n not in files or not n.endswith(".py") for n in chosen):
        raise ValueError("selector must be exactly29 pinned test files, with no flags")
    return chosen


def coverage(xml_bytes, chosen):
    root = ET.fromstring(xml_bytes)
    rows = list(root.iter("testcase"))
    if not rows or any(any(c.tag in {"failure", "error", "skipped"} for c in row) for row in rows):
        raise ValueError("JUnit missing cases or contains nonpassing cases")
    modules = {n: n[:-3].replace("/", ".") for n in chosen}
    counts = {n: 0 for n in chosen}
    for row in rows:
        cls = row.get("classname", "")
        matches = [n for n, module in modules.items() if cls == module or cls.startswith(module + ".")]
        if len(matches) != 1:
            raise ValueError("JUnit case outside exact selector files: " + cls)
        counts[matches[0]] += 1
    if any(n == 0 for n in counts.values()):
        raise ValueError("a selected test file produced no passing JUnit case")
    return {"testcases": len(rows), "file_counts": counts, "all29_files_observed": True, "xml_sha256": hashlib.sha256(xml_bytes).hexdigest()}
