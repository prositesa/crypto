"""P5S-09: original default PAPER stop FULL, real SIGKILL, same-file query.

This is the distinct paper.db SYSTEM/financial path, not DbJournal or the filled
PRIMARY kill witness. No product hook, manufactured recovery or LIVE claim.
"""

from __future__ import annotations

import json
import signal
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.unit.store.support import Child

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="real Linux pidfd/SIGKILL acceptance"
)
CHILD = Path(__file__).with_name("paper_cp4s_child.py")


def _start(directory: Path, mode: str) -> Child:
    return Child(
        subprocess.Popen(
            [sys.executable, "-I", str(CHILD), str(directory), mode],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            close_fds=True,
            start_new_session=True,
        )
    )


def test_default_paper_stop_sent_full_queries_original_id_after_real_sigkill(  # noqa: PLR0915 -- One physical kill/reopen sequence with all money and identity oracles.
    tmp_path: Path,
) -> None:
    directory = tmp_path / "paper"
    directory.mkdir()
    first = _start(directory, "kill")
    try:
        cut = json.loads(first.read_line())
        assert cut["boundary"] == "PAPER_STOP_FULL_BEFORE_ADAPTER_OUTCOME"
        before = cut["facts"]
        assert before["dispatch_state"] == "SENT"
        assert before["adapter_returns"] == 0
        assert len(before["primary_orders"]) == len(before["cash_holds"]) == 1
        assert Decimal(before["saved"]["quantity"]) > 0
        assert len(before["saved"]["algos"]) == 1
        assert first.read_ready() == first.process.pid
        files = tuple(directory / "data_dir" / name for name in ("core.db", "paper.db"))
        identities = tuple((file.stat().st_dev, file.stat().st_ino) for file in files)
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
    finally:
        first.dispose()
    second = _start(directory, "recover")
    try:
        result = json.loads(second.read_line())
        second.release()
        assert second.process.returncode == 0
        assert result["boundary"] == "COLD_PAPER_STOP_RECOVERY"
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
        assert queries, ("cold recovery did not query the original SENT stop CID", trace)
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
    finally:
        second.dispose()
