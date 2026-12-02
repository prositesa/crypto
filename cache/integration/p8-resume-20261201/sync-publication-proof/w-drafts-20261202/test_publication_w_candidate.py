"""Synthetic controls prepared for Linux x86; not run on Windows or against live data."""
import copy
import importlib.util
import sys
import unittest
from pathlib import Path

path = Path(__file__).with_name("publication_w_candidate.py")
spec = importlib.util.spec_from_file_location("W_pure_control_subject", path)
w = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = w
spec.loader.exec_module(w)

OWN = "cache/integration/p8-resume-20261201/control-owned.json"
OID = "a" * 40
OLD = "b" * 40
HEAD = "c" * 40
NEW = "d" * 40
REF = "e" * 40
FOREIGN = "cache/integration/p6-resume-20261130/integrated-review.md"


def fixture():
    manifest = {"owned_rows": [{"path": OWN, "oid": OID, "bytes": 7}],
                "observer_rows": [{"path": key, "oid": OLD, "bytes": 3} for key in sorted(w.OBSERVERS)],
                "source_publication_contract": {"primary": {"sha": HEAD}}}
    remote = {OWN: {"type": "blob", "sha": OID, "size": 7}}
    local = {OWN: {"status": "OK", "oid": OID, "bytes": 7}}
    for key in w.OBSERVERS:
        remote[key] = {"type": "blob", "sha": OLD, "size": 3}
        local[key] = {"status": "OK", "oid": OLD, "bytes": 3}
    frame = {"source_before": {"local": HEAD, "public": HEAD},
             "source_after": {"local": HEAD, "public": HEAD},
             "ref_before": REF, "ref_after": REF,
             "manifest_before": b"frozen-control", "manifest_after": b"frozen-control",
             "public_commits": {"primary": HEAD}}
    return manifest, remote, copy.deepcopy(local), copy.deepcopy(local), frame


class OwnedAndObserverControls(unittest.TestCase):
    def check_frame(self, values):
        return w.evaluate(*values)

    def test_all_owned_match(self):
        result = self.check_frame(fixture())
        self.assertTrue(result["owned_publication_pass"])
        self.assertEqual(result["owned_counts"], {"MATCH": 1, "MISSING": 0, "DIFFERS": 0})
        self.assertFalse(result["phase_acceptance"])
        self.assertFalse(result["actual_case0"])

    def test_foreign_after_cut_drift_is_visible_nonblocking(self):
        values = fixture()
        values[1][FOREIGN] = {"type": "blob", "sha": NEW, "size": 9}
        values[2][FOREIGN] = values[3][FOREIGN] = {"status": "OK", "oid": NEW, "bytes": 9}
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        observer = next(row for row in result["observer_rows"] if row["path"] == FOREIGN)
        self.assertTrue(observer["changed_since_cut"])
        self.assertTrue(observer["current_matches_remote"])

    def test_foreign_changes_during_probe_remain_visible(self):
        values = fixture()
        values[3][FOREIGN] = {"status": "OK", "oid": NEW, "bytes": 9}
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        self.assertTrue(next(row for row in result["observer_rows"] if row["path"] == FOREIGN)["changed_during_probe"])

    def test_foreign_missing_remote_does_not_become_owned_success_claim(self):
        values = fixture()
        del values[1][FOREIGN]
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        row = next(row for row in result["observer_rows"] if row["path"] == FOREIGN)
        self.assertIsNone(row["remote_oid"])
        self.assertFalse(row["current_matches_remote"])

    def test_foreign_policy_rejection_is_explicit_nonblocking(self):
        values = fixture()
        values[3][FOREIGN] = {"status": "POLICY_REJECTED", "reason": "protected path"}
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        self.assertEqual(next(row for row in result["observer_rows"] if row["path"] == FOREIGN)["local_after"]["status"], "POLICY_REJECTED")

    def test_foreign_unavailable_at_cut_can_appear_later(self):
        values = fixture()
        row = next(row for row in values[0]["observer_rows"] if row["path"] == FOREIGN)
        row.pop("oid"); row.pop("bytes"); row["snapshot_unavailable"] = {"status": "UNAVAILABLE"}
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        self.assertTrue(next(row for row in result["observer_rows"] if row["path"] == FOREIGN)["changed_since_cut"])

    def test_owned_missing_remote_fails(self):
        values = fixture(); del values[1][OWN]
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_wrong_oid_fails(self):
        values = fixture(); values[1][OWN]["sha"] = NEW
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_wrong_bytes_fails(self):
        values = fixture(); values[1][OWN]["size"] = 8
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_tree_is_not_blob(self):
        values = fixture(); values[1][OWN]["type"] = "tree"
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_local_changed_before_fails(self):
        values = fixture(); values[2][OWN]["oid"] = NEW
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_local_changed_after_fails(self):
        values = fixture(); values[3][OWN]["oid"] = NEW
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_policy_rejection_fails_without_dropping_row(self):
        values = fixture(); values[3][OWN] = {"status": "POLICY_REJECTED", "reason": "protected path"}
        result = self.check_frame(values)
        self.assertFalse(result["owned_publication_pass"])
        self.assertEqual(len(result["owned_rows"]), 1)

    def test_ref_movement_fails(self):
        values = fixture(); values[4]["ref_after"] = NEW
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_manifest_movement_fails(self):
        values = fixture(); values[4]["manifest_after"] = b"changed"
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_source_local_public_mismatch_fails(self):
        values = fixture(); values[4]["source_after"]["public"] = NEW
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_source_current_head_moves_fails(self):
        values = fixture(); values[4]["source_after"] = {"local": NEW, "public": NEW}
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_missing_current_source_oids_fail(self):
        values = fixture(); values[4]["source_before"] = values[4]["source_after"] = {"local": None, "public": None}
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_missing_immutable_commit_fails(self):
        values = fixture(); values[4]["public_commits"] = {}
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_stable_new_doc_head_is_informative_not_a_retag(self):
        values = fixture(); values[4]["source_before"] = values[4]["source_after"] = {"local": NEW, "public": NEW}
        result = self.check_frame(values)
        self.assertTrue(result["owned_publication_pass"])
        self.assertFalse(result["source_expected_is_current_head"])
        self.assertTrue(result["historical_V_verdict_not_retagged"])

    def test_history_does_not_override_owned_missing(self):
        values = fixture(); values[0]["historical_matches"] = [OWN]; del values[1][OWN]
        self.assertFalse(self.check_frame(values)["owned_publication_pass"])

    def test_owned_cannot_be_reclassified_as_observer(self):
        values = fixture(); values[0]["owned_rows"][0]["path"] = FOREIGN
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_unknown_observer_rejected(self):
        values = fixture(); values[0]["observer_rows"][0]["path"] = "cache/integration/unapproved-foreign.json"
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_duplicate_owned_rejected(self):
        values = fixture(); values[0]["owned_rows"].append(dict(values[0]["owned_rows"][0]))
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_escape_rejected(self):
        values = fixture(); values[0]["owned_rows"][0]["path"] = "cache/integration/../../outside.json"
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_bool_owned_size_rejected(self):
        values = fixture(); values[0]["owned_rows"][0]["bytes"] = True
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_unapproved_memory_rejected(self):
        values = fixture(); values[0]["owned_rows"][0]["path"] = "claude-memory/unapproved.md"
        with self.assertRaises(w.PlanError): self.check_frame(values)

    def test_policy_rejected_bytes_are_never_fingerprinted(self):
        class Previous:
            @staticmethod
            def fingerprint(data):
                raise AssertionError("forbidden content must not be fingerprinted")
        class Base:
            @staticmethod
            def local_path(key): return key
            @staticmethod
            def public_bytes(path, rules): return None, "protected path"
        value = w.local_observation(Previous, Base, OWN, None)
        self.assertEqual(value, {"status": "POLICY_REJECTED", "reason": "protected path"})


if __name__ == "__main__":
    unittest.main()
