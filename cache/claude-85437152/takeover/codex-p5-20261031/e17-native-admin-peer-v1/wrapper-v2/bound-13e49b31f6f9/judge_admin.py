"""Strict DATA parsing of the new native Admin receipt; DATA tests grant no native proof."""

from __future__ import annotations

import re
import stat
from typing import cast

READ_FIELDS = {
    "client_id",
    "book",
    "venue_id",
    "venue",
    "symbol",
    "order_id",
    "kind",
    "side",
    "state",
    "qty",
    "price",
    "cum_qty",
    "reduce_only",
    "revision",
    "ts_utc_ns",
}
JOURNAL_FIELDS = {"sequence", "book", "ts_utc_ns", "component", "action", "row_hash"}


def need(value: object) -> None:
    if not value:
        raise ValueError("ADMIN_NATIVE_RECEIPT_REFUSED")


def mapping(value: object, keys: set[str]) -> dict[str, object]:
    need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def sequence(value: object, length: int | None = None) -> list[object]:
    need(type(value) is list)
    result = cast("list[object]", value)
    need(length is None or len(result) == length)
    return result


def integer(value: object, *, positive: bool = False) -> int:
    need(type(value) is int and (value > 0 if positive else value >= 0))
    return cast("int", value)


def digest(value: object) -> str:
    need(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))
    return cast("str", value)


def peer(value: object, uid: int, groups: list[int]) -> dict[str, object]:
    row = mapping(value, {"pid", "start_ticks", "uids", "gids", "groups", "caps", "nnp"})
    integer(row["pid"], positive=True)
    integer(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        need([integer(n) for n in sequence(row[key], 4)] == [uid] * 4)
    need([integer(n) for n in sequence(row["groups"])] == groups)
    need(integer(row["nnp"]) == 1)
    caps = mapping(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    need(all(integer(n) == 0 for n in caps.values()))
    return row


def fields(value: object, names: set[str]) -> dict[str, object]:
    pairs = sequence(value, len(names))
    result: dict[str, object] = {}
    for item in pairs:
        pair = sequence(item, 2)
        name = pair[0]
        need(type(name) is str and name not in result)
        result[cast("str", name)] = pair[1]
    need(set(result) == names)
    return result


def product(value: object, files: dict[str, str]) -> dict[str, object]:
    row = mapping(
        value,
        {
            "event",
            "core",
            "clients",
            "completion",
            "wait_statuses",
            "cleanup_complete",
            "DATA_unused_market_health",
            "negative1000_group1004_is_DATA",
            "full_service_vault_target_phase",
        },
    )
    need(row["event"] == "ADMIN_NATIVE_PRODUCT")
    need(
        row["cleanup_complete"]
        is row["DATA_unused_market_health"]
        is row["negative1000_group1004_is_DATA"]
        is True
    )
    need(row["full_service_vault_target_phase"] is False)
    need([integer(n) for n in sequence(row["wait_statuses"], 4)] == [0, 0, 0, 0])
    core = mapping(row["core"], {"event", "identity", "socket", "before", "database", "client_id"})
    need(core["event"] == "core.ready")
    owner = peer(core["identity"], 1001, [1004])
    endpoint = [integer(n) for n in sequence(core["socket"], 5)]
    need(
        endpoint[0] > 0 and endpoint[1] > 0 and endpoint[2:] == [stat.S_IFSOCK | 0o660, 1001, 1004]
    )
    database = [integer(n) for n in sequence(core["database"], 6)]
    need(
        database[0] > 0
        and database[1] > 0
        and database[2:] == [stat.S_IFREG | 0o600, 1001, 1001, 1]
    )
    snapshot = [integer(n) for n in sequence(core["before"], 4)]
    need(snapshot[:3] == [3, 1, 1] and snapshot[3] > 0)
    need(
        type(core["client_id"]) is str
        and re.fullmatch("entL00[0-9A-HJKMNP-TV-Z]{26}", core["client_id"])
    )
    completion = mapping(
        row["completion"],
        {"event", "before", "after", "seen", "endpoint_removed", "store_closed", "source_pins"},
    )
    need(
        completion["event"] == "core.done"
        and completion["before"] == completion["after"] == core["before"]
    )
    need(completion["endpoint_removed"] is completion["store_closed"] is True)
    source = mapping(
        completion["source_pins"], set(cast("dict[str, object]", completion["source_pins"]))
    )
    need(0 < len(source) <= 1024)
    for path, pin in source.items():
        need(path.startswith("src/trader") and path in files and digest(pin) == files[path])
    need(
        {
            "src/trader/sys/service/admin_composition.py",
            "src/trader/sys/service/admin_reads.py",
            "src/trader/sys/service/admin_wiring.py",
            "src/trader/sys/service/server.py",
            "src/trader/store/runtime.py",
            "src/trader/admin/api/api.py",
        }
        <= set(source)
    )
    need(
        completion["seen"]
        == [
            [1002, "orders.list"],
            [1002, "journal.tail"],
            [1002, "live.stop"],
            [1003, "orders.list"],
            [1003, "live.stop"],
        ]
    )
    identities = [integer(owner["pid"], positive=True)]
    for item, role, uid, groups, kinds in zip(
        sequence(row["clients"], 3),
        ("portal", "deploy", "forbidden"),
        (1002, 1003, 1000),
        ([1004], [1004, 1005], [1004]),
        (("read", "read", "UNAVAILABLE"), ("PEER_REFUSED", "UNAVAILABLE"), ("native-refused",)),
        strict=True,
    ):
        client = mapping(item, {"event", "role", "identity", "responses"})
        need(client["event"] == "client.done" and client["role"] == role)
        identity = peer(client["identity"], uid, groups)
        identities.append(integer(identity["pid"], positive=True))
        for response, kind in zip(sequence(client["responses"], len(kinds)), kinds, strict=True):
            r = mapping(
                response,
                {"verb", "kind", "peer"}
                if role == "forbidden"
                else {"verb", "kind", "peer", "reply_sha256", "rows"},
            )
            need(r["kind"] == kind)
            p = mapping(r["peer"], {"pid", "uid", "gid"})
            need(
                integer(p["pid"], positive=True) == owner["pid"]
                and integer(p["uid"]) == integer(p["gid"]) == 1001
            )
            if kind == "native-refused":
                need(r["verb"] == "orders.list")
                continue
            digest(r["reply_sha256"])
            if kind != "read":
                need(
                    r["rows"] is None
                    and r["verb"] == ("orders.list" if kind == "PEER_REFUSED" else "live.stop")
                )
                continue
            if r["verb"] == "orders.list":
                order = fields(sequence(r["rows"], 1)[0], READ_FIELDS)
                need(
                    order["client_id"] == core["client_id"]
                    and order["book"] == "LIVE"
                    and order["symbol"] == "BTCUSDT"
                )
                need(order["qty"] == "1" and order["side"] == "BUY")
            else:
                need(r["verb"] == "journal.tail")
                for raw_journal, seq, action in zip(
                    sequence(r["rows"], 3),
                    (3, 2, 1),
                    ("ORDER_CREATED", "DISPATCH_RESERVE", "SQLITE_STARTUP_GRADE"),
                    strict=True,
                ):
                    journal = fields(raw_journal, JOURNAL_FIELDS)
                    need(
                        integer(journal["sequence"], positive=True) == seq
                        and journal["action"] == action
                    )
                    integer(journal["ts_utc_ns"], positive=True)
                    digest(journal["row_hash"])
    need(len(set(identities)) == 4)
    return row


def judge_authored(objects: object, files: dict[str, str]) -> dict[str, object]:
    try:
        rows = sequence(objects)
        authored = [value for value in rows if type(value) is dict and "event" in value]
        need(len(authored) == 1)
        result = product(authored[0], files)
        return {
            "held": True,
            "causal_violation": False,
            "cases": 1,
            "native_acceptance": False,
            "core_pid": cast(
                "dict[str, object]", cast("dict[str, object]", result["core"])["identity"]
            )["pid"],
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "causal_violation": False, "cases": 0, "native_acceptance": False}


def stamp(value: object) -> list[int]:
    result = [integer(n) for n in sequence(value, 9)]
    need(result[0] > 0 and result[1] > 0)
    return result


def judge_volume_prep(objects: object) -> dict[str, object]:
    """Validate one native setup receipt; DATA-only calls prove no native fact."""
    try:
        rows = [
            row
            for row in sequence(objects)
            if type(row) is dict and row.get("status") == "IR26_OWNED_VOLUME_PREP"
        ]
        need(len(rows) == 1)
        row = mapping(
            rows[0],
            {
                "status",
                "rw_path",
                "ro_path",
                "before_full_stamp",
                "after_full_stamp",
                "mount_before",
                "mount_after",
                "empty_before",
                "empty_after",
                "aliases_path_fd_full_identity_held",
                "rw_native_writable",
                "ro_native_readonly",
                "fds_closed",
            },
        )
        need(row["rw_path"] == "/scratch" and row["ro_path"] == "/run/trader-brain-context")
        before, after = stamp(row["before_full_stamp"]), stamp(row["after_full_stamp"])
        need(stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2)
        need(before[3] <= 2**32 - 2 and before[4] <= 2**32 - 2)
        need(after[:2] == before[:2] and after[5:8] == before[5:8])
        need(after[2:5] == [stat.S_IFDIR | 0o755, 0, 0])
        for key in (
            "empty_before",
            "empty_after",
            "aliases_path_fd_full_identity_held",
            "rw_native_writable",
            "ro_native_readonly",
        ):
            need(row[key] is True)
        need(sequence(row["fds_closed"], 2) == [True, True])
        need(all(n is True for n in sequence(row["fds_closed"])))
        need(row["mount_before"] == row["mount_after"])
        view = mapping(row["mount_before"], {"/scratch", "/run/trader-brain-context"})
        rw, ro = (
            mapping(view[path], {"mount_id", "parent_id", "device", "inode", "readonly"})
            for path in ("/scratch", "/run/trader-brain-context")
        )
        for item in (rw, ro):
            for key in ("mount_id", "parent_id", "device", "inode"):
                integer(item[key], positive=True)
        need(rw["readonly"] is False and ro["readonly"] is True)
        need(rw["mount_id"] != ro["mount_id"])
        need(rw["device"] == ro["device"] == before[0])
        need(rw["inode"] == ro["inode"] == before[1])
        return {"held": True, "receipt": row}  # noqa: TRY300 - keep reused validator body exact.
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False}
