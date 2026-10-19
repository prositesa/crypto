"""Apply explicit reviewed reference errata, preserving every original audit byte."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def main() -> None:
    path = HERE / "integration-audit.json"
    original = path.read_bytes()
    assert digest(original) == "cd3f66565429729b0d613cdc1fb5eca643860e4176b006209d76113407ccd3b5"
    correction_path = HERE / "merged-reference-corrections.json"
    raw = correction_path.read_bytes()
    assert digest(raw) == "9121e2c1914905b192b9a8aeeb0fae39bc0bbce60b77c62be8013b2c7c5873bd"
    correction = json.loads(raw)
    before = json.loads(original)
    document = deepcopy(before)
    exclusions = {row["id"]: row for row in correction["exclusions"]}
    assert sorted(exclusions) == correction["affected_ids"]
    for row in document["rows"]:
        refs = row["references_at_original_audit_snapshot"]
        excluded = exclusions.get(row["id"], {}).get("exclude_from_accepted_evidence", [])
        assert set(excluded) <= set(refs)
        row["accepted_evidence_references"] = sorted(set(refs) - set(excluded))
        if excluded:
            row["reference_errata"] = exclusions[row["id"]]
    for old, new in zip(before["rows"], document["rows"], strict=True):
        assert all(old[key] == new[key] for key in old)
    document["schema"] = "numbered-improvement-integration-audit-v2"
    document["reference_errata"] = {
        "path": correction_path.name, "sha256": digest(raw),
        "applied_utc": datetime.now(timezone.utc).isoformat(),
        "preserved_initial_integration_sha256": digest(original),
        "scope": "Exclude28 irrelevant Kelly citations across14rows; no requirement/status/phase/acceptance/original_row changes;179 retains its legitimate Kelly foundation evidence.",
        "original_snapshot_references_remain_historical": True,
    }
    assert document["counts"] == {"PARTIAL": 113, "planned-only": 57, "missing": 9}
    history = HERE / "history"
    history.mkdir(exist_ok=True)
    with (history / "integration-audit-initial-cd3f6656.json").open("xb") as stream:
        stream.write(original)
    assert (history / "integration-audit-initial-cd3f6656.json").read_bytes() == original
    encoded = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    temporary = path.with_name(path.name + ".errata.tmp")
    temporary.write_bytes(encoded)
    if path.read_bytes() != original:
        temporary.unlink()
        raise RuntimeError("Concurrent integration audit edit")
    temporary.replace(path)
    annex = ROOT / "docs/spec/decision-quality-requirements-2026-10-19.md"
    annex_before = annex.read_bytes()
    assert digest(annex_before) == "c405e4a62146df486aa5e3c9e3f33a5ed2936c72726b0a7a30a8974f2081d766"
    text = annex_before.decode("utf-8")
    anchor = "References name the original hashed audit snapshot. Existing tests were read, not\nrerun for this audit; R10 repair receipts are separate. No new feature acceptance or\nruntime deployment is claimed by this table."
    assert text.count(anchor) == 1
    note = """
Independent review found28 irrelevant Kelly citations in14 learning rows of the
original121–180 audit. Explicit `merged-reference-corrections.json` excludes those
from accepted evidence; the canonical integration audit applies this errata and
preserves raw snapshot references/original rows. Initial bytes remain in `history/`.
No requirement, status, phase or acceptance condition changed. Source existence and
valid line numbers alone never establish that a reference implements a feature.
"""
    text = text.replace(anchor, anchor + "\n" + note, 1)
    annex_tmp = annex.with_name(annex.name + ".errata.tmp")
    annex_tmp.write_text(text, encoding="utf-8", newline="\n")
    if annex.read_bytes() != annex_before:
        annex_tmp.unlink()
        raise RuntimeError("Concurrent annex edit")
    annex_tmp.replace(annex)
    assert correction_path.read_bytes() == raw
    print(json.dumps({"integration_sha256": digest(encoded), "annex_sha256": digest(annex.read_bytes()),
                      "affected_rows": len(exclusions), "excluded_references": sum(len(row["exclude_from_accepted_evidence"]) for row in exclusions.values()),
                      "requirements_changed": False, "counts": document["counts"]}))


if __name__ == "__main__":
    main()
