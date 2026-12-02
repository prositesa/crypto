"""Synthetic controls prepared for Linux x86; not run on Windows or against live data."""
import copy
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

path = Path(__file__).with_name("publication_w_candidate_v2.py")
spec = importlib.util.spec_from_file_location("W_v2_pure_control_subject", path)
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


class CaptureAdapterControls(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="W-v2-controls-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.patch = mock.patch.object(w, "CANON", self.root)
        self.patch.start(); self.addCleanup(self.patch.stop)
        self.plan_folder = self.root / ".cache/integration/p8-resume-20261201/sync-publication-proof"
        self.plan_folder.mkdir(parents=True)
        self.plan = self.plan_folder / "w-owned-plan-control.json"
        self.destination = self.root / ".cache/integration/p8-publication-W-control.json"
        self.bad = "cache/integration/p8-resume-20261201/control-bad.json"
        self.responses = {OWN: (b"owned-ok", None)}
        self.hash_inputs = []
        self.public_reads = []
        self.plan_calls = 0
        self.plan_reason = None
        self.changed_plan_on_second_read = False
        self.rules = SimpleNamespace(name_reason=lambda name: None, content_reason=lambda data, assignments=False: None)
        outer = self
        class Previous:
            @staticmethod
            def fingerprint(data):
                outer.hash_inputs.append(data)
                return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        class Base:
            @staticmethod
            def local_path(key): return key
            @staticmethod
            def protected(name): return "credential" in name
            @staticmethod
            def policy(): return outer.rules
            @staticmethod
            def source_head(): return HEAD
            @staticmethod
            def branch_head(): return HEAD
            @staticmethod
            def public_bytes(path, rules):
                outer.public_reads.append(path)
                if isinstance(path, Path):
                    outer.plan_calls += 1
                    if outer.plan_reason: return None, outer.plan_reason
                    if outer.changed_plan_on_second_read and outer.plan_calls > 1: return b"changed-plan", None
                    return outer.plan_bytes, None
                value = outer.responses.get(path, (b"observer", None))
                if isinstance(value, BaseException): raise value
                return value
        self.previous, self.base = Previous, Base
        self.helper_patch = mock.patch.object(w, "helpers", return_value=(Previous, Base))
        self.helper_patch.start(); self.addCleanup(self.helper_patch.stop)
        self.set_plan([OWN, self.bad])

    def set_plan(self, owned):
        value = {"owned_paths": owned, "observer_paths": sorted(w.OBSERVERS), "primary": HEAD,
                 "source_publication_contract": {"primary": {"sha": HEAD}}}
        self.plan_bytes = json.dumps(value, sort_keys=True).encode()
        self.plan.write_bytes(self.plan_bytes)
        self.plan_sha = hashlib.sha256(self.plan_bytes).hexdigest()

    def assert_nothing_published(self):
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.destination.parent.glob("*.sync-tmp")), [])

    def test_capture_owned_OK_then_missing_refuses_entire_cut(self):
        self.responses[self.bad] = FileNotFoundError("synthetic-read-failure")
        with self.assertRaisesRegex(w.PlanError, "control-bad.json:UNAVAILABLE:FileNotFoundError"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assert_nothing_published()
        self.assertEqual(self.hash_inputs, [b"owned-ok"])

    def test_capture_owned_OK_then_policy_reject_no_protected_hash(self):
        self.responses[self.bad] = (None, "protected path")
        with self.assertRaisesRegex(w.PlanError, "control-bad.json:POLICY_REJECTED:protected path"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assert_nothing_published()
        self.assertEqual(self.hash_inputs, [b"owned-ok"])

    def test_capture_owned_OK_then_type_error_refuses(self):
        self.responses[self.bad] = ("not-bytes", None)
        with self.assertRaisesRegex(w.PlanError, "control-bad.json:READ_ERROR:CONTENT_TYPE_NOT_BYTES"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assert_nothing_published()
        self.assertEqual(self.hash_inputs, [b"owned-ok"])

    def test_capture_owned_read_error_has_path_and_reason(self):
        self.responses[self.bad] = PermissionError("synthetic")
        with self.assertRaisesRegex(w.PlanError, "control-bad.json:UNAVAILABLE:PermissionError"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assert_nothing_published()

    def test_outside_plan_readonly_trap_before_any_read_or_helper(self):
        outside = self.root / "outside.json"
        self.helper_patch.stop()
        with mock.patch.object(w, "helpers") as helpers, mock.patch.object(Path, "read_bytes", side_effect=AssertionError("read trap")):
            with self.assertRaisesRegex(w.PlanError, "PLAN_OUTSIDE_CLOSED_PUBLIC_NAMESPACE"):
                w.capture_plan(outside, "0" * 64, self.destination)
            helpers.assert_not_called()
        self.assert_nothing_published()

    def test_protected_plan_name_refused_before_public_read(self):
        protected = self.plan_folder / "w-owned-plan-credential.json"
        with self.assertRaisesRegex(w.PlanError, "PLAN_NAME_POLICY_REJECTED"):
            w.capture_plan(protected, "0" * 64, self.destination)
        self.assertEqual(self.public_reads, [])
        self.assert_nothing_published()

    def test_plan_policy_reject_precedes_hash_and_parse(self):
        self.plan_reason = "protected path"
        with self.assertRaisesRegex(w.PlanError, "PLAN_PUBLIC_READ_REJECTED"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assertEqual(self.hash_inputs, [])
        self.assert_nothing_published()

    def test_changed_plan_after_collection_refuses_cut(self):
        self.set_plan([OWN]); self.changed_plan_on_second_read = True
        with self.assertRaisesRegex(w.PlanError, "CAPTURE_INPUT_CHANGED"):
            w.capture_plan(self.plan, self.plan_sha, self.destination)
        self.assert_nothing_published()

    def test_foreign_policy_reject_is_observed_not_dropped(self):
        self.set_plan([OWN]); self.responses[FOREIGN] = (None, "protected path")
        result = w.capture_plan(self.plan, self.plan_sha, self.destination)
        saved = json.loads(self.destination.read_bytes())
        self.assertEqual(result["owned_rows"], 1)
        self.assertEqual(result["observer_rows"], 6)
        row = next(row for row in saved["observer_rows"] if row["path"] == FOREIGN)
        self.assertEqual(row["snapshot_unavailable"]["status"], "POLICY_REJECTED")
        self.assertEqual(list(self.destination.parent.glob("*.sync-tmp")), [])


class OwnedTemporaryControls(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="W-v2-writer-controls-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        patch = mock.patch.object(w, "CANON", self.root)
        patch.start(); self.addCleanup(patch.stop)
        self.folder = self.root / ".cache/integration"
        self.folder.mkdir(parents=True)
        self.destination = self.folder / "p8-publication-W-control.json"
        self.temporary = self.destination.with_name(self.destination.name + ".controlled.sync-tmp")
        patch = mock.patch.object(w, "owned_temp_path", return_value=self.temporary)
        patch.start(); self.addCleanup(patch.stop)
        self.payload = b'{"public":"control"}\n'

    def failing_open(self, stage, primary, extra=None, close_error=None):
        original = Path.open
        target = self.temporary
        class Wrapper:
            def __init__(self, stream): self.stream = stream
            @property
            def closed(self): return self.stream.closed
            def fileno(self): return self.stream.fileno()
            def write(self, data):
                if stage == "write":
                    if extra: extra()
                    raise primary
                return self.stream.write(data)
            def flush(self):
                if stage == "flush": raise primary
                return self.stream.flush()
            def close(self):
                self.stream.close()
                if close_error: raise close_error
        def opened(path, mode="r", *args, **kwargs):
            result = original(path, mode, *args, **kwargs)
            return Wrapper(result) if path == target and mode == "xb" else result
        return mock.patch.object(Path, "open", opened)

    def assert_clean_unpublished(self):
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.temporary.exists())

    def test_success_create_new_readback_and_temp_removed(self):
        result = w.write_new_manifest(self.destination, self.payload)
        self.assertEqual(self.destination.read_bytes(), self.payload)
        self.assertEqual(result["sha256"], hashlib.sha256(self.payload).hexdigest())
        self.assertFalse(self.temporary.exists())

    def test_write_error_primary_preserved_and_owned_temp_removed(self):
        primary = OSError("synthetic write")
        with self.failing_open("write", primary):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()
        self.assertIsNone(primary.capture_observation["cleanup_debt"])

    def test_flush_error_primary_preserved_and_temp_removed(self):
        primary = OSError("synthetic flush")
        with self.failing_open("flush", primary):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()

    def test_fsync_error_primary_preserved_and_temp_removed(self):
        primary = OSError("synthetic fsync")
        with mock.patch.object(w.os, "fsync", side_effect=primary):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()

    def test_publish_error_primary_preserved_and_temp_removed(self):
        primary = OSError("synthetic publish")
        with mock.patch.object(w.os, "link", side_effect=primary):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()
        self.assertEqual(primary.capture_observation["publication_effect"], "UNKNOWN")

    def test_cancel_preserved_and_temp_removed(self):
        primary = KeyboardInterrupt("synthetic cancel")
        with self.failing_open("write", primary):
            with self.assertRaises(KeyboardInterrupt) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()

    def test_close_debt_does_not_hide_first_write_error(self):
        primary = OSError("first write")
        with self.failing_open("write", primary, close_error=OSError("secondary close")):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary); self.assert_clean_unpublished()
        self.assertEqual(primary.capture_observation["cleanup_debt"][0]["reason"], "TEMP_STREAM_CLOSE_FAILED")

    def test_cleanup_failure_visible_without_hiding_primary(self):
        primary = OSError("first write")
        original = Path.unlink
        def unlink(path, *args, **kwargs):
            if path == self.temporary: raise PermissionError("synthetic cleanup")
            return original(path, *args, **kwargs)
        with self.failing_open("write", primary), mock.patch.object(Path, "unlink", unlink):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary)
        self.assertFalse(self.destination.exists()); self.assertTrue(self.temporary.exists())
        self.assertEqual(primary.capture_observation["cleanup_debt"][0]["reason"], "TEMP_UNLINK_FAILED")
        self.assertTrue(any("CAPTURE_OUTCOME" in note for note in primary.__notes__))

    def test_foreign_replaced_temp_preserved(self):
        primary = OSError("first write")
        alias = self.folder / "owned-control-alias"
        def replace():
            os.link(self.temporary, alias)
            self.temporary.unlink()
            self.temporary.write_bytes(b"foreign-temp")
        with self.failing_open("write", primary, extra=replace):
            with self.assertRaises(OSError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary)
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.temporary.read_bytes(), b"foreign-temp")
        self.assertEqual(primary.capture_observation["cleanup_debt"][0]["reason"], "FOREIGN_OR_REPLACED_TEMP_PRESERVED")

    def test_foreign_preexisting_temp_never_cleaned(self):
        self.temporary.write_bytes(b"foreign-temp")
        with self.assertRaises(FileExistsError) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertEqual(self.temporary.read_bytes(), b"foreign-temp")
        self.assertFalse(self.destination.exists())
        self.assertFalse(caught.exception.capture_observation["temporary_created"])

    def test_foreign_destination_appearing_at_publish_preserved(self):
        original = w.os.link
        def link(source, target, **kwargs):
            self.destination.write_bytes(b"foreign-destination")
            return original(source, target, **kwargs)
        with mock.patch.object(w.os, "link", link):
            with self.assertRaises(FileExistsError): w.write_new_manifest(self.destination, self.payload)
        self.assertEqual(self.destination.read_bytes(), b"foreign-destination")
        self.assertFalse(self.temporary.exists())

    def test_cancel_after_publish_retains_completed_destination(self):
        primary = KeyboardInterrupt("cancel after publish")
        original = Path.read_bytes
        def read(path):
            if path == self.destination: raise primary
            return original(path)
        with mock.patch.object(Path, "read_bytes", read):
            with self.assertRaises(KeyboardInterrupt) as caught: w.write_new_manifest(self.destination, self.payload)
        self.assertIs(caught.exception, primary)
        self.assertEqual(self.destination.read_bytes(), self.payload)
        self.assertFalse(self.temporary.exists())
        self.assertEqual(primary.capture_observation["publication_effect"], "PUBLISHED")


if __name__ == "__main__":
    unittest.main()
