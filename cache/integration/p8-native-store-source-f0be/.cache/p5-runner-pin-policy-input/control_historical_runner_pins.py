# ruff: noqa: INP001, PT009, T201 -- Standalone stdlib Linux controls, no product or router execution.
"""Classify exact published P5 JSON fields against retained public Git blob DATA.

No canonical workflow is imported. Both modules are copied snapshots next to this
script; their main functions never run. Every positive uses immutable real blobs,
with wrong source/consumer/location/literal/missing-object/changed-record controls.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

PUBLICATION = "62d262d470a7387896c45f2132e5ab33a9e0123b"
SOURCE = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
LEDGER = "docs/evidence/phase-5/exit-evidence.json"
EXIT = "docs/evidence/phase-5/phase-exit.json"
RUNNER = "scripts/linux_gate.py"
RUNNER_SHA = "5e53917b9e816eb2937ac54bdf0e502cacd1299a53e53f5d5757578848a77fe9"
LEDGER_SHA = "ce6595ab96d97576c86e869a402f28d11edf8b1433e72fd61eaf7d15a60e21b1"
EXIT_SHA = "d5538a673bc6d766d8e7cca7d2a80d5de599b7b72c157d7c9fca19b5f751a2c9"
OBJECT_INDEX_SHA = "24297db05b521d742283761e093ed9282e0bf9d7e80aba93a8e4da00e94b82d9"


def load_snapshot(name: str) -> ModuleType:
    path = Path(__file__).resolve().with_name(name)
    spec = importlib.util.spec_from_file_location("p5_pin_" + name.replace("-", "_"), path)
    if spec is None or spec.loader is None:
        raise RuntimeError("copied workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if Path(module.__file__).resolve() != path:
        raise RuntimeError("non-candidate module was imported")
    return module


class HistoricalRunnerPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(__file__).resolve().parent
        index = (cls.root / "git-objects.json").read_bytes()
        if hashlib.sha256(index).hexdigest() != OBJECT_INDEX_SHA:
            raise RuntimeError("public Git DATA index changed")
        cls.objects = {}
        for item in json.loads(index):
            path = cls.root / "git-objects" / item["fixture"]
            data = path.read_bytes()
            if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise RuntimeError("public Git DATA object changed: " + item["path"])
            cls.objects[item["head"], item["path"]] = data
        cls.candidate = load_snapshot("pregate.py")
        cls.before = load_snapshot("before-pregate.py")
        cls.ledger = cls.objects[PUBLICATION, LEDGER]
        cls.exit = cls.objects[PUBLICATION, EXIT]

    def read_object(self, head: str, path: str) -> bytes:
        try:
            return self.objects[head, path]
        except KeyError:
            raise subprocess.CalledProcessError(128, ["git", "show", f"{head}:{path}"]) from None

    def pins(self, consumer: str, raw: bytes) -> dict[tuple[int, str], str]:
        return self.candidate.verified_p5_ledger_pins(consumer, raw, self.read_object)

    def test_exact_original_publications_and_runner_are_fixture_inputs(self) -> None:
        self.assertEqual(hashlib.sha256(self.ledger).hexdigest(), LEDGER_SHA)
        self.assertEqual(hashlib.sha256(self.exit).hexdigest(), EXIT_SHA)
        self.assertEqual(hashlib.sha256(self.read_object(SOURCE, RUNNER)).hexdigest(), RUNNER_SHA)
        self.assertEqual(json.loads(self.ledger)["product_head"], SOURCE)
        self.assertEqual(json.loads(self.exit)["accepted_head"], SOURCE)

    def test_two_measured_runner_fields_classify_at_their_exact_lines(self) -> None:
        ledger = self.pins(LEDGER, self.ledger)
        phase_exit = self.pins(EXIT, self.exit)
        self.assertEqual(ledger[2174, RUNNER], RUNNER_SHA)
        self.assertEqual(phase_exit, {(7, RUNNER): RUNNER_SHA})
        self.assertEqual(set(self.candidate.P5_HISTORICAL_CONSUMERS), {LEDGER, EXIT})

    def test_every_existing_field_remains_identical_to_the_original_classifier(self) -> None:
        original = self.before.verified_p5_ledger_pins(LEDGER, self.ledger, self.read_object)
        self.assertEqual(len(original), 13)
        current = self.pins(LEDGER, self.ledger)
        self.assertEqual(
            {key: value for key, value in current.items() if key != (2174, RUNNER)}, original
        )
        self.assertEqual(len(current), 14)
        self.assertNotIn(1999, {line for line, _ in current})
        self.assertNotIn(2036, {line for line, _ in current})

    def test_same_bytes_at_another_consumer_are_not_an_exception(self) -> None:
        for consumer in (
            "docs/evidence/phase-5/copied-exit-evidence.json",
            "scripts/linux_gate.py",
        ):
            self.assertEqual(self.pins(consumer, self.ledger), {})
            self.assertEqual(self.pins(consumer, self.exit), {})

    def test_each_consumer_has_its_own_record_hash(self) -> None:
        self.assertEqual(self.pins(EXIT, self.ledger), {})
        self.assertEqual(self.pins(LEDGER, self.exit), {})

    def test_wrong_location_target_or_literal_cannot_match_a_returned_pin(self) -> None:
        for consumer, raw, line in ((LEDGER, self.ledger, 2174), (EXIT, self.exit, 7)):
            pins = self.pins(consumer, raw)
            self.assertNotEqual(pins.get((line + 1, RUNNER)), RUNNER_SHA)
            self.assertNotEqual(pins.get((line, "scripts/another_runner.py")), RUNNER_SHA)
            self.assertNotEqual(pins.get((line, RUNNER)), "0" * 64)
            self.assertNotEqual(
                pins.get((line, RUNNER)), hashlib.sha256(b"current runner").hexdigest()
            )

    def test_wrong_qualified_source_blob_refuses_both_records(self) -> None:
        def changed_source(head: str, path: str) -> bytes:
            data = self.read_object(head, path)
            return data + b"\n# changed runner\n" if (head, path) == (SOURCE, RUNNER) else data

        for consumer, raw in ((LEDGER, self.ledger), (EXIT, self.exit)):
            self.assertEqual(
                self.candidate.verified_p5_ledger_pins(consumer, raw, changed_source), {}
            )

    def test_missing_qualified_source_git_object_refuses_both_records(self) -> None:
        def missing_source(head: str, path: str) -> bytes:
            if (head, path) == (SOURCE, RUNNER):
                raise subprocess.CalledProcessError(128, ["git", "show", f"{head}:{path}"])
            return self.read_object(head, path)

        for consumer, raw in ((LEDGER, self.ledger), (EXIT, self.exit)):
            self.assertEqual(
                self.candidate.verified_p5_ledger_pins(consumer, raw, missing_source), {}
            )

    def test_changed_or_missing_publication_git_object_refuses_both_records(self) -> None:
        def changed_publication(head: str, path: str) -> bytes:
            data = self.read_object(head, path)
            return data + b"\n" if head == PUBLICATION else data

        def missing_publication(head: str, path: str) -> bytes:
            if head == PUBLICATION:
                raise subprocess.CalledProcessError(128, ["git", "show", f"{head}:{path}"])
            return self.read_object(head, path)

        for consumer, raw in ((LEDGER, self.ledger), (EXIT, self.exit)):
            for reader in (changed_publication, missing_publication):
                self.assertEqual(self.candidate.verified_p5_ledger_pins(consumer, raw, reader), {})

    def test_modified_record_and_wrong_literal_refuse_before_git_lookup(self) -> None:
        def no_read(head: str, path: str) -> bytes:
            raise AssertionError(f"unverified input reached Git lookup: {head}:{path}")

        for consumer, raw in ((LEDGER, self.ledger), (EXIT, self.exit)):
            for altered in (raw + b"\n", raw.replace(RUNNER_SHA.encode(), b"0" * 64, 1)):
                self.assertEqual(
                    self.candidate.verified_p5_ledger_pins(consumer, altered, no_read), {}
                )

    def test_exact_qualified_source_head_is_used_for_each_new_runner_field(self) -> None:
        seen = []

        def tracked_reader(head: str, path: str) -> bytes:
            seen.append((head, path))
            return self.read_object(head, path)

        for consumer, raw in ((LEDGER, self.ledger), (EXIT, self.exit)):
            seen.clear()
            self.assertTrue(self.candidate.verified_p5_ledger_pins(consumer, raw, tracked_reader))
            self.assertIn((SOURCE, RUNNER), seen)
            self.assertEqual({head for head, path in seen if path == RUNNER}, {SOURCE})
            self.assertEqual(seen[0], (PUBLICATION, consumer))


def main() -> int:
    if not sys.platform.startswith("linux"):
        raise RuntimeError("controls run only on Linux through the official workflow")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(HistoricalRunnerPins)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(
        json.dumps(
            {
                "controls": result.testsRun,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "candidate_only": True,
                "real_public_git_blob_fixtures": True,
                "router_contacted": False,
            }
        )
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
