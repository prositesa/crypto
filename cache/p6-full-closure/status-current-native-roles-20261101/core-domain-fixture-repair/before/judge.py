"""Closed DATA judge. A clean resource exit cannot turn a query refusal into PASS."""

from __future__ import annotations

import re
from typing import Any


def closed(row: Any, keys: Any) -> Any:
    assert type(row) is dict and set(row) == set(keys.split())
    return row


def integer(value: Any, low: Any = 0) -> Any:
    assert type(value) is int and value >= low
    return value


def identity(row: Any, uid: Any) -> Any:
    closed(row, "pid start_ticks uids gids groups caps nnp")
    integer(row["pid"], 1)
    integer(row["start_ticks"], 1)
    assert row["uids"] == row["gids"] == [uid] * 4
    assert all(type(n) is int for n in row["uids"] + row["gids"])
    assert row["groups"] == ([1004, 1110] if uid == 1001 else [1110])
    assert all(type(n) is int for n in row["groups"])
    closed(row["caps"], "CapInh CapPrm CapEff CapBnd CapAmb")
    assert all(type(n) is int and n == 0 for n in row["caps"].values())
    assert type(row["nnp"]) is int and row["nnp"] == 1


def event(rows: Any, name: Any) -> Any:
    found = [r for r in rows if r.get("event") == name]
    assert len(found) == 1
    return found[0]


def prepared(row: Any) -> Any:
    closed(
        row,
        "event context installation_sha256 installation_DATA_only ManualClock_zero_freshness_DATA installed_ro_view domain_from_actual_frozen_Core_reader kernel_global_qualified_by_reader",
    )
    assert row["event"] == "fixture.prepared"
    assert re.fullmatch(r"[0-9a-f]{64}", row["installation_sha256"])
    assert all(
        row[k] is True
        for k in ("installation_DATA_only", "ManualClock_zero_freshness_DATA", "installed_ro_view")
    )
    domain = row["domain_from_actual_frozen_Core_reader"]
    assert type(domain) is str and (
        re.fullmatch(r"time:\[[1-9][0-9]*\]", domain) or domain == "kernel-global"
    )
    assert type(row["kernel_global_qualified_by_reader"]) is bool
    assert row["kernel_global_qualified_by_reader"] is (domain == "kernel-global")
    context = closed(
        row["context"],
        "status rw_path ro_path before_full_stamp after_full_stamp mount_before mount_after empty_before empty_after aliases_path_fd_full_identity_held rw_native_writable ro_native_readonly fds_closed",
    )
    assert context["status"] == "IR26_OWNED_VOLUME_PREP"
    assert context["rw_path"] == "/scratch" and context["ro_path"] == "/run/trader-brain-context"
    for key in ("before_full_stamp", "after_full_stamp"):
        assert type(context[key]) is list and len(context[key]) == 9
        for value in context[key]:
            integer(value)
    before, after = context["before_full_stamp"], context["after_full_stamp"]
    assert before[:2] == after[:2] and after[2:5] == [0o40755, 0, 0]
    assert context["mount_before"] == context["mount_after"]
    for key in (
        "empty_before",
        "empty_after",
        "aliases_path_fd_full_identity_held",
        "rw_native_writable",
        "ro_native_readonly",
    ):
        assert context[key] is True
    assert type(context["fds_closed"]) is list and len(context["fds_closed"]) == 2
    assert all(value is True for value in context["fds_closed"])
    return context


def armed(rows: Any, mode: Any, binding: Any) -> Any:
    armed = closed(
        event(rows, "driver.armed"),
        "event mode root mounts group manifest_sha256 instrumentation source_readonly files outer_wait_bound_s",
    )
    assert armed["mode"] == mode and armed["files"] == 2226
    assert armed["outer_wait_bound_s"] == 7200 and armed["source_readonly"] is True
    assert armed["manifest_sha256"] == binding["manifest_sha256"]
    assert armed["instrumentation"] == binding["witness_pins"]
    root = closed(armed["root"], "pid uid gid cap_eff cap_bnd")
    integer(root["pid"], 1)
    assert root["uid"] == root["gid"] == [0, 0, 0]
    assert type(root["uid"]) is type(root["gid"]) is list
    assert all(type(value) is int for value in root["uid"] + root["gid"])
    assert root["cap_eff"] == root["cap_bnd"] == "00000000a80425fb"
    group = closed(armed["group"], "gid created")
    assert type(group["gid"]) is int and group["gid"] == 1110 and type(group["created"]) is bool
    mounts = armed["mounts"]
    assert type(mounts) is dict and set(mounts) == set(
        "/src /scratch /run/trader-brain-context /installation-prepare /run/trader-brain-installed /root-clock-frozen-manifest.json /witness".split()
    )
    identifiers = []
    for path, view in mounts.items():
        closed(
            view, "mount_id parent_id device root options filesystem device_number inode readonly"
        )
        for name in ("mount_id", "parent_id", "inode"):
            integer(view[name], 1)
        integer(view["device_number"])
        identifiers.append(view["mount_id"])
        for name in ("device", "root", "options", "filesystem"):
            assert type(view[name]) is str and 0 < len(view[name]) <= 4096
        readonly = path not in ("/scratch", "/installation-prepare") and not (
            path == "/run/trader-brain-context" and mode == "core"
        )
        assert view["readonly"] is readonly
    assert len(set(identifiers)) == 7
    return armed


def driver(rows: Any, mode: Any, binding: Any) -> Any:
    armed(rows, mode, binding)
    final = closed(
        event(rows, "driver.final"),
        "event mode returned checks cleanup_complete target_or_factory_acceptance",
    )
    assert final["mode"] == mode and final["returned"] is True
    assert final["cleanup_complete"] is True and final["target_or_factory_acceptance"] is False
    closed(
        final["checks"],
        "source work root fds processes children mounts private_mounts instrumentation",
    )
    assert all(value is True for value in final["checks"].values())
    done = closed(
        event(rows, "root.done"),
        "event mode positive owned_children_reaped owned_fds_closed private_data_removed core_context_entries_after target_or_factory_acceptance",
    )
    assert done["mode"] == mode and done["target_or_factory_acceptance"] is False
    assert all(
        done[key] is True
        for key in ("positive", "owned_children_reaped", "owned_fds_closed", "private_data_removed")
    )
    assert done["core_context_entries_after"] == (
        {"calls": 0, "login": 0, "status": 0} if mode == "core" else None
    )
    if mode == "core":
        closed(done["core_context_entries_after"], "calls login status")
        assert all(
            type(value) is int and value == 0
            for value in done["core_context_entries_after"].values()
        )


def _nominal_judge(core: Any, sbox: Any, binding: Any) -> Any:
    assert [r["event"] for r in core] == [
        "driver.armed",
        "core.ready",
        "core.native-probe",
        "core.done",
        "role.closed",
        "root.done",
        "driver.final",
    ]
    assert [r["event"] for r in sbox] == [
        "driver.armed",
        "fixture.prepared",
        "fixture.prep-reaped",
        "sbox.done",
        "role.closed",
        "forbidden.done",
        "role.closed",
        "root.done",
        "driver.final",
    ]
    for rows, mode in ((core, "core"), (sbox, "sbox")):
        driver(rows, mode, binding)
    context = prepared(event(sbox, "fixture.prepared"))
    reaped = closed(event(sbox, "fixture.prep-reaped"), "event wait_status core_modules_in_parent")
    assert type(reaped["wait_status"]) is int and reaped["wait_status"] == 0
    assert reaped["core_modules_in_parent"] is False
    ready = closed(
        event(core, "core.ready"),
        "event identity pid_namespace socket_inode acceptor_state_before_native_probe",
    )
    identity(ready["identity"], 1001)
    assert ready["acceptor_state_before_native_probe"] == "CORO_CREATED"
    assert type(ready["socket_inode"]) is list and len(ready["socket_inode"]) == 2
    for n in ready["socket_inode"]:
        integer(n, 1)
    probe = closed(
        event(core, "core.native-probe"),
        "event credentials connection request_bytes probe_fd_closed not_trace_of_second_connection reader",
    )
    assert type(probe["credentials"]) is list and len(probe["credentials"]) == 3
    for n in probe["credentials"]:
        integer(n)
    assert probe["credentials"][1:] == [1120, 1120]
    assert type(probe["connection"]) is int and probe["connection"] == 1
    assert type(probe["request_bytes"]) is int and probe["request_bytes"] == 0
    assert probe["probe_fd_closed"] is probe["not_trace_of_second_connection"] is True
    reader = closed(probe["reader"], "module name accepted exception_class")
    assert (
        reader["module"] == "trader.sys.service.brain_status_rpc"
        and reader["name"] == "peer_identity"
    )
    assert reader["accepted"] is True and reader["exception_class"] is None
    actual = closed(
        event(sbox, "sbox.done"),
        "event identity pid_namespace probe_core_peer connections metadata_probe_request_bytes production_query_succeeded query_failure_class fixed_readonly_custody_passed observation core_modules_imported",
    )
    identity(actual["identity"], 1120)
    assert actual["core_modules_imported"] is False
    assert actual["connections"] == 2 and type(actual["connections"]) is int
    assert (
        actual["metadata_probe_request_bytes"] == 0
        and type(actual["metadata_probe_request_bytes"]) is int
    )
    assert actual["fixed_readonly_custody_passed"] is True
    assert actual["production_query_succeeded"] is True and actual["query_failure_class"] is None
    assert type(actual["observation"]) is dict and set(actual["observation"]) == set(
        "provider_id account_id session_id operation_id context_sha256 runner_uid cli_version tree_sha256 start_nonce boot_id time_namespace release installation_sha256 measured_mono_ns expires_mono_ns".split()
    )
    assert (
        actual["observation"]["installation_sha256"]
        == event(sbox, "fixture.prepared")["installation_sha256"]
    )
    assert actual["observation"]["provider_id"] == "claude_cli"
    assert (
        actual["observation"]["time_namespace"]
        == event(sbox, "fixture.prepared")["domain_from_actual_frozen_Core_reader"]
    )
    assert (
        type(actual["observation"]["runner_uid"]) is int
        and actual["observation"]["runner_uid"] == 1131
    )
    for key in ("measured_mono_ns", "expires_mono_ns"):
        integer(actual["observation"][key])
    for key in ("context_sha256", "tree_sha256", "installation_sha256"):
        assert type(actual["observation"][key]) is str and re.fullmatch(
            r"[0-9a-f]{64}", actual["observation"][key]
        )
    assert type(actual["probe_core_peer"]) is list and actual["probe_core_peer"][1:] == [1001, 1001]
    for value in actual["probe_core_peer"]:
        integer(value)
    assert len(actual["probe_core_peer"]) == 3
    for row in (ready, actual):
        assert type(row["pid_namespace"]) is str and re.fullmatch(
            r"pid:\[[1-9][0-9]*\]", row["pid_namespace"]
        )
    assert ready["pid_namespace"] != actual["pid_namespace"]
    refused = closed(
        event(sbox, "forbidden.done"), "event identity core_peer request_bytes refused_with_eof"
    )
    identity(refused["identity"], 1000)
    assert type(refused["core_peer"]) is list and len(refused["core_peer"]) == 3
    assert refused["core_peer"][1:] == [1001, 1001]
    for value in refused["core_peer"]:
        integer(value)
    assert type(refused["request_bytes"]) is int and refused["request_bytes"] == 0
    assert refused["refused_with_eof"] is True
    # EOF proves native refusal; it does NOT isolate a UID branch when peer PID==0.
    final = closed(
        event(core, "core.done"),
        "event query_has_owned_identity endpoint_removed journal_unchanged_by_queries status_and_login_permits_removed",
    )
    assert all(value is True for key, value in final.items() if key != "event")
    for rows, expected in (
        (core, [ready["identity"]]),
        (sbox, [actual["identity"], refused["identity"]]),
    ):
        closed_rows = [r for r in rows if r["event"] == "role.closed"]
        assert len(closed_rows) == len(expected)
        for row, initial in zip(closed_rows, expected, strict=True):
            closed(row, "event identity")
            assert row["identity"] == initial
    mounts = event(sbox, "driver.armed")["mounts"]
    assert context["after_full_stamp"][:2] == [
        mounts["/scratch"]["device_number"],
        mounts["/scratch"]["inode"],
    ]
    return {
        "bounded_native_query": True,
        "UID_branch_isolated": False,
        "installed_factory_or_target_acceptance": False,
        "DATA_installation_and_runner": True,
    }


def judge(core: Any, sbox: Any, binding: Any) -> Any:
    """Require added measured facts AND every unchanged nominal positive predicate."""
    assert [r["event"] for r in core] == [
        "driver.armed",
        "core.installation-preflight",
        "core.ready",
        "core.native-probe",
        "core.done",
        "role.closed",
        "role.reaped",
        "root.done",
        "driver.final",
    ]
    assert [r["event"] for r in sbox] == [
        "driver.armed",
        "fixture.prepared",
        "fixture.prep-reaped",
        "sbox.context-preflight",
        "sbox.done",
        "role.closed",
        "role.reaped",
        "forbidden.done",
        "role.closed",
        "role.reaped",
        "root.done",
        "driver.final",
    ]
    measured = closed(
        event(core, "core.installation-preflight"),
        "event identity kernel_boot_id kernel_time_namespace fixture_boot_id "
        "fixture_time_namespace fixture_boot_matches_kernel fixture_domain_matches_kernel "
        "fixture_sha256 projection_error_class projection_error_reason reader_accepted "
        "reader_error_class reader_error_reason reader_snapshot_sha256 clock_mono_ns "
        "fixture_Clock_DATA authority_granted",
    )
    identity(measured["identity"], 1001)
    assert measured["identity"] == event(core, "core.ready")["identity"]
    fixture = event(sbox, "fixture.prepared")
    assert measured["authority_granted"] is False and measured["fixture_Clock_DATA"] is True
    assert type(measured["clock_mono_ns"]) is int and measured["clock_mono_ns"] == 0
    assert measured["fixture_boot_matches_kernel"] is True
    assert measured["fixture_domain_matches_kernel"] is True
    assert measured["fixture_boot_id"] == measured["kernel_boot_id"]
    assert measured["fixture_time_namespace"] == measured["kernel_time_namespace"]
    assert measured["kernel_time_namespace"] == fixture["domain_from_actual_frozen_Core_reader"]
    assert type(measured["kernel_boot_id"]) is str and re.fullmatch(
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", measured["kernel_boot_id"]
    )
    assert measured["reader_accepted"] is True
    assert all(
        measured[k] is None
        for k in (
            "projection_error_class",
            "projection_error_reason",
            "reader_error_class",
            "reader_error_reason",
        )
    )
    assert (
        measured["fixture_sha256"]
        == measured["reader_snapshot_sha256"]
        == fixture["installation_sha256"]
    )
    context = closed(
        event(sbox, "sbox.context-preflight"),
        "event identity before_sha256 after_probe_sha256 bytes_unchanged original_check_preserved authority_granted",
    )
    actual = event(sbox, "sbox.done")
    identity(context["identity"], 1120)
    assert context["identity"] == actual["identity"]
    assert context["authority_granted"] is False
    assert context["bytes_unchanged"] is context["original_check_preserved"] is True
    assert type(context["before_sha256"]) is str and re.fullmatch(
        r"[0-9a-f]{64}", context["before_sha256"]
    )
    assert context["before_sha256"] == context["after_probe_sha256"]
    assert actual["query_failure_reason"] is None
    for rows, expected in ((core, ["core"]), (sbox, ["sbox", "forbidden"])):
        reap = [r for r in rows if r["event"] == "role.reaped"]
        finished = [r for r in rows if r["event"] == "role.closed"]
        assert len(reap) == len(finished) == len(expected)
        for row, role, done in zip(reap, expected, finished, strict=True):
            closed(row, "event role pid native_wait_status pidfd_closed channel_closed")
            assert row["role"] == role
            integer(row["pid"], 1)
            assert row["pid"] == done["identity"]["pid"]
            assert type(row["native_wait_status"]) is int and row["native_wait_status"] == 0
            assert row["pidfd_closed"] is row["channel_closed"] is True
    projected_core = [
        r for r in core if r["event"] not in ("core.installation-preflight", "role.reaped")
    ]
    projected_sbox = []
    for row in sbox:
        if row["event"] in ("sbox.context-preflight", "role.reaped"):
            continue
        projected_sbox.append(
            {k: v for k, v in row.items() if k != "query_failure_reason"}
            if row["event"] == "sbox.done"
            else row
        )
    return _nominal_judge(projected_core, projected_sbox, binding)
