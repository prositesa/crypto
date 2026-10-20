"""Bounded read-only path-collision diagnosis, without importing the synchronizer.

No matched bytes, surrounding text, memory text, remote blob bytes or stderr are
written or printed. Only literal selected files and their declared path metadata
are inspected. Git is restricted to cat-file on the local origin tracking ref.
"""

import ast
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PREFIX = ".cache/p4-impl/R11/resume-20261019/"
ORIGIN_REF = "refs/remotes/origin/sync-state"
SELECTED = (
    "risk-instrument-source-test-readiness.json",
    "risk-instrument-source-test-statics-first-2bee34d5532347fc84d7f8da7c0f79ba/result.json",
    "risk-instrument-source-test-statics-final-1cc9241212e04e7485433b3f7ee405f1/result.json",
    "risk-instrument-source-test-statics-class-repair-6f1d2d5911b54bdaa428a142ed58c711/result.json",
    "risk-instrument-native-statics-isolated-3c65b3d7c00942c4a53c5ddf9eca4346/receipt.json",
    "risk-instrument-source-api.json",
    "risk-instrument-source-implementation-review.json",
    "shared-memory-inplace-risk-instrument-source-claim.json",
)


def main() -> None:
    source = ROOT / "scripts/sync_state.py"
    node = next(n for n in ast.parse(source.read_bytes()).body
                if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                and n.target.id == "SECRET_PATTERNS")
    assert isinstance(node.value, ast.Tuple)
    item = next(n for n in node.value.elts if isinstance(n, ast.Tuple)
                and ast.literal_eval(n.elts[0]) == "openai key")
    call = item.elts[1]
    assert isinstance(call, ast.Call)
    pattern_bytes = ast.literal_eval(call.args[0])
    assert type(pattern_bytes) is bytes
    pattern = re.compile(pattern_bytes)
    # Only actual declared SAME files from this current in-place receipt.
    memory_receipt_path = HERE / SELECTED[-1]
    memory_receipt = json.loads(memory_receipt_path.read_bytes())
    memory = [Path(row["path"]) for row in memory_receipt["results"]]
    expected_memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
    assert set(memory) == {expected_memory / "MEMORY.md", expected_memory / "project_ai-trader-desktop.md"}
    paths = [HERE / name for name in SELECTED]
    paths += [ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py",
              ROOT / "tests/unit/ctl/test_risk_instrument_source.py", ROOT / "docs/HANDOFF.md", *memory]
    assert len(paths) == len(set(paths))
    known_components: set[bytes] = set()

    def remember(path: Path) -> None:
        for part in path.parts:
            if part.startswith("risk-instrument-"):
                known_components.add(part.encode("ascii"))

    def metadata(value: object) -> None:
        if isinstance(value, dict):
            for child in value.values():
                metadata(child)
        elif isinstance(value, list):
            for child in value:
                metadata(child)
        elif isinstance(value, str):
            normalized = value.replace("\\", "/")
            if normalized.startswith(PREFIX):
                path = ROOT / normalized
            elif normalized.startswith(ROOT.as_posix() + "/.cache/"):
                path = Path(normalized)
            else:
                return
            if path.is_relative_to(ROOT) and path.exists():
                remember(path)

    for path in paths:
        assert path.is_file() and not path.is_symlink() and not path.is_junction()
        remember(path)
        if path.suffix == ".json":
            metadata(json.loads(path.read_bytes()))
    rows = []
    for path in paths:
        data = path.read_bytes()
        literal_spans = []
        for component in known_components:
            start = data.find(component)
            while start >= 0:
                literal_spans.append((start, start + len(component)))
                start = data.find(component, start + 1)
        matches = [{"offset": match.start(), "length": match.end() - match.start(),
                    "inside_known_literal_filename": any(a <= match.start() and match.end() <= b
                                                         for a, b in literal_spans),
                    "preceded_by_ascii_token_character": match.start() > 0 and
                    data[match.start() - 1] in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"}
                   for match in pattern.finditer(data)]
        local = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()
        if path in memory:
            remote = "claude-memory/" + path.name
        elif path.is_relative_to(ROOT / ".cache"):
            remote = "cache/" + path.relative_to(ROOT / ".cache").as_posix()
        else:
            remote = None
        origin = None
        if remote is not None:
            argv = ["git", "cat-file", "blob", ORIGIN_REF + ":" + remote]
            done = subprocess.run(argv, cwd=ROOT, capture_output=True, check=False, timeout=30)
            origin = {"argv": argv, "exit_code": done.returncode,
                      "blob_exists": done.returncode == 0,
                      "blob_sha256": sha256(done.stdout).hexdigest() if done.returncode == 0 else None,
                      "blob_matches_current_bytes": done.stdout == data if done.returncode == 0 else None}
        rows.append({"path": local, "sha256": sha256(data).hexdigest(), "bytes": len(data),
                     "raw_byte_matches": matches, "origin_tracking_blob": origin})
    board = (ROOT / "docs/HANDOFF.md").read_text(encoding="utf-8").splitlines()
    sync_rows = [{"line": i, "task": line.split("|")[1].strip(),
                  "state": line.split("|")[3].strip()}
                 for i, line in enumerate(board, 1)
                 if line.startswith("| three-way sync,")]
    result = {
        "schema": "sync-openai-path-collision-diagnosis-v1",
        "utc": datetime.now(timezone.utc).isoformat(),
        "source_pins": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in
                        ("scripts/sync_state.py", "tests/unit/scaffold/test_sync_state.py", "docs/HANDOFF.md")},
        "helper_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "pattern_extracted_by_stdlib_ast_only": {"assignment_line": node.lineno,
                                                "pattern_line": item.lineno,
                                                "synchronizer_imported_or_invoked": False},
        "scope": "Exactly the eight declared risk artifacts, current updater/test/HANDOFF and SAME two receipt memory paths. Raw-byte regex diagnosis only, not a whole-cache/security scan.",
        "inputs": rows,
        "match_count": sum(len(row["raw_byte_matches"]) for row in rows),
        "unclassified_match_count": sum(not hit["inside_known_literal_filename"]
                                         for row in rows for hit in row["raw_byte_matches"]),
        "origin_limit": "Local refs/remotes/origin/sync-state only, without fetch/push/sync. Existing blob may be stale: compare current SHA rather than treating existence as current publication.",
        "work_board": {"sync_rows": sync_rows, "different_active_sync_claim_visible": any(
            row["state"].startswith("ACTIVE") for row in sync_rows),
            "future_claim_required": True, "current_task_remains_same_R11": True},
        "existing_test_references": [
            {"path": "tests/unit/scaffold/test_sync_state.py", "line": 371, "scope": "assembled key positives"},
            {"path": "tests/unit/scaffold/test_sync_state.py", "line": 377, "scope": "only short-prefix/binary ordinary negatives"},
            {"path": "tests/unit/scaffold/test_sync_state.py", "line": 382, "scope": "binary and UTF16 positives"},
            {"path": "tests/unit/scaffold/test_sync_state.py", "line": 645, "scope": "filtered present file retains old remote bytes"},
            {"path": "tests/unit/scaffold/test_sync_state.py", "line": 1987, "scope": "assigned exchange key stays out of origin"}],
        "proposal_not_implemented_or_tested": {
            "minimal_change": "Only OpenAI prefix gets a fixed-width negative lookbehind for ASCII key-token characters, preventing a start inside a longer identifier/filename. Keep its existing prefix/body, all other key patterns, assignment screening and encoded-form scanning.",
            "candidate_regex": "(?<![A-Za-z0-9_-])sk-(?:proj-)?[A-Za-z0-9_-]{32,}",
            "boundary_policy": "Recognize standalone key tokens. Whitespace, quotes, colon, equals and slash are valid preceding delimiters; ASCII letters/digits/underscore/hyphen are token constituents. Parent must adopt this narrower high-precision token policy before any code change.",
            "required_future_controls": [
                "Assembled legacy/project key positives at byte0, after whitespace/newline, JSON quotes/colon/equals and Authorization Bearer; suffix quote/whitespace/punctuation.",
                "Existing fake OpenAI and Anthropic, every other SECRET_PATTERNS member and assignment positives remain detected; no literal secret-looking test string in repository.",
                "Actual known risk evidence path components and full JSON/Markdown/Windows-POSIX paths are ordinary negatives, including updater and SAME notes examples assembled from nonsensitive parts.",
                "Token-attached ASCII-letter/digit/underscore/hyphen prefixes are negatives; separators before a standalone key remain positives. Explicitly document changed treatment of arbitrary key substrings in longer tokens.",
                "Both positive standalone keys and filename negatives in UTF8, UTF16/BOM, UTF16LE and UTF16BE; existing binary-prefix checks retained.",
                "Hermetic actual sync publishes formerly filtered nonsensitive cache and SAME notes, preserves an older remote value until a valid replacement, and still omits actual assembled keys from every Git object."]},
        "tracked_edits": 0, "functional_tests_or_sync_runs": 0,
        "secret_text_emitted_or_saved": False,
    }
    output = HERE / "sync-openai-path-collision-diagnosis.json"
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"path": str(output), "sha256": sha256(output.read_bytes()).hexdigest(),
                      "explicit_inputs": len(rows), "match_count": result["match_count"],
                      "unclassified_match_count": result["unclassified_match_count"],
                      "matching_inputs": sum(bool(row["raw_byte_matches"]) for row in rows),
                      "origin_absent": sum(row["origin_tracking_blob"] is not None and not row["origin_tracking_blob"]["blob_exists"] for row in rows),
                      "origin_stale": sum(row["origin_tracking_blob"] is not None and row["origin_tracking_blob"]["blob_exists"] and not row["origin_tracking_blob"]["blob_matches_current_bytes"] for row in rows)}))


if __name__ == "__main__":
    main()
