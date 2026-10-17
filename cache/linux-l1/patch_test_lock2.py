"""Throwaway patch helper for the release-age part of test_lock.py (L1). Not part of the tree."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "tests" / "unit" / "scaffold" / "test_lock.py"
t = P.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, (old[:80], t.count(old))
    t = t.replace(old, new)


rep('''def test_every_locked_wheel_has_one_age_record_with_the_locked_hash() -> None:
    records = {(canonical(row["name"]), row["version"]): row for row in _json(AGES)["wheels"]}
    locked = _locked_wheels()
    assert set(records) == set(locked)
    for key, hashes in locked.items():
        assert hashes == (records[key]["sha256"],), key
        assert records[key]["yanked"] is False, key
        assert records[key]["index_sha256_matches_lock"] is True, key
''', '''def _manifest_wheels() -> dict[str, str]:
    """sha256 -> wheel file name of every wheel of every manifest row."""
    manifest = _json(MANIFEST)
    return {
        wheel["sha256"]: wheel["wheel"]
        for rows in manifest["locks"].values()
        for row in rows
        for wheel in row["wheels"]
    }


def test_every_locked_wheel_file_has_one_age_record_with_its_hash() -> None:
    """One record per wheel FILE (L1): a compiled pin has one record per architecture."""
    records: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in _json(AGES)["wheels"]:
        records.setdefault((canonical(row["name"]), row["version"]), []).append(row)
    locked = _locked_wheels()
    assert set(records) == set(locked)
    files = _manifest_wheels()
    for key, hashes in locked.items():
        assert sorted(hashes) == sorted(row["sha256"] for row in records[key]), key
        for row in records[key]:
            assert row["wheel"] == files[row["sha256"]], key
            assert row["yanked"] is False, key
            assert row["index_sha256_matches_lock"] is True, key
''')
rep('''def test_the_release_age_policy_is_the_cooldown_that_the_user_adopted() -> None:
    """Closing answer D2 (2026-10-09): a cooldown of 3 days, accepted by the user, dated."""
    policy = _json(POLICY)
    assert policy["accepted_by_user"] is True
    assert policy["accepted_on"] == "2026-10-09"
    assert policy["status"].startswith("ADOPTED 2026-10-09")
    assert policy["min_release_age_days"] == 3
    assert policy["young_pins"] == [], "the adopted cooldown leaves no young pin to list"
''', '''def test_the_release_age_policy_is_the_cooldown_that_the_user_adopted() -> None:
    """Closing answer D2 (2026-10-09): a cooldown of 3 days, accepted by the user, dated."""
    policy = _json(POLICY)
    assert policy["accepted_by_user"] is True
    assert policy["accepted_on"] == "2026-10-09"
    assert policy["status"].startswith("ADOPTED 2026-10-09")
    assert policy["min_release_age_days"] == 3
    assert policy["young_pins"] == [], "the adopted cooldown leaves no young pin to list"


def test_the_linux_re_lock_moved_the_reference_to_its_index_read_and_held_every_version() -> None:
    """Linux port decision D1/D2 (2026-10-15): reference = the index read date, cutoff = that
    date minus 3 days at 00:00Z, every version held (Option B, the documented re-lock)."""
    policy = _json(POLICY)
    assert policy["age_reference_date"] == "2026-10-15"
    assert policy["uploaded_prior_to"] == "2026-10-12T00:00:00Z"
    assert "LINUX RE-LOCK 2026-10-15" in policy["status"]
    assert "no version moved" in policy["status"]
    assert _json(AGES)["read_on"] == "2026-10-15"
''')
rep('''    assert "urllib" in ages["provenance"]
    assert len(ages["wheels"]) == len(_locked_wheels())
''', '''    assert "urllib" in ages["provenance"]
    assert "D1/D2" in ages["scope_status"]
    assert len(ages["wheels"]) == sum(len(hashes) for hashes in _locked_wheels().values())
    assert len(ages["wheels"]) == len(_manifest_wheels())
''')

P.write_text(t, encoding="utf-8", newline="\n")
print("patched")
