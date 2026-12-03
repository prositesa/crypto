"""P5S-09: original default PAPER stop FULL, real SIGKILL, same-file query.

This is the distinct paper.db SYSTEM/financial path, not DbJournal or the filled
PRIMARY kill witness. No product hook, manufactured recovery or LIVE claim.
"""

from __future__ import annotations

import json
import signal
import sqlite3
import subprocess
import sys
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.unit.store.support import Child
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="real Linux pidfd/SIGKILL acceptance"
)
CHILD = Path(__file__).with_name("paper_cp4s_child.py")
# Native complete-work maximum104.300s; doubled and rounded up to30s.
CP4_PROTOCOL_TIMEOUT_S = 210.0


def _start(directory: Path, mode: str, *, verify_default_ms: int | None = None) -> Child:
    arguments = [sys.executable, "-I", str(CHILD), str(directory), mode]
    if verify_default_ms is not None:
        arguments.append(str(verify_default_ms))
    return Child(
        subprocess.Popen(
            arguments,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            close_fds=True,
            start_new_session=True,
        )
    )


def _read_line(child: Child, directory: Path) -> str:
    try:
        return child.read_line(protocol_timeout_s=CP4_PROTOCOL_TIMEOUT_S)
    except BaseException as error:
        facts = directory / "cp4s-failure.json"
        if facts.is_file():
            error.add_note("P5-CP4S-ACTUAL " + facts.read_text(encoding="utf-8"))
        raise


def _outcome_ids(database: Path, client_id: str) -> tuple[str, ...]:
    """Count physical original OUTCOME rows only after that writer process exited."""
    identities: list[str] = []
    with closing(
        sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=0)
    ) as connection:
        rows = connection.execute(
            "SELECT event_id,payload_json FROM event_outbox WHERE kind=? ORDER BY seq",
            (PAPER_RISK_EVENT_KIND,),
        ).fetchall()
    for identity, raw in rows:
        origin_text = json.loads(raw).get("plan_origin_json")
        if not isinstance(origin_text, str):
            continue
        origin = json.loads(origin_text)
        if (
            origin.get("format") == "trader.native-paper-protection-origin.v1"
            and origin.get("phase") == "PROTECTION_OUTCOME"
            and json.loads(origin["record_json"])["client_id"] == client_id
        ):
            identities.append(identity)
    return tuple(identities)


@pytest.mark.parametrize("cut_state", ["SENT", "OUTCOME"], ids=("sent-full", "outcome-full"))
def test_default_paper_stop_sent_full_queries_original_id_after_real_sigkill(  # noqa: PLR0915 -- One physical kill/reopen sequence with all money and identity oracles.
    tmp_path: Path,
    cut_state: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    directory = tmp_path / "paper"
    directory.mkdir()
    first = _start(directory, "kill" if cut_state == "SENT" else "kill-outcome")
    try:
        cut = json.loads(_read_line(first, directory))
        assert cut["boundary"] == (
            "PAPER_STOP_FULL_BEFORE_ADAPTER_OUTCOME"
            if cut_state == "SENT"
            else "PAPER_OUTCOME_FULL_BEFORE_COVER_CHECKPOINT"
        )
        before = cut["facts"]
        assert before["dispatch_state"] == cut_state
        if cut_state == "SENT":
            assert before["adapter_returns"] == 0
        else:
            assert before["adapter_returns"] > 0
        assert before["placement_depth"] == 1, "kill must interrupt the real placement stack"
        assert len(before["primary_orders"]) == len(before["cash_holds"]) == 1
        assert Decimal(before["saved"]["quantity"]) > 0
        assert len(before["saved"]["algos"]) == 1
        assert first.read_ready() == first.process.pid
        files = tuple(directory / "data_dir" / name for name in ("core.db", "paper.db"))
        identities = tuple((file.stat().st_dev, file.stat().st_ino) for file in files)
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
        before_outcomes = _outcome_ids(files[1], before["stop_client_id"])
        assert len(before_outcomes) == (0 if cut_state == "SENT" else 1)
    finally:
        first.dispose()
    second = _start(directory, "recover")
    try:
        result = json.loads(_read_line(second, directory))
        second.release()
        assert second.process.returncode == 0
        assert result["boundary"] == "COLD_PAPER_STOP_RECOVERY"
        # Keep original-clock measurements in the official log on success too.
        with capsys.disabled():
            print(  # noqa: T201 -- Bounded timing DATA; no success or performance verdict.
                "P5_CP4S_TIMING "
                + json.dumps({"cut_state": cut_state, "startup": result["startup"]})
            )
        assert result["placement_depths"] == [0], "cold recovery must retire the dead call stack"
        after_outcomes = _outcome_ids(files[1], before["stop_client_id"])
        assert len(after_outcomes) == 1
        if cut_state == "OUTCOME":
            assert after_outcomes == before_outcomes, "cold replay must not republish OUTCOME"
        assert result["pid"] == result["session"] == second.process.pid
        assert second.process.pid != first.process.pid
        assert tuple((file.stat().st_dev, file.stat().st_ino) for file in files) == identities
        cold = result["cold"]
        for name in (
            "primary_orders",
            "cash_holds",
            "retained",
            "stop_client_id",
            "dispatch_state",
            "dispatch_sha256",
        ):
            assert cold[name] == before[name], name
        trace = cast("list[dict[str, object]]", result["trace"])
        assert result["trace_count"] == len(trace), "bounded trace overflow cannot qualify"
        queries = [
            index
            for index, row in enumerate(trace)
            if row["event"] == "QUERY_RETURN" and row["client_id"] == before["stop_client_id"]
        ]
        assert queries, ("cold recovery did not query the original stop CID", trace)
        ready = [index for index, row in enumerate(trace) if row["event"] == "READINESS"]
        assert len(ready) == 1
        assert queries[0] < ready[0], "uncertain stop reached readiness before its original QUERY"
        effects = [
            index
            for index, row in enumerate(trace)
            if row["event"] in {"STOP_SUBMIT", "ADAPTER_EFFECT"}
        ]
        assert not effects or queries[0] < effects[0], trace
        assert not any(
            row["event"] == "STOP_SUBMIT" and row["client_id"] == before["stop_client_id"]
            for row in trace
        ), "original unknown stop was blindly resubmitted"
        after = result["saved"]
        assert after["book_update_id"] >= before["saved"]["book_update_id"]
        primary = [
            row for row in after["orders"] if row["request"]["dispatch_key"]["purpose"] == "PRIMARY"
        ]
        old_primary = [
            row
            for row in before["saved"]["orders"]
            if row["request"]["dispatch_key"]["purpose"] == "PRIMARY"
        ]
        assert primary == old_primary
        assert after["fills"][: len(before["saved"]["fills"])] == before["saved"]["fills"]
        assert len(after["algos"]) == 1
        assert after["algos"][0]["request"] == before["saved"]["algos"][0]["request"]
        if Decimal(after["quantity"]) == 0:
            stop = after["algos"][0]
            if stop["status"] == "TRIGGERED":
                (child,) = [
                    row for row in after["orders"] if row["order_id"] == stop["child_order_id"]
                ]
                assert child["request"]["client_id"] == before["stop_client_id"]
                assert child["request"]["reduce_only"] is True
                assert child["status"] == "FILLED"
                assert child["fills"]
            else:
                flats = [
                    row
                    for row in trace
                    if row["event"] == "ADAPTER_EFFECT" and row["quantity"] == "0"
                ]
                assert flats, "flat must be the real durable reducing operation"
                assert int(str(flats[0]["mono_ns"])) <= before["protection_deadline_mono_ns"]
        else:
            assert result["protected"] is True
            assert Decimal(after["quantity"]) == Decimal(before["saved"]["quantity"])
            assert after["algos"][0]["status"] == "NEW"
            assert result["cover_algos"] == [
                {"state": "ACKED", "algo_id": after["algos"][0]["algo_id"]}
            ]
    finally:
        second.dispose()


def test_default_upgrade_recovers_original_protection_window_without_human_row(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Real old10s default SENT/FULL survives cold35s default without a policy row."""
    original_start, original_read = _start, _read_line
    messages: list[dict[str, object]] = []

    def start(directory: Path, mode: str) -> Child:
        return original_start(
            directory, mode, verify_default_ms=35_000 if mode == "recover" else 10_000
        )

    def read(child: Child, directory: Path) -> str:
        line = original_read(child, directory)
        messages.append(json.loads(line))
        return line

    with monkeypatch.context() as patch:
        patch.setattr(sys.modules[__name__], "_start", start)
        patch.setattr(sys.modules[__name__], "_read_line", read)
        # Keep all original real-SIGKILL/QUERY/no-second-POST/FULL/money oracles.
        test_default_paper_stop_sent_full_queries_original_id_after_real_sigkill(
            tmp_path, "SENT", capsys
        )
    directory = tmp_path / "paper"
    assert json.loads((directory / "cp4s-default-seed.json").read_bytes()) == {
        "value": 10_000,
        "version": 0,
        "explicit_rows": 0,
    }
    assert json.loads((directory / "cp4s-default-recover.json").read_bytes()) == {
        "value": 35_000,
        "version": 0,
        "explicit_rows": 0,
    }
    before, recovered = messages
    facts = cast("dict[str, object]", before["facts"])
    first_fill = cast("int", facts["first_fill_mono_ns"])
    original_deadline = cast("int", facts["protection_deadline_mono_ns"])
    assert original_deadline - first_fill == 10_000 * 1_000_000
    assert recovered["protected"] is True
    assert recovered["protection_windows"] == [
        {
            "first_fill_mono_ns": first_fill,
            "trade_deadline_mono_ns": original_deadline,
            "cover_deadline_mono_ns": original_deadline,
            "binding_deadline_mono_ns": original_deadline,
        }
    ]
