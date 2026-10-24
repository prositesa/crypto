"""Read-only two-parent document-union proof and saved failed-node selections."""

import collections
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OUT = HERE / "independent-union-review.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_text(ref):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", "show", ref + ":docs/GLOSSARY.md"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")


def subsequence(original, candidate):
    position = 0
    matched = []
    for line in original:
        position = candidate.index(line, position) + 1
        matched.append(position)
    return {"complete": True, "original_lines": len(original), "last_candidate_line": position, "matched_positions_sha256": hashlib.sha256(json.dumps(matched).encode()).hexdigest()}


assert not OUT.exists()
names = ("base-0525.md", "kr1-68bdaa.md", "damaged-180.md", "candidate.md", "recovery-proposal.json")
before = {name: sha(HERE / name) for name in names}
base = (HERE / names[0]).read_text(encoding="utf-8").splitlines()
kr1 = (HERE / names[1]).read_text(encoding="utf-8").splitlines()
candidate = (HERE / names[3]).read_text(encoding="utf-8").splitlines()
assert before["base-0525.md"] == hashlib.sha256(git_text("0525a5d58").encode()).hexdigest()
assert before["kr1-68bdaa.md"] == hashlib.sha256(git_text("68bdaa5a7").encode()).hexdigest()
old_kr1 = git_text("68bdaa5a7^").splitlines()
old_r14 = git_text("0525a5d58^").splitlines()
kr1_additions = collections.Counter(kr1) - collections.Counter(old_kr1)
candidate_additions = collections.Counter(candidate) - collections.Counter(base)
assert kr1_additions == candidate_additions
assert not (collections.Counter(base) - collections.Counter(candidate))
assert len(candidate) == 1544 and (HERE / "candidate.md").stat().st_size == 253289
assert before["candidate.md"] == "1a7e75acebd49be1786a0d7e0e694e41bdf5fa4ed749772fc62f62725dba40e8"
proofs = {"full_0525": subsequence(base, candidate), "full_68bdaa_KR1": subsequence(kr1, candidate)}
headings = collections.Counter(line for line in candidate if line.startswith("#"))
assert headings == collections.Counter(line for line in base if line.startswith("#"))
assert all(value == 1 for value in headings.values()) and len(headings) == 44
codes = ("NTC.SETTLEMENT_FX_UNKNOWN", "NTC.SETTLEMENT_BASIS_TWO_LEG", "RISK.SETTLEMENT_BASIS_EXTREME", "RISK.INSTRUMENT_DISLOCATED", "RISK.VENUE_POSITION_CAP")
code_counts = {code: sum(line.startswith(f"| `{code}` |") for line in candidate) for code in codes}
assert set(code_counts.values()) == {1}
namespace_rows = [line for line in kr1_additions if line.startswith("| `") and " | NEVER | " in line]
assert len(namespace_rows) == 5
assert all(candidate.count(line) == 1 for line in namespace_rows)
r14_additions = collections.Counter(base) - collections.Counter(old_r14)
assert sum(r14_additions.values()) == 14
assert all(collections.Counter(candidate)[line] >= count for line, count in r14_additions.items())
assert all(any(f"`{name}`" in line for line in candidate) for name in ("GUARD.HEADROOM_GAP", "GUARD.CANCEL_TERMINAL", "GUARD.FEE_ABOVE_CEILING", "GUARD_DISAGREE", "HUMAN_SAFEBOX"))
after = {name: sha(HERE / name) for name in names}
assert before == after
payload = {
    "status": "CLOSED_INDEPENDENT_DOCUMENT_UNION_REVIEW_NO_FINDINGS_NO_TESTS_OR_TRACKED_EDITS",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "hashes_before": before,
    "hashes_after": after,
    "candidate_bytes": 253289,
    "candidate_lines": 1544,
    "both_full_parent_ordered_subsequence_proofs": proofs,
    "exact_added_line_multiset_equals_only_KR1_commit_insertions": True,
    "new_line_count": sum(kr1_additions.values()),
    "all44original_headings_exact_once_no_new_or_duplicate_heading": True,
    "new_risk_code_row_counts": code_counts,
    "five_new_namespace_rows_exactly_once": namespace_rows,
    "KR1_calibration_and_explicit_debt_prose_retained": [line for line in kr1_additions if line.startswith("KR1's proposed defaults")],
    "R14_original_0525_fourteen_added_lines_all_retained": dict(r14_additions),
    "R14_wording_precision": "0525's GLOSSARY delta is14guard-race/state lines. This audit preservesallofit. Literalphase-exitkeys invariants_green/property_cases were not in either original GLOSSARY; no extra invented definitions are added by recovery.",
    "append_only_semantics": "Wholecomplete0525andwholecompleteKR1arebothverbatimorderedsubsequences. Counterdifferenceisexactly17KR1insertedlinesincludingblanks; no originalline/code/kind/state/grant/proposeddefaultisrewritten. All2.13/2.14/latersectionsandoriginaltailremain.",
    "source_provenance": "BothoriginalGitparentscomplete; d9mergealonecreatestruncation. Thiscandidateisreviewablecompleteunion,notwhole-docrollbackornewpolicy.",
    "review_scope": "Readcachedcandidate/preimagesandGitobjects only; no importingproject/test code, no tests/reruns and no candidate/product/docs/Gitmutations. Rootownsclaim/sync/application/nativefailedselection.",
    "findings": [],
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
matrix = json.loads((HERE.parent / "causal-matrix.json").read_text(encoding="utf-8"))
all_nodes = sorted({row["id"] for group in matrix["clusters"].values() for row in group})
glossary_nodes = sorted(row["id"] for row in matrix["clusters"]["GLOSSARY_MERGE_TRUNCATION"])
assert len(all_nodes) == 126 and len(glossary_nodes) == 122
for name, values in (("selection-nodes.json", all_nodes), ("glossary-selection-nodes.json", glossary_nodes)):
    target = HERE.parent / name
    assert not target.exists()
    target.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT), "findings": [], "full_parent_subsequences": True, "selection126": str(HERE.parent / "selection-nodes.json"), "glossary122": str(HERE.parent / "glossary-selection-nodes.json")}))
