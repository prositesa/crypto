"""Actual SQLite Root decisions bind the precise previewed row, never its reused code."""

import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.safebox.approve.test_pairing import PHONE, must, pairing
from tests.safebox.consent.support import book
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.approve import pairing as module


def preview(p: module.Pairing) -> dict[str, object]:
    rows = must(p.list_root({}))["pending"]
    assert isinstance(rows, list)
    assert len(rows) == 1
    assert isinstance(rows[0], dict)
    return rows[0]


def test_a_root_decision_without_its_previewed_reference_is_malformed(tmp_path: Path) -> None:
    """Only {display_id, expected_ref}: the old code-only root decision has no producer."""
    with book(tmp_path) as b:
        p, devices = pairing(b)
        try:
            must(p.start({"source": PHONE, "device": "Phone"}))
            row = preview(p)
            for decide in (p.approve_root, p.reject_root):
                assert decide({"display_id": row["display_id"]}) is None
                assert decide({"expected_ref": row["expected_ref"]}) is None
                assert decide({**row}) is None
            assert preview(p) == row  # still pending: nothing was decided
        finally:
            p.close()
            devices.close()


def test_conditional_preview_is_root_only_and_original_finish_still_issues_once(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            start = must(p.start({"source": PHONE, "device": "Phone"}))
            row = preview(p)
            ref = row["expected_ref"]
            assert set(row) == {"display_id", "source", "device", "age_s", "expected_ref"}
            assert set(p.pending(b.clock.now_utc_ns())[0]) == {
                "display_id",
                "source",
                "device",
                "age_s",
            }
            assert str(start["pre"]) not in json.dumps(row)
            args = {"display_id": row["display_id"], "expected_ref": ref}
            assert must(p.approve_root(args))["decision"] == "APPROVED"
            assert must(p.approve_root(args)) == {"refused": "UNKNOWN"}
            finished = must(p.finish({"pre": start["pre"], "source": PHONE}))
            assert devices.known(str(finished["device"]), b.clock.now_utc_ns())
            assert must(p.finish({"pre": start["pre"], "source": PHONE})) == {"refused": "PAIR"}
        finally:
            p.close()
            devices.close()


def test_expired_code_reuse_cannot_redirect_old_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(secrets, "choice", lambda alphabet: alphabet[0])
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            must(p.start({"source": PHONE, "device": "Original"}))
            old = preview(p)
            b.clock.advance(module.PAIR_TTL_NS)
            must(p.start({"source": PHONE, "device": "Replacement"}))
            new = preview(p)
            assert old["display_id"] == new["display_id"]
            assert old["expected_ref"] != new["expected_ref"]
            assert must(
                p.approve_root(
                    {"display_id": old["display_id"], "expected_ref": old["expected_ref"]}
                )
            ) == {"refused": "UNKNOWN"}
            assert preview(p) == new
            assert (
                must(
                    p.reject_root(
                        {"display_id": new["display_id"], "expected_ref": new["expected_ref"]}
                    )
                )["decision"]
                == "REJECTED"
            )
        finally:
            p.close()
            devices.close()


@pytest.mark.parametrize("reference", [None, True, 1, "", "prq_" + "A" * 16, "prq_" + "a" * 17])
def test_malformed_reference_never_falls_back_to_code(tmp_path: Path, reference: object) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            start = must(p.start({"source": PHONE, "device": "Phone"}))
            before = preview(p)
            assert (
                p.approve_root({"display_id": start["display_id"], "expected_ref": reference})
                is None
            )
            assert preview(p) == before
        finally:
            p.close()
            devices.close()


def test_wrong_reference_and_concurrent_decisions_change_exactly_one_row(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            must(p.start({"source": PHONE, "device": "Phone"}))
            row = preview(p)
            assert must(
                p.approve_root({"display_id": row["display_id"], "expected_ref": "prq_" + "0" * 16})
            ) == {"refused": "UNKNOWN"}
            assert preview(p) == row
            args = {"display_id": row["display_id"], "expected_ref": row["expected_ref"]}
            with ThreadPoolExecutor(max_workers=2) as workers:
                futures = [workers.submit(p.approve_root, args) for _ in range(2)]
                results = [
                    must(future.result(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)) for future in futures
                ]
            assert sum(result.get("decision") == "APPROVED" for result in results) == 1
            assert sum(result.get("refused") == "UNKNOWN" for result in results) == 1
        finally:
            p.close()
            devices.close()


def test_original_sqlite_reopen_retains_reference_and_lost_reply_is_not_a_retry(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            started = must(p.start({"source": PHONE, "device": "Phone"}))
            row = preview(p)
            p.close()
            p = module.Pairing(b.path, devices, b.ledger, b.clock)
            p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
            assert preview(p) == row
            args = {"display_id": row["display_id"], "expected_ref": row["expected_ref"]}
            # Deliberately discard the committed response, as a lost observer would.
            p.approve_root(args)
            assert must(p.status({"pre": started["pre"]}))["state"] == "APPROVED"
            assert must(p.approve_root(args)) == {"refused": "UNKNOWN"}
        finally:
            p.close()
            devices.close()


def test_conditional_clock_is_sampled_only_inside_owned_lock_and_sqlite_write_turn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        p._db.execute(f"PRAGMA busy_timeout={FUNCTIONAL_JOURNAL_WAIT_MS}")
        try:
            started = must(p.start({"source": PHONE, "device": "Phone"}))
            row = preview(p)
            original = b.clock.now_utc_ns
            sampled = []

            def inside_write_turn() -> int:
                assert p._lock.locked()
                assert p._db.in_transaction
                sampled.append(True)
                return original() + module.PAIR_TTL_NS

            with monkeypatch.context() as patch:
                patch.setattr(b.clock, "now_utc_ns", inside_write_turn)
                assert must(
                    p.approve_root(
                        {"display_id": row["display_id"], "expected_ref": row["expected_ref"]}
                    )
                ) == {"refused": "UNKNOWN"}
            assert sampled == [True]
            assert must(p.status({"pre": started["pre"]}))["state"] == "EXPIRED"
        finally:
            p.close()
            devices.close()
