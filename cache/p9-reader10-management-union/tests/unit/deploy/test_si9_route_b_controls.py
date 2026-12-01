# Standalone deploy test namespace, matching existing deploy tests.
# ruff: noqa: INP001
"""SI9 route B: the native observation cases, the laptop judge and the step-4 DATA qualification.

``scripts/linux_si9_root_control.py`` (cases ``si9b-prepare``, ``si9b-observe`` and
``si9b-retire``, ROOT_ROUTE_B_Q1_Q15_DISPOSITION Q6) executes exactly the source-pinned top-level
``_si9b_*`` functions and the three ``_root_si9b_*`` entries below (``ROUTE_B_ORACLE_AST_SHA256``)
in its closed namespace, as Root on trader-test, over the fixed TEST-ONLY layout /data/si9b and the
transport /data/si9b-xfer (Q3). Prepare measures its preconditions read-only, creates only the
literal layout rows and its creation record (owned.json) and ends with the O0 gather; observe
is read only and stage free; retire joins its gather to that record under the accepted
transitions BEFORE any effect (a foreign or replaced name refuses the whole run with no effect)
and then removes only names inside classified closed sets. No case reads a private byte, starts
a role, mounts anything or acts on RouterOS: the real containers, mounts and words are the user's
acts and transcripts (Q9), judged here on the laptop (``_si9b_judge``) with the archived reports.

``None`` step-4 pins are UNMEASURED: the post-init and post-serve sb/state name sets come only from
the step-4 x86 DATA qualification at the end of this file (Q11), which runs on the Linux legs; until
they are measured every state that needs them is UNCLASSIFIED. Nothing here is native acceptance,
phase acceptance, READY, a production custody step or a RouterOS act.
"""

from __future__ import annotations

import ast
import errno
import hashlib
import io
import json
import os
import re
import select
import signal
import stat
import sys
import time
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NamedTuple

import pytest
from deploy.router import adv12_keyowner, adv12_pins, sbox_health

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[3]


# --- native functions (source-pinned; executed by the governed Root harness only) ---------------


def _si9b_tables() -> dict[str, Any]:
    """The literal Route B tables: layout rows, tool texts, custody rows, closed sets, step-4 pins.

    One source for the native cases, the DATA tests and the laptop judge; never caller input.
    """
    tools = {
        "census.sh": (
            "#!/bin/sh\n"
            'echo "SI9B-ID $(id)"\n'
            "sed 's/^/SI9B-UIDMAP /' /proc/self/uid_map\n"
            "sed 's/^/SI9B-GIDMAP /' /proc/self/gid_map\n"
            "grep -E '^(Uid|Gid|Groups|CapInh|CapPrm|CapEff|CapBnd|CapAmb|NoNewPrivs|NSpid):'"
            " /proc/self/status | sed 's/^/SI9B-STATUS /'\n"
            'echo "SI9B-NS $(readlink /proc/self/ns/pid) $(readlink /proc/1/ns/pid)"\n'
            "sha256sum /usr/local/lib/trader-vps/*.py /usr/local/sbin/trader-vps-entrypoint"
            " /usr/local/sbin/trader-safebox /usr/local/sbin/trader-vault"
            " /usr/local/bin/trader-sbox-health /opt/sbox-bootstrap/source.json"
            " | sed 's/^/SI9B-SHA /'\n"
        ),
        "hc.sh": (
            "#!/bin/sh\n"
            'echo "SI9B-HC $(id -u):$(id -g) $(readlink /proc/self/ns/pid)'
            ' $(readlink /proc/1/ns/pid)"\n'
            "exit 0\n"
        ),
        "probe.sh": (
            "#!/bin/sh\n"
            "echo SI9B-PROBE-BEGIN\n"
            "/bin/sh /mnt/si9b-tool/census.sh\n"
            "sed 's/^/SI9B-MI /' /proc/self/mountinfo\n"
            "stat -c 'SI9B-ST %n:%f:%u:%g:%d:%i:%h' /data /data/si /data/si-out /data/sb"
            " /mnt/oldvault /mnt/si9b-tool /run /run/trader-sbox /run/trader-attest 2>&1"
            " | sed 's/^stat: /SI9B-ST-ERR /'\n"
            "echo SI9B-PROBE-END\n"
            "exec sleep 60\n"
        ),
        "ready.sh": (
            "#!/bin/sh\n"
            "want=$1\n"
            "sleep 35\n"
            "n=0\n"
            'while [ "$n" -lt 60 ]; do\n'
            "  if got=$(/usr/local/bin/trader-sbox-health); then\n"
            '    echo "SI9B-READY $got $n"\n'
            '    [ "$got" = "$want" ] && exit 0\n'
            "    exit 76\n"
            "  fi\n"
            "  n=$((n + 1))\n"
            "  sleep 2\n"
            "done\n"
            'echo "SI9B-READY-TIMEOUT $want"\n'
            "exit 75\n"
        ),
    }
    # One actual owned child runs the entire original producer, including its original sleep.
    # Its wait result is not a claim about the later RouterOS container exit.
    tools["probe.sh"] = (
        "#!/bin/sh\n(\n"
        + tools["probe.sh"].removeprefix("#!/bin/sh\n")
        + ") &\nprobe_pid=$!\n"
        + 'if wait "$probe_pid"; then probe_rc=0; else probe_rc=$?; fi\n'
        + 'printf "SI9B-PROBE-RESULT child %s\\n" "$probe_rc"\n'
        + 'exit "$probe_rc"\n'
    )
    o0 = {
        "layout": "LAYOUT",
        "tool": "TOOL",
        "ws": "EMPTY",
        "ws-si2": "EMPTY",
        "wsx-pos": "EMPTY",
        "wsx": "PREPARED_EMPTY",
        "fresh": "PRECREATED_UNSAFE",
        "sb": "EMPTY",
        "oldvault": "KAT_FIXTURE",
        "link-sbox": "EMPTY",
        "link-attest": "EMPTY",
        "xfer": "TRANSFER_STAGE1",
        "opaque": "OPAQUE_DIRS_ONLY",
    }
    return {
        "data": "/data",
        "layout": "si9b",
        "xfer": "si9b-xfer",
        "tar": "trader-vps-si9b-arm64.tar",
        "opaque_root": "si9b-9d92eeda",
        "opaque_rows": ("", "ws", "wsx", "sbox", "probe", "layers"),
        "kit_stage1": ("01-setup.rsc",),
        "kit": [
            "01-setup.rsc",
            "02-probe.rsc",
            "03-ws-first.rsc",
            "04-ws-restart-ws3.rsc",
            "05-wsx-fresh-sbun.rsc",
            "06-sbox-neg.rsc",
            "07-sbox-pos.rsc",
            "08-sbox-restart.rsc",
            "09-rollback.rsc",
            "10-files.rsc",
            "S-probe.rsc",
            "S-sbox.rsc",
            "S-ws.rsc",
            "S-wsx.rsc",
        ],
        "tar_limit": 1 << 30,
        "kit_limit": 1 << 20,
        "public_limit": 1 << 16,
        "text_limit": 1 << 14,
        "census_limit": 512,
        "receipt_format": "linux-gate.si9b-receipt.v1",
        "receipt_limit": 1 << 18,
        "free_factor": 10,
        "free_extra": 4 << 30,
        "projection_bytes": 32 << 20,
        "projection_ns": 240_000_000_000,
        "data_owner": [1000, 0o750],
        "kat": [
            "tests/fixtures/vault/linux_vault_v1.json",
            "e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447",
        ],
        "kat_vault_sha256": "63acc27d0efc16f034405a4e37ec0b10d35adf7510fff0d112c69b8c7c536903",
        "tools": tools,
        "tool_sha256": {
            "census.sh": "87c6eabcd9e0528c2532abc065febb7adad69ad82677774faa77eb6ddc591ce5",
            "hc.sh": "c9f8011cb803cdd17617b4c38c8375323e88ec8109ffa9d56a4be9dee5a09824",
            "probe.sh": "0d9974cdb6d02127161a631f887f86fab353895fea27ad21787538372fbf462a",
            "ready.sh": "4d8be7a6603c8144a6d10da81660eac23c4a5685b17ffd0fe6cc610873b8b71a",
        },
        # Creation order below the layout root (root:root 0755, made first): rel, kind, uid, gid,
        # mode. The positive roots are a TEST FIXTURE only (Q4); link dirs are PLAN 4.1's (Q5).
        "rows": [
            ["tool", "dir", 0, 0, 0o755],
            ["tool/census.sh", "tool", 0, 0, 0o555],
            ["tool/hc.sh", "tool", 0, 0, 0o555],
            ["tool/probe.sh", "tool", 0, 0, 0o555],
            ["tool/ready.sh", "tool", 0, 0, 0o555],
            ["ws-si", "dir", 0, 0, 0o755],
            ["ws-si2", "dir", 0, 0, 0o755],
            ["ws-out", "dir", 0, 0, 0o755],
            ["wsx-pos-si", "dir", 0, 0, 0o755],
            ["wsx-pos-out", "dir", 0, 0, 0o755],
            ["wsx-si", "dir", 0, 0, 0o755],
            ["wsx-si/nest", "dir", 0, 0, 0o755],
            ["wsx-out", "dir", 0, 0, 0o755],
            ["wsx-sb", "dir", 0, 0, 0o755],
            ["fresh", "dir", 0, 0, 0o755],
            ["fresh/si", "dir", 0, 0, 0o777],
            ["fresh/out", "dir", 0, 0, 0o777],
            ["sb", "dir", 0, 0, 0o755],
            ["oldvault", "dir", 1001, 1001, 0o700],
            ["oldvault/vault.tv1", "kat", 1001, 1001, 0o600],
            ["oldvault/vault.lock", "empty", 1001, 1001, 0o600],
            ["link-sbox", "dir", 1010, 1010, 0o755],
            ["link-attest", "dir", 1010, 1010, 0o755],
        ],
        "subtrees": {
            "tool": ["tool"],
            "ws": ["ws-si", "ws-out"],
            "ws-si2": ["ws-si2"],
            "wsx-pos": ["wsx-pos-si", "wsx-pos-out"],
            "wsx": ["wsx-si", "wsx-out", "wsx-sb"],
            "fresh": ["fresh"],
            "sb": ["sb"],
            "oldvault": ["oldvault"],
            "link-sbox": ["link-sbox"],
            "link-attest": ["link-attest"],
        },
        # The accepted transitions of the recorded rows, cumulative O0->O6 (_SI9B_TRANSITIONS):
        # ID5 directories may gain new names, FRESH keeps (dev, ino, uid, gid); every other name
        # prepare recorded stays ID9. Retire joins its census to prepare's record under these only.
        "grow": {
            "ws-si": "ID5",
            "ws-out": "ID5",
            "fresh": "ID5",
            "wsx-pos-si": "ID5",
            "wsx-pos-out": "ID5",
            "sb": "ID5",
            "link-sbox": "ID5",
            "link-attest": "ID5",
        },
        # Prepare's creation record in the layout root (root:root 0400, written once at creation).
        "owned": "owned.json",
        "owned_format": "linux-gate.si9b-owned.v1",
        "words": {
            "layout": ["LAYOUT"],
            "tool": ["TOOL"],
            "ws": ["EMPTY", "EXPORTED"],
            "ws-si2": ["EMPTY"],
            "wsx-pos": ["EMPTY", "EXPORTED"],
            "wsx": ["PREPARED_EMPTY"],
            "fresh": ["PREPARED_EMPTY", "PRECREATED_UNSAFE"],
            "sb": ["EMPTY", "SBGK_READY", "INIT_BOUND", "BOUND_SERVED"],
            "oldvault": ["KAT_FIXTURE"],
            "link-sbox": ["EMPTY", "SOCKET_LEFT"],
            "link-attest": ["EMPTY", "SOCKET_LEFT"],
            "xfer": ["TRANSFER_STAGE1", "TRANSFER"],
            "opaque": ["OPAQUE_DIRS_ONLY"],
        },
        "o0": o0,
        # [uid, gid, mode(, size)] of the producers' rows (adv12_keyowner, adv12_pins,
        # safebox_state, trader_safebox.sbx); parity-tested against their literals.
        "custody": {
            "base": [0, 0, 0o755],
            "bench_keys": [0, 0, 0o700],
            "bench_dir": [0, 0, 0o700],
            "bench_key": [0, 0, 0o400, 32],
            "bench_identity": [0, 0, 0o400],
            "export": [0, 0, 0o444],
            "sbgk_keys": [0, 0, 0o711],
            "sbgk_dir": [0, 1011, 0o750],
            "sbgk_key": [1011, 1011, 0o600, 32],
            "trust": [0, 0, 0o700],
            "record": [0, 0, 0o400],
            "lock": [0, 0, 0o600, 0],
            "control": [0, 0, 0o700],
            "state": [1010, 1010, 0o700],
            "legacy_dir": [1001, 1001, 0o700],
            "legacy_file": [1001, 1001, 0o600],
            "link": [1010, 1010, 0o755],
            "socket": [1010, 1010, 0o666],
            "transfer": [1000, 1000],
        },
        "identity_format": "trader.adv12-identity.v1",
        # Opened (bounded, single-link regular) only when the census path fully matches.
        "public": [
            ["si9b/tool/(census|hc|probe|ready)\\.sh", "sha"],
            ["si9b/oldvault/vault\\.tv1", "sha"],
            ["si9b/owned\\.json", "text"],
            ["si9b/(ws|wsx-pos)-si/keys/bench\\.identity", "text"],
            ["si9b/(ws|wsx-pos)-out/bench\\.identity", "text"],
            ["si9b/sb/trust/(sbgk\\.identity|pins\\.json)", "text"],
            ["si9b/sb/releases/(INIT_INTENT|INIT_RESULT)", "text"],
            ["si9b/sb/releases/INIT_BASIS", "sha"],
            ["si9b/sb/root-control/import-legacy/current\\.json", "text"],
            [
                (
                    "si9b/sb/root-control/import-legacy/[0-9a-f]{32}/"
                    "(intent|[0-9a-f]{32}\\.(attempt|result|refused|unknown))\\.json"
                ),
                "text",
            ],
        ],
        "private": ["bench.key", "sbgk.key", "control.lock", ".init.lock"],
        # Step-4 DATA pins (ROOT Q11): never READY. None = UNMEASURED (refuses the states).
        "w_bound": "KEY_MISSING",
        "import_line": "entries: 0",
        "sockets": {"link-attest": "attest.sock", "link-sbox": "sbox.sock"},
        "post_init_state": ["backup", "sbox.db", "vault.lock", "vault.tv1", "vault.tv1.prev"],
        "post_serve_state": [
            "backup",
            "journal",
            "sbox.db",
            "stars.db",
            "stars.db-shm",
            "stars.db-wal",
            "vault.lock",
            "vault.tv1",
            "vault.tv1.prev",
        ],
        "state_dirs": {"journal": "[0-9]{4}-[0-9]{2}-[0-9]{2}\\.jsonl"},
    }


def _si9b_stat(directory: int | None, name: str) -> list[int]:
    """The 9-field no-follow identity (dev, ino, mode, uid, gid, nlink, size, mtime, ctime)."""
    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _si9b_entries(fd: int) -> list[str]:
    """The sorted names of one held directory descriptor (never its possibly replaced path)."""
    return sorted(os.listdir(fd))


def _si9b_dir(directory: int | None, name: str) -> int:
    """A held no-follow directory descriptor whose name still names the same inode."""
    fd = os.open(
        name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        info = os.fstat(fd)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        assert stat.S_ISDIR(info.st_mode)
        assert (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _si9b_public(
    directory: int, name: str, tables: dict[str, Any], *, text: bool
) -> dict[str, Any]:
    """One closed public record read whole (bounded single-link regular file, identity held).

    Anything else is the fixed word SI9B_PRIVATE_READ_REFUSED with no byte read.
    """
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
    try:
        info = os.fstat(fd)
        limit = tables["public_limit"]
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            return {"public": "SI9B_PRIVATE_READ_REFUSED"}
        before = [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
        chunks: list[bytes] = []
        count = 0
        while block := os.read(fd, min(65536, limit + 1 - count)):
            chunks.append(block)
            count += len(block)
            assert count <= limit
        raw = b"".join(chunks)
        info = os.fstat(fd)
        assert [
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        ] == before
        named = _si9b_stat(directory, name)
        assert [named[0], named[1], named[6], named[7], named[8]] == before
        assert len(raw) == info.st_size
    finally:
        os.close(fd)
    found: dict[str, Any] = {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
    if text and len(raw) <= tables["text_limit"] and all(32 <= c < 127 or c == 10 for c in raw):
        found["text"] = raw.decode("ascii")
    return found


def _si9b_hash(
    directory: int, name: str, limit: int, guard: tuple[int, int] | None
) -> dict[str, Any]:
    """Streaming sha256 of one single-link regular file; ``guard`` (bytes, ns) projects the
    whole hash after its first ``bytes`` and stops (``infra``) when it would exceed ``ns``.

    The elapsed time is the kernel's own one-shot timer armed at ``ns`` (its remaining time),
    never a host clock read.
    """
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
    timer = -1
    try:
        info = os.fstat(fd)
        before = [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
        assert stat.S_ISREG(info.st_mode)
        assert info.st_nlink == 1
        assert 0 < info.st_size <= limit
        digest = hashlib.sha256()
        count = 0
        rate = None
        if guard is not None:
            flags = os.TFD_CLOEXEC | os.TFD_NONBLOCK
            timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=flags)
            os.timerfd_settime_ns(timer, initial=guard[1], interval=0)
        while block := os.read(fd, 1 << 20):
            digest.update(block)
            count += len(block)
            assert count <= info.st_size
            if guard is not None and rate is None and count >= guard[0]:
                remaining = os.timerfd_gettime_ns(timer)[0]  # 0 once the whole budget expired
                elapsed = max(1, guard[1] - remaining) if remaining > 0 else guard[1] + 1
                rate = count * 1_000_000_000 // (elapsed * 1_048_576)
                if elapsed * info.st_size // count > guard[1]:
                    return {"infra": True, "mib_per_s": rate, "size": info.st_size}
        info = os.fstat(fd)
        assert [
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        ] == before
        assert count == info.st_size
    finally:
        if timer >= 0:
            os.close(timer)
        os.close(fd)
    return {"sha256": digest.hexdigest(), "size": count, "mib_per_s": rate}


def _si9b_opaque_census(tables: dict[str, Any], data: int) -> dict[str, Any]:
    """Only six literal directory identities; never image-root contents or private data."""
    census: dict[str, Any] = {}
    opaque = tables["opaque_root"]
    try:
        opaque_fd = _si9b_dir(data, opaque)
    except FileNotFoundError:
        return {opaque + ("/" + rel if rel else ""): None for rel in tables["opaque_rows"]}
    try:
        for rel in tables["opaque_rows"]:
            path = opaque + ("/" + rel if rel else "")
            try:
                census[path] = {"id": _si9b_stat(opaque_fd if rel else data, rel or opaque)}
            except FileNotFoundError:
                census[path] = None
    finally:
        os.close(opaque_fd)
    return census


def _si9b_gather(tables: dict[str, Any]) -> dict[str, Any]:  # noqa: PLR0915 -- One fixed census.
    """The stage-free read-only observation (observe, prepare's final O0, retire's census).

    lstat/fstat through no-follow directory descriptors by exact listed names; only the closed
    public set is opened. bench.key, sbgk.key, the two lock files and every file under sb/state
    are never opened: sb/state is listed one level, its pinned day-file directories one more.
    No tar hash, no caller input, no effect.
    """
    top, box = tables["layout"], tables["xfer"]
    state = top + "/sb/state"
    patterns = [(re.compile(pattern), kind) for pattern, kind in tables["public"]]
    census: dict[str, Any] = {}

    def walk(directory: int, rel: str) -> None:
        names = _si9b_entries(directory)
        assert len(census) + len(names) <= tables["census_limit"]
        census[rel]["entries"] = names
        for name in names:
            child = rel + "/" + name
            entry: dict[str, Any] = {"id": _si9b_stat(directory, name)}
            census[child] = entry
            inside = child.startswith(state + "/")
            if stat.S_ISDIR(entry["id"][2]):
                if inside and not (rel == state and name in tables["state_dirs"]):
                    continue  # any other directory under sb/state stays stat only
                held = _si9b_dir(directory, name)
                try:
                    if inside:
                        listed = _si9b_entries(held)
                        assert len(census) + len(listed) <= tables["census_limit"]
                        entry["entries"] = listed
                        for leaf in listed:
                            census[child + "/" + leaf] = {"id": _si9b_stat(held, leaf)}
                    else:
                        walk(held, child)
                finally:
                    os.close(held)
            elif stat.S_ISREG(entry["id"][2]):
                kinds = [kind for pattern, kind in patterns if pattern.fullmatch(child)]
                if kinds:
                    assert name not in tables["private"]
                    assert not inside
                    entry.update(_si9b_public(directory, name, tables, text=kinds[0] == "text"))

    data = _si9b_dir(None, tables["data"])
    try:
        for name in (top, box):
            try:
                identity = _si9b_stat(data, name)
            except FileNotFoundError:
                census[name] = None
                continue
            census[name] = {"id": identity}
            if stat.S_ISDIR(identity[2]):
                held = _si9b_dir(data, name)
                try:
                    walk(held, name)
                finally:
                    os.close(held)
        assert len(census) + len(tables["opaque_rows"]) <= tables["census_limit"]
        census.update(_si9b_opaque_census(tables, data))
        root = _si9b_stat(None, tables["data"])
        info = os.fstat(data)
        assert root[:2] == [info.st_dev, info.st_ino]
    finally:
        os.close(data)
    with Path("/proc/self/uid_map").open("rb") as source:
        uid_map = source.read(4097)
    assert len(uid_map) <= 4096
    available = [
        int(line.split()[1])
        for line in Path("/proc/meminfo").read_bytes().splitlines()
        if line.startswith(b"MemAvailable:")
    ]
    assert len(available) == 1
    return {
        "data": root,
        "uid": list(os.getresuid()),
        "uidmap": uid_map.decode("ascii"),
        "mem_available_kb": available[0],
        "census": census,
        "words": _si9b_classify(tables, census),
    }


def _si9b_classify(  # noqa: C901, PLR0912, PLR0915 -- One closed classifier of the fixed layout.
    tables: dict[str, Any], census: dict[str, Any]
) -> dict[str, str]:
    """Exactly one closed state word per subtree; any other shape, a temporary name or an
    ambiguous match is UNCLASSIFIED. An absent fixed root is ABSENT (before prepare/after retire).
    """
    top, box = tables["layout"], tables["xfer"]
    rows = tables["custody"]
    hex32 = re.compile("[0-9a-f]{32}")

    def row(rel: str) -> dict[str, Any] | None:
        value = census.get(rel)
        return value if type(value) is dict else None

    def field(rel: str, key: str) -> object:
        found = row(rel)
        return None if found is None else found.get(key)

    def node(rel: str, kind: int, owner: list[int] | None, mode: int | None) -> bool:
        found = row(rel)
        if found is None:
            return False
        ident = found["id"]
        return (
            stat.S_IFMT(ident[2]) == kind
            and (owner is None or ident[3:5] == owner)
            and (mode is None or stat.S_IMODE(ident[2]) == mode)
        )

    def folder(rel: str, custody: list[int] | None, entries: list[str]) -> bool:
        owner, mode = (None, None) if custody is None else (custody[:2], custody[2])
        return node(rel, stat.S_IFDIR, owner, mode) and field(rel, "entries") == sorted(entries)

    def leaf(rel: str, custody: list[int]) -> bool:
        found = row(rel)
        return (
            found is not None
            and node(rel, stat.S_IFREG, custody[:2], custody[2])
            and found["id"][5] == 1
            and (len(custody) < 4 or found["id"][6] == custody[3])
        )

    def closed(rel: str, names: set[str]) -> bool:
        return {name for name in census if name == rel or name.startswith(rel + "/")} == {
            rel,
            *(rel + "/" + name for name in names),
        }

    def record(rel: str, peer: str, container: str) -> bool:
        text = field(rel, "text")
        if type(text) is not str or not text.endswith("\n"):
            return False
        try:
            value = json.loads(text[:-1])
        except ValueError:
            return False
        return (
            type(value) is dict
            and set(value) == {"container", "format", "id", "key"}
            and value["format"] == tables["identity_format"]
            and (value["id"], value["container"]) == (peer, container)
            and type(value["key"]) is str
            and re.fullmatch("[0-9a-f]{64}", value["key"]) is not None
            and value["key"] != "0" * 64
            and json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n" == text
        )

    def texts(rel: str, names: list[str]) -> bool:
        return all(
            leaf(rel + "/" + name, rows["record"]) and type(field(rel + "/" + name, "text")) is str
            for name in names
        )

    def pair(si: str, out: str) -> str:
        if folder(si, rows["base"], []) and folder(out, rows["base"], []):
            return "EMPTY" if closed(si, set()) and closed(out, set()) else "UNCLASSIFIED"
        keys, own, export = si + "/keys", si + "/keys/bench.identity", out + "/bench.identity"
        exported = (
            folder(si, rows["base"], ["keys"])
            and folder(keys, rows["bench_keys"], ["bench", "bench.identity"])
            and folder(keys + "/bench", rows["bench_dir"], ["bench.key"])
            and leaf(keys + "/bench/bench.key", rows["bench_key"])
            and leaf(own, rows["bench_identity"])
            and folder(out, rows["base"], ["bench.identity"])
            and leaf(export, rows["export"])
            and closed(si, {"keys", "keys/bench", "keys/bench/bench.key", "keys/bench.identity"})
            and closed(out, {"bench.identity"})
            and record(own, "bench", "trader-workshop")
            and field(export, "text") == field(own, "text")
        )
        return "EXPORTED" if exported else "UNCLASSIFIED"

    def sbgk(sb: str, trust: list[str]) -> bool:
        return (
            folder(sb + "/keys", rows["sbgk_keys"], ["sbgk"])
            and folder(sb + "/keys/sbgk", rows["sbgk_dir"], ["sbgk.key"])
            and leaf(sb + "/keys/sbgk/sbgk.key", rows["sbgk_key"])
            and folder(sb + "/trust", rows["trust"], trust)
            and leaf(sb + "/trust/sbgk.identity", rows["record"])
            and record(sb + "/trust/sbgk.identity", "sbgk", "trader-sbox")
        )

    def bound(sb: str) -> str:  # noqa: PLR0911 -- One closed post-init shape, many refusals.
        legacy = sb + "/root-control/import-legacy"
        ids = field(legacy, "entries")
        found = [name for name in ids if hex32.fullmatch(name)] if type(ids) is list else []
        if len(found) != 1:
            return "UNCLASSIFIED"
        operation = legacy + "/" + found[0]
        names = field(operation, "entries")
        attempts = (
            [name[:-13] for name in names if name.endswith(".attempt.json")]
            if (type(names) is list)
            else []
        )
        if len(attempts) != 1 or not hex32.fullmatch(attempts[0]):
            return "UNCLASSIFIED"
        records = ["intent.json", attempts[0] + ".attempt.json", attempts[0] + ".result.json"]
        state = sb + "/state"
        names = field(state, "entries")
        if not (
            folder(sb, rows["base"], ["keys", "releases", "root-control", "state", "trust"])
            and sbgk(sb, ["pins.json", "sbgk.identity"])
            and texts(sb + "/trust", ["pins.json"])
            and folder(sb + "/releases", rows["control"], [".init.lock", *init_names])
            and leaf(sb + "/releases/.init.lock", rows["lock"])
            and leaf(sb + "/releases/INIT_BASIS", rows["record"])
            and texts(sb + "/releases", ["INIT_INTENT", "INIT_RESULT"])
            and folder(sb + "/root-control", rows["control"], ["import-legacy"])
            and folder(legacy, rows["control"], ["control.lock", "current.json", found[0]])
            and leaf(legacy + "/control.lock", rows["lock"])
            and texts(legacy, ["current.json"])
            and folder(operation, rows["control"], records)
            and texts(operation, records)
            and node(state, stat.S_IFDIR, rows["state"][:2], rows["state"][2])
            and type(names) is list
        ):
            return "UNCLASSIFIED"
        inner: set[str] = set()
        for name in names:
            child = state + "/" + name
            pattern = tables["state_dirs"].get(name)
            if node(child, stat.S_IFREG, rows["state"][:2], None):
                inner.add("state/" + name)
            elif pattern is not None and node(child, stat.S_IFDIR, rows["state"][:2], None):
                listed = field(child, "entries")
                if type(listed) is not list or not all(
                    re.fullmatch(pattern, day) and node(child + "/" + day, stat.S_IFREG, None, None)
                    for day in listed
                ):
                    return "UNCLASSIFIED"
                inner.update({"state/" + name, *("state/" + name + "/" + day for day in listed)})
            else:
                return "UNCLASSIFIED"
        fixed = {
            *sbgk_names,
            "trust/pins.json",
            "releases",
            *("releases/" + name for name in (".init.lock", *init_names)),
            "root-control",
            "root-control/import-legacy",
            "root-control/import-legacy/control.lock",
            "root-control/import-legacy/current.json",
            "root-control/import-legacy/" + found[0],
            *("root-control/import-legacy/" + found[0] + "/" + name for name in records),
            "state",
        }
        if not closed(sb, fixed | inner):
            return "UNCLASSIFIED"
        matched = [
            word
            for word, pin in (
                ("INIT_BOUND", tables["post_init_state"]),
                ("BOUND_SERVED", tables["post_serve_state"]),
            )
            if pin is not None and sorted(names) == sorted(pin)
        ]
        return matched[0] if len(matched) == 1 else "UNCLASSIFIED"

    init_names = ["INIT_BASIS", "INIT_INTENT", "INIT_RESULT"]
    sbgk_names = {"keys", "keys/sbgk", "keys/sbgk/sbgk.key", "trust", "trust/sbgk.identity"}
    words: dict[str, str] = {}
    base = top + "/"
    if census.get(top) is None:
        words.update(dict.fromkeys(["layout", *tables["subtrees"]], "ABSENT"))
    else:
        names = sorted([*(rel for rel, *_ in tables["rows"] if "/" not in rel), tables["owned"]])
        own = base + tables["owned"]
        good = folder(top, rows["base"], names) and leaf(own, rows["record"])
        good = good and type(field(own, "text")) is str
        words["layout"] = "LAYOUT" if good else "UNCLASSIFIED"
        tool = base + "tool"
        tools = sorted(tables["tools"])
        good = folder(tool, rows["base"], tools) and closed(tool, set(tools))
        good = good and all(
            leaf(tool + "/" + name, [0, 0, 0o555])
            and field(tool + "/" + name, "sha256") == tables["tool_sha256"][name]
            for name in tools
        )
        words["tool"] = "TOOL" if good else "UNCLASSIFIED"
        words["ws"] = pair(base + "ws-si", base + "ws-out")
        empty = folder(base + "ws-si2", rows["base"], []) and closed(base + "ws-si2", set())
        words["ws-si2"] = "EMPTY" if empty else "UNCLASSIFIED"
        words["wsx-pos"] = pair(base + "wsx-pos-si", base + "wsx-pos-out")
        good = folder(base + "wsx-si", rows["base"], ["nest"]) and closed(base + "wsx-si", {"nest"})
        good = good and folder(base + "wsx-si/nest", rows["base"], [])
        good = good and all(
            folder(base + name, rows["base"], []) and closed(base + name, set())
            for name in ("wsx-out", "wsx-sb")
        )
        words["wsx"] = "PREPARED_EMPTY" if good else "UNCLASSIFIED"
        fresh = base + "fresh"
        if folder(fresh, rows["base"], []) and closed(fresh, set()):
            words["fresh"] = "PREPARED_EMPTY"
        elif (
            node(fresh, stat.S_IFDIR, rows["base"][:2], rows["base"][2])
            and field(fresh, "entries") == ["out", "si"]
            and closed(fresh, {"out", "si"})
            and folder(fresh + "/out", [0, 0, 0o777], [])
            and folder(fresh + "/si", [0, 0, 0o777], [])
        ):
            words["fresh"] = "PRECREATED_UNSAFE"  # actual native test DATA, never a safe role grant
        else:
            words["fresh"] = "UNCLASSIFIED"
        sb = base + "sb"
        if folder(sb, rows["base"], []) and closed(sb, set()):
            words["sb"] = "EMPTY"
        elif folder(sb, rows["base"], ["keys", "trust"]) and sbgk(sb, ["sbgk.identity"]):
            words["sb"] = "SBGK_READY" if closed(sb, sbgk_names) else "UNCLASSIFIED"
        else:
            words["sb"] = bound(sb)
        old = base + "oldvault"
        good = folder(old, rows["legacy_dir"], ["vault.lock", "vault.tv1"])
        good = good and closed(old, {"vault.lock", "vault.tv1"})
        good = good and leaf(old + "/vault.tv1", rows["legacy_file"])
        good = good and field(old + "/vault.tv1", "sha256") == tables["kat_vault_sha256"]
        good = good and leaf(old + "/vault.lock", [*rows["legacy_file"], 0])
        words["oldvault"] = "KAT_FIXTURE" if good else "UNCLASSIFIED"
        for name, socket in sorted(tables["sockets"].items()):
            link = base + name
            if folder(link, rows["link"], []) and closed(link, set()):
                words[name] = "EMPTY"
            elif (
                folder(link, rows["link"], [socket])
                and closed(link, {socket})
                and node(link + "/" + socket, stat.S_IFSOCK, rows["socket"][:2], rows["socket"][2])
            ):
                words[name] = "SOCKET_LEFT"
            else:
                words[name] = "UNCLASSIFIED"
    if census.get(box) is None:
        words["xfer"] = "ABSENT"
    else:
        owner = rows["transfer"]
        tar, kit = box + "/" + tables["tar"], box + "/kit"
        good = node(box, stat.S_IFDIR, owner, None) and field(box, "entries") == sorted(
            ["kit", tables["tar"]]
        )
        good = good and node(kit, stat.S_IFDIR, owner, None)
        active = (
            tables["kit_stage1"]
            if field(kit, "entries") == sorted(tables["kit_stage1"])
            else tables["kit"]
        )
        good = good and field(kit, "entries") == sorted(active)
        good = good and closed(box, {"kit", tables["tar"], *("kit/" + n for n in active)})
        for path, limit in (
            (tar, tables["tar_limit"]),
            *((kit + "/" + name, tables["kit_limit"]) for name in active),
        ):
            found = row(path)
            good = good and found is not None and node(path, stat.S_IFREG, owner, None)
            good = good and found is not None and found["id"][5] == 1
            good = good and found is not None and 0 < found["id"][6] <= limit
        words["xfer"] = (
            ("TRANSFER_STAGE1" if active == tables["kit_stage1"] else "TRANSFER")
            if good
            else "UNCLASSIFIED"
        )
    opaque = [
        census.get(tables["opaque_root"] + ("/" + rel if rel else ""))
        for rel in tables["opaque_rows"]
    ]
    words["opaque"] = (
        "ABSENT"
        if all(row is None for row in opaque)
        else (
            "OPAQUE_DIRS_ONLY"
            if all(
                type(row) is dict
                and stat.S_ISDIR(row["id"][2])
                and [row["id"][3], row["id"][4], stat.S_IMODE(row["id"][2])] == [0, 0, 0o755]
                for row in opaque
            )
            else "UNCLASSIFIED"
        )
    )
    return words


def _si9b_capture_ids(observation: dict[str, Any]) -> dict[str, Any]:
    """Only original native identity DATA; never a freshly adopted deletion baseline."""
    return {
        "data": observation["data"],
        "uidmap": observation["uidmap"],
        "census": {
            name: None if row is None else row["id"] for name, row in observation["census"].items()
        },
    }


def _si9b_accepted_capture(capture: object) -> bool:
    """Closed complete identity capture in Root's immutable acceptance."""
    if type(capture) is not dict or set(capture) != {"receipt_sha256", "data", "uidmap", "census"}:
        return False
    if not (
        type(capture["receipt_sha256"]) is str
        and re.fullmatch("[0-9a-f]{64}", capture["receipt_sha256"])
        and type(capture["uidmap"]) is str
        and type(capture["census"]) is dict
        and all(type(name) is str for name in capture["census"])
    ):
        return False
    return all(
        type(value) is list and len(value) == 9 and all(type(item) is int for item in value)
        for value in [
            capture["data"],
            *(value for value in capture["census"].values() if value is not None),
        ]
    )


def _si9b_acceptance_document(raw: str) -> dict[str, Any]:
    """Duplicate-free object codec only for the closed Root acceptance and its bound documents."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for name, value in items:
            assert name not in result
            result[name] = value
        return result

    body = json.loads(raw, object_pairs_hook=pairs)
    assert type(body) is dict
    return body


def _si9b_accepted_kits(body: dict[str, Any]) -> None:
    assert type(body["stage1_kit_json"]) is str
    assert type(body["kit_json"]) is str
    stage1 = _si9b_acceptance_document(body["stage1_kit_json"])
    final = _si9b_acceptance_document(body["kit_json"])
    assert stage1["stage"] == "STAGE1"
    assert final["stage"] == "FINAL"
    assert (
        final["stage1_sha256"]
        == hashlib.sha256(body["stage1_kit_json"].encode("utf-8")).hexdigest()
    )
    assert sorted(name for name in stage1["files"] if name.endswith(".rsc")) == ["01-setup.rsc"]
    assert stage1["files"]["01-setup.rsc"] == final["files"]["01-setup.rsc"]
    assert all(
        kit["image_sha256"] == body["tar"]["sha256"] and kit["image_bytes"] == body["tar"]["bytes"]
        for kit in (stage1, final)
    )


def _si9b_cleanup_binding(raw: str, phase: str) -> dict[str, Any]:
    body = _si9b_acceptance_document(raw)
    assert type(body) is dict
    assert set(body) == {
        "format",
        "u0_sha256",
        "u9_sha256",
        "carrier",
        "run_creation",
    }
    assert body["format"] == "root.si9b-cleanup-binding.v1"
    assert type(body["u0_sha256"]) is str
    assert re.fullmatch("[0-9a-f]{64}", body["u0_sha256"])
    carrier = body["carrier"]
    assert type(carrier) is dict
    assert set(carrier) == {"container", "mount"}
    assert type(carrier["container"]) is dict
    assert set(carrier["container"]) == {
        "id",
        "name",
        "root",
        "image",
        "mountlists",
    }
    assert carrier["container"]["name"] == "trader-test"
    assert all(type(value) is str and bool(value) for value in carrier["container"].values())
    mount = carrier["mount"]
    assert type(mount) is dict
    assert set(mount) == {"id", "list", "src", "dst", "mode"}
    assert all(type(value) is str and bool(value) for value in mount.values())
    assert mount["src"].removeprefix("/") == "nvme1/test/data"
    assert mount["dst"] == "/data"
    assert mount["mode"] in {"rw", "ro"}
    created = body["run_creation"]
    assert type(created) is dict
    assert set(created) == {"ros_file_row", "native_ids", "u1_sha256"}
    ros_row = created["ros_file_row"]
    assert type(ros_row) is dict
    assert set(ros_row) == {"id", "name", "type", "creation_time"}
    assert all(type(value) is str and bool(value) for value in ros_row.values())
    assert ros_row["name"].removeprefix("/") == "nvme1/test/data/si9b-9d92eeda"
    assert type(created["native_ids"]) is dict
    assert type(created["u1_sha256"]) is str
    assert re.fullmatch("[0-9a-f]{64}", created["u1_sha256"])
    if phase == "RETIRE_O6":
        assert type(body["u9_sha256"]) is str
        assert re.fullmatch("[0-9a-f]{64}", body["u9_sha256"])
    else:
        assert body["u9_sha256"] is None
    return body


def _si9b_acceptance(raw: str, case: str, source: dict[str, Any]) -> dict[str, Any] | None:
    """Root-authored phase-specific DATA from the governed job, not a caller ready flag."""
    if not raw:
        assert case != "si9b-retire"
        return None
    assert type(raw) is str
    assert len(raw.encode("ascii")) <= 65_536
    body = _si9b_acceptance_document(raw)
    assert type(body) is dict
    assert set(body) == {
        "format",
        "phase",
        "source",
        "prepare_sha256",
        "owned_sha256",
        "record_sha256",
        "tar",
        "stage1_kit_json",
        "kit_json",
        "u1_sha256",
        "transfer",
        "o6",
        "pre_retire_json",
        "cleanup_json",
    }
    assert json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True) == raw
    assert body["format"] == "linux-gate.si9b-acceptance.v1"
    assert (case, body["phase"]) in {
        ("si9b-observe", "PRE_U2_KIT"),
        ("si9b-retire", "RETIRE_O6"),
    }
    assert type(body["source"]) is dict
    assert set(body["source"]) == {"head", "tree", "files"}
    assert all(
        type(body["source"][name]) is str and re.fullmatch("[0-9a-f]{40}", body["source"][name])
        for name in ("head", "tree")
    )
    assert body["source"]["files"] == source
    assert all(
        type(body[name]) is str and re.fullmatch("[0-9a-f]{64}", body[name])
        for name in ("prepare_sha256", "owned_sha256", "record_sha256", "u1_sha256")
    )
    assert type(body["tar"]) is dict
    assert set(body["tar"]) == {"sha256", "bytes"}
    assert type(body["tar"]["sha256"]) is str
    assert re.fullmatch("[0-9a-f]{64}", body["tar"]["sha256"])
    assert type(body["tar"]["bytes"]) is int
    assert body["tar"]["bytes"] > 0
    _si9b_accepted_kits(body)
    assert _si9b_accepted_capture(body["transfer"])
    assert type(body["cleanup_json"]) is str
    cleanup = _si9b_cleanup_binding(body["cleanup_json"], body["phase"])
    assert cleanup["run_creation"]["u1_sha256"] == body["u1_sha256"]
    root = "si9b-9d92eeda"
    names = {root, *(root + "/" + rel for rel in ("ws", "wsx", "sbox", "probe", "layers"))}
    assert set(cleanup["run_creation"]["native_ids"]) == names
    assert all(
        cleanup["run_creation"]["native_ids"][name] == body["transfer"]["census"][name]
        for name in names
    )
    if body["phase"] == "RETIRE_O6":
        assert _si9b_accepted_capture(body["o6"])
        assert type(body["pre_retire_json"]) is str
        previous = _si9b_acceptance_document(body["pre_retire_json"])
        assert previous["source"] == body["source"]
        assert previous["stage"] == "pre-retire"
        verdict = previous["result"]
        assert verdict["stage"] == "PRE_RETIRE"
        assert verdict["verdict"] == "GREEN"
        assert verdict["missing"] == []
        assert verdict["findings"] == []
        assert verdict["bound"]["O0"] == body["prepare_sha256"]
        assert verdict["bound"]["O6"] == body["o6"]["receipt_sha256"]
        assert verdict["bound"]["record"] == body["record_sha256"]
        assert verdict["bound"]["U0"] == cleanup["u0_sha256"]
        assert (
            verdict["bound"]["kit"] == hashlib.sha256(body["kit_json"].encode("utf-8")).hexdigest()
        )
    else:
        assert body["o6"] is None
        assert body["pre_retire_json"] is None
    return body


def _si9b_transfer_foreign(
    tables: dict[str, Any], acceptance: dict[str, Any], before: dict[str, Any]
) -> list[str]:
    """Compare only the Root-accepted original transfer; no current-shape ownership adoption."""
    box = tables["xfer"]
    expected = acceptance["transfer"]["census"]
    census = before["census"]
    names = {
        box,
        box + "/kit",
        box + "/" + tables["tar"],
        *(box + "/kit/" + name for name in tables["kit"]),
    }
    present = {
        name
        for name, row in census.items()
        if row is not None and (name == box or name.startswith(box + "/"))
    }
    if (
        present != names
        or {
            name
            for name, row in expected.items()
            if row is not None and (name == box or name.startswith(box + "/"))
        }
        != names
    ):
        return [box]
    foreign = []
    for name in sorted(names):
        original, current = expected[name], census[name]["id"]
        if (current[:5] if name in {box, box + "/kit"} else current) != (
            original[:5] if name in {box, box + "/kit"} else original
        ):
            foreign.append(name)
    final = json.loads(acceptance["kit_json"])
    if sorted(name for name in final["files"] if name.endswith(".rsc")) != sorted(tables["kit"]):
        return [box + "/kit"]
    data = _si9b_dir(None, tables["data"])
    xfer = kit = -1
    try:
        xfer = _si9b_dir(data, box)
        kit = _si9b_dir(xfer, "kit")
        for name in tables["kit"]:
            path = box + "/kit/" + name
            if _si9b_stat(kit, name) != census[path]["id"]:
                foreign.append(path)
                continue
            found = _si9b_hash(kit, name, tables["kit_limit"], None)
            if (
                found["sha256"] != final["files"][name]
                or _si9b_stat(kit, name) != census[path]["id"]
            ):
                foreign.append(path)
    finally:
        for fd in (kit, xfer, data):
            if fd >= 0:
                os.close(fd)
    return sorted(set(foreign))


def _si9b_pre_u2_foreign(
    tables: dict[str, Any], acceptance: dict[str, Any], before: dict[str, Any]
) -> list[str]:
    expected = acceptance["transfer"]
    current = _si9b_capture_ids(before)
    foreign = _si9b_owned(tables, before, acceptance) + _si9b_transfer_foreign(
        tables, acceptance, before
    )
    if current["data"][:5] != expected["data"][:5] or current["uidmap"] != expected["uidmap"]:
        foreign.append("/data")
    if current["census"] != expected["census"]:
        foreign.append("PRE_U2_CAPTURE_CHANGED")
    if before["words"] != {**tables["o0"], "xfer": "TRANSFER"}:
        foreign.append("PRE_U2_PROTECTION_INVARIANT")
    return sorted(set(foreign))


def _si9b_o6_foreign(acceptance: dict[str, Any], before: dict[str, Any]) -> list[str]:
    """Every late-created name joins Root's accepted actual O6 BEFORE the first unlink."""
    expected = acceptance["o6"]
    current = _si9b_capture_ids(before)
    if current["data"][:5] != expected["data"][:5] or current["uidmap"] != expected["uidmap"]:
        return ["/data"]
    foreign = sorted(set(current["census"]) ^ set(expected["census"]))
    for name in sorted(set(current["census"]) & set(expected["census"])):
        actual, original = current["census"][name], expected["census"][name]
        if actual is None or original is None:
            opaque = "si9b-9d92eeda"
            if actual is None and (
                name == opaque
                or name in {opaque + "/" + rel for rel in ("ws", "wsx", "sbox", "probe", "layers")}
            ):
                continue
            if actual != original:
                foreign.append(name)
        elif (actual[:5] if stat.S_ISDIR(original[2]) else actual) != (
            original[:5] if stat.S_ISDIR(original[2]) else original
        ):
            foreign.append(name)
    return sorted(set(foreign))


def _si9b_owned(
    tables: dict[str, Any], observation: dict[str, Any], acceptance: dict[str, Any] | None = None
) -> list[str]:
    """The ownership join of one gather to prepare's own creation record (pure DATA, no effect).

    The record (si9b/owned.json, written by si9b-prepare at creation) is authenticated first:
    a root:root 0400 single-link regular file read whole, canonical, the closed format, naming
    its own (dev, ino), /data and exactly the layout rows plus the transfer prepare measured.
    Then /data keeps its recorded ID5, every recorded name is present with its recorded identity
    under the accepted transitions (``grow``: ID5 or FRESH's (dev, ino, uid, gid), else ID9) and
    every other present name is new inside a joined ``grow`` directory. The record is never the
    caller's own census and a fresh shape is never adopted. Returns the foreign names, [] only
    when everything joined.
    """
    top, box = tables["layout"], tables["xfer"]
    census = observation["census"]
    path = top + "/" + tables["owned"]
    found = census.get(path)
    text = found.get("text") if type(found) is dict else None
    try:
        record = json.loads(text) if type(text) is str else None
    except ValueError:
        record = None
    names = {top, box, box + "/kit", box + "/" + tables["tar"]}
    names.update(top + "/" + rel for rel, *_ in tables["rows"])
    names.update(
        tables["opaque_root"] + ("/" + rel if rel else "") for rel in tables["opaque_rows"]
    )
    names.update(box + "/kit/" + name for name in tables["kit_stage1"])
    custody = tables["custody"]["record"]
    if not (
        type(found) is dict
        and type(record) is dict
        and set(record) == {"data", "format", "owned", "self"}
        and record["format"] == tables["owned_format"]
        and json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True) == text
        and type(record["owned"]) is dict
        and set(record["owned"]) == names
        and all(
            type(ident) is list and len(ident) == 9 and all(type(value) is int for value in ident)
            for ident in [record["data"], *record["owned"].values()]
        )
        and found["id"][:2] == record["self"]
        and stat.S_ISREG(found["id"][2])
        and [*found["id"][3:5], stat.S_IMODE(found["id"][2]), found["id"][5]] == [*custody, 1]
    ):
        return [path]
    if (
        acceptance is not None
        and hashlib.sha256(text.encode("utf-8")).hexdigest() != acceptance["owned_sha256"]
    ):
        return [path]
    foreign = [] if observation["data"][:5] == record["data"][:5] else [tables["data"]]
    picks = {"ID5": [0, 1, 2, 3, 4], "FRESH": [0, 1, 3, 4], "ID9": list(range(9))}
    grow = {top + "/" + rel: kind for rel, kind in tables["grow"].items()}
    for rel, ident in sorted(record["owned"].items()):
        now = census.get(rel)
        opaque = rel == tables["opaque_root"] or rel.startswith(tables["opaque_root"] + "/")
        if opaque and now is None and acceptance is not None and acceptance["phase"] == "RETIRE_O6":
            continue  # only fixed opaque dirs after governed U9; no native recursive deletion
        fields = picks[
            "ID5"
            if opaque or (acceptance is not None and rel in {box, box + "/kit"})
            else grow.get(rel, "ID9")
        ]
        if (
            type(now) is not dict
            or stat.S_IFMT(now["id"][2]) != stat.S_IFMT(ident[2])
            or [now["id"][i] for i in fields] != [ident[i] for i in fields]
        ):
            foreign.append(rel)
    joined = [root for root in grow if root in record["owned"] and root not in foreign]
    for rel in sorted(census):
        if census[rel] is None or rel in record["owned"] or rel == path:
            continue
        final = box + "/kit/"
        if acceptance is not None and rel.startswith(final) and rel[len(final) :] in tables["kit"]:
            original = acceptance["transfer"]["census"].get(rel)
            if type(census[rel]) is not dict or census[rel]["id"] != original:
                foreign.append(rel)
        elif not any(rel.startswith(root + "/") for root in joined):
            foreign.append(rel)
    return sorted(foreign)


def _si9b_remove(parent: int, name: str, expected: list[int], *, whole: bool) -> None:
    """Remove one named entry only while it is still the expected inode (never a walk or read).

    ``whole``: a leaf keeps all 9 fields and a directory its 5 owner fields (removing its own
    children changed nlink and times); else only (dev, ino, type), for prepare's own unwind of
    entries it chowned and chmodded itself after recording them.
    """
    actual = _si9b_stat(parent, name)
    if stat.S_ISDIR(expected[2]):
        assert actual[:5] == expected[:5] if whole else actual[:2] == expected[:2]
        assert stat.S_ISDIR(actual[2])
        os.rmdir(name, dir_fd=parent)
    else:
        assert actual == expected if whole else actual[:2] == expected[:2]
        assert stat.S_IFMT(actual[2]) == stat.S_IFMT(expected[2])
        os.unlink(name, dir_fd=parent)
    os.fsync(parent)


def _si9b_failure(error: BaseException) -> list[object]:
    """Bounded failure words: the class and the failing oracle line, never args, paths or bytes."""
    source = _si9b_failure.__code__.co_filename  # The compiled oracle source, never a caller path.
    line = 0
    trace = error.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == source:
            line = trace.tb_lineno
        trace = trace.tb_next
    return [type(error).__name__, line]


def _si9b_emit(report_fd: int, tables: dict[str, Any], case: str, body: dict[str, Any]) -> None:
    """One canonical bounded receipt to the harness pipe, drained concurrently by its parent."""
    receipt = {"format": tables["receipt_format"], "case": case, **body}
    raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    encoded = raw.encode("ascii")
    assert len(encoded) <= tables["receipt_limit"]
    view = memoryview(encoded)
    while view:
        view = view[os.write(report_fd, view) :]


def _si9b_prepare(tables: dict[str, Any]) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One fixed effect lifetime with its own unwind.
    """si9b-prepare: read-only preconditions BEFORE any effect, then only the layout rows (O_EXCL,
    explicit fchown/fchmod, fsync), the creation record (owned.json: the ID9 of /data, the layout
    root, every row and the measured transfer, and its own (dev, ino)), then the O0 gather, which
    must join to the record and equal it.

    A refusal unwinds exactly its own recorded names, newest first, by (dev, ino, type); the first
    unwind refusal keeps the rest retained. The projection guard refuses as INFRA (no effect).
    """
    top, box, tar = tables["layout"], tables["xfer"], tables["tar"]
    receipt: dict[str, Any] = {
        "outcome": "SI9B_PREPARE_REFUSED",
        "stage": "preconditions",
        "infra": False,
        "free_bytes": None,
        "tar": None,
        "kit": None,
        "failure": None,
        "retained": 0,
        "observation": None,
    }
    held: list[int] = []
    plan: list[tuple[int, str, list[int]]] = []
    try:
        data = _si9b_dir(None, tables["data"])
        held.append(data)
        info = os.fstat(data)
        assert [info.st_uid, stat.S_IMODE(info.st_mode)] == tables["data_owner"]
        assert top not in _si9b_entries(data)
        assert tables["opaque_root"] not in _si9b_entries(data)
        xfer = _si9b_dir(data, box)
        held.append(xfer)
        kit = _si9b_dir(xfer, "kit")
        held.append(kit)
        assert _si9b_entries(xfer) == sorted(["kit", tar])
        assert _si9b_entries(kit) == sorted(tables["kit_stage1"])

        def transfer() -> dict[str, list[int]]:
            found = {"": _si9b_stat(data, box), "kit": _si9b_stat(xfer, "kit")}
            found[tar] = _si9b_stat(xfer, tar)
            found.update({"kit/" + name: _si9b_stat(kit, name) for name in tables["kit_stage1"]})
            return found

        before = transfer()
        for rel, identity in before.items():
            assert identity[3:5] == tables["custody"]["transfer"]
            folder = rel in {"", "kit"}
            assert stat.S_ISDIR(identity[2]) if folder else stat.S_ISREG(identity[2])
            assert folder or identity[5] == 1
        size = before[tar][6]
        assert 0 < size <= tables["tar_limit"]
        vfs = os.statvfs(tables["data"])
        receipt["free_bytes"] = vfs.f_bavail * vfs.f_frsize
        assert receipt["free_bytes"] >= tables["free_factor"] * size + tables["free_extra"]
        raw = (ROOT / tables["kat"][0]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == tables["kat"][1]
        vault = bytes.fromhex(json.loads(raw)["empty_index_file"]["file_hex"])
        assert hashlib.sha256(vault).hexdigest() == tables["kat_vault_sha256"]
        bodies = {"kat": vault, "empty": b""}
        bodies.update({"tool/" + n: text.encode("ascii") for n, text in tables["tools"].items()})
        for name, digest in tables["tool_sha256"].items():
            assert hashlib.sha256(bodies["tool/" + name]).hexdigest() == digest
        receipt["stage"] = "hash"
        guard = (tables["projection_bytes"], tables["projection_ns"])
        receipt["tar"] = _si9b_hash(xfer, tar, tables["tar_limit"], guard)
        receipt["infra"] = receipt["tar"].get("infra") is True
        assert not receipt["infra"]  # an over-budget projection refuses BEFORE any effect
        receipt["kit"] = {
            name: _si9b_hash(kit, name, tables["kit_limit"], None)["sha256"]
            for name in tables["kit_stage1"]
        }
        assert transfer() == before
        receipt["stage"] = "effects"
        os.mkdir(top, 0o700, dir_fd=data)
        plan.append((data, top, _si9b_stat(data, top)))
        layout = _si9b_dir(data, top)
        held.append(layout)
        os.fchmod(layout, tables["custody"]["base"][2])
        fds = {"": layout}
        for rel, kind, uid, gid, mode in tables["rows"]:
            parent_rel, _, name = rel.rpartition("/")
            parent = fds[parent_rel]
            if kind == "dir":
                os.mkdir(name, 0o700, dir_fd=parent)
                plan.append((parent, name, _si9b_stat(parent, name)))
                fd = _si9b_dir(parent, name)
                held.append(fd)
                fds[rel] = fd
            else:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
                fd = os.open(name, flags, 0o600, dir_fd=parent)
                held.append(fd)
                plan.append((parent, name, _si9b_stat(parent, name)))
                view = memoryview(bodies[rel if kind == "tool" else kind])
                while view:
                    view = view[os.write(fd, view) :]
            os.fchown(fd, uid, gid)
            os.fchmod(fd, mode)
            os.fsync(fd)
            os.fsync(parent)
        opaque = tables["opaque_root"]
        opaque_fds: dict[str, int] = {}
        for rel in tables["opaque_rows"]:
            parent = data if not rel else opaque_fds[""]
            name = rel or opaque
            os.mkdir(name, 0o700, dir_fd=parent)
            plan.append((parent, name, _si9b_stat(parent, name)))
            fd = _si9b_dir(parent, name)
            held.append(fd)
            opaque_fds[rel] = fd
            os.fchown(fd, 0, 0)
            os.fchmod(fd, 0o755)
            os.fsync(fd)
            os.fsync(parent)
        assert _si9b_entries(opaque_fds[""]) == sorted(rel for rel in tables["opaque_rows"] if rel)
        assert all(_si9b_entries(fd) == [] for rel, fd in opaque_fds.items() if rel)
        record = tables["owned"]
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(record, flags, 0o600, dir_fd=layout)
        held.append(fd)
        plan.append((layout, record, _si9b_stat(layout, record)))
        # The creation identities once the last layout name exists (nothing below changes them).
        assert transfer() == before
        owned = {top: _si9b_stat(data, top)}
        for rel, *_ in tables["rows"]:
            parent_rel, _, name = rel.rpartition("/")
            owned[top + "/" + rel] = _si9b_stat(fds[parent_rel], name)
        owned.update({box + ("/" + rel if rel else ""): found for rel, found in before.items()})
        owned.update(
            {
                opaque + ("/" + rel if rel else ""): _si9b_stat(
                    opaque_fds[""] if rel else data, rel or opaque
                )
                for rel in tables["opaque_rows"]
            }
        )
        own = os.fstat(fd)
        written = json.dumps(
            {
                "data": _si9b_stat(None, tables["data"]),
                "format": tables["owned_format"],
                "owned": owned,
                "self": [own.st_dev, own.st_ino],
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        assert len(written) <= tables["text_limit"]
        view = memoryview(written.encode("ascii"))
        while view:
            view = view[os.write(fd, view) :]
        os.fchown(fd, *tables["custody"]["record"][:2])
        os.fchmod(fd, tables["custody"]["record"][2])
        os.fsync(fd)
        os.fsync(layout)
        os.fsync(data)
        receipt["stage"] = "gather"
        observation = _si9b_gather(tables)
        assert observation["words"] == tables["o0"]
        assert _si9b_owned(tables, observation) == []
        assert all(observation["census"][rel]["id"] == found for rel, found in owned.items())
        receipt.update(outcome="PREPARED", observation=observation)
    except BaseException as error:
        receipt["failure"] = [receipt["stage"], *_si9b_failure(error)]
        try:
            while plan:
                _si9b_remove(*plan[-1], whole=False)
                plan.pop()
        except (OSError, AssertionError):
            pass  # The first unwind refusal keeps it and every older name retained.
        receipt["retained"] = len(plan)
        if not isinstance(error, Exception):
            raise
    finally:
        for fd in reversed(held):
            os.close(fd)
    return receipt


def _si9b_retire(  # noqa: C901, PLR0912, PLR0915 -- One fixed retirement.
    tables: dict[str, Any], acceptance: dict[str, Any] | None = None
) -> dict[str, Any]:
    """si9b-retire: join the gather to prepare's own creation record BEFORE any effect, then
    remove only joined names inside classified closed sets.

    The gather is classified like observe and joined (_si9b_owned) to the identities prepare
    recorded at creation under the accepted transitions; one foreign, replaced or unrecorded name
    refuses the whole run (SI9B_RETIRE_REFUSED) before the first unlink, every name kept exactly
    as found, no fresh shape adopted. Joined: bottom-up through no-follow descriptors whose
    (dev, ino) equal the joined census, each identity rechecked right before its unlink (ID9 for
    leaves, ID5 for directories); never a private read. The record and then the layout root go
    last, only when nothing else is retained. Unclassified or changed entries are RETAINED
    (uncertainty kept, never forced); success requires /data/si9b and /data/si9b-xfer absent.
    """
    top, box = tables["layout"], tables["xfer"]
    record = top + "/" + tables["owned"]
    before = _si9b_gather(tables)
    census, words = before["census"], before["words"]
    present = sorted(rel for rel in census if census[rel] is not None)
    foreign = (
        ["ROOT_ACCEPTED_O6_REQUIRED"]
        if acceptance is None
        else sorted(
            set(
                _si9b_owned(tables, before, acceptance)
                + _si9b_o6_foreign(acceptance, before)
                + _si9b_transfer_foreign(tables, acceptance, before)
            )
        )
    )
    if any(
        census.get(tables["opaque_root"] + ("/" + rel if rel else "")) is not None
        for rel in tables["opaque_rows"]
    ):
        foreign.append("OPAQUE_ROOTFS_CLEANUP_HELD")
    if foreign:
        return {
            "outcome": "SI9B_RETIRE_REFUSED",
            "before": before,
            "removed": 0,
            "retained": present,
            "foreign": foreign,
            "absent": [
                census[top] is None,
                census[box] is None,
                census[tables["opaque_root"]] is None,
            ],
        }
    removable: set[str] = set()
    for subtree, roots in tables["subtrees"].items():
        if words[subtree] not in {"UNCLASSIFIED", "ABSENT"}:
            for root in roots:
                base = top + "/" + root
                removable.update(rel for rel in census if rel == base or rel.startswith(base + "/"))
    if words["xfer"] == "TRANSFER":
        removable.update(rel for rel in census if rel == box or rel.startswith(box + "/"))
    retained = [rel for rel in present if rel not in removable and rel not in {top, record}]
    removed = 0
    data = _si9b_dir(None, tables["data"])

    def remove(rel: str) -> bool:
        parts = rel.split("/")
        chain: list[int] = []
        try:
            parent = data
            for depth, part in enumerate(parts[:-1]):
                parent = _si9b_dir(parent, part)
                chain.append(parent)
                info = os.fstat(parent)
                expected = census["/".join(parts[: depth + 1])]["id"]
                assert [info.st_dev, info.st_ino] == expected[:2]
            _si9b_remove(parent, parts[-1], census[rel]["id"], whole=True)
        except (OSError, AssertionError):
            return False
        finally:
            for fd in reversed(chain):
                os.close(fd)
        return True

    try:
        for rel in sorted(removable, key=lambda item: (-item.count("/"), item)):
            if remove(rel):
                removed += 1
            else:
                retained.append(rel)
        for rel in (record, top):
            if census.get(rel) is None:
                continue
            if words["layout"] == "LAYOUT" and not retained and remove(rel):
                removed += 1
            else:
                retained.append(rel)
    finally:
        os.close(data)
    absent: list[bool] = []
    for name in (top, box, tables["opaque_root"]):
        try:
            _si9b_stat(None, tables["data"] + "/" + name)
        except FileNotFoundError:
            absent.append(True)
        else:
            absent.append(False)
    outcome = "RETIRED" if absent == [True, True, True] and not retained else "SI9B_RETIRE_RETAINED"
    return {
        "outcome": outcome,
        "before": before,
        "removed": removed,
        "retained": sorted(retained),
        "foreign": [],
        "absent": absent,
    }


def _root_si9b_prepare(report_fd: int) -> None:
    """Native entry si9b-prepare: Root on trader-test; its receipt carries O0 or the refusal."""
    assert sys.platform == "linux"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    tables = _si9b_tables()
    _si9b_emit(report_fd, tables, "si9b-prepare", _si9b_prepare(tables))


def _root_si9b_observe(report_fd: int, acceptance: dict[str, Any] | None = None) -> None:
    """Native entry si9b-observe: read only and stage free; UNCLASSIFIED refuses the outcome."""
    assert sys.platform == "linux"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    tables = _si9b_tables()
    try:
        observation = _si9b_gather(tables)
    except Exception as error:
        sys.stdout.write("SI9B-FAILED " + json.dumps(_si9b_failure(error)) + "\n")
        sys.stdout.flush()
        raise
    refused = "UNCLASSIFIED" in observation["words"].values()
    if acceptance is not None:
        refused = bool(_si9b_pre_u2_foreign(tables, acceptance, observation)) or refused
    outcome = "SI9B_STATE_UNCLASSIFIED" if refused else "OBSERVED"
    _si9b_emit(report_fd, tables, "si9b-observe", {"outcome": outcome, "observation": observation})


def _root_si9b_retire(report_fd: int, acceptance: dict[str, Any] | None = None) -> None:
    """Native entry si9b-retire: after the user's 09-rollback only (transcript U9)."""
    assert sys.platform == "linux"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    tables = _si9b_tables()
    try:
        body = _si9b_retire(tables, acceptance)
    except Exception as error:
        sys.stdout.write("SI9B-FAILED " + json.dumps(_si9b_failure(error)) + "\n")
        sys.stdout.flush()
        raise
    _si9b_emit(report_fd, tables, "si9b-retire", body)


# --- laptop judge (archived reports and verbatim transcripts only; never native) ----------------

_O0: Final[dict[str, tuple[str, ...]]] = {
    name: (word,) for name, word in _si9b_tables()["o0"].items()
}
_O1: Final = _O0 | {"ws": ("EXPORTED",), "fresh": ("PRECREATED_UNSAFE",), "xfer": ("TRANSFER",)}
_O3: Final = _O1 | {"wsx-pos": ("EXPORTED",)}
_O4: Final = _O3 | {"sb": ("SBGK_READY",)}
_O5: Final = _O4 | {"sb": ("INIT_BOUND",)}
_O6: Final = _O5 | {
    "sb": ("BOUND_SERVED",),
    "link-sbox": ("EMPTY", "SOCKET_LEFT"),
    "link-attest": ("EMPTY", "SOCKET_LEFT"),
}
# Label, native case, transition from the previous label, the allowed words after it.
ROUTE_B_STEPS: Final[tuple[tuple[str, str, str, dict[str, tuple[str, ...]]], ...]] = (
    ("O0", "si9b-prepare", "", _O0),
    ("O1", "si9b-observe", "O0->O1", _O1),
    ("O2", "si9b-observe", "O1->O2", _O1),
    ("O3", "si9b-observe", "O2->O3", _O3),
    ("O4", "si9b-observe", "O3->O4", _O4),
    ("O5", "si9b-observe", "O4->O5", _O5),
    ("O6", "si9b-observe", "O5->O6", _O6),
)
# RETIRE and U9 exist only after Root's disposition of the step-26 verdict (Q15): the separate
# retire check judges them, never the pre-retire verdict. Label, native case, transition.
ROUTE_B_RETIRE: Final = ("RETIRE", "si9b-retire", "O6->RETIRE")
# Every entry not under a named rule must be ID9-equal to the previous observe (continuity_rules).
# ID5_NEW: the named directory ID5-equal, its existing children ID9, new children allowed.
# FRESH: (dev, ino, uid, gid) equal, mode as measured, new children allowed.
# ID5_FREE: ID5 equal, children free. ID5_MTIME: ID5 equal, mtime CHANGED, children free.
_SI9B_TRANSITIONS: Final[dict[str, dict[str, str]]] = {
    "O0->O1": {"si9b/ws-si": "ID5_NEW", "si9b/ws-out": "ID5_NEW", "si9b/fresh": "ID5_NEW"},
    "O1->O2": {},
    "O2->O3": {"si9b/wsx-pos-si": "ID5_NEW", "si9b/wsx-pos-out": "ID5_NEW"},
    "O3->O4": {"si9b/sb": "ID5_NEW"},
    "O4->O5": {"si9b/sb": "ID5_NEW", "si9b/sb/trust": "ID5_NEW"},
    "O5->O6": {
        "si9b/sb/state": "ID5_FREE",
        "si9b/link-sbox": "ID5_MTIME",
        "si9b/link-attest": "ID5_MTIME",
    },
    # U9 removes only RouterOS config, the RouterOS tar copy and the run directory (no data side).
    "O6->RETIRE": {},
}
_SI9B_Q3_SLOTS: Final = {
    "Q3-U1": ("O0", "O1", "O0->O1"),
    "Q3-U2": ("O0", "O1", "O0->O1"),
    "Q3-U3": ("O0", "O1", "O0->O1"),
    "Q3-U4": ("O1", "O2", "O1->O2"),
    "Q3-U5": ("O2", "O3", "O2->O3"),
    "Q3-U6": ("O3", "O4", "O3->O4"),
    "Q3-U7": ("O4", "O5", "O4->O5"),
    "Q3-U8": ("O5", "O6", "O5->O6"),
    "Q3-U9": ("O6", "RETIRE", "O6->RETIRE"),
}
_SI9B_OUTCOMES: Final = {
    "si9b-prepare": "PREPARED",
    "si9b-observe": "OBSERVED",
    "si9b-retire": "RETIRED",
}
_TOOL: Final = ("tool", "ro")
# Per probed list: in-container destination -> (layout source, rw/ro); plus the tool mount.
_SI9B_MOUNT_LISTS: Final[dict[str, dict[str, tuple[str, str]]]] = {
    "si9b-ws": {"/data/si": ("ws-si", "rw"), "/data/si-out": ("ws-out", "rw")},
    "si9b-ws3": {"/data/si": ("ws-si2", "rw"), "/data/si-out": ("ws-out", "rw")},
    "si9b-wsxpos": {"/data/si": ("wsx-pos-si", "rw"), "/data/si-out": ("wsx-pos-out", "rw")},
    "si9b-v2a": {"/data/si": ("wsx-si", "rw")},
    "si9b-v2b": {"/data/si": ("wsx-si", "rw"), "/data/si-out": ("wsx-si/nest", "rw")},
    "si9b-v2c": {"/data/si": ("wsx-si", "rw"), "/data/si-out": ("wsx-out", "ro")},
    "si9b-v2d": {
        "/data/si": ("wsx-si", "rw"),
        "/data/si-out": ("wsx-out", "rw"),
        "/data/sb": ("wsx-sb", "rw"),
    },
    "si9b-fresh": {"/data/si": ("fresh/si", "rw"), "/data/si-out": ("fresh/out", "rw")},
    "si9b-sbun": {
        "/data/si-out": ("ws-out", "ro"),
        "/mnt/oldvault": ("oldvault", "ro"),
        "/run/trader-sbox": ("link-sbox", "rw"),
        "/run/trader-attest": ("link-attest", "rw"),
    },
    "si9b-sbrw": {
        "/data/sb": ("sb", "rw"),
        "/data/si-out": ("ws-out", "rw"),
        "/mnt/oldvault": ("oldvault", "ro"),
        "/run/trader-sbox": ("link-sbox", "rw"),
        "/run/trader-attest": ("link-attest", "rw"),
    },
    "si9b-sb": {
        "/data/sb": ("sb", "rw"),
        "/data/si-out": ("ws-out", "ro"),
        "/mnt/oldvault": ("oldvault", "ro"),
        "/run/trader-sbox": ("link-sbox", "rw"),
        "/run/trader-attest": ("link-attest", "rw"),
    },
}
# (workshop, sbox) answers of the two IMAGE mount observations each list must give.
_SI9B_VERDICTS: Final[dict[str, tuple[bool, bool]]] = {
    "si9b-ws": (True, False),
    "si9b-ws3": (True, False),
    "si9b-wsxpos": (True, False),
    "si9b-v2a": (False, False),
    "si9b-v2b": (False, False),
    "si9b-v2c": (False, False),
    "si9b-v2d": (False, True),
    "si9b-fresh": (True, False),
    "si9b-sbun": (False, False),
    "si9b-sbrw": (False, True),
    "si9b-sb": (False, True),
}
_SI9B_ROLE: Final = re.compile(
    r"\b(?:WORKSHOP|SBOX|SELFTEST|CONSENT)_[A-Z0-9_]+|IMAGE operation refused"
)
# Per user act: the closed role words of each marker window (log lines after one SI9B-MARK up to
# the next) and the ordered shell lines it must print (printed words and exit codes only).
_SI9B_ACTS: Final[dict[str, dict[str, Any]]] = {
    "U3": {"windows": {"U3 ws-first": ["WORKSHOP_BENCH_EXPORTED"]}, "shell": []},
    "U4": {
        "windows": {
            "U4 ws-restart": ["WORKSHOP_BENCH_EXPORTED"],
            "U4 ws3": ["WORKSHOP_BENCH_FROZEN_KEY_MISSING"],
        },
        "shell": [],
    },
    "U5": {
        "windows": {
            "U5 wsx-baseline": ["WORKSHOP_BENCH_EXPORTED"],
            "U5 wsx-placeholder": ["WORKSHOP_VAULT_KEY_REFUSED"],
            "U5 v2a": ["WORKSHOP_UNRESTORED_MOUNT"],
            "U5 v2b": ["WORKSHOP_UNRESTORED_MOUNT"],
            "U5 v2c": ["WORKSHOP_UNRESTORED_MOUNT"],
            "U5 v2d": ["WORKSHOP_UNRESTORED_MOUNT"],
            "U5 fresh": ["WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED"],
            "U5 sbun": ["SBOX_UNRESTORED_MOUNT"],
        },
        "shell": [],
    },
    "U6": {
        "windows": {"U6 sbrw": []},
        "shell": [
            "SI9B-READY UNRESTORED [0-9]+",
            "SI9B-EXIT ready 0",
            "SBOX_INIT_PINS_HELD_BENCH_TRANSPORT_REFUSED",
            "IMAGE operation refused",
            "SI9B-EXIT init 78",
        ],
    },
    "U7": {
        "windows": {"U7 sb": []},
        "shell": [
            "SI9B-READY UNRESTORED [0-9]+",
            "SI9B-EXIT ready 0",
            "{IMPORT}",
            "SI9B-EXIT import 0",
            "BOUND",
            "SI9B-EXIT init 0",
            "FINALIZED",
            "SI9B-EXIT init2 78",
        ],
    },
    "U8": {
        "windows": {"U8 restart": []},
        "shell": ["SI9B-READY {W_BOUND} [0-9]+", "SI9B-EXIT ready 0"],
    },
}
_SI9B_PUBLIC_TEXTS: Final = ("PUBLIC-SI9-ROUTE-B-NOT-A-KEY",)
# Every input of the step-26 verdict besides O0-O6 (Q6: a missing one is UNQUALIFIED, never a pass).
_SI9B_PRE_RETIRE_ACTS: Final = ("U0", "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8")
_SI9B_FILES: Final = ("record", "census", "kit")
# Shell census (census.sh) per act: (uid 0 required, SI9B-NS pair checked here). R4: the init and
# import paths (U6, U7) run as uid 0; U7's pair is correlated by ROOT-INIT-E2E (_si9b_namespace).
_SI9B_SHELL_ACTS: Final[dict[str, tuple[bool, bool]]] = {
    "U3": (False, False),
    "U6": (True, True),
    "U7": (True, False),
    "U8": (False, True),
}
_SI9B_UID0: Final = re.compile(r"uid=0\(root\) gid=0\(root\)(?: groups=\S+)?")
_SI9B_HEX64: Final = re.compile(r"[0-9a-f]{64}")
_SI9B_RECORD_FORMAT: Final = "root.si9-route-b-current-c4-image-build.v1"
_SI9B_CENSUS_FORMAT: Final = "claude.si9-route-b-image-static-census.v1"


def _si9b_mount_path(raw: str) -> str:
    """One octal-escaped mountinfo path decoded like supervisor._proc_mount_path."""
    escapes = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}
    pieces = raw.split("\\")
    result = pieces[0]
    for piece in pieces[1:]:
        if piece[:3] not in escapes:
            raise ValueError("mount path malformed")
        result += escapes[piece[:3]] + piece[3:]
    return result


def _si9b_components(path: str) -> tuple[str, ...]:
    """Whole decoded path components, like supervisor._mount_components (never a prefix)."""
    if path == "/":
        return ()
    parts = path.split("/")
    if len(parts) < 2 or parts[0] or any(part in {"", ".", ".."} for part in parts[1:]):
        raise ValueError("mount path refused")
    return tuple(parts[1:])


def _si9b_mount_verdicts(lines: list[str]) -> tuple[bool, bool]:
    """(workshop, sbox) answers of the IMAGE's two mount observations over one mountinfo table.

    The same whole-table rules as supervisor.workshop_mount_observation and
    sbox_mount_observation over decoded text (parity-tested); a read-only statvfs flag is not in
    a table, so only the mount options decide rw here.
    """
    rows = [fields for fields in (line.split() for line in lines) if len(fields) >= 10]
    found: dict[str, list[list[str]]] = {"/data/si": [], "/data/si-out": []}
    roots: list[list[str]] = []
    foreign = False
    sbox = 0
    for fields in rows:
        path = _si9b_mount_path(fields[4])
        sbox += path == "/data/sb"
        if path in found:
            found[path].append(fields)
            continue
        components = _si9b_components(path)
        if not components:
            roots.append(fields)
        elif components[:1] == ("data",):
            foreign = True
    workshop = not foreign and len(roots) == 1 and all(len(rows) == 1 for rows in found.values())
    if workshop:
        si, out = found["/data/si"][0], found["/data/si-out"][0]
        workshop = si[1] == roots[0][0] and out[1] == roots[0][0]
        if workshop and si[2] == out[2]:
            one = _si9b_components(_si9b_mount_path(si[3]))
            two = _si9b_components(_si9b_mount_path(out[3]))
            workshop = two[: len(one)] != one and one[: len(two)] != two
        workshop = workshop and all("rw" in row[5].split(",") for row in (si, out))
    return workshop, sbox == 1


def _si9b_windows(text: str) -> dict[str, list[list[str]]]:
    """The lines after each SI9B-MARK <R8> <tag> up to the next marker, one list per occurrence."""
    windows: dict[str, list[list[str]]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        index = line.find("SI9B-MARK ")
        if index >= 0:
            words = line[index:].split(maxsplit=2)
            current = []
            windows.setdefault(words[2].strip() if len(words) == 3 else "", []).append(current)
        elif current is not None:
            current.append(line)
    return windows


def _si9b_tokens(lines: list[str], token: str) -> list[str]:
    """The rest of each line after its first ``token`` (the RouterOS log prefix varies)."""
    return [line[line.find(token) + len(token) :].rstrip() for line in lines if token in line]


def _si9b_sha_rows(lines: list[str]) -> list[tuple[str, str]]:
    """Sorted (path, sha256) of every SI9B-SHA line; a malformed line stays an unmatched row."""
    rows = [row.split() for row in _si9b_tokens(lines, "SI9B-SHA ")]
    return sorted((w[1], w[0]) if len(w) == 2 else (" ".join(w), "") for w in rows)


def _si9b_ordered(lines: list[str], patterns: list[str]) -> list[str]:
    """The full-line patterns, in order, that no later stripped line matches."""
    position = 0
    absent: list[str] = []
    for pattern in patterns:
        for index in range(position, len(lines)):
            if re.fullmatch(pattern, lines[index].strip()):
                position = index + 1
                break
        else:
            absent.append(pattern)
    return absent


def _si9b_census_paths(tables: dict[str, Any]) -> list[str]:
    """The paths (shell globs) census.sh hashes into its SI9B-SHA lines, from its pinned text."""
    script: str = tables["tools"]["census.sh"]
    for line in script.splitlines():
        if line.startswith("sha256sum "):
            return line.partition("|")[0].split()[1:]
    return []


def _si9b_image(  # noqa: C901, PLR0912 -- One closed record/census binding.
    record_raw: bytes, census_raw: bytes, tables: dict[str, Any]
) -> tuple[list[str], dict[str, Any] | None]:
    """IMAGE_BUILD_RECORD bound by IMAGE_STATIC_CENSUS (Q6, Q9): the exported tar's sha256, size
    and R8, and the in-image sha256 of every path census.sh hashes. The record holds no per-file
    hashes; the census's merged view binds each path to its context file. None when unreadable."""
    try:
        record, census = json.loads(record_raw), json.loads(census_raw)
        export = record["steps"]["7_export"]
        image: dict[str, Any] = {
            "sha256": export["sha256"],
            "bytes": export["bytes"],
            "r8": export["R8"],
        }
        checks = {check["name"]: check for check in census["checks"]}
        green = census["verdict"] == "CENSUS_GREEN" and all(
            check["result"] == "PASS" for check in census["checks"]
        )
        bound = census["inputs"]["record"]["sha256"]
        tar = checks["tar_sha256_size"]["data"]
        baked = checks["baked_paths_merged_view"]["data"]
    except (ValueError, KeyError, TypeError):
        return ["image: build record or static census unreadable"], None
    if not isinstance(baked, dict):
        return ["image: build record or static census unreadable"], None
    findings: list[str] = []
    if record.get("format") != _SI9B_RECORD_FORMAT or census.get("format") != _SI9B_CENSUS_FORMAT:
        findings.append("image: not the route-b build record and static census")
    if not green:
        findings.append("image: the static census is not GREEN")
    if bound != hashlib.sha256(record_raw).hexdigest() or census.get("head") != record.get("head"):
        findings.append("image: the static census does not bind this build record")
    sha = image["sha256"]
    if not (
        isinstance(sha, str)
        and _SI9B_HEX64.fullmatch(sha)
        and type(image["bytes"]) is int
        and image["bytes"] > 0
        and image["r8"] == sha[:8]
    ):
        findings.append("image: the build record's export is malformed")
    if tar != {"bytes": image["bytes"], "sha256": sha}:
        findings.append("image: the static census tar differs from the build record")
    shas: dict[str, str] = {}
    patterns = _si9b_census_paths(tables)
    if not patterns:
        findings.append("image: census.sh hashes no path")
    for pattern in patterns:
        regex = re.escape(pattern).replace(r"\*", "[^/]*")
        hits = sorted(path for path in baked if re.fullmatch(regex, path))
        if not hits:
            findings.append(f"image: no baked path for {pattern}")
        for path in hits:
            row = baked[path]
            value = row.get("image_sha256") if isinstance(row, dict) else None
            if (
                not isinstance(value, str)
                or not _SI9B_HEX64.fullmatch(value)
                or row.get("context_sha256") != value
            ):
                findings.append(f"image: {path} is not bound to its context file")
            else:
                shas[path] = value
    image["shas"] = shas
    image["basis"] = shas.get("/opt/sbox-bootstrap/source.json")
    return findings, image


def _si9b_transfer_findings(
    receipt: dict[str, Any], image: dict[str, Any] | None, kit_raw: bytes, tables: dict[str, Any]
) -> list[str]:
    """Design step 10's laptop check: prepare's native tar sha256/size equal the build record, its
    kit sha256 equal KIT.json, and KIT.json names that same image."""
    findings: list[str] = []
    tar = receipt.get("tar")
    if image is None:
        findings.append("O0: no qualified build record to bind the transported tar")
    elif not isinstance(tar, dict) or [tar.get("sha256"), tar.get("size")] != [
        image["sha256"],
        image["bytes"],
    ]:
        findings.append("O0: transported tar differs from the build record")
    try:
        kit = json.loads(kit_raw)
        files = kit["files"]
    except (ValueError, KeyError, TypeError):
        return [*findings, "KIT.json unreadable"]
    if not isinstance(files, dict):
        return [*findings, "KIT.json unreadable"]
    if sorted(name for name in files if str(name).endswith(".rsc")) != sorted(tables["kit_stage1"]):
        findings.append("KIT.json does not list exactly the kit files")
    if image is not None and [kit.get("image_sha256"), kit.get("image_bytes")] != [
        image["sha256"],
        image["bytes"],
    ]:
        findings.append("KIT.json names another image")
    hashed = receipt.get("kit")
    if (
        not isinstance(hashed, dict)
        or sorted(hashed) != sorted(tables["kit_stage1"])
        or any(hashed[name] != files.get(name) for name in tables["kit_stage1"])
    ):
        findings.append("O0: transported kit differs from KIT.json")
    return findings


def _si9b_marker_findings(act: str, text: str, r8: str | None) -> list[str]:
    """Every SI9B-MARK line of a transcript names the build record's run (R8)."""
    lines = [line for line in text.splitlines() if "SI9B-MARK " in line]
    marks = [line[line.find("SI9B-MARK ") :].split() for line in lines]
    if r8 is None:
        return [f"{act}: no qualified build record for the run markers"]
    if any(len(words) < 3 or words[1] != r8 for words in marks):
        return [f"{act}: a run marker names another image"]
    return []


def _si9b_u2_log_windows(text: str) -> tuple[dict[str, list[list[str]]], list[str]]:
    """Complete per-probe original filtered messages, never a truncated final batch print."""
    lines = text.splitlines()
    windows: dict[str, list[list[str]]] = {}
    findings: list[str] = []
    at = 0
    while at < len(lines):
        begin = re.fullmatch(r"SI9B-LOG-WINDOW-BEGIN ([0-9a-f]{8}) U2 ([a-z0-9-]+)", lines[at])
        if begin is None:
            at += 1
            continue
        run, name = begin.groups()
        start = at + 1
        at = start
        while at < len(lines) and not lines[at].startswith("SI9B-LOG-WINDOW-END "):
            at += 1
        if at == len(lines):
            findings.append(f"{name}: incomplete original log window")
            break
        end = re.fullmatch(
            r"SI9B-LOG-WINDOW-END ([0-9a-f]{8}) U2 ([a-z0-9-]+) lines ([0-9]+)", lines[at]
        )
        payload = lines[start:at]
        key = "U2 " + name
        marks = [
            line[line.find("SI9B-MARK ") :].split(maxsplit=2)
            for line in payload
            if "SI9B-MARK " in line
        ]
        if (
            end is None
            or end.group(1) != run
            or end.group(2) != name
            or int(end.group(3)) != len(payload)
        ):
            findings.append(f"{name}: original log count/run differs")
        elif name not in _SI9B_MOUNT_LISTS or key in windows or marks != [["SI9B-MARK", run, key]]:
            findings.append(f"{name}: unknown/duplicate original log window or marker")
        else:
            windows[key] = _si9b_windows("\n".join(payload)).get(key, [])
        at += 1
    findings += [
        f"{name}: no complete per-probe log window"
        for name in _SI9B_MOUNT_LISTS
        if "U2 " + name not in windows
    ]
    return windows, findings


def _si9b_probe_result_findings(lines: list[str]) -> list[str]:
    """Actual original producer child completion, never an inferred container exit code."""
    begin = [i for i, line in enumerate(lines) if "SI9B-PROBE-BEGIN" in line]
    end = [i for i, line in enumerate(lines) if "SI9B-PROBE-END" in line]
    results = _si9b_tokens(lines, "SI9B-PROBE-RESULT ")
    if len(begin) != 1 or len(end) != 1 or results != ["child 0"]:
        return ["probe: missing, multiple or unsuccessful CHILD_WAIT_RESULT"]
    result_at = next(i for i, line in enumerate(lines) if "SI9B-PROBE-RESULT " in line)
    if not begin[0] < end[0] < result_at:
        return ["probe: CHILD_WAIT_RESULT is not after complete original output"]
    allowed = (
        "SI9B-PROBE-BEGIN",
        "SI9B-PROBE-END",
        "SI9B-ID ",
        "SI9B-UIDMAP ",
        "SI9B-GIDMAP ",
        "SI9B-STATUS ",
        "SI9B-NS ",
        "SI9B-SHA ",
        "SI9B-MI ",
        "SI9B-ST ",
        "SI9B-ST-ERR ",
        "SI9B-HC ",
        "SI9B-HCSHOW ",
    )
    if any(not any(prefix in line for prefix in allowed) for line in lines[begin[0] : result_at]):
        return ["probe: unexpected error/output before CHILD_WAIT_RESULT"]
    return []


def _si9b_table_findings(  # noqa: C901, PLR0912, PLR0915 -- One closed per-list table judge.
    u2: str, o0: dict[str, Any], shas: dict[str, str] | None
) -> list[str]:
    """Step 13: the U2 probe tables of every list against O0, before any role start (B2); the
    SI9B-SHA lines against the build record's in-image sha256 (``None``: no qualified record)."""
    findings: list[str] = []
    census = o0["census"]
    windows, framed_findings = _si9b_u2_log_windows(u2)
    findings += framed_findings
    uid_map = [" ".join(line.split()) for line in o0["uidmap"].splitlines()]
    for name, mounts in _SI9B_MOUNT_LISTS.items():
        found = windows.get("U2 " + name)
        if not found:
            findings.append(f"{name}: no probe window")
            continue
        lines = found[-1]
        findings.extend(f"{name}: {finding}" for finding in _si9b_probe_result_findings(lines))
        if not _si9b_tokens(lines, "SI9B-PROBE-BEGIN") or not _si9b_tokens(lines, "SI9B-PROBE-END"):
            findings.append(f"{name}: incomplete probe")
        table = _si9b_tokens(lines, "SI9B-MI ")
        expected = mounts | {"/mnt/si9b-tool": _TOOL}
        rows = [row.split() for row in table]
        paths = [_si9b_mount_path(fields[4]) for fields in rows]
        # A destination mounted twice refuses before any mapping or lookup: a table keyed by
        # destination keeps only the later row and hides a stacked foreign or wrong-mode mount.
        twice = sorted({point for point in paths if paths.count(point) > 1})
        findings += [f"{name}: {point} is mounted more than once" for point in twice]
        points: dict[str, list[str]] = {} if twice else dict(zip(paths, rows, strict=True))
        roots = [fields for path, fields in points.items() if path == "/"]
        if not twice and len(roots) != 1:
            findings.append(f"{name}: root mount count {len(roots)}")
            continue
        for point, fields in points.items():
            if point in expected:
                source, mode = expected[point]
                if mode not in fields[5].split(",") or fields[1] != roots[0][0]:
                    findings.append(f"{name}: {point} is not {mode} on the root mount")
                if not _si9b_mount_path(fields[3]).endswith("/si9b/" + source):
                    findings.append(f"{name}: {point} does not mount the layout's {source}")
            elif _si9b_components(point)[:1] in {("data",), ("mnt",)} or point.startswith(
                "/run/trader-"
            ):
                findings.append(f"{name}: unexpected mount {point}")
        findings += [f"{name}: {point} not mounted" for point in expected if point not in paths]
        if _si9b_mount_verdicts(table) != _SI9B_VERDICTS[name]:
            findings.append(f"{name}: mount census answers differ")
        stats: dict[str, list[str]] = {}
        for row in _si9b_tokens(lines, "SI9B-ST "):
            parts = row.split(":")
            if len(parts) == 7:
                stats[parts[0]] = parts[1:]
        if stats.get("/data", [""])[:3] != ["41ed", "0", "0"]:
            findings.append(f"{name}: /data is not root 0755")
        for point, (source, _mode) in expected.items():
            seen = stats.get(point)
            if seen is None:
                findings.append(f"{name}: no stat row for {point}")
                continue
            numbers = [int(seen[0], 16), *(int(value) for value in seen[1:5])]
            if source.startswith("fresh/"):
                if stat.S_IMODE(numbers[0]) != 0o777 or not stat.S_ISDIR(numbers[0]):
                    findings.append(f"{name}: {point} is not the measured RouterOS 0777 root")
                continue
            row0 = census.get("si9b/" + source)
            if not isinstance(row0, dict):
                findings.append(f"{name}: {source} not in O0")
                continue
            ident = row0["id"]
            if numbers != [ident[2], ident[3], ident[4], *ident[:2]]:
                findings.append(f"{name}: {point} is not O0's {source}")
        if [" ".join(row.split()) for row in _si9b_tokens(lines, "SI9B-UIDMAP ")] != uid_map:
            findings.append(f"{name}: uid map differs from trader-test (PA-1)")
        if shas is None:
            findings.append(f"{name}: no qualified build record for the SI9B-SHA lines")
        elif _si9b_sha_rows(lines) != sorted(shas.items()):
            findings.append(f"{name}: in-container sha256 differs from the build record")
    return findings


def _si9b_fresh_findings(u2: str, o1: dict[str, Any]) -> list[str]:
    """C-WS-ADV12-6 precondition (design step 15): the probe's /data/si and /data/si-out on
    si9b-fresh are O1's fresh/si and fresh/out by (dev, ino)."""
    found = _si9b_windows(u2).get("U2 si9b-fresh")
    stats: dict[str, list[str]] = {}
    for row in _si9b_tokens(found[-1] if found else [], "SI9B-ST "):
        parts = row.split(":")
        if len(parts) == 7:
            stats[parts[0]] = parts[1:]
    findings: list[str] = []
    for point, source in (("/data/si", "fresh/si"), ("/data/si-out", "fresh/out")):
        seen, row = stats.get(point), o1["census"].get("si9b/" + source)
        try:
            same = (
                seen is not None
                and isinstance(row, dict)
                and [int(value) for value in seen[3:5]] == row["id"][:2]
            )
        except (ValueError, KeyError, TypeError):
            same = False
        if not same:
            findings.append(f"si9b-fresh: {point} is not O1's {source} (dev, ino)")
    return findings


def _si9b_accepted_transition(
    old: dict[str, Any], new: dict[str, Any], transition: str, acceptance: dict[str, Any] | None
) -> tuple[set[str], list[str]]:
    opaque = "si9b-9d92eeda"
    opaque_names = {
        opaque,
        *(opaque + "/" + name for name in ("ws", "wsx", "sbox", "probe", "layers")),
    }
    handled: set[str] = set()
    findings: list[str] = []
    for rel in sorted(set(old) | set(new)):
        if rel in opaque_names:
            handled.add(rel)
            first, second = old.get(rel), new.get(rel)
            absent = transition == "O6->RETIRE" and acceptance is not None and second is None
            if not absent and (
                first is None or second is None or first["id"][:5] != second["id"][:5]
            ):
                findings.append(f"{rel} original opaque directory changed")
        elif (
            acceptance is not None
            and transition == "O0->O1"
            and (rel == "si9b-xfer" or rel.startswith("si9b-xfer/"))
        ):
            handled.add(rel)
            original, current = acceptance["transfer"]["census"].get(rel), new.get(rel)
            if current is None or current["id"] != original:
                findings.append(f"{rel} is not Root's accepted final transfer")
    return handled, findings


def _si9b_transition_findings(  # noqa: C901, PLR0912 -- One closed continuity rule set.
    before: dict[str, Any],
    after: dict[str, Any],
    transition: str,
    acceptance: dict[str, Any] | None = None,
) -> list[str]:
    """continuity_rules: every entry not named as changed is ID9-equal; /data ID5 continuous."""
    rules = _SI9B_TRANSITIONS[transition]
    findings: list[str] = []
    if before["data"][:5] != after["data"][:5]:
        findings.append("/data ID5 changed")
    if before["uidmap"] != after["uidmap"]:
        findings.append("uid map changed")

    def rule(rel: str) -> tuple[str, str]:
        keys = [key for key in rules if rel == key or rel.startswith(key + "/")]
        key = max(keys, key=len) if keys else ""
        return key, rules.get(key, "")

    old, new = before["census"], after["census"]
    handled, accepted_findings = _si9b_accepted_transition(old, new, transition, acceptance)
    findings += accepted_findings
    for rel in sorted(set(old) | set(new)):
        if rel in handled:
            continue
        key, kind = rule(rel)
        child = bool(key) and rel != key
        if rel not in new:
            if not (child and kind in {"ID5_FREE", "ID5_MTIME"}):
                findings.append(f"{rel} vanished")
            continue
        if rel not in old:
            if not child:
                findings.append(f"{rel} appeared")
            continue
        first, second = old[rel], new[rel]
        if first is None or second is None:
            if first != second:
                findings.append(f"{rel} presence changed")
            continue
        one, two = first["id"], second["id"]
        if not key or (child and kind in {"ID5_NEW", "FRESH"}):
            if one != two or first.get("sha256") != second.get("sha256"):
                findings.append(f"{rel} changed")
        elif child:
            continue  # free children of ID5_FREE / ID5_MTIME
        elif kind == "FRESH":
            if [one[0], one[1], one[3], one[4]] != [two[0], two[1], two[3], two[4]]:
                findings.append(f"{rel} is not the same fresh directory")
        elif one[:5] != two[:5]:
            findings.append(f"{rel} ID5 changed")
        elif kind == "ID5_MTIME" and one[7] == two[7]:
            findings.append(f"{rel} mtime unchanged (no socket was bound)")
    return findings


def _si9b_record_findings(
    label: str,
    observation: dict[str, Any],
    tables: dict[str, Any],
    acceptance: dict[str, Any] | None = None,
) -> list[str]:
    """Every observation joins prepare's creation record (the native retire join); O0, gathered
    right after the record was written, equals it on /data and every recorded name (ID9)."""
    foreign = _si9b_owned(tables, observation, acceptance)
    if foreign or label != "O0":
        return [f"{label}: {rel} is not prepare's recorded ownership" for rel in foreign]
    census = observation["census"]
    record = json.loads(census[tables["layout"] + "/" + tables["owned"]]["text"])
    changed = [rel for rel, ident in sorted(record["owned"].items()) if census[rel]["id"] != ident]
    changed += [tables["data"]] if observation["data"] != record["data"] else []
    return [f"O0: {rel} differs from prepare's creation record" for rel in changed]


def _si9b_u6_stderr_findings(text: str) -> list[str]:
    """Original init stderr is framed separately from stdout, commands and RouterOS logs."""
    lines = text.splitlines()
    markers = (
        "SI9B-U6-STDOUT-BEGIN",
        "SI9B-U6-STDOUT-END",
        "SI9B-U6-STDERR-BEGIN",
        "SI9B-U6-STDERR-END",
    )
    if any(lines.count(marker) != 1 for marker in markers):
        return ["U6: exactly one stdout/stderr frame required"]
    positions = [lines.index(marker) for marker in markers]
    if positions != sorted(positions):
        return ["U6: stdout/stderr frames out of order"]
    out_start, out_end, err_start, err_end = positions
    if lines[out_start + 1 : out_end] or lines[err_start + 1 : err_end] != [
        "SBOX_INIT_PINS_HELD_BENCH_TRANSPORT_REFUSED",
        "IMAGE operation refused",
    ]:
        return ["U6: original init stdout/stderr differs"]
    if lines.count("SI9B-EXIT init 78") != 1 or lines.index("SI9B-EXIT init 78") <= err_end:
        return ["U6: original init status is not after stderr"]
    return []


def _si9b_act_findings(act: str, text: str, tables: dict[str, Any]) -> list[str]:
    """One user act: the closed role words of its marker windows and its ordered shell lines."""
    findings: list[str] = []
    spec = _SI9B_ACTS[act]
    findings.extend(_si9b_u6_stderr_findings(text) if act == "U6" else [])
    windows = _si9b_windows(text)
    for tag, expected in spec["windows"].items():
        if tag not in windows:
            findings.append(f"{act}: no window {tag}")
        for lines in windows.get(tag, []):
            words = sorted(m.group(0) for line in lines for m in _SI9B_ROLE.finditer(line))
            if words != sorted(expected):
                findings.append(f"{act} {tag}: role words {words}, expected {sorted(expected)}")
    secrets = (*_SI9B_PUBLIC_TEXTS, _si9b_kat_text())
    logged = "\n".join(line for found in windows.values() for lines in found for line in lines)
    if any(secret in logged for secret in secrets):
        findings.append(f"{act}: a public placeholder or KAT text appears in a log line")
    position = 0
    shell = [line.strip() for line in text.splitlines()]
    for pattern in spec["shell"]:
        wanted = pattern.replace("{W_BOUND}", tables["w_bound"])
        wanted = wanted.replace("{IMPORT}", re.escape(tables["import_line"]))
        for index in range(position, len(shell)):
            if re.fullmatch(wanted, shell[index]):
                position = index + 1
                break
        else:
            findings.append(f"{act}: shell line {wanted!r} missing or out of order")
    if act == "U7" and "IMAGE operation refused" in shell:
        findings.append("U7: IMAGE operation refused")
    return findings


def _si9b_shell_findings(act: str, text: str, shas: dict[str, str] | None) -> list[str]:
    """The act's one shell census (census.sh) before its first ready line: SI9B-SHA lines equal
    the build record's in-image sha256 (C-WS-ADV12-1, U26); uid 0 for the init and import paths
    (R4); the SI9B-NS pair where it is a precondition (C-WS-ADV12-4, U8)."""
    root, paired = _SI9B_SHELL_ACTS[act]
    lines = [line.strip() for line in text.splitlines()]
    findings: list[str] = []
    ids = [index for index, line in enumerate(lines) if "SI9B-ID " in line]
    ready = [index for index, line in enumerate(lines) if "SI9B-READY" in line]
    if len(ids) != 1 or (ready and ids[0] > ready[0]):
        findings.append(f"{act}: not exactly one shell census before the ready probe")
    if shas is None:
        findings.append(f"{act}: no qualified build record for the SI9B-SHA lines")
    elif _si9b_sha_rows(lines) != sorted(shas.items()):
        findings.append(f"{act}: in-container sha256 differs from the build record")
    if root:
        status = [row.split() for row in _si9b_tokens(lines, "SI9B-STATUS ")]
        uid = [words[1:] for words in status if words[:1] == ["Uid:"]]
        gid = [words[1:] for words in status if words[:1] == ["Gid:"]]
        named = _si9b_tokens(lines, "SI9B-ID ")
        if (
            not named
            or not all(_SI9B_UID0.fullmatch(row) for row in named)
            or uid != [["0"] * 4]
            or gid != [["0"] * 4]
        ):
            findings.append(f"{act}: the init/import shell is not uid 0")
    if paired:
        findings += _si9b_namespace(text, act)[0]
    return findings


def _si9b_kat_text() -> str:
    raw = (ROOT / _si9b_tables()["kat"][0]).read_text(encoding="utf-8")
    return str(json.loads(raw)["tvk1"]["text"])


def _si9b_namespace(text: str, act: str) -> tuple[list[str], str]:
    """The SI9B-NS pair of one shell census: findings, and the namespace when both are equal."""
    pairs = [line.split() for line in _si9b_tokens(text.splitlines(), "SI9B-NS ")]
    pairs = [words for words in pairs if len(words) == 2]
    if not pairs or any(words != pairs[0] or words[0] != words[1] for words in pairs):
        return [f"{act}: shell and PID 1 namespaces differ or are missing"], ""
    return [], pairs[0][0]


def _si9b_init_findings(o5: dict[str, Any], namespace: str, basis: str | None) -> list[str]:
    """ROOT-INIT-E2E O5 records: pins, INIT_* correlation, import daemon stamp and result."""
    census = o5["census"]

    def text(rel: str) -> str:
        value = census.get("si9b/sb/" + rel)
        return value.get("text", "") if isinstance(value, dict) else ""

    def sha(rel: str) -> str:
        value = census.get("si9b/sb/" + rel)
        return value.get("sha256", "") if isinstance(value, dict) else ""

    findings: list[str] = []
    try:
        bench = json.loads(census["si9b/ws-out/bench.identity"]["text"])["key"]
        sbgk = json.loads(text("trust/sbgk.identity"))["key"]
        intent = json.loads(text("releases/INIT_INTENT"))
        result = json.loads(text("releases/INIT_RESULT"))
        legacy = "root-control/import-legacy/"
        current = json.loads(text(legacy + "current.json"))["import_id"]
        names = census["si9b/sb/" + legacy + current]["entries"]
        attempt = next(name for name in names if name.endswith(".attempt.json"))[:-13]
        stamp = json.loads(text(legacy + current + "/intent.json"))
        tried = json.loads(text(legacy + current + "/" + attempt + ".attempt.json"))
        done = json.loads(text(legacy + current + "/" + attempt + ".result.json"))
    except (KeyError, ValueError, TypeError, StopIteration):
        return ["ROOT-INIT-E2E: O5 records unreadable"]
    if text("trust/pins.json") != adv12_pins.pins_bytes(sbgk, bench).decode("ascii"):
        findings.append("pins.json is not the canonical table of the exported keys")
    if intent.get("pins_sha256") != sha("trust/pins.json"):
        findings.append("INIT_INTENT pins hash differs")
    if intent.get("basis_sha256") != sha("releases/INIT_BASIS"):
        findings.append("INIT_INTENT basis hash differs")
    if basis is None or sha("releases/INIT_BASIS") != basis:
        findings.append("INIT_BASIS is not the record's sbox-bootstrap/source.json")
    answer = {"state_id": intent.get("state_id"), "intent_sha256": sha("releases/INIT_INTENT")}
    if (
        result.get("format") != "trader.sbox-init-result.v1"
        or result.get("result") != "BOUND"
        or {name: result.get(name) for name in answer} != answer
    ):
        findings.append("INIT_RESULT does not correlate the held intent")
    findings.extend(
        "import daemon stamp is not the U7 shell namespace"
        for value in (stamp.get("daemon"), tried.get("daemon"))
        if not isinstance(value, dict)
        or type(value.get("pid")) is not int
        or value["pid"] <= 0
        or value.get("namespace") != namespace
    )
    answered = done.get("answer", {})
    if (
        done.get("status") != "COMMITTED"
        or answered.get("entry_count") != 0
        or answered.get("cipher_sha256") != _si9b_tables()["kat_vault_sha256"]
    ):
        findings.append("import result is not COMMITTED over the KAT file")
    return findings


def _si9b_texts(
    evidence: dict[str, Any], acts: tuple[str, ...]
) -> tuple[dict[str, str], list[str], list[str]]:
    """The verbatim archived transcripts (bytes) of ``acts`` decoded strictly as UTF-8: the texts,
    the missing acts (absent or not bytes) and a finding per undecodable one."""
    archived = evidence.get("transcripts", {})
    texts: dict[str, str] = {}
    missing: list[str] = []
    findings: list[str] = []
    for act in acts:
        raw = archived.get(act)
        if not isinstance(raw, bytes):
            missing.append(act)
            continue
        try:
            texts[act] = raw.decode("utf-8")
        except UnicodeDecodeError:
            findings.append(f"{act}: transcript is not UTF-8")
    return texts, missing, findings


def _si9b_bound(evidence: dict[str, Any], names: tuple[str, ...]) -> dict[str, str]:
    """sha256 of every archived input a verdict read (Q6): the raw transcript and file bytes, and
    each report's canonical receipt bytes (the _si9b_emit encoding)."""
    bound: dict[str, str] = {}
    for name in names:
        value = evidence.get("reports", {}).get(name)
        if isinstance(value, dict):
            raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            bound[name] = hashlib.sha256(raw.encode("ascii")).hexdigest()
        value = evidence.get("transcripts", {}).get(name, evidence.get(name))
        if isinstance(value, bytes):
            bound[name] = hashlib.sha256(value).hexdigest()
    return bound


def _si9b_q3_findings(
    evidence: dict[str, Any],
    observations: dict[str, dict[str, Any]],
    acceptance: dict[str, Any] | None,
    tables: dict[str, Any],
) -> list[str]:
    reports = evidence.get("reports", {})
    findings: list[str] = []
    allowed = {name for name, *_ in ROUTE_B_STEPS} | {"RETIRE", *_SI9B_Q3_SLOTS}
    findings += ["Q3: unknown observation slot" for name in reports if name not in allowed]
    for name, (previous, following, transition) in _SI9B_Q3_SLOTS.items():
        if name not in reports:
            continue
        receipt = reports[name]
        if (
            type(receipt) is not dict
            or receipt.get("case") != "si9b-observe"
            or receipt.get("outcome") != "OBSERVED"
        ):
            findings.append(f"{name}: original observation receipt required")
            continue
        captured = receipt.get("observation")
        if (
            type(captured) is not dict
            or type(captured.get("census")) is not dict
            or previous not in observations
        ):
            findings.append(f"{name}: previous original capture missing")
            continue
        if _si9b_classify(tables, captured["census"]) != captured.get("words"):
            findings.append(f"{name}: original classification differs")
        findings += _si9b_record_findings(name, captured, tables, acceptance)
        before = observations[previous]
        if name in {"Q3-U2", "Q3-U3"}:
            if acceptance is None or _si9b_capture_ids(captured) != {
                key: acceptance["transfer"][key] for key in ("data", "uidmap", "census")
            }:
                findings.append(f"{name}: Root accepted pre-U2 capture differs")
        else:
            findings += [
                f"{name}: {item}"
                for item in _si9b_transition_findings(before, captured, "O6->RETIRE", None)
            ]
        if following in observations:
            findings += [
                f"{name}->{following}: {item}"
                for item in _si9b_transition_findings(
                    captured, observations[following], transition, acceptance
                )
            ]
    return findings


def _si9b_judge(  # noqa: C901, PLR0912, PLR0915 -- One closed step-26 verdict.
    evidence: dict[str, Any], tables: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Step 26, the pre-retire verdict for Root's disposition (step 27): printed words, exit codes,
    native observations and the image/kit binding only. Required: O0-O6, U0-U8 (archived bytes),
    the build record, the static census and KIT.json; a missing one is UNQUALIFIED (Q6), any
    finding RED; never READY, never native or phase acceptance. RETIRE and U9 come only after the
    disposition (Q15) and are judged by _si9b_retire_judge, never here."""
    tables = _si9b_tables() if tables is None else tables
    reports = evidence.get("reports", {})
    texts, missing, findings = _si9b_texts(evidence, _SI9B_PRE_RETIRE_ACTS)
    missing += [name for name in _SI9B_FILES if not isinstance(evidence.get(name), bytes)]
    image: dict[str, Any] | None = None
    if "record" not in missing and "census" not in missing:
        problems, image = _si9b_image(evidence["record"], evidence["census"], tables)
        findings += problems
    acceptance = None
    raw_acceptance = evidence.get("acceptance_json")
    if type(raw_acceptance) is not str or not raw_acceptance:
        missing.append("PRE_U2_KIT_ACCEPTANCE")
    else:
        try:
            acceptance = _si9b_acceptance(
                raw_acceptance, "si9b-observe", evidence.get("source_files", {})
            )
        except (AssertionError, ValueError, KeyError, TypeError):
            findings.append("Root accepted pre-U2 binding invalid")
    observations: dict[str, dict[str, Any]] = {}
    previous = ""
    for label, case, transition, words in ROUTE_B_STEPS:
        receipt = reports.get(label)
        if not isinstance(receipt, dict):
            missing.append(label)
            previous = ""
            continue
        if receipt.get("case") != case or receipt.get("outcome") != _SI9B_OUTCOMES[case]:
            findings.append(f"{label}: outcome {receipt.get('outcome')!r}")
            previous = ""
            continue
        observation = receipt.get("observation")
        if not isinstance(observation, dict) or not isinstance(observation.get("census"), dict):
            findings.append(f"{label}: no observation")
            previous = ""
            continue
        observed = _si9b_classify(tables, observation["census"])
        if observed != observation.get("words"):
            findings.append(f"{label}: native words differ from the laptop classification")
        findings += [
            f"{label}: {name} {observed.get(name)}, expected {allowed}"
            for name, allowed in words.items()
            if observed.get(name) not in allowed
        ]
        findings += _si9b_record_findings(label, observation, tables, acceptance)
        if transition and previous:
            changed = _si9b_transition_findings(
                observations[previous], observation, transition, acceptance
            )
            findings += [f"{transition}: {finding}" for finding in changed]
        observations[label] = observation
        previous = label
    if isinstance(reports.get("O0"), dict) and acceptance is not None:
        findings += _si9b_transfer_findings(
            reports["O0"], image, acceptance["stage1_kit_json"].encode("utf-8"), tables
        )
        if acceptance["prepare_sha256"] != _si9b_bound(evidence, ("O0",)).get("O0"):
            findings.append("Root acceptance names another original prepare")
        if acceptance["kit_json"].encode("utf-8") != evidence.get("kit"):
            findings.append("Root acceptance names another final KIT")
        if acceptance["u1_sha256"] != _si9b_bound(evidence, ("U1",)).get("U1"):
            findings.append("Root acceptance names another U1")
    findings += _si9b_q3_findings(evidence, observations, acceptance, tables)
    r8 = None if image is None else str(image["r8"])
    shas = None if image is None else image["shas"]
    for act, text in texts.items():
        if act != "U0":  # U0's read-only prints come before the kit exists
            findings += _si9b_marker_findings(act, text, r8)
    created = [rf"SI9B_CREATED_NOT_STARTED run {re.escape(str(r8))}: .*"]
    if "U1" in texts and _si9b_ordered(texts["U1"].splitlines(), created):
        findings.append(f"U1: no SI9B_CREATED_NOT_STARTED line of run {r8}")
    if "U2" in texts and "O0" in observations:
        findings += _si9b_table_findings(texts["U2"], observations["O0"], shas)
    if "U2" in texts and "O1" in observations:
        findings += _si9b_fresh_findings(texts["U2"], observations["O1"])
    for act in _SI9B_ACTS:
        if act in texts:
            findings += _si9b_act_findings(act, texts[act], tables)
    for act in _SI9B_SHELL_ACTS:
        if act in texts:
            findings += _si9b_shell_findings(act, texts[act], shas)
    if "U7" in texts and "O5" in observations:
        problems, namespace = _si9b_namespace(texts["U7"], "U7")
        basis = None if image is None else image["basis"]
        findings += problems or _si9b_init_findings(observations["O5"], namespace, basis)
    names = (
        *(label for label, *_ in ROUTE_B_STEPS),
        *(name for name in _SI9B_Q3_SLOTS if name in reports and name != "Q3-U9"),
        *_SI9B_PRE_RETIRE_ACTS,
        *_SI9B_FILES,
    )
    verdict = "UNQUALIFIED" if missing else "RED" if findings else "GREEN"
    return {
        "stage": "PRE_RETIRE",
        "verdict": verdict,
        "findings": findings,
        "missing": missing,
        "counts": {
            "reports": len(observations),
            "transcripts": len(texts),
            "findings": len(findings),
        },
        "bound": _si9b_bound(evidence, names),
        "ready_claimed": False,
        "native_acceptance": "ROOT_DISPOSITION_REQUIRED",
    }


def _si9b_retire_acceptance(
    evidence: dict[str, Any],
) -> tuple[dict[str, Any] | None, list[str], list[str]]:
    missing: list[str] = []
    findings: list[str] = []
    acceptance = None
    raw_acceptance = evidence.get("retire_acceptance_json")
    if type(raw_acceptance) is not str or not raw_acceptance:
        missing.append("ROOT_ACCEPTED_O6")
    else:
        try:
            acceptance = _si9b_acceptance(
                raw_acceptance, "si9b-retire", evidence.get("source_files", {})
            )
        except (AssertionError, ValueError, KeyError, TypeError):
            findings.append("Root accepted O6 binding invalid")
    if acceptance is not None:
        cleanup = _si9b_cleanup_binding(acceptance["cleanup_json"], "RETIRE_O6")
        if cleanup["u9_sha256"] != _si9b_bound(evidence, ("U9",)).get("U9"):
            findings.append("Root acceptance names another actual U9")
        if acceptance["o6"]["receipt_sha256"] != _si9b_bound(evidence, ("O6",)).get("O6"):
            findings.append("Root acceptance names another actual O6")
    return acceptance, missing, findings


def _si9b_retire_judge(  # noqa: C901, PLR0912 -- One closed retire check.
    evidence: dict[str, Any], tables: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Steps 29-30, the separate retire check after Root's disposition, U9 and si9b-retire (Q15):
    U9 printed both removal lines of this run in order; the native retire census is classified
    like the laptop does, joined to prepare's creation record before any removal (no foreign
    name, natively and here) and ID9-continuous from O6 (U9 touches no data-side name); the
    layout is absent with nothing retained. A missing U9, RETIRE, O6 or build record is
    UNQUALIFIED."""
    tables = _si9b_tables() if tables is None else tables
    reports = evidence.get("reports", {})
    label, case, transition = ROUTE_B_RETIRE
    texts, missing, findings = _si9b_texts(evidence, ("U9",))
    missing += [name for name in ("O6", label) if not isinstance(reports.get(name), dict)]
    if not isinstance(evidence.get("record"), bytes):
        missing.append("record")
    r8: str | None = None
    if "record" not in missing:
        try:
            r8 = str(json.loads(evidence["record"])["steps"]["7_export"]["R8"])
        except (ValueError, KeyError, TypeError):
            findings.append("record unreadable")
    acceptance, acceptance_missing, acceptance_findings = _si9b_retire_acceptance(evidence)
    missing += acceptance_missing
    findings += acceptance_findings
    retire = reports.get(label)
    if isinstance(retire, dict):
        if (
            retire.get("case") != case
            or retire.get("outcome") != _SI9B_OUTCOMES[case]
            or retire.get("absent") != [True, True, True]
            or retire.get("retained") != []
        ):
            findings.append(f"{label}: layout retained")
        before = retire.get("before")
        o6 = reports.get("O6")
        last = o6.get("observation") if isinstance(o6, dict) else None
        if not isinstance(before, dict) or not isinstance(before.get("census"), dict):
            findings.append(f"{label}: no census before the removal")
        elif _si9b_classify(tables, before["census"]) != before.get("words"):
            findings.append(f"{label}: native words differ from the laptop classification")
        elif isinstance(last, dict) and isinstance(last.get("census"), dict):
            changed = _si9b_transition_findings(last, before, transition, acceptance)
            findings += [f"{transition}: {finding}" for finding in changed]
        elif isinstance(o6, dict):
            findings.append("O6: no observation")
        if (
            acceptance is not None
            and isinstance(before, dict)
            and _si9b_o6_foreign(acceptance, before)
        ):
            findings.append(f"{label}: before-effects identities differ from accepted O6")
        if retire.get("foreign") != []:
            findings.append(f"{label}: foreign names refused before any removal")
        if (
            isinstance(before, dict)
            and isinstance(before.get("census"), dict)
            and isinstance(before.get("data"), list)
            and _si9b_owned(tables, before, acceptance)
        ):
            findings.append(f"{label}: the census before the removal is not prepare's ownership")
    if "U9" in texts:
        findings += _si9b_marker_findings("U9", texts["U9"], r8)
        removed = [
            rf"SI9B_OWN_CONFIG_REMOVED run {re.escape(str(r8))}",
            rf"SI9B_FILES_REMOVED run {re.escape(str(r8))}: .*",
        ]
        if _si9b_ordered(texts["U9"].splitlines(), removed):
            findings.append(f"U9: the removal lines of run {r8} are missing or out of order")
    verdict = "UNQUALIFIED" if missing else "RED" if findings else "GREEN"
    return {
        "stage": "RETIRE",
        "verdict": verdict,
        "findings": findings,
        "missing": missing,
        "counts": {"findings": len(findings)},
        "bound": _si9b_bound(evidence, ("O6", label, "U9", "record")),
        "ready_claimed": False,
        "native_acceptance": "ROOT_DISPOSITION_REQUIRED",
    }


# --- ordinary DATA tests ----------------------------------------------------------------------

# The native names the governed harness executes (kept equal to ROUTE_B_ORACLE_NAMES).
_NATIVE: Final = frozenset(
    {
        "_si9b_tables",
        "_si9b_opaque_census",
        "_si9b_capture_ids",
        "_si9b_accepted_capture",
        "_si9b_acceptance_document",
        "_si9b_accepted_kits",
        "_si9b_cleanup_binding",
        "_si9b_acceptance",
        "_si9b_transfer_foreign",
        "_si9b_pre_u2_foreign",
        "_si9b_o6_foreign",
        "_si9b_stat",
        "_si9b_entries",
        "_si9b_dir",
        "_si9b_public",
        "_si9b_hash",
        "_si9b_gather",
        "_si9b_classify",
        "_si9b_owned",
        "_si9b_remove",
        "_si9b_failure",
        "_si9b_emit",
        "_si9b_prepare",
        "_si9b_retire",
        "_root_si9b_prepare",
        "_root_si9b_observe",
        "_root_si9b_retire",
    }
)
_NAMESPACE: Final = frozenset(
    {"__builtins__", "ROOT", "Path", "os", "stat", "json", "hashlib", "sys", "time", "re"}
)
# Synthetic DATA pins only, never the measured post-init/post-serve sets (step-4 tests own those).
_TEST_TABLES: Final[dict[str, Any]] = {
    **_si9b_tables(),
    "post_init_state": ["sbox.db", "vault.lock", "vault.tv1"],
    "post_serve_state": ["journal", "sbox.db", "vault.lock", "vault.tv1"],
}
_BENCH: Final = "2b" * 32
_BENCH_POS: Final = "3c" * 32
_SBGK: Final = "1a" * 32
_DEV: Final = 66306
# Synthetic DATA identity: measured run prefix/size, deliberately synthetic full tar SHA.
# The real 9d92eeda... tar remains bound only by its actual record/census/KIT.
_R8: Final = "9d92eeda"
_TAR_SHA256: Final = _R8 + "9" * 56
_TAR_BYTES: Final = 168741376
_HEAD: Final = "4" * 40
_NS: Final = "pid:[4026532001]"
_DATA_ID: Final = (_DEV, 2, stat.S_IFDIR | 0o750, 1000, 1000, 9, 4096, 7, 7)


def _tree() -> ast.Module:
    return ast.parse(Path(__file__).read_text(encoding="utf-8"))


def _source_literal(path: str, name: str) -> object:
    """One module-level literal of a producer source, read statically (never imported)."""
    for node in ast.parse((ROOT / path).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == name and node.value:
            return ast.literal_eval(node.value)
        if isinstance(node, ast.Assign) and [ast.unparse(item) for item in node.targets] == [name]:
            return ast.literal_eval(node.value)
    raise AssertionError(name)


def _source_strings(path: str) -> set[str]:
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and type(node.value) is str
    }


def _identity(peer: str, key: str) -> str:
    return adv12_keyowner.encode_identity(adv12_keyowner.owner(peer), key).decode("ascii")


def _ino(rel: str) -> int:
    return int(hashlib.sha256(rel.encode("ascii")).hexdigest()[:8], 16)


class _Census:
    """A producer-shaped synthetic census: stable inodes, mtime = the stage that last changed it."""

    def __init__(self) -> None:
        self.rows: dict[str, Any] = {}

    def put(
        self,
        rel: str,
        kind: int,
        custody: list[int],
        since: int,
        *,
        entries: list[str] | None = None,
        size: int = 0,
        **extra: object,
    ) -> None:
        ino = _ino(rel)
        mode = kind | custody[2]
        stamp = 1_700_000_000_000_000_000 + since
        row: dict[str, Any] = {
            "id": [_DEV, ino, mode, custody[0], custody[1], 1, size, stamp, stamp]
        }
        if entries is not None:
            row["entries"] = sorted(entries)
        row.update(extra)
        self.rows[rel] = row

    def folder(self, rel: str, custody: list[int], since: int, entries: list[str]) -> None:
        self.put(rel, stat.S_IFDIR, custody, since, entries=entries, size=4096)

    def text(self, rel: str, custody: list[int], since: int, body: str) -> None:
        raw = body.encode("ascii")
        self.put(
            rel,
            stat.S_IFREG,
            custody,
            since,
            size=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
            text=body,
        )


def _init_texts(bench: str) -> dict[str, str]:
    """Producer-shaped public INIT and import records (synthetic DATA, canonical forms)."""

    def canonical(value: object) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"

    pins = adv12_pins.pins_bytes(_SBGK, bench).decode("ascii")
    basis = canonical(
        {
            "files": {},
            "format": "trader.sbox-bootstrap-source.v1",
            "source_bytes": 0,
            "source_files": 0,
        }
    )
    intent = canonical(
        {
            "basis_sha256": hashlib.sha256(basis.encode()).hexdigest(),
            "format": "trader.sbox-init-intent.v1",
            "pins_sha256": hashlib.sha256(pins.encode()).hexdigest(),
            "state_id": "5" * 32,
        }
    )
    result = canonical(
        {
            "format": "trader.sbox-init-result.v1",
            "intent_sha256": hashlib.sha256(intent.encode()).hexdigest(),
            "pins_sha256": hashlib.sha256(pins.encode()).hexdigest(),
            "result": "BOUND",
            "sbox_db_genesis_sha256": "6" * 64,
            "state_id": "5" * 32,
            "vault_generation": 8,
        }
    )
    daemon = {
        "boot_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12,
        "namespace": "pid:[4026532001]",
        "pid": 41,
        "start_ticks": 9,
    }
    answer = {
        "cipher_sha256": _si9b_tables()["kat_vault_sha256"],
        "entry_count": 0,
        "status": "IMPORTED",
    }
    return {
        "pins": pins,
        "basis": basis,
        "intent": intent,
        "result": result,
        "current": canonical(
            {"format": "trader.sbox.vault-import-current.v1", "import_id": "a" * 32}
        ),
        "stamp": canonical({"daemon": daemon, "format": "trader.sbox.vault-import-intent.v1"}),
        "attempt": canonical({"daemon": daemon, "format": "trader.sbox.vault-import-attempt.v1"}),
        "done": canonical({"answer": answer, "status": "COMMITTED"}),
    }


def _synthetic(stage: int, *, socket_left: bool = False) -> dict[str, Any]:
    """A producer-shaped observation of O<stage> with prepare's creation record over the O0
    identities, as si9b-prepare writes it (DATA, never a native or RouterOS fact)."""
    tables = _TEST_TABLES
    census = _synthetic_census(stage, socket_left=socket_left)
    zero = census if stage == 0 else _synthetic_census(0)
    box = tables["xfer"]
    names = ["si9b", *("si9b/" + rel for rel, *_ in tables["rows"]), box, box + "/kit"]
    names += [box + "/" + tables["tar"], *(box + "/kit/" + name for name in tables["kit_stage1"])]
    names += [tables["opaque_root"] + ("/" + rel if rel else "") for rel in tables["opaque_rows"]]
    owned = "si9b/" + tables["owned"]
    record = {
        "data": list(_DATA_ID),
        "format": tables["owned_format"],
        "owned": {rel: zero.rows[rel]["id"] for rel in names},
        "self": [_DEV, _ino(owned)],
    }
    body = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    census.text(owned, tables["custody"]["record"], 0, body)
    census.rows["si9b"]["entries"] = sorted([*census.rows["si9b"]["entries"], tables["owned"]])
    return {
        "data": list(_DATA_ID),
        "uid": [0, 0, 0],
        "uidmap": "         0      32768 1878523903\n",
        "mem_available_kb": 9_000_000,
        "census": census.rows,
        "words": _si9b_classify(tables, census.rows),
    }


def _synthetic_census(stage: int, *, socket_left: bool = False) -> _Census:  # noqa: C901, PLR0912, PLR0915 -- One synthetic route.
    """The producer-shaped names of O<stage> without the creation record (DATA)."""
    tables = _TEST_TABLES
    rows = tables["custody"]
    census = _Census()
    top = sorted(rel for rel, *_ in tables["rows"] if "/" not in rel)
    census.folder("si9b", rows["base"], 0, top)
    for rel, kind, uid, gid, mode in tables["rows"]:
        name = "si9b/" + rel
        children = [r.rpartition("/")[2] for r, *_ in tables["rows"] if r.rpartition("/")[0] == rel]
        if kind == "dir":
            census.folder(name, [uid, gid, mode], 0, children)
        elif kind == "tool":
            body = tables["tools"][rel.rpartition("/")[2]]
            census.put(
                name,
                stat.S_IFREG,
                [uid, gid, mode],
                0,
                size=len(body),
                sha256=hashlib.sha256(body.encode()).hexdigest(),
            )
        elif kind == "kat":
            census.put(
                name, stat.S_IFREG, [uid, gid, mode], 0, size=126, sha256=tables["kat_vault_sha256"]
            )
        else:
            census.put(name, stat.S_IFREG, [uid, gid, mode], 0)
    for si, out, key, since in (
        ("ws-si", "ws-out", _BENCH, 1),
        ("wsx-pos-si", "wsx-pos-out", _BENCH_POS, 3),
    ):
        if stage < since:
            continue
        base, export = "si9b/" + si, "si9b/" + out
        census.folder(base, rows["base"], since, ["keys"])
        census.folder(base + "/keys", rows["bench_keys"], since, ["bench", "bench.identity"])
        census.folder(base + "/keys/bench", rows["bench_dir"], since, ["bench.key"])
        census.put(base + "/keys/bench/bench.key", stat.S_IFREG, rows["bench_key"], since, size=32)
        census.text(
            base + "/keys/bench.identity", rows["bench_identity"], since, _identity("bench", key)
        )
        census.folder(export, rows["base"], since, ["bench.identity"])
        census.text(export + "/bench.identity", rows["export"], since, _identity("bench", key))
    if stage >= 1:
        census.folder("si9b/fresh", [0, 0, 0o755], 0, ["out", "si"])
        census.folder("si9b/fresh/out", [0, 0, 0o777], 0, [])
        census.folder("si9b/fresh/si", [0, 0, 0o777], 0, [])
    sb = "si9b/sb"
    texts = _init_texts(_BENCH)
    if stage >= 4:
        trust = ["sbgk.identity"] if stage == 4 else ["pins.json", "sbgk.identity"]
        names = (
            ["keys", "trust"]
            if stage == 4
            else ["keys", "releases", "root-control", "state", "trust"]
        )
        census.folder(sb, rows["base"], 4 if stage == 4 else 5, names)
        census.folder(sb + "/keys", rows["sbgk_keys"], 4, ["sbgk"])
        census.folder(sb + "/keys/sbgk", rows["sbgk_dir"], 4, ["sbgk.key"])
        census.put(sb + "/keys/sbgk/sbgk.key", stat.S_IFREG, rows["sbgk_key"], 4, size=32)
        census.folder(sb + "/trust", rows["trust"], 4 if stage == 4 else 5, trust)
        census.text(sb + "/trust/sbgk.identity", rows["record"], 4, _identity("sbgk", _SBGK))
    if stage >= 5:
        census.text(sb + "/trust/pins.json", rows["record"], 5, texts["pins"])
        census.folder(
            sb + "/releases",
            rows["control"],
            5,
            [".init.lock", "INIT_BASIS", "INIT_INTENT", "INIT_RESULT"],
        )
        census.put(sb + "/releases/.init.lock", stat.S_IFREG, rows["lock"], 5)
        basis = texts["basis"].encode()
        census.put(
            sb + "/releases/INIT_BASIS",
            stat.S_IFREG,
            rows["record"],
            5,
            size=len(basis),
            sha256=hashlib.sha256(basis).hexdigest(),
        )
        census.text(sb + "/releases/INIT_INTENT", rows["record"], 5, texts["intent"])
        census.text(sb + "/releases/INIT_RESULT", rows["record"], 5, texts["result"])
        legacy = sb + "/root-control/import-legacy"
        operation = legacy + "/" + "a" * 32
        census.folder(sb + "/root-control", rows["control"], 5, ["import-legacy"])
        census.folder(legacy, rows["control"], 5, ["control.lock", "current.json", "a" * 32])
        census.put(legacy + "/control.lock", stat.S_IFREG, rows["lock"], 5)
        census.text(legacy + "/current.json", rows["record"], 5, texts["current"])
        records = ["intent.json", "b" * 32 + ".attempt.json", "b" * 32 + ".result.json"]
        census.folder(operation, rows["control"], 5, records)
        for name, body in zip(
            records, (texts["stamp"], texts["attempt"], texts["done"]), strict=True
        ):
            census.text(operation + "/" + name, rows["record"], 5, body)
        pin = tables["post_init_state"] if stage == 5 else tables["post_serve_state"]
        census.folder(sb + "/state", rows["state"], 5, pin)
        for name in pin:
            if name == "journal":
                census.folder(sb + "/state/journal", rows["state"], 6, ["2026-11-10.jsonl"])
                census.put(sb + "/state/journal/2026-11-10.jsonl", stat.S_IFREG, rows["state"], 6)
            else:
                census.put(sb + "/state/" + name, stat.S_IFREG, rows["state"], stage)
    if stage >= 6:
        for name, socket in sorted(tables["sockets"].items()):
            census.folder("si9b/" + name, rows["link"], 6, [socket] if socket_left else [])
            if socket_left:
                census.put("si9b/" + name + "/" + socket, stat.S_IFSOCK, rows["socket"], 6)
    box = tables["xfer"]
    owner = [*rows["transfer"], 0o755]
    census.folder(box, owner, 0, ["kit", tables["tar"]])
    census.put(
        box + "/" + tables["tar"], stat.S_IFREG, [*rows["transfer"], 0o644], 0, size=168741376
    )
    active = tables["kit_stage1"] if stage == 0 else tables["kit"]
    census.folder(box + "/kit", owner, 0, list(active))
    for name in active:
        census.put(box + "/kit/" + name, stat.S_IFREG, [*rows["transfer"], 0o644], 0, size=900)
    for rel in tables["opaque_rows"]:
        path = tables["opaque_root"] + ("/" + rel if rel else "")
        census.folder(path, [0, 0, 0o755], 0, [])
    return census


def test_native_functions_are_plain_uncollected_pinned_names_without_an_entry() -> None:
    tree = _tree()
    native = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith(("_si9b_", "_root_si9b_"))
    }
    laptop = {"_si9b_mount_path", "_si9b_components", "_si9b_mount_verdicts", "_si9b_windows"}
    laptop |= {"_si9b_tokens", "_si9b_table_findings", "_si9b_transition_findings"}
    laptop |= {"_si9b_act_findings", "_si9b_kat_text", "_si9b_namespace", "_si9b_init_findings"}
    laptop |= {"_si9b_judge", "_si9b_retire_judge", "_si9b_texts", "_si9b_bound"}
    laptop |= {"_si9b_sha_rows", "_si9b_ordered", "_si9b_census_paths", "_si9b_image"}
    laptop |= {"_si9b_transfer_findings", "_si9b_marker_findings", "_si9b_fresh_findings"}
    laptop |= {"_si9b_shell_findings", "_si9b_record_findings"}
    laptop |= {
        "_si9b_accepted_transition",
        "_si9b_probe_result_findings",
        "_si9b_q3_findings",
        "_si9b_retire_acceptance",
        "_si9b_u2_log_windows",
        "_si9b_u6_stderr_findings",
    }
    assert native - laptop == _NATIVE
    nodes = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in _NATIVE
    ]
    assert all(not node.decorator_list for node in nodes)
    assert not any(
        isinstance(node, ast.If) and "__main__" in ast.unparse(node.test) for node in tree.body
    )
    imports = (ast.Import, ast.ImportFrom)
    assert not any(isinstance(item, imports) for node in nodes for item in ast.walk(node))


def test_native_functions_load_only_the_closed_namespace_builtins_and_pinned_names() -> None:
    """Cheap pre-dispatch free-name check of the exact captured code (lessons 23 and 41)."""
    import builtins  # noqa: PLC0415 -- Only the builtin name set of this check.
    import symtable  # noqa: PLC0415

    nodes = [
        node for node in _tree().body if isinstance(node, ast.FunctionDef) and node.name in _NATIVE
    ]
    source = "from __future__ import annotations\n" + ast.unparse(
        ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    )
    loaded: set[str] = set()

    def visit(table: symtable.SymbolTable) -> None:
        for symbol in table.get_symbols():
            if symbol.is_referenced() and symbol.is_global():
                loaded.add(symbol.get_name())
        for child in table.get_children():
            visit(child)

    for child in symtable.symtable(source, "si9b-oracle", "exec").get_children():
        visit(child)
    allowed = _NAMESPACE | set(dir(builtins)) | _NATIVE
    assert loaded <= allowed, sorted(loaded - allowed)
    assert {"ROOT", "os", "stat", "json", "hashlib", "time", "re"} <= loaded


def test_tool_texts_hash_to_their_pins_and_the_kat_rows_follow_the_fixture() -> None:
    tables = _si9b_tables()
    assert {
        name: hashlib.sha256(text.encode("ascii")).hexdigest()
        for name, text in tables["tools"].items()
    } == tables["tool_sha256"]
    raw = (ROOT / tables["kat"][0]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == tables["kat"][1]
    kat = json.loads(raw)
    assert kat["classification"] == "PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY_NEVER_OPERATOR_KEYS"
    vault = bytes.fromhex(kat["empty_index_file"]["file_hex"])
    assert hashlib.sha256(vault).hexdigest() == tables["kat_vault_sha256"]
    assert json.loads(kat["empty_index_file"]["index_ascii"])["entries"] == []
    rows = {rel: row for rel, *row in tables["rows"]}
    assert rows["oldvault"] == ["dir", 1001, 1001, 0o700]
    assert rows["oldvault/vault.tv1"] == ["kat", 1001, 1001, 0o600]
    assert rows["oldvault/vault.lock"] == ["empty", 1001, 1001, 0o600]
    assert [rel for rel, *_ in tables["rows"] if rel.startswith("tool/")] == [
        "tool/" + n for n in sorted(tables["tools"])
    ]
    parents = {rel.rpartition("/")[0] for rel, *_ in tables["rows"]} - {""}
    order = [rel for rel, *_ in tables["rows"]]
    assert all(
        order.index(parent) < order.index(rel)
        for rel in order
        for parent in parents
        if rel.startswith(parent + "/")
    )
    for word in tables["o0"].values():
        assert word in {w for words in tables["words"].values() for w in words}


def test_tables_follow_the_producer_words_modes_and_names() -> None:  # noqa: PLR0915 -- One parity table.
    """Literal parity with adv12_keyowner, adv12_pins, safebox_state, sbx and supervisor_image."""
    tables = _si9b_tables()
    rows = tables["custody"]
    owner = adv12_keyowner
    bench, sbgk = owner.owner("bench"), owner.owner("sbgk")
    assert rows["base"] == [0, 0, owner.BASE_MODE]
    assert owner.EXPORT_PARENT_MODE == 0o755
    assert rows["bench_keys"] == [0, 0, bench.keys_mode]
    assert rows["bench_dir"] == [*bench.directory_owner, bench.directory_mode]
    assert rows["bench_key"] == [*bench.key_owner, bench.key_mode, owner.KEY_BYTES]
    assert rows["bench_identity"] == [0, 0, owner.RECORD_MODE]
    assert rows["export"] == [0, 0, owner.EXPORT_MODE] == [0, 0, adv12_pins.EXPORT_MODE]
    assert rows["sbgk_keys"] == [0, 0, sbgk.keys_mode]
    assert rows["sbgk_dir"] == [*sbgk.directory_owner, sbgk.directory_mode]
    assert rows["sbgk_key"] == [*sbgk.key_owner, sbgk.key_mode, owner.KEY_BYTES]
    assert rows["trust"] == [0, 0, adv12_pins.TRUST_MODE]
    assert rows["record"] == [0, 0, adv12_pins.RECORD_MODE] == [0, 0, owner.RECORD_MODE]
    assert tables["identity_format"] == owner.IDENTITY_FORMAT
    assert (bench.identity_parent, bench.identity_name, sbgk.identity_parent) == (
        ("keys",),
        "bench.identity",
        ("trust",),
    )
    assert len(_identity("bench", _BENCH)) == 154
    assert len(_identity("sbgk", _SBGK)) == 149
    state = "deploy/router/safebox_state.py"
    assert rows["control"] == [0, 0, _source_literal(state, "MODE_DIRECTORY")]
    assert rows["lock"] == [0, 0, _source_literal(state, "MODE_FILE"), 0]
    assert rows["record"][2] == _source_literal(state, "MODE_RECORD")
    assert rows["state"] == [_source_literal(state, "SBOX_UID")] * 2 + [0o700]
    assert rows["legacy_dir"][:2] == [_source_literal(state, "LEGACY_UID")] * 2
    assert rows["legacy_file"][2] == _source_literal(state, "MODE_FILE")
    assert _source_literal(state, "INIT_LOCK") == ".init.lock" in tables["private"]
    assert [
        _source_literal(state, name) for name in ("INIT_BASIS", "INIT_INTENT", "INIT_RESULT")
    ] == ["INIT_BASIS", "INIT_INTENT", "INIT_RESULT"]
    assert _source_literal(state, "INIT_FINALIZED_WORD") == "FINALIZED"
    assert _source_literal(state, "INIT_FINALIZED_EXIT") == 78
    assert _source_literal("src/trader_safebox/sbx.py", "GATE_MODE") == rows["socket"][2]
    assert _source_literal("src/trader_safebox/sbx.py", "ATTEST_MODE") == rows["socket"][2]
    run = next(
        node
        for node in ast.walk(ast.parse((ROOT / state).read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef) and node.name == "run"
    )
    printed = "sys.stdout.write('entries: ' + str(answer['entry_count']) + '\\n')"
    assert printed in [ast.unparse(node) for node in ast.walk(run) if isinstance(node, ast.Expr)]
    assert tables["import_line"] == "entries: 0"
    image = _source_strings("deploy/router/supervisor_image.py")
    for word in (
        "WORKSHOP_VAULT_KEY_REFUSED\n",
        "WORKSHOP_UNRESTORED_MOUNT\n",
        "WORKSHOP_BENCH_EXPORTED\n",
        "SBOX_UNRESTORED_MOUNT\n",
        "IMAGE operation refused\n",
        "WORKSHOP_BENCH_",
        "SBOX_SBGK_",
        "SBOX_INIT_PINS_",
        "SBOX_INIT_METADATA_REFUSED\n",
    ):
        assert word in image, word
    words = {w for act in _SI9B_ACTS.values() for found in act["windows"].values() for w in found}
    assert "WORKSHOP_BENCH_" + owner.HELD_EXPORT_TRANSPORT in words
    assert "WORKSHOP_BENCH_" + owner.FROZEN_KEY_MISSING in words
    assert "SBOX_INIT_PINS_" + adv12_pins.HELD_BENCH_TRANSPORT in _SI9B_ACTS["U6"]["shell"]
    assert tables["w_bound"] in sbox_health.WORDS
    assert tables["w_bound"] != "READY"
    peers = tomllib.loads((ROOT / "src/trader_safebox/data/peers.toml").read_text(encoding="utf-8"))
    assert {
        Path(peers["sockets"][name]["path"]).name for name in ("sbox.sock", "attest.sock")
    } == set(tables["sockets"].values())
    assert {
        peers["sockets"][name]["path"].rsplit("/", 1)[0] for name in ("sbox.sock", "attest.sock")
    } == {"/run/trader-sbox", "/run/trader-attest"}
    day = next(
        node
        for node in ast.parse(
            (ROOT / "src/trader_safebox/gate/journal.py").read_text(encoding="utf-8")
        ).body
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == "DAY_FILE"
    )
    assert isinstance(day.value, ast.Call)
    assert ast.literal_eval(day.value.args[0]) == tables["state_dirs"]["journal"]


@pytest.mark.parametrize("stage", range(7))
def test_classifier_names_each_producer_shaped_stage_with_its_route_word(stage: int) -> None:
    observation = _synthetic(stage)
    expected = {name: allowed[0] for name, allowed in ROUTE_B_STEPS[stage][3].items()}
    assert observation["words"] == expected


def test_classifier_names_a_left_socket_and_refuses_unmeasured_init_pins() -> None:
    left = _synthetic(6, socket_left=True)
    assert (left["words"]["link-sbox"], left["words"]["link-attest"]) == ("SOCKET_LEFT",) * 2
    for stage in (5, 6):  # the real tables: UNMEASURED pins refuse every state that needs them
        assert _si9b_classify(_si9b_tables(), _synthetic(stage)["census"])["sb"] == "UNCLASSIFIED"
    same = _TEST_TABLES | {"post_serve_state": _TEST_TABLES["post_init_state"]}
    assert _si9b_classify(same, _synthetic(5)["census"])["sb"] == "UNCLASSIFIED"  # ambiguous
    # One pin measured, one UNMEASURED: each guard bites alone, never masked by the ambiguity one.
    half = _TEST_TABLES | {"post_serve_state": None}
    assert _si9b_classify(half, _synthetic(5)["census"])["sb"] == "INIT_BOUND"
    assert _si9b_classify(half, _synthetic(6)["census"])["sb"] == "UNCLASSIFIED"
    assert set(_si9b_classify(_TEST_TABLES, {"si9b": None, "si9b-xfer": None}).values()) == {
        "ABSENT"
    }


_DAMAGE: Final[dict[str, tuple[int, str, str, str, object]]] = {
    "export-temporary": (1, "ws", "si9b/ws-out/.bench.identity.new", "add", None),
    "export-two-links": (1, "ws", "si9b/ws-out/bench.identity", "id", (5, 2)),
    "export-differs": (
        1,
        "ws",
        "si9b/ws-out/bench.identity",
        "text",
        _identity("bench", "4d" * 32),
    ),
    "bench-key-mode": (1, "ws", "si9b/ws-si/keys/bench/bench.key", "id", (2, stat.S_IFREG | 0o440)),
    "bench-key-size": (1, "ws", "si9b/ws-si/keys/bench/bench.key", "id", (6, 31)),
    "fresh-extra": (1, "fresh", "si9b/fresh/si/keys", "add", None),
    "fresh-owner": (1, "fresh", "si9b/fresh", "id", (3, 1000)),
    "tool-bytes": (0, "tool", "si9b/tool/probe.sh", "sha256", "0" * 64),
    "wsx-extra": (0, "wsx", "si9b/wsx-sb/sb", "add", None),
    "kat-bytes": (0, "oldvault", "si9b/oldvault/vault.tv1", "sha256", "0" * 64),
    "lock-size": (0, "oldvault", "si9b/oldvault/vault.lock", "id", (6, 1)),
    "sbgk-key-owner": (4, "sb", "si9b/sb/keys/sbgk/sbgk.key", "id", (3, 0)),
    "sbgk-temporary": (4, "sb", "si9b/sb/keys/.sbgk.new", "add", None),
    "pins-unread": (5, "sb", "si9b/sb/trust/pins.json", "text", None),
    "init-lock-missing": (5, "sb", "si9b/sb/releases/.init.lock", "drop", None),
    "second-import": (5, "sb", "si9b/sb/root-control/import-legacy/" + "c" * 32, "add", None),
    "state-extra": (5, "sb", "si9b/sb/state/sbox.db-x", "add", None),
    "state-owner": (5, "sb", "si9b/sb/state/sbox.db", "id", (3, 0)),
    "journal-name": (6, "sb", "si9b/sb/state/journal/notes.txt", "add", None),
    "socket-mode": (6, "link-sbox", "si9b/link-sbox/sbox.sock", "id", (2, stat.S_IFSOCK | 0o600)),
    "xfer-extra": (0, "xfer", "si9b-xfer/kit/README.md", "add", None),
    "tar-links": (0, "xfer", "si9b-xfer/trader-vps-si9b-arm64.tar", "id", (5, 2)),
}


@pytest.mark.parametrize("damage", sorted(_DAMAGE))
def test_classifier_refuses_every_one_property_damage(damage: str) -> None:
    stage, subtree, rel, kind, value = _DAMAGE[damage]
    observation = _synthetic(stage, socket_left=damage == "socket-mode")
    census = json.loads(json.dumps(observation["census"]))
    assert _si9b_classify(_TEST_TABLES, census)[subtree] != "UNCLASSIFIED"
    parent = rel.rpartition("/")[0]
    if kind == "add":
        census[rel] = {"id": [_DEV, 7, stat.S_IFREG | 0o600, 0, 0, 1, 0, 1, 1]}
        if isinstance(census.get(parent), dict) and "entries" in census[parent]:
            census[parent]["entries"] = sorted([*census[parent]["entries"], rel.rpartition("/")[2]])
    elif kind == "drop":
        del census[rel]
        census[parent]["entries"].remove(rel.rpartition("/")[2])
    elif kind == "id":
        assert isinstance(value, tuple)
        census[rel]["id"][value[0]] = value[1]
    elif value is None:
        census[rel].pop(kind)
    else:
        census[rel][kind] = value
    assert _si9b_classify(_TEST_TABLES, census)[subtree] == "UNCLASSIFIED"


@pytest.mark.parametrize(
    "record",
    [
        _identity("bench", _BENCH).replace(_BENCH, "0" * 64),
        _identity("bench", _BENCH).replace(_BENCH, _BENCH.upper()),
        _identity("bench", _BENCH).replace("trader-workshop", "trader-sbox"),
        _identity("bench", _BENCH).replace('"id":"bench"', '"id":"sbgk"'),
        _identity("bench", _BENCH).replace("adv12-identity.v1", "adv12-identity.v2"),
        _identity("bench", _BENCH).replace(":", ": "),
        _identity("bench", _BENCH)[:-1],
        _identity("bench", _BENCH)[:-2] + ',"key":"' + _BENCH + '"}\n',
    ],
)
def test_classifier_refuses_a_noncanonical_identity_record_even_when_both_sides_agree(
    record: str,
) -> None:
    census = json.loads(json.dumps(_synthetic(1)["census"]))
    for rel in ("si9b/ws-si/keys/bench.identity", "si9b/ws-out/bench.identity"):
        census[rel]["text"] = record
    assert _si9b_classify(_TEST_TABLES, census)["ws"] == "UNCLASSIFIED"


def test_route_transitions_accept_the_synthetic_route_and_the_judge_marks_missing_evidence() -> (
    None
):
    observations = [_synthetic(stage) for stage in range(7)]
    complete = _route_evidence()
    accepted = _si9b_acceptance(
        complete["acceptance_json"], "si9b-observe", complete["source_files"]
    )
    for index in range(1, 7):
        transition = ROUTE_B_STEPS[index][2]
        assert (
            _si9b_transition_findings(
                observations[index - 1],
                observations[index],
                transition,
                accepted if index == 1 else None,
            )
            == []
        )
    left = _synthetic(6, socket_left=True)
    assert _si9b_transition_findings(observations[5], left, "O5->O6") == []
    reports: dict[str, Any] = {
        label: {"case": case, "outcome": _SI9B_OUTCOMES[case], "observation": observation}
        for (label, case, _transition, _words), observation in zip(
            ROUTE_B_STEPS, observations, strict=False
        )
    }
    judged = _si9b_judge({"reports": reports, "transcripts": {}}, _TEST_TABLES)
    assert judged["verdict"] == "UNQUALIFIED"
    added = sorted(set(_TEST_TABLES["kit"]) - set(_TEST_TABLES["kit_stage1"]))
    expected = []
    for label in range(1, 7):
        expected += [
            f"O{label}: si9b-xfer/kit/{name} is not prepare's recorded ownership" for name in added
        ]
        if label == 1:
            expected += [f"O0->O1: si9b-xfer/kit/{name} appeared" for name in added]
    assert judged["findings"] == expected
    assert judged["missing"] == [*_ACTS, "record", "census", "kit", "PRE_U2_KIT_ACCEPTANCE"]
    assert judged["ready_claimed"] is False
    del complete["transcripts"]["U2"]
    qualified = _si9b_judge(complete, _TEST_TABLES)
    assert qualified["verdict"] == "UNQUALIFIED"
    assert qualified["missing"] == ["U2"]
    assert qualified["findings"] == []
    complete["reports"]["O3"]["outcome"] = "SI9B_STATE_UNCLASSIFIED"
    assert _si9b_judge(complete, _TEST_TABLES)["findings"] == [
        "O3: outcome 'SI9B_STATE_UNCLASSIFIED'"
    ]


_SHIFT: Final[dict[str, tuple[int, str, int, int]]] = {
    "o0-source-rewritten": (1, "si9b/ws-si2", 7, 99),
    "o0-ws-root-replaced": (1, "si9b/ws-si", 1, 99),
    "o1-fresh-renamed-inode": (1, "si9b/fresh", 1, 99),
    "o2-restart-republished": (2, "si9b/ws-out/bench.identity", 8, 99),
    "o3-fresh-chmod": (3, "si9b/fresh/si", 2, stat.S_IFDIR | 0o755),
    "o3-sb-written-unmounted": (3, "si9b/sb", 7, 99),
    "o4-ws-out-written": (4, "si9b/ws-out", 7, 99),
    "o5-oldvault-touched": (5, "si9b/oldvault/vault.tv1", 7, 99),
    "o5-sbgk-identity-rewritten": (5, "si9b/sb/trust/sbgk.identity", 8, 99),
    "o6-pins-rewritten": (6, "si9b/sb/trust/pins.json", 7, 99),
    "o6-link-replaced": (6, "si9b/link-sbox", 1, 99),
    "o6-xfer-touched": (6, "si9b-xfer/trader-vps-si9b-arm64.tar", 7, 99),
    "o6-layout-root-touched": (6, "si9b", 7, 99),
}


@pytest.mark.parametrize("shift", sorted(_SHIFT))
def test_transition_refuses_each_one_field_change_outside_its_named_rule(shift: str) -> None:
    stage, rel, index, number = _SHIFT[shift]
    before, after = _synthetic(stage - 1), _synthetic(stage)
    transition = ROUTE_B_STEPS[stage][2]
    evidence = _route_evidence()
    accepted = (
        _si9b_acceptance(evidence["acceptance_json"], "si9b-observe", evidence["source_files"])
        if stage == 1
        else None
    )
    assert _si9b_transition_findings(before, after, transition, accepted) == []
    after["census"][rel]["id"][index] = number
    assert _si9b_transition_findings(before, after, transition, accepted)


def test_transition_requires_bound_sockets_data_continuity_and_the_same_uid_map() -> None:
    before, after = _synthetic(5), _synthetic(6)
    after["census"]["si9b/link-attest"]["id"][7] = before["census"]["si9b/link-attest"]["id"][7]
    assert _si9b_transition_findings(before, after, "O5->O6") == [
        "si9b/link-attest mtime unchanged (no socket was bound)"
    ]
    after = _synthetic(6)
    after["data"][1] = 3
    after["uidmap"] = "0 0 4294967295\n"
    assert _si9b_transition_findings(before, after, "O5->O6") == [
        "/data ID5 changed",
        "uid map changed",
    ]


def _mount(
    mount_id: int, parent: int, device: str, root: str, point: str, options: str = "rw"
) -> str:
    return f"{mount_id} {parent} {device} {root} {point} {options},relatime shared:{mount_id} - ext4 /dev/nvme1n1 rw"  # noqa: E501


_ROOTFS: Final = "24 1 0:31 / / rw,relatime - overlay overlay rw"


def _list_table(name: str) -> list[str]:
    """The mountinfo table one probed list gives (synthetic DATA in the RouterOS bind form)."""
    lines = [_ROOTFS, _mount(30, 24, "0:40", "/", "/proc"), _mount(31, 24, "0:41", "/", "/run")]
    for number, (point, (source, mode)) in enumerate(
        sorted((_SI9B_MOUNT_LISTS[name] | {"/mnt/si9b-tool": _TOOL}).items()), start=40
    ):
        lines.append(_mount(number, 24, "259:3", "/test/data/si9b/" + source, point, mode))
    return lines


def _u2(o0: dict[str, Any], shas: dict[str, str]) -> str:
    """A synthetic U2 transcript (RouterOS-like log prefixes) for every list: its census.sh
    SI9B-SHA lines and O1's fresh roots as the probe stats them (DATA only)."""
    out = ["[admin@router] > /import file-name=nvme1/test/data/si9b-xfer/kit/02-probe.rsc"]
    census = o0["census"]
    fresh = _synthetic(1)["census"]
    for name, mounts in _SI9B_MOUNT_LISTS.items():
        out.append(f" 12:00:00 script,info SI9B-MARK {_R8} U2 {name}")
        out += [
            " 12:00:01 container,info SI9B-PROBE-BEGIN",
            " 12:00:01 container,info SI9B-ID uid=0(root) gid=0(root)",
        ]
        out.append(" 12:00:01 container,info SI9B-UIDMAP          0      32768 1878523903")
        out += [
            f" 12:00:01 container,info SI9B-SHA {sha}  {path}" for path, sha in sorted(shas.items())
        ]
        out += [f" 12:00:01 container,info SI9B-MI {line}" for line in _list_table(name)]
        out.append(" 12:00:01 container,info SI9B-ST /data:41ed:0:0:43:2:9")
        for point, (source, _mode) in (mounts | {"/mnt/si9b-tool": _TOOL}).items():
            if source.startswith("fresh/"):
                ident = fresh["si9b/" + source]["id"]
                row = f"{point}:41ff:0:0:{ident[0]}:{ident[1]}:2"
                out.append(" 12:00:01 container,info SI9B-ST " + row)
                continue
            ident = census["si9b/" + source]["id"]
            row = f"{point}:{ident[2]:x}:{ident[3]}:{ident[4]}:{ident[0]}:{ident[1]}:2"
            out.append(" 12:00:01 container,info SI9B-ST " + row)
        out.append(" 12:00:01 container,info SI9B-PROBE-END")
        out.append(" 12:01:01 container,info SI9B-PROBE-RESULT child 0")
        out.append(f"SI9B-HCSHOW {name} measured")
    original = _si9b_windows("\n".join(out))
    framed = []
    for name in _SI9B_MOUNT_LISTS:
        key = "U2 " + name
        payload = [f"SI9B-MARK {_R8} {key}", *original[key][0]]
        framed += [
            f"SI9B-LOG-WINDOW-BEGIN {_R8} {key}",
            *payload,
            f"SI9B-LOG-WINDOW-END {_R8} {key} lines {len(payload)}",
        ]
    return "\n".join(framed) + "\n"


def test_table_judge_accepts_every_probed_list_and_refuses_each_one_property_change() -> None:
    o0 = _synthetic(0)
    shas = _image_shas()
    text = _u2(o0, shas)
    assert _si9b_table_findings(text, o0, shas) == []
    changes = {
        "si-out-ro": (
            "U2 si9b-ws",
            "/test/data/si9b/ws-out /data/si-out rw,",
            "/test/data/si9b/ws-out /data/si-out ro,",
        ),
        "data-volume": (
            "U2 si9b-ws",
            "SI9B-MI 24 1",
            "SI9B-MI 29 24 259:3 /v /data rw,relatime shared:9 - ext4 x rw\n SI9B-MI 24 1",
        ),
        "fresh-not-0777": ("U2 si9b-fresh", ":41ff:", ":41ed:"),
        "sb-source-other": (
            "U2 si9b-sb",
            "/test/data/si9b/sb /data/sb",
            "/test/data/si9b/wsx-sb /data/sb",
        ),
        "uid-map": ("U2 si9b-v2c", "32768 1878523903", "100000 65536"),
        "sb-other-device": (
            "U2 si9b-sb",
            "SI9B-ST /data/sb:41ed:0:0:66306:",
            "SI9B-ST /data/sb:41ed:0:0:66307:",
        ),
        "no-probe-end": ("U2 si9b-v2a", "SI9B-PROBE-END", "SI9B-PROBE-HALT"),
    }
    for name, (tag, old, new) in changes.items():
        begin = f"SI9B-LOG-WINDOW-BEGIN {_R8} {tag}\n"
        end = f"SI9B-LOG-WINDOW-END {_R8} {tag} lines "
        assert text.count(begin) == 1
        head, marker, tail = text.partition(begin)
        window, ending, rest = tail.partition(end)
        assert ending == end
        prefix, original, suffix_window = window.partition(old)
        assert original == old
        changed = prefix + new + suffix_window
        assert changed == window.replace(old, new, 1)
        count, suffix = rest.split("\n", 1)
        updated_count = int(count) + changed.count("\n") - window.count("\n")
        damaged = head + marker + changed + ending + str(updated_count) + "\n" + suffix
        assert damaged != text, name
        assert _si9b_table_findings(damaged, o0, shas), name
    other = shas | {"/usr/local/bin/trader-sbox-health": "e" * 64}
    assert _si9b_table_findings(text, o0, other) == [
        f"{name}: in-container sha256 differs from the build record" for name in _SI9B_MOUNT_LISTS
    ]
    assert _si9b_table_findings(text, o0, None) == [
        f"{name}: no qualified build record for the SI9B-SHA lines" for name in _SI9B_MOUNT_LISTS
    ]


def _act(words: dict[str, list[str]], shell: list[str]) -> str:
    lines = [
        "/container/shell trader-si9b-x",
        *shell,
        '/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"',
    ]
    for tag, found in words.items():
        lines.append(f" 12:00:00 script,info SI9B-MARK {_R8} {tag}")
        lines += [f" 12:00:30 container,info {word}" for word in found]
    return "\n".join(lines) + "\n"


def test_act_judge_counts_closed_role_words_and_ordered_shell_lines() -> None:
    tables = _TEST_TABLES
    u7 = [
        "SI9B-READY UNRESTORED 3",
        "SI9B-EXIT ready 0",
        "entries: 0",
        "SI9B-EXIT import 0",
        "BOUND",
        "SI9B-EXIT init 0",
        "FINALIZED",
        "SI9B-EXIT init2 78",
    ]
    assert _si9b_act_findings("U7", _act({"U7 sb": []}, u7), tables) == []
    assert _si9b_act_findings("U7", _act({"U7 sb": ["CONSENT_UNATTESTED"]}, u7), tables)
    swapped = [*u7[:4], u7[5], u7[4], *u7[6:]]
    assert _si9b_act_findings("U7", _act({"U7 sb": []}, swapped), tables)
    assert _si9b_act_findings("U7", _act({"U7 sb": []}, [*u7, "IMAGE operation refused"]), tables)
    u5 = {tag: list(found) for tag, found in _SI9B_ACTS["U5"]["windows"].items()}
    assert _si9b_act_findings("U5", _act(u5, []), tables) == []
    u5["U5 sbun"] = [*u5["U5 sbun"], "SBOX_SBGK_HELD_CUSTODY_REFUSED"]
    assert _si9b_act_findings("U5", _act(u5, []), tables)
    u8 = [f"SI9B-READY {tables['w_bound']} 0", "SI9B-EXIT ready 0"]
    assert _si9b_act_findings("U8", _act({"U8 restart": []}, u8), tables) == []
    assert _si9b_act_findings(
        "U8", _act({"U8 restart": []}, ["SI9B-READY READY 0", "SI9B-EXIT ready 0"]), tables
    )
    leaked = _act({"U5 v2a": ["PUBLIC-SI9-ROUTE-B-NOT-A-KEY"]}, [])
    assert any("placeholder" in finding for finding in _si9b_act_findings("U5", leaked, tables))


def test_init_judge_correlates_the_o5_records_with_the_u7_namespace() -> None:
    o5 = _synthetic(5)
    basis = o5["census"]["si9b/sb/releases/INIT_BASIS"]["sha256"]
    assert _si9b_init_findings(o5, "pid:[4026532001]", basis) == []
    for other in (None, "f" * 64):  # no qualified record never skips the INIT_BASIS binding
        assert _si9b_init_findings(o5, "pid:[4026532001]", other) == [
            "INIT_BASIS is not the record's sbox-bootstrap/source.json"
        ]
    assert _si9b_init_findings(o5, "pid:[4026532002]", basis)
    damaged = json.loads(json.dumps(o5))
    damaged["census"]["si9b/sb/trust/pins.json"]["text"] = adv12_pins.pins_bytes(
        _SBGK, _BENCH_POS
    ).decode()
    assert _si9b_init_findings(damaged, "pid:[4026532001]", basis)
    assert _si9b_namespace("SI9B-NS pid:[1] pid:[1]\n", "U7") == ([], "pid:[1]")
    assert _si9b_namespace("SI9B-NS pid:[1] pid:[2]\n", "U7")[0]


def test_receipts_of_the_whole_route_fit_their_canonical_bound() -> None:
    tables = _TEST_TABLES
    for stage in range(7):
        body = {
            "format": tables["receipt_format"],
            "case": "si9b-observe",
            "outcome": "OBSERVED",
            "observation": _synthetic(stage, socket_left=True),
        }
        assert (
            len(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
            <= tables["receipt_limit"] // 4
        )
    retire = {
        "format": tables["receipt_format"],
        "case": "si9b-retire",
        "outcome": "RETIRED",
        "before": _synthetic(6),
        "removed": 90,
        "retained": [],
        "foreign": [],
        "absent": [True, True],
    }
    assert (
        len(json.dumps(retire, sort_keys=True, separators=(",", ":")).encode())
        <= tables["receipt_limit"]
    )
    assert len(_synthetic(6)["census"]) <= tables["census_limit"] // 4


# --- the step-26 pre-retire verdict and the separate retire check (synthetic DATA route) --------

_U7_SHELL: Final = (
    "SI9B-READY UNRESTORED 3",
    "SI9B-EXIT ready 0",
    "entries: 0",
    "SI9B-EXIT import 0",
    "BOUND",
    "SI9B-EXIT init 0",
    "FINALIZED",
    "SI9B-EXIT init2 78",
)
_VAULT: Final = "/usr/local/sbin/trader-vault"


def _image_shas() -> dict[str, str]:
    """In-image sha256 of every path census.sh hashes (synthetic; source.json = O5's INIT_BASIS)."""
    names = ("adv12_keyowner", "adv12_pins", "safebox_state", "supervisor")
    paths = [f"/usr/local/lib/trader-vps/{name}.py" for name in names]
    paths += [
        "/usr/local/sbin/trader-vps-entrypoint",
        "/usr/local/sbin/trader-safebox",
        _VAULT,
        "/usr/local/bin/trader-sbox-health",
    ]
    shas = {path: hashlib.sha256(path.encode("ascii")).hexdigest() for path in paths}
    basis = str(_synthetic(5)["census"]["si9b/sb/releases/INIT_BASIS"]["sha256"])
    return shas | {"/opt/sbox-bootstrap/source.json": basis}


def _image_files(shas: dict[str, str]) -> tuple[bytes, bytes]:
    """A producer-shaped IMAGE_BUILD_RECORD and IMAGE_STATIC_CENSUS (only the fields read)."""
    export = {"R8": _R8, "bytes": _TAR_BYTES, "sha256": _TAR_SHA256}
    record = {"format": _SI9B_RECORD_FORMAT, "head": _HEAD, "steps": {"7_export": export}}
    record_raw = json.dumps(record, indent=1).encode("ascii") + b"\n"
    baked = dict(shas)
    # Baked paths census.sh never hashes, one of them below its glob's directory.
    for path in ("/usr/local/sbin/trader-ctl", "/usr/local/lib/trader-vps/keys/x.py"):
        baked[path] = hashlib.sha256(path.encode("ascii")).hexdigest()
    merged = {path: {"context_sha256": sha, "image_sha256": sha} for path, sha in baked.items()}
    tar = {"bytes": _TAR_BYTES, "sha256": _TAR_SHA256}
    census = {
        "format": _SI9B_CENSUS_FORMAT,
        "head": _HEAD,
        "verdict": "CENSUS_GREEN",
        "inputs": {"record": {"sha256": hashlib.sha256(record_raw).hexdigest()}},
        "checks": [
            {"name": "tar_sha256_size", "result": "PASS", "data": tar},
            {"name": "baked_paths_merged_view", "result": "PASS", "data": merged},
        ],
    }
    return record_raw, json.dumps(census, indent=1).encode("ascii") + b"\n"


def _kit_hashes() -> dict[str, str]:
    return {name: hashlib.sha256(name.encode("ascii")).hexdigest() for name in _TEST_TABLES["kit"]}


def _kit_file(hashes: dict[str, str]) -> bytes:
    """A KIT.json in the P0 hardware-kit form: the rendered files' sha256 and the image named."""
    kit = {
        "format": "claude.si9-route-b-kit.v1",
        "image_sha256": _TAR_SHA256,
        "image_bytes": _TAR_BYTES,
        "files": hashes | {"KIT-SI9-ROUTE-B.md": "d" * 64},
    }
    return json.dumps(kit, indent=1).encode("ascii") + b"\n"


def _shell_census(shas: dict[str, str]) -> list[str]:
    """census.sh's lines as one uid-0 container shell prints them (synthetic DATA)."""
    return [
        "SI9B-ID uid=0(root) gid=0(root) groups=0(root)",
        "SI9B-UIDMAP          0      32768 1878523903",
        "SI9B-STATUS Uid:\t0\t0\t0\t0",
        "SI9B-STATUS Gid:\t0\t0\t0\t0",
        f"SI9B-NS {_NS} {_NS}",
        *(f"SI9B-SHA {sha}  {path}" for path, sha in sorted(shas.items())),
    ]


def _data_acceptance(evidence: dict[str, Any], *, retire: bool = False) -> str:
    """Complete protocol DATA for parser tests, not a physical receipt or an operator ACK."""
    tables = _TEST_TABLES
    source_files = dict.fromkeys(
        (
            "tests/unit/deploy/test_si9_route_b_controls.py",
            "scripts/linux_gate.py",
            "scripts/linux_si9_root_control.py",
        ),
        "a" * 64,
    )
    evidence["source_files"] = source_files
    source = {"head": _HEAD, "tree": _HEAD, "files": source_files}
    stage1 = json.loads(_kit_file({name: _kit_hashes()[name] for name in tables["kit_stage1"]}))
    stage1["stage"] = "STAGE1"
    stage1_raw = json.dumps(stage1, sort_keys=True, separators=(",", ":"))
    final = json.loads(evidence["kit"])
    final.update(stage="FINAL", stage1_sha256=hashlib.sha256(stage1_raw.encode()).hexdigest())
    evidence["kit"] = json.dumps(final, sort_keys=True, separators=(",", ":")).encode()
    transfer = _synthetic(0)
    final_rows = _synthetic(1)["census"]
    transfer["census"].update(
        {name: row for name, row in final_rows.items() if name.startswith(tables["xfer"])}
    )
    transfer["words"] = _si9b_classify(tables, transfer["census"])
    raw_transfer = {
        "format": tables["receipt_format"],
        "case": "si9b-observe",
        "outcome": "OBSERVED",
        "observation": transfer,
    }
    transfer_ids = _si9b_capture_ids(transfer)
    transfer_ids["receipt_sha256"] = hashlib.sha256(
        json.dumps(raw_transfer, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    owned = transfer["census"]["si9b/owned.json"]["text"]

    def digest(value: object) -> str:
        return hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    cleanup = {
        "format": "root.si9b-cleanup-binding.v1",
        "u0_sha256": hashlib.sha256(evidence["transcripts"]["U0"]).hexdigest(),
        "u9_sha256": hashlib.sha256(evidence["transcripts"]["U9"]).hexdigest() if retire else None,
        "carrier": {
            "container": {
                "id": "*1",
                "name": "trader-test",
                "root": "test/root",
                "image": "test",
                "mountlists": "test-data",
            },
            "mount": {
                "id": "*2",
                "list": "test-data",
                "src": "nvme1/test/data",
                "dst": "/data",
                "mode": "rw",
            },
        },
        "run_creation": {
            "ros_file_row": {
                "id": "*3",
                "name": "nvme1/test/data/si9b-9d92eeda",
                "type": "directory",
                "creation_time": "synthetic-data",
            },
            "native_ids": {
                tables["opaque_root"] + ("/" + rel if rel else ""): transfer["census"][
                    tables["opaque_root"] + ("/" + rel if rel else "")
                ]["id"]
                for rel in tables["opaque_rows"]
            },
            "u1_sha256": hashlib.sha256(evidence["transcripts"]["U1"]).hexdigest(),
        },
    }
    o6 = None
    previous = None
    if retire:
        o6 = _si9b_capture_ids(evidence["reports"]["O6"]["observation"])
        o6["receipt_sha256"] = digest(evidence["reports"]["O6"])
        previous = json.dumps(
            {
                "source": source,
                "stage": "pre-retire",
                "result": _si9b_judge(evidence, _TEST_TABLES),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    body = {
        "format": "linux-gate.si9b-acceptance.v1",
        "phase": "RETIRE_O6" if retire else "PRE_U2_KIT",
        "source": source,
        "prepare_sha256": digest(evidence["reports"]["O0"]),
        "owned_sha256": hashlib.sha256(owned.encode()).hexdigest(),
        "record_sha256": hashlib.sha256(evidence["record"]).hexdigest(),
        "tar": {"sha256": _TAR_SHA256, "bytes": _TAR_BYTES},
        "stage1_kit_json": stage1_raw,
        "kit_json": evidence["kit"].decode(),
        "u1_sha256": hashlib.sha256(evidence["transcripts"]["U1"]).hexdigest(),
        "transfer": transfer_ids,
        "o6": o6,
        "pre_retire_json": previous,
        "cleanup_json": json.dumps(cleanup, sort_keys=True, separators=(",", ":")),
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def _route_evidence() -> dict[str, Any]:
    """A complete pre-retire evidence set (synthetic DATA; never a native report, a RouterOS
    transcript or the real image): archived bytes for U0-U8 and the files, receipts O0-O6."""
    tables = _TEST_TABLES
    shas = _image_shas()
    record, census = _image_files(shas)
    observations = [_synthetic(stage) for stage in range(7)]
    reports: dict[str, Any] = {
        label: {
            "format": tables["receipt_format"],
            "case": case,
            "outcome": _SI9B_OUTCOMES[case],
            "observation": observation,
        }
        for (label, case, _transition, _words), observation in zip(
            ROUTE_B_STEPS, observations, strict=True
        )
    }
    tar = {"sha256": _TAR_SHA256, "size": _TAR_BYTES, "mib_per_s": 210}
    reports["O0"] |= {
        "tar": tar,
        "kit": {name: _kit_hashes()[name] for name in tables["kit_stage1"]},
    }
    census_lines = _shell_census(shas)
    u1 = [
        f" 12:00:00 script,info SI9B-MARK {_R8} U1 created",
        (
            f"SI9B_CREATED_NOT_STARTED run {_R8}: wait until all four trader-si9b containers"
            " show stopped, then send the transcript"
        ),
    ]
    u6 = [
        *census_lines,
        "SI9B-READY UNRESTORED 3",
        "SI9B-EXIT ready 0",
        "SI9B-U6-STDOUT-BEGIN",
        "SI9B-U6-STDOUT-END",
        "SI9B-U6-STDERR-BEGIN",
        "SBOX_INIT_PINS_HELD_BENCH_TRANSPORT_REFUSED",
        "IMAGE operation refused",
        "SI9B-U6-STDERR-END",
        "SI9B-EXIT init 78",
    ]
    u8 = [*census_lines, f"SI9B-READY {tables['w_bound']} 0", "SI9B-EXIT ready 0"]
    texts = {
        "U0": "[admin@router] > /system/resource/print\n   uptime: 3d2h\n",
        "U1": "\n".join(u1) + "\n",
        "U2": _u2(observations[0], shas),
        "U3": _act(_SI9B_ACTS["U3"]["windows"], census_lines),
        "U4": _act(_SI9B_ACTS["U4"]["windows"], []),
        "U5": _act(_SI9B_ACTS["U5"]["windows"], []),
        "U6": _act(_SI9B_ACTS["U6"]["windows"], u6),
        "U7": _act(_SI9B_ACTS["U7"]["windows"], [*census_lines, *_U7_SHELL]),
        "U8": _act(_SI9B_ACTS["U8"]["windows"], u8),
    }
    evidence = {
        "reports": reports,
        "transcripts": {act: text.encode("utf-8") for act, text in texts.items()},
        "record": record,
        "census": census,
        "kit": _kit_file(_kit_hashes()),
    }
    evidence["acceptance_json"] = _data_acceptance(evidence)
    return evidence


def _retire_evidence() -> dict[str, Any]:
    """The route plus U9 and the native retire receipt (synthetic DATA, after the disposition)."""
    evidence = _route_evidence()
    evidence["reports"]["RETIRE"] = {
        "format": _TEST_TABLES["receipt_format"],
        "case": "si9b-retire",
        "outcome": "RETIRED",
        "before": _synthetic(6),
        "removed": 90,
        "retained": [],
        "foreign": [],
        "absent": [True, True, True],
    }
    u9 = (
        f"SI9B_OWN_CONFIG_REMOVED run {_R8}\n"
        f"SI9B_FILES_REMOVED run {_R8}: the data-side layout is removed only by Root native"
        " si9b-retire\n"
    )
    evidence["transcripts"]["U9"] = u9.encode("utf-8")
    before = evidence["reports"]["RETIRE"]["before"]
    for rel in _TEST_TABLES["opaque_rows"]:
        before["census"][_TEST_TABLES["opaque_root"] + ("/" + rel if rel else "")] = None
    before["words"] = _si9b_classify(_TEST_TABLES, before["census"])
    evidence["retire_acceptance_json"] = _data_acceptance(evidence, retire=True)
    return evidence


def _replace(evidence: dict[str, Any], act: str, old: str, new: str) -> None:
    text = evidence["transcripts"][act].decode("utf-8")
    assert old in text, (act, old)
    evidence["transcripts"][act] = text.replace(old, new, 1).encode("utf-8")


def _strip(evidence: dict[str, Any], act: str, token: str) -> None:
    lines = evidence["transcripts"][act].decode("utf-8").splitlines(keepends=True)
    kept = [line for line in lines if token not in line]
    assert len(kept) < len(lines), (act, token)
    evidence["transcripts"][act] = "".join(kept).encode("utf-8")


def _edit_json(evidence: dict[str, Any], name: str, edit: Callable[[Any], object]) -> None:
    value = json.loads(evidence[name])
    edit(value)
    evidence[name] = json.dumps(value, indent=1).encode("ascii") + b"\n"


def _edit_owned(evidence: dict[str, Any], edit: Callable[[Any], object]) -> None:
    """Rewrite O0's creation record canonically, with its sha256 and size (DATA damage)."""
    row = evidence["reports"]["O0"]["observation"]["census"]["si9b/owned.json"]
    record = json.loads(row["text"])
    edit(record)
    body = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    row.update(text=body, sha256=hashlib.sha256(body.encode("ascii")).hexdigest())
    row["id"][6] = len(body)


def _sha_line(path: str, sha: str | None = None) -> str:
    return f"SI9B-SHA {_image_shas()[path] if sha is None else sha}  {path}"


def _fresh_row(point: str, source: str, shift: int = 0) -> str:
    ident = _synthetic(1)["census"]["si9b/" + source]["id"]
    return f"SI9B-ST {point}:41ff:0:0:{ident[0]}:{ident[1] + shift}:"


def _late_census(evidence: dict[str, Any]) -> None:
    line = "SI9B-ID uid=0(root) gid=0(root) groups=0(root)\n"
    _replace(evidence, "U7", line, "")
    _replace(evidence, "U7", "SI9B-EXIT ready 0\n", "SI9B-EXIT ready 0\n" + line)


def _baked(census: Any) -> Any:
    return census["checks"][1]["data"]


_SOURCE_JSON: Final = "/opt/sbox-bootstrap/source.json"
_BASIS_FINDING: Final = "INIT_BASIS is not the record's sbox-bootstrap/source.json"
_SHA_FINDING: Final = "in-container sha256 differs from the build record"
_UID_FINDING: Final = "the init/import shell is not uid 0"
_NS_FINDING: Final = "shell and PID 1 namespaces differ or are missing"
_CENSUS_FINDING: Final = "not exactly one shell census before the ready probe"
_TAR_FINDING: Final = "O0: transported tar differs from the build record"
_KIT_FINDING: Final = "O0: transported kit differs from KIT.json"
_OTHER_NS: Final = "pid:[4026531836]"
# One damage of the complete route -> the exact finding it must produce (the verdict is RED).
_JUDGE_DAMAGE: Final[dict[str, tuple[Callable[[dict[str, Any]], object], str]]] = {
    "tar-sha": (lambda e: e["reports"]["O0"]["tar"].update(sha256="f" * 64), _TAR_FINDING),
    "tar-size": (lambda e: e["reports"]["O0"]["tar"].update(size=_TAR_BYTES - 1), _TAR_FINDING),
    "tar-absent": (lambda e: e["reports"]["O0"].update(tar=None), _TAR_FINDING),
    "kit-receipt": (
        lambda e: e["reports"]["O0"]["kit"].update({"02-probe.rsc": "e" * 64}),
        _KIT_FINDING,
    ),
    "kit-json-sha": (
        lambda e: _edit_json(e, "kit", lambda k: k["files"].update({"09-rollback.rsc": "e" * 64})),
        "Root acceptance names another final KIT",
    ),
    "kit-json-extra": (
        lambda e: _edit_json(e, "kit", lambda k: k["files"].update({"11-more.rsc": "e" * 64})),
        "Root acceptance names another final KIT",
    ),
    "kit-json-image": (
        lambda e: _edit_json(e, "kit", lambda k: k.update(image_bytes=_TAR_BYTES + 1)),
        "Root acceptance names another final KIT",
    ),
    "kit-unreadable": (lambda e: e.update(kit=b"[]"), "Root acceptance names another final KIT"),
    "record-unbound": (
        lambda e: e.update(record=e["record"] + b" "),
        "image: the static census does not bind this build record",
    ),
    "record-export": (
        lambda e: _edit_json(e, "record", lambda r: r["steps"]["7_export"].update(R8="deadbeef")),
        "image: the build record's export is malformed",
    ),
    "census-tar": (
        lambda e: _edit_json(e, "census", lambda c: c["checks"][0]["data"].update(bytes=1)),
        "image: the static census tar differs from the build record",
    ),
    "census-red": (
        lambda e: _edit_json(e, "census", lambda c: c.update(verdict="CENSUS_RED")),
        "image: the static census is not GREEN",
    ),
    "census-unreadable": (
        lambda e: e.update(census=b"{}"),
        "image: build record or static census unreadable",
    ),
    "census-context": (
        lambda e: _edit_json(
            e, "census", lambda c: _baked(c)[_VAULT].update(context_sha256="a" * 64)
        ),
        f"image: {_VAULT} is not bound to its context file",
    ),
    "basis-other": (
        lambda e: _edit_json(
            e,
            "census",
            lambda c: _baked(c)[_SOURCE_JSON].update(
                context_sha256="a" * 64, image_sha256="a" * 64
            ),
        ),
        _BASIS_FINDING,
    ),
    "basis-unbaked": (
        lambda e: _edit_json(e, "census", lambda c: _baked(c).pop(_SOURCE_JSON)),
        _BASIS_FINDING,
    ),
    "u1-created": (
        lambda e: _replace(e, "U1", "SI9B_CREATED_NOT_STARTED", "SI9B_NOT_CREATED"),
        f"U1: no SI9B_CREATED_NOT_STARTED line of run {_R8}",
    ),
    "u4-marker": (
        lambda e: _replace(e, "U4", f"SI9B-MARK {_R8}", "SI9B-MARK deadbeef"),
        "U4: a run marker names another image",
    ),
    "u2-sha": (
        lambda e: _replace(e, "U2", _sha_line(_VAULT), _sha_line(_VAULT, "0" * 64)),
        f"si9b-ws: {_SHA_FINDING}",
    ),
    "u3-sha": (
        lambda e: _replace(e, "U3", _sha_line(_VAULT), _sha_line(_VAULT, "0" * 64)),
        f"U3: {_SHA_FINDING}",
    ),
    "u6-sha-gone": (lambda e: _strip(e, "U6", "SI9B-SHA "), f"U6: {_SHA_FINDING}"),
    "u7-sha": (
        lambda e: _replace(e, "U7", _sha_line(_SOURCE_JSON), _sha_line(_SOURCE_JSON, "0" * 64)),
        f"U7: {_SHA_FINDING}",
    ),
    "u8-sha-extra": (
        lambda e: _replace(
            e, "U8", _sha_line(_VAULT), _sha_line(_VAULT) + "\n" + _sha_line(_VAULT)
        ),
        f"U8: {_SHA_FINDING}",
    ),
    "u6-uid": (
        lambda e: _replace(
            e, "U6", "SI9B-ID uid=0(root) gid=0(root)", "SI9B-ID uid=1010(sbox) gid=1010(sbox)"
        ),
        f"U6: {_UID_FINDING}",
    ),
    "u7-status-uid": (
        lambda e: _replace(e, "U7", "Uid:\t0\t0\t0\t0", "Uid:\t0\t1010\t0\t0"),
        f"U7: {_UID_FINDING}",
    ),
    "u7-no-status": (lambda e: _strip(e, "U7", "SI9B-STATUS "), f"U7: {_UID_FINDING}"),
    "u6-ns": (
        lambda e: _replace(e, "U6", f"SI9B-NS {_NS} {_NS}", f"SI9B-NS {_NS} {_OTHER_NS}"),
        f"U6: {_NS_FINDING}",
    ),
    "u8-ns": (
        lambda e: _replace(e, "U8", f"SI9B-NS {_NS} {_NS}", f"SI9B-NS {_OTHER_NS} {_NS}"),
        f"U8: {_NS_FINDING}",
    ),
    "u8-ns-gone": (lambda e: _strip(e, "U8", "SI9B-NS "), f"U8: {_NS_FINDING}"),
    "u7-census-late": (_late_census, f"U7: {_CENSUS_FINDING}"),
    "u6-census-twice": (
        lambda e: _replace(
            e, "U6", "SI9B-ID uid=0", "SI9B-ID uid=0(root) gid=0(root)\nSI9B-ID uid=0"
        ),
        f"U6: {_CENSUS_FINDING}",
    ),
    "fresh-si-ino": (
        lambda e: _replace(
            e, "U2", _fresh_row("/data/si", "fresh/si"), _fresh_row("/data/si", "fresh/si", 1)
        ),
        "si9b-fresh: /data/si is not O1's fresh/si (dev, ino)",
    ),
    "fresh-out-dev": (
        lambda e: _replace(
            e,
            "U2",
            _fresh_row("/data/si-out", "fresh/out"),
            _fresh_row("/data/si-out", "fresh/out").replace(f":{_DEV}:", f":{_DEV + 1}:"),
        ),
        "si9b-fresh: /data/si-out is not O1's fresh/out (dev, ino)",
    ),
    "u3-not-utf8": (lambda e: e["transcripts"].update(U3=b"\xff"), "U3: transcript is not UTF-8"),
    "owned-record-other": (
        lambda e: _edit_owned(e, lambda r: r["owned"]["si9b/tool"].__setitem__(1, 12345)),
        "O0: si9b/owned.json is not prepare's recorded ownership",
    ),
    "o0-not-record": (
        lambda e: e["reports"]["O0"]["observation"]["census"]["si9b/ws-out"]["id"].__setitem__(
            7, 1
        ),
        "O0: si9b/ws-out differs from prepare's creation record",
    ),
}
# The design's step-26 inputs (Q6), written out: never derived from the judge's own constants.
_ACTS: Final = ("U0", "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8")
_REQUIRED: Final = ("O0", "O1", "O2", "O3", "O4", "O5", "O6", *_ACTS, "record", "census", "kit")


def test_pre_retire_judge_is_green_on_the_complete_route_and_binds_every_input() -> None:
    evidence = _route_evidence()
    judged = _si9b_judge(evidence, _TEST_TABLES)
    assert judged["findings"] == []
    assert judged["missing"] == []
    assert judged["verdict"] == "GREEN"
    assert judged["stage"] == "PRE_RETIRE"
    assert judged["ready_claimed"] is False
    assert judged["counts"] == {"reports": 7, "transcripts": 9, "findings": 0}
    assert sorted(judged["bound"]) == sorted(_REQUIRED)
    assert judged["bound"]["U2"] == hashlib.sha256(evidence["transcripts"]["U2"]).hexdigest()
    assert judged["bound"]["census"] == hashlib.sha256(evidence["census"]).hexdigest()
    receipt = json.dumps(evidence["reports"]["O5"], sort_keys=True, separators=(",", ":"))
    assert judged["bound"]["O5"] == hashlib.sha256(receipt.encode("ascii")).hexdigest()
    problems, image = _si9b_image(evidence["record"], evidence["census"], _TEST_TABLES)
    assert problems == []
    assert image is not None
    assert image["shas"] == _image_shas()  # baked paths census.sh never hashes stay out
    assert image["basis"] == _image_shas()[_SOURCE_JSON]


@pytest.mark.parametrize("name", _REQUIRED)
def test_pre_retire_judge_is_unqualified_without_any_one_required_input(name: str) -> None:
    evidence = _route_evidence()
    evidence["reports"].pop(name, None)
    evidence["transcripts"].pop(name, None)
    evidence.pop(name, None)
    judged = _si9b_judge(evidence, _TEST_TABLES)
    assert judged["missing"] == [name]
    assert judged["verdict"] == "UNQUALIFIED"
    assert name not in judged["bound"]


def test_pre_retire_judge_counts_a_transcript_that_is_not_archived_bytes_as_missing() -> None:
    evidence = _route_evidence()
    evidence["transcripts"]["U5"] = evidence["transcripts"]["U5"].decode("utf-8")
    judged = _si9b_judge(evidence, _TEST_TABLES)
    assert judged["missing"] == ["U5"]
    assert judged["verdict"] == "UNQUALIFIED"


@pytest.mark.parametrize("damage", sorted(_JUDGE_DAMAGE))
def test_pre_retire_judge_names_each_damaged_binding_census_or_shell(damage: str) -> None:
    evidence = _route_evidence()
    mutate, expected = _JUDGE_DAMAGE[damage]
    mutate(evidence)
    judged = _si9b_judge(evidence, _TEST_TABLES)
    assert judged["missing"] == []
    assert judged["verdict"] == "RED"
    assert expected in judged["findings"], judged["findings"]


def test_retire_check_is_separate_from_the_pre_retire_verdict_and_requires_its_evidence() -> None:
    route = _route_evidence()
    pending = _si9b_retire_judge(route, _TEST_TABLES)
    assert pending["missing"] == ["U9", "RETIRE", "ROOT_ACCEPTED_O6"]
    assert pending["verdict"] == "UNQUALIFIED"
    evidence = _retire_evidence()
    judged = _si9b_retire_judge(evidence, _TEST_TABLES)
    assert judged["findings"] == []
    assert judged["missing"] == []
    assert judged["verdict"] == "GREEN"
    assert judged["stage"] == "RETIRE"
    assert sorted(judged["bound"]) == ["O6", "RETIRE", "U9", "record"]
    # The pre-retire verdict never reads RETIRE or U9: a retained retirement leaves it unchanged.
    evidence["reports"]["RETIRE"]["retained"] = ["si9b/sb"]
    assert _si9b_judge(evidence, _TEST_TABLES) == _si9b_judge(route, _TEST_TABLES)
    assert _si9b_retire_judge(evidence, _TEST_TABLES)["verdict"] == "RED"
    for name in ("O6", "record"):
        partial = _retire_evidence()
        partial["reports"].pop(name, None)
        partial.pop(name, None)
        assert _si9b_retire_judge(partial, _TEST_TABLES)["missing"] == [name]


_RETIRE_FINDING: Final = f"U9: the removal lines of run {_R8} are missing or out of order"
_RETIRE_DAMAGE: Final[dict[str, tuple[Callable[[dict[str, Any]], object], str]]] = {
    "retained": (
        lambda e: e["reports"]["RETIRE"].update(
            outcome="SI9B_RETIRE_RETAINED", retained=["si9b/sb"]
        ),
        "RETIRE: layout retained",
    ),
    "present": (
        lambda e: e["reports"]["RETIRE"].update(absent=[True, False]),
        "RETIRE: layout retained",
    ),
    "words": (
        lambda e: e["reports"]["RETIRE"]["before"].update(words={}),
        "RETIRE: native words differ from the laptop classification",
    ),
    "foreign-refused": (
        lambda e: e["reports"]["RETIRE"].update(
            outcome="SI9B_RETIRE_REFUSED", removed=0, foreign=["si9b/ws-out"]
        ),
        "RETIRE: foreign names refused before any removal",
    ),
    "before-replaced": (
        lambda e: e["reports"]["RETIRE"]["before"]["census"]["si9b/ws-out"]["id"].__setitem__(1, 7),
        "RETIRE: the census before the removal is not prepare's ownership",
    ),
    "changed-after-o6": (
        lambda e: e["reports"]["RETIRE"]["before"].update(uidmap="0 0 4294967295\n"),
        "O6->RETIRE: uid map changed",
    ),
    "u9-order": (
        lambda e: e["transcripts"].update(
            U9=b"".join(reversed(e["transcripts"]["U9"].splitlines(keepends=True)))
        ),
        _RETIRE_FINDING,
    ),
    "u9-other-run": (
        lambda e: _replace(e, "U9", f"run {_R8}\n", "run deadbeef\n"),
        _RETIRE_FINDING,
    ),
}


@pytest.mark.parametrize("damage", sorted(_RETIRE_DAMAGE))
def test_retire_check_names_each_retained_or_unbound_retirement(damage: str) -> None:
    evidence = _retire_evidence()
    mutate, expected = _RETIRE_DAMAGE[damage]
    mutate(evidence)
    judged = _si9b_retire_judge(evidence, _TEST_TABLES)
    assert judged["missing"] == []
    assert judged["verdict"] == "RED"
    assert expected in judged["findings"], judged["findings"]


# --- Linux-only DATA: mount judge parity and the step-4 x86 qualification (critique B1, Q11) ----


class _ProcCensusData:
    """DATA stand-in of supervisor._ProcCensus: its fixed mountinfo bytes, checked, closed."""

    def __init__(self, mounts: bytes) -> None:
        self.mounts = mounts

    def check(self) -> None:
        return None

    def close(self) -> None:
        return None


class _MountOs:
    """The kernel's view of ``os``: euid 0 and a read-write statvfs; every other name is real."""

    @staticmethod
    def geteuid() -> int:
        return 0

    @staticmethod
    def statvfs(_path: bytes) -> object:
        return type("Vfs", (), {"f_flag": 0})()

    def __getattr__(self, name: str) -> object:
        return getattr(os, name)


@pytest.mark.skipif(sys.platform != "linux", reason="deploy/router/supervisor.py needs fcntl")
def test_mount_judge_agrees_with_both_image_mount_observations_on_every_list_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from deploy.router import supervisor  # noqa: PLC0415 -- Linux-only producer (fcntl).

    tables = {name: _list_table(name) for name in _SI9B_MOUNT_LISTS}
    tables["nested-alias"] = [
        *_list_table("si9b-ws"),
        _mount(70, 40, "259:3", "/x", "/data/si/keys"),
    ]
    tables["two-roots"] = [
        *_list_table("si9b-ws"),
        "50 24 0:60 / / rw,relatime - overlay overlay rw",
    ]
    tables["same-source"] = [
        line.replace("/test/data/si9b/ws-out ", "/test/data/si9b/ws-si ")
        for line in _list_table("si9b-ws")
    ]
    tables["sibling-prefix"] = [
        line.replace("/test/data/si9b/ws-out ", "/test/data/si9b/ws-si-out ")
        for line in _list_table("si9b-ws")
    ]
    monkeypatch.setattr(supervisor, "os", _MountOs())
    for name, lines in tables.items():
        table = ("\n".join(lines) + "\n").encode("ascii")
        monkeypatch.setattr(supervisor, "_ProcCensus", lambda table=table: _ProcCensusData(table))
        image = (supervisor.workshop_mount_observation(), supervisor.sbox_mount_observation())
        assert _si9b_mount_verdicts(lines) == image, name
        if name in _SI9B_VERDICTS:
            assert image == _SI9B_VERDICTS[name], name


def _names(path: Path) -> list[str]:
    return sorted(item.name for item in path.iterdir())


def _step4_world(base: Path) -> dict[str, Any]:
    """The KAT legacy file through the ORIGINAL import calls and init owner at the test uid.

    ImportOwner._import's own FileVault calls (stage check, import_image, check) and
    init_owner.held_metadata/initialize/verify_bound_state over test-owned 0400 held records:
    x86 DATA preconditions (lesson 22), never the native Root/1010 owners or a router fact.
    """
    from deploy.router import safebox_state  # noqa: PLC0415
    from tests.support.sbox_init_intent import encode_intent  # noqa: PLC0415

    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- Linux-only (fcntl).
    from trader_safebox.vault.filekeys import derive_intake  # noqa: PLC0415
    from trader_safebox.vault.filevault import FileVault  # noqa: PLC0415
    from trader_safebox.vault.init_owner import held_metadata, initialize, verify_bound_state  # noqa: PLC0415
    from trader_safebox.vault.state_binding import InitIntent  # noqa: PLC0415
    from trader_safebox.vault.vaultkey import KeyIntake, VaultKey  # noqa: PLC0415

    tables = _si9b_tables()
    kat = json.loads((ROOT / tables["kat"][0]).read_text(encoding="utf-8"))
    key = VaultKey.parse(kat["tvk1"]["text"])  # the original tvk1 parser of the PUBLIC KAT
    keys = derive_intake(KeyIntake(key, None, ()))
    key.wipe()
    image = bytes.fromhex(kat["empty_index_file"]["file_hex"])
    clock = SystemClock()
    uid = os.getuid()
    state = base / "state"
    state.mkdir(mode=0o700)
    stage = state / ".import-test"
    stage.mkdir(mode=0o700)
    (stage / "vault.tv1").write_bytes(image)
    (stage / "vault.tv1").chmod(0o600)
    # ImportOwner._import's order: staged check and import while the stage exists, then retired.
    FileVault.open(str(stage), keys, expected_uid=uid, namespace="trader", clock=clock).check()
    imported = FileVault(str(state), keys, expected_uid=uid, namespace="trader", clock=clock)
    imported.import_image(image)
    count = (
        FileVault.open(str(state), keys, expected_uid=uid, namespace="trader", clock=clock)
        .check()
        .entry_count
    )
    (stage / "vault.tv1").unlink()
    stage.rmdir()
    post_import = _names(state)
    # Match the approved Root PA-1 publisher.
    pins = b'{"format":1,"pins":{},"seq":1}'
    safebox_state.parse_init_pins(pins)
    charter = (ROOT / "src/trader_safebox/data/BRAIN_CHARTER_V1.txt").read_bytes()
    basis = json.dumps(
        {
            "files": {
                "trader_safebox/data/BRAIN_CHARTER_V1.txt": {
                    "sha256": hashlib.sha256(charter).hexdigest(),
                    "size": len(charter),
                }
            },
            "format": "trader.sbox-bootstrap-source.v1",
            "source_bytes": len(charter),
            "source_files": 1,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    intent = InitIntent(
        state_id=os.urandom(16).hex(),
        basis_sha256=hashlib.sha256(basis).hexdigest(),
        pins_sha256=hashlib.sha256(pins).hexdigest(),
    )
    raw = encode_intent(intent)
    assert safebox_state.parse_init_intent(raw) == {
        "format": "trader.sbox-init-intent.v1",
        "state_id": intent.state_id,
        "basis_sha256": intent.basis_sha256,
        "pins_sha256": intent.pins_sha256,
    }
    paths: list[str] = []
    for relative, body in (
        ("releases/INIT_INTENT", raw),
        ("trust/pins.json", pins),
        ("releases/INIT_BASIS", basis),
    ):
        path = base / relative
        path.parent.mkdir(mode=0o700, exist_ok=True)
        path.write_bytes(body)
        path.chmod(0o400)
        paths.append(str(path.resolve()))
    fds = tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)
    owner = (uid, os.getgid())
    held = held_metadata(fds, owner=owner, paths=(paths[0], paths[1], paths[2]))
    result = initialize(held, keys, state=state, uid=uid, clock=clock)
    post_init = _names(state)
    bound = verify_bound_state(
        fds,
        keys,
        state=state,
        uid=uid,
        clock=clock,
        owner=owner,
        paths=(paths[0], paths[1], paths[2]),
    )
    for fd in fds:
        os.close(fd)
    return {
        "import_line": "entries: " + str(count),
        "post_import": post_import,
        "post_init": post_init,
        "result": result,
        "bound": bound,
        "state": state,
        "trust": base / "trust",
    }


def _step4_serve(world: dict[str, Any], base: Path) -> dict[str, Any]:  # noqa: PLR0915 -- One owned forked serve lifetime.
    """The ORIGINAL sbx.bootstrap_bound(bound) in a forked child with only its production paths
    (production_layout and the guard's STATE_DIR) redirected into ``base``; measured, never READY.
    """
    import resource  # noqa: PLC0415 -- Actual Linux child scalar diagnostic only.

    from trader_safebox import sbx  # noqa: PLC0415 -- Linux-only (resource).
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415

    local, gate, attest = base / "local", base / "link-sbox", base / "link-attest"
    local.mkdir(mode=0o700)
    gate.mkdir(mode=0o755)
    attest.mkdir(mode=0o755)
    layout = sbx.Layout(
        state=world["state"],
        local_run=local,
        gate_address=str(gate / "sbox.sock"),
        root_address=str(local / "root.sock"),
        web_address=str(local / "web.sock"),
        attest_address=str(attest / "attest.sock"),
        trust=world["trust"],
    )
    reader, writer = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:  # pragma: no cover -- The child reports through its exit status and stderr.
        code = 70
        try:
            os.dup2(writer, 2)
            os.close(reader)
            child_output = os.fdopen(os.dup(writer), "w", encoding="utf-8", buffering=1)
            sys.stdout = child_output
            sys.stderr = child_output
            soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
            open_count = sum(1 for _ in Path("/proc/self/fd").iterdir())
            child_output.write(
                "SI9B-STEP4-FD "
                + json.dumps(
                    {
                        "soft": soft,
                        "hard": hard,
                        "open_count": open_count,
                    }
                )
                + "\n"
            )
            with pytest.MonkeyPatch.context() as patch:  # only these two production paths
                patch.setattr(sbx, "production_layout", lambda: layout)
                patch.setattr(sbx, "STATE_DIR", world["state"])
                code = sbx.bootstrap_bound(world["bound"])
        except BaseException:  # noqa: BLE001 -- An escaping exception is its own exit word.
            code = 71
        finally:
            os._exit(code)
    os.close(writer)
    clock = SystemClock()
    status = local / "status.json"
    found: dict[str, Any] = {"first_status": False, "word": None}
    pidfd = os.pidfd_open(pid)
    reaped = False
    try:
        deadline = clock.monotonic_ns() + 60_000_000_000
        while clock.monotonic_ns() < deadline and not status.exists():
            if select.select([pidfd], [], [], 0.25)[0]:
                break
        if status.exists():
            found["first_status"] = True
            found["word"] = sbox_health.probe(str(status), clock.now_utc_ns())
            found["sockets"] = {
                "link-sbox": _names(gate),
                "link-attest": _names(attest),
            }
            found["state_serving"] = _names(world["state"])
            os.kill(pid, signal.SIGTERM)
        if not select.select([pidfd], [], [], 30)[0]:
            os.kill(pid, signal.SIGKILL)
            found["killed"] = True
        _, waited = os.waitpid(pid, 0)
        reaped = True
        found["exit"] = os.waitstatus_to_exitcode(waited)
    finally:
        if not reaped:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(pidfd)
    os.set_blocking(reader, False)
    try:
        error = os.read(reader, 65536)
    except BlockingIOError:
        error = b""
    os.close(reader)
    captured_lines = error.decode("ascii", "replace").splitlines()
    found["stderr"] = captured_lines[-8:]
    diagnostic = [line for line in captured_lines if line.startswith("SI9B-STEP4-FD ")]
    assert len(diagnostic) == 1, "STEP4_FD_CAPTURE_REQUIRED"
    capture = json.loads(diagnostic[0].removeprefix("SI9B-STEP4-FD "))
    assert type(capture) is dict, "STEP4_FD_SCALARS_REQUIRED"
    assert set(capture) == {"soft", "hard", "open_count"}, "STEP4_FD_SCALARS_REQUIRED"
    assert all(type(value) is int for value in capture.values()), "STEP4_FD_SCALARS_REQUIRED"
    assert all(-1 <= capture[name] < 2**63 for name in ("soft", "hard"))
    assert 0 <= capture["open_count"] < 2**63
    found["fd"] = capture
    sys.stdout.write("SI9B-STEP4-FD " + json.dumps(capture, sort_keys=True) + "\n")
    found["after"] = {
        "link-sbox": _names(gate),
        "link-attest": _names(attest),
    }
    found["post_serve"] = _names(world["state"])
    found["local"] = _names(local)
    return found


def _step4_exec_images(base: Path) -> dict[str, list[int]]:
    """Only the existing test world's fixed held/state identities, never private file bytes."""
    names = (
        "releases/INIT_INTENT",
        "trust/pins.json",
        "releases/INIT_BASIS",
        "state",
        "state/vault.tv1",
        "state/vault.tv1.prev",
        "state/vault.lock",
        "state/sbox.db",
    )
    images = {}
    for name in names:
        info = (base / name).lstat()
        assert info.st_uid == os.getuid()
        if name == "state":
            assert stat.S_ISDIR(info.st_mode)
            images[name] = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]
        else:
            assert stat.S_ISREG(info.st_mode)
            if name not in {"state/vault.tv1", "state/vault.tv1.prev"}:
                assert info.st_nlink == 1
            images[name] = [
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ]
    return images


def _step4_exec_capture(world: dict[str, Any], base: Path) -> dict[str, Any]:
    from trader_safebox.vault.state_binding import encode_binding  # noqa: PLC0415

    assert world["state"].resolve() == base.resolve() / "state"
    return {
        "base": str(base.resolve()),
        "images": _step4_exec_images(base),
        "binding": encode_binding(world["bound"].binding).decode("ascii"),
        "post_init": world["post_init"],
    }


def _step4_exec_orchestrator(captured: dict[str, Any]) -> dict[str, Any]:
    """Fresh exec re-verifies the SAME existing state before the unchanged fork/serve helper."""
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415
    from trader_safebox.vault.filekeys import derive_intake  # noqa: PLC0415
    from trader_safebox.vault.init_owner import verify_bound_state  # noqa: PLC0415
    from trader_safebox.vault.state_binding import encode_binding  # noqa: PLC0415
    from trader_safebox.vault.vaultkey import KeyIntake, VaultKey  # noqa: PLC0415

    assert type(captured) is dict
    assert set(captured) == {"base", "images", "binding", "post_init"}
    assert type(captured["base"]) is str
    base = Path(captured["base"])
    assert base.is_absolute()
    assert base.resolve() == base
    assert _step4_exec_images(base) == captured["images"], "STEP4_EXISTING_INPUT_CHANGED"
    assert _names(base / "state") == captured["post_init"]
    kat = json.loads((ROOT / _si9b_tables()["kat"][0]).read_text(encoding="utf-8"))
    key = VaultKey.parse(kat["tvk1"]["text"])  # Existing public KAT, not a serialized key.
    keys = derive_intake(KeyIntake(key, None, ()))
    key.wipe()
    paths = tuple(
        str(base / name)
        for name in (
            "releases/INIT_INTENT",
            "trust/pins.json",
            "releases/INIT_BASIS",
        )
    )
    descriptors: list[int] = []
    try:
        descriptors.extend(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC) for path in paths
        )
        bound = verify_bound_state(
            tuple(descriptors),
            keys,
            state=base / "state",
            uid=os.getuid(),
            clock=SystemClock(),
            owner=(os.getuid(), os.getgid()),
            paths=(paths[0], paths[1], paths[2]),
        )
    finally:
        for descriptor in descriptors:
            os.close(descriptor)
    assert encode_binding(bound.binding).decode("ascii") == captured["binding"]
    assert _step4_exec_images(base) == captured["images"], "STEP4_EXISTING_INPUT_CHANGED"
    assert _names(base / "state") == captured["post_init"]
    return _step4_serve({"state": base / "state", "trust": base / "trust", "bound": bound}, base)


def _step4_exec_serve(
    world: dict[str, Any], base: Path, *, captured: dict[str, Any] | None = None
) -> dict[str, Any]:
    from tests.unit.scaffold.test_hypothesis import run_bounded  # noqa: PLC0415

    original = _step4_exec_capture(world, base) if captured is None else captured
    raw = json.dumps(original, sort_keys=True, separators=(",", ":"))
    assert len(raw.encode("utf-8")) <= 16_384
    code = (
        "import importlib.util,json,sys\n"
        "from pathlib import Path\n"
        "root=Path(sys.argv[1]);sys.path[:0]=[str(root),str(root/'src')]\n"
        "p=root/'tests/unit/deploy/test_si9_route_b_controls.py'\n"
        "s=importlib.util.spec_from_file_location('step4_exact_exec',p)\n"
        "m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)\n"
        "try:\n"
        " result=m._step4_exec_orchestrator(json.loads(sys.argv[2]))\n"
        "except AssertionError as e:\n"
        " if str(e)!='STEP4_EXISTING_INPUT_CHANGED':raise\n"
        " sys.stderr.write('SI9B-STEP4-EXEC-REFUSED EXISTING_INPUT_CHANGED\\n')\n"
        " raise SystemExit(78)\n"
        "sys.stdout.write('SI9B-STEP4-EXEC '+json.dumps(result,sort_keys=True)+'\\n')\n"
    )
    done = run_bounded(
        [sys.executable, "-I", "-B", "-c", code, str(ROOT), raw],
        cwd=ROOT,
        env=dict(os.environ),
        timeout_s=90,
    )
    if done.returncode != 0:
        assert done.returncode == 78, "STEP4_EXEC_UNEXPECTED_FAILURE"
        assert done.stdout == "", "STEP4_EXEC_UNEXPECTED_FAILURE"
        assert done.stderr == "SI9B-STEP4-EXEC-REFUSED EXISTING_INPUT_CHANGED\n", (
            "STEP4_EXEC_UNEXPECTED_FAILURE"
        )
        raise AssertionError("STEP4_EXEC_EXISTING_INPUT_CHANGED")
    assert done.stderr == "", "STEP4_EXEC_UNEXPECTED_STDERR"
    assert len(done.stdout.encode("utf-8")) <= 65_536
    lines = done.stdout.splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("SI9B-STEP4-FD ")
    assert lines[1].startswith("SI9B-STEP4-EXEC ")
    served = json.loads(lines[1].removeprefix("SI9B-STEP4-EXEC "))
    assert type(served) is dict
    required = {"first_status", "word", "exit", "stderr", "fd", "after", "post_serve", "local"}
    assert required <= set(served) <= required | {"sockets", "state_serving", "killed"}
    assert type(served["first_status"]) is bool
    assert type(served["exit"]) is int
    assert served["word"] is None or type(served["word"]) is str
    assert "killed" not in served or served["killed"] is True
    for field in ("stderr", "post_serve", "local", "state_serving"):
        if field in served:
            assert type(served[field]) is list
            assert len(served[field]) <= 64
            assert all(type(name) is str and len(name) <= 1024 for name in served[field])
    for field in ("after", "sockets"):
        if field in served:
            assert type(served[field]) is dict
            assert set(served[field]) == {"link-sbox", "link-attest"}
            for names in served[field].values():
                assert type(names) is list
                assert len(names) <= 2
                assert all(type(name) is str and len(name) <= 128 for name in names)
    assert served["fd"] == json.loads(lines[0].removeprefix("SI9B-STEP4-FD "))
    assert type(served["fd"]) is dict
    assert set(served["fd"]) == {"soft", "hard", "open_count"}
    assert all(type(number) is int for number in served["fd"].values())
    sys.stdout.write(lines[0] + "\n")  # Only the bounded scalar record, never the input binding.
    return served


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux vault, fork, sockets and /proc")
def test_step4_kat_import_and_init_through_the_original_owners(tmp_path: Path) -> None:
    """Step 4 (a): the KAT legacy file imports with the pinned line and initializes BOUND."""
    tables = _si9b_tables()
    world = _step4_world(tmp_path)
    assert world["import_line"] == tables["import_line"]
    assert world["result"].state_id == world["bound"].binding.state_id
    assert world["result"].vault_generation >= 1
    assert (
        world["bound"].binding.pins_sha256
        == hashlib.sha256(b'{"format":1,"pins":{},"seq":1}').hexdigest()
    )
    assert "sbox.db" in world["post_init"]
    assert "sbox.db" not in world["post_import"]


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux vault, fork, sockets and /proc")
def test_step4_original_bound_serve_reaches_its_first_status_with_the_pinned_word(
    tmp_path: Path,
) -> None:
    """Step 4 (b), critique B1 / Root Q11: ending before the first status is a PRODUCT DEFECT."""
    tables = _si9b_tables()
    world = _step4_world(tmp_path)
    served = _step4_exec_serve(world, tmp_path)
    assert served["first_status"], "PRODUCT_DEFECT premature bound serve exit: " + json.dumps(
        served, default=str
    )
    assert served["word"] == tables["w_bound"] != "READY", json.dumps(served, default=str)
    sockets = {name: [socket] for name, socket in tables["sockets"].items()}
    assert served["sockets"] == sockets, json.dumps(served, default=str)
    assert served["exit"] == 0, json.dumps(served, default=str)
    assert "killed" not in served, json.dumps(served, default=str)
    assert served["after"] == {"link-sbox": [], "link-attest": []}  # graceful stop unlinked both


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux vault, fork, sockets and /proc")
def test_step4_state_name_pins_equal_the_measured_original_sets(tmp_path: Path) -> None:
    """The post-init and post-serve sb/state names are pinned ONLY from this measurement."""
    tables = _si9b_tables()
    world = _step4_world(tmp_path)
    served = _step4_exec_serve(world, tmp_path)
    assert served["first_status"] is True
    assert served["exit"] == 0
    assert "killed" not in served
    sys.stdout.write(
        "SI9B-STEP4-CURRENT-STATE "
        + json.dumps(
            {"serving": served["state_serving"], "stopped": served["post_serve"]},
            sort_keys=True,
        )
        + "\n"
    )
    measured = {"post_init_state": world["post_init"], "post_serve_state": served["post_serve"]}
    assert {name: tables[name] for name in measured} == measured, "STEP4_PINS " + json.dumps(
        measured
    )
    assert measured["post_init_state"] != measured["post_serve_state"]


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux fork, descriptors and /proc")
def test_step4_owned_descriptor_pressure_reaches_original_fd_headroom_refusal(
    tmp_path: Path,
) -> None:
    """Controlled fork inheritance, not an attribution of the historical whole-run failure."""
    world = _step4_world(tmp_path)
    owned: list[int] = []
    try:
        for _ in range(128):
            owned.extend(os.pipe())
        assert len(owned) == 256
        served = _step4_serve(world, tmp_path)
        assert served["fd"]["open_count"] >= len(owned) + 3
        assert served["first_status"] is False
        assert served["word"] is None
        assert served["exit"] == 1
        assert "SELFTEST_FAILED FD_HEADROOM" in served["stderr"]
        assert served["after"] == {"link-sbox": [], "link-attest": []}
        assert served["post_serve"] == world["post_init"]
    finally:
        for descriptor in owned:
            os.close(descriptor)


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux exec, fork and existing state")
def test_step4_clean_exec_serves_same_state_under_owned_descriptor_pressure(tmp_path: Path) -> None:
    from trader_safebox.selftest import FD_FREE_MIN, NOFILE  # noqa: PLC0415

    world = _step4_world(tmp_path)
    tables = _si9b_tables()
    owned: list[int] = []
    try:
        for _ in range(128):
            owned.extend(os.pipe())
        assert len(owned) == 256
        served = _step4_exec_serve(world, tmp_path)
        assert NOFILE - served["fd"]["open_count"] >= FD_FREE_MIN
        for descriptor in owned:
            os.fstat(descriptor)  # Parent-owned, still held after exec.
        assert served["first_status"] is True
        assert served["word"] == tables["w_bound"] != "READY"
        assert served["sockets"] == {name: [socket] for name, socket in tables["sockets"].items()}
        assert served["exit"] == 0
        assert "killed" not in served
        assert served["after"] == {"link-sbox": [], "link-attest": []}
        assert {
            "post_init_state": world["post_init"],
            "post_serve_state": served["post_serve"],
        } == {name: tables[name] for name in ("post_init_state", "post_serve_state")}
        assert served["post_serve"] != world["post_init"]
    finally:
        for descriptor in owned:
            os.close(descriptor)


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux exec and original held inodes")
def test_step4_clean_exec_refuses_same_byte_held_inode_replacement_before_bootstrap(
    tmp_path: Path,
) -> None:
    world = _step4_world(tmp_path)
    captured = _step4_exec_capture(world, tmp_path)
    path = tmp_path / "releases/INIT_BASIS"
    original = path.read_bytes()  # Public test INIT_BASIS, never a key or production record.
    replacement = tmp_path / "same-byte-held"
    replacement.write_bytes(original)
    replacement.chmod(0o400)
    Path(replacement).replace(path)
    assert path.read_bytes() == original
    changed = _step4_exec_images(tmp_path)
    assert changed["releases/INIT_BASIS"][1] != captured["images"]["releases/INIT_BASIS"][1]
    assert {name: image for name, image in changed.items() if name != "releases/INIT_BASIS"} == {
        name: image for name, image in captured["images"].items() if name != "releases/INIT_BASIS"
    }
    with pytest.raises(AssertionError, match=r"^STEP4_EXEC_EXISTING_INPUT_CHANGED$"):
        _step4_exec_serve(world, tmp_path, captured=captured)
    assert _step4_exec_images(tmp_path) == changed
    assert _names(world["state"]) == world["post_init"]
    assert not (tmp_path / "local").exists()
    assert not (tmp_path / "link-sbox").exists()
    assert not (tmp_path / "link-attest").exists()


# --- DATA: the pinned prepare/retire over an in-memory tree (RB-SOURCE-1; never a kernel fact) ---


class _Stat(NamedTuple):
    st_dev: int
    st_ino: int
    st_mode: int
    st_uid: int
    st_gid: int
    st_nlink: int
    st_size: int
    st_mtime_ns: int
    st_ctime_ns: int


class _Vfs(NamedTuple):
    f_bavail: int
    f_frsize: int


class _Node:
    """One in-memory inode (DATA)."""

    def __init__(self, ino: int, mode: int, owner: tuple[int, int], stamp: int) -> None:
        self.ino = ino
        self.mode = mode
        self.uid, self.gid = owner
        self.mtime = stamp
        self.ctime = stamp
        self.data = bytearray()
        self.children: dict[str, _Node] = {}


class _FakeOs:
    """An in-memory no-follow tree serving exactly the calls the pinned native functions make
    (DATA only: never a kernel, a native filesystem fact or Root authority). A name change
    touches its parent's mtime/ctime like the kernel; every native state change is logged."""

    O_RDONLY = 0
    O_WRONLY = 1
    O_CREAT = 0o100
    O_EXCL = 0o200
    O_NONBLOCK = 0o4000
    O_DIRECTORY = 0o200000
    O_NOFOLLOW = 0o400000
    O_CLOEXEC = 0o2000000
    TFD_CLOEXEC = 0o2000000
    TFD_NONBLOCK = 0o4000

    def __init__(self) -> None:
        self.stamp = 1_700_000_000_000_000_000
        self.inodes = 100
        self.next_fd = 2
        self.root = self.node(stat.S_IFDIR | 0o755, (0, 0))
        self.files: dict[int, tuple[_Node, list[int]]] = {}
        self.timers: dict[int, int] = {}
        self.effects: list[str] = []

    def tick(self) -> int:
        self.stamp += 1_000_003
        return self.stamp

    def node(self, mode: int, owner: tuple[int, int]) -> _Node:
        self.inodes += 1
        return _Node(self.inodes, mode, owner, self.tick())

    def parent(self, path: str, dir_fd: int | None) -> tuple[_Node, str]:
        if path.startswith("/"):
            here, parts = self.root, path[1:].split("/")
        elif dir_fd is None:
            raise FileNotFoundError(errno.ENOENT, path)
        else:
            here, parts = self.files[dir_fd][0], path.split("/")
        for part in parts[:-1]:
            if part not in here.children:
                raise FileNotFoundError(errno.ENOENT, path)
            here = here.children[part]
            if not stat.S_ISDIR(here.mode):
                raise NotADirectoryError(errno.ENOTDIR, path)
        return here, parts[-1]

    def lookup(self, path: str, dir_fd: int | None = None) -> _Node:
        parent, name = self.parent(path, dir_fd)
        if name not in parent.children:
            raise FileNotFoundError(errno.ENOENT, path)
        return parent.children[name]

    def result(self, found: _Node) -> _Stat:
        folder = stat.S_ISDIR(found.mode)
        links = 2 + sum(stat.S_ISDIR(c.mode) for c in found.children.values()) if folder else 1
        size = 4096 if folder else len(found.data)
        return _Stat(
            _DEV, found.ino, found.mode, found.uid, found.gid, links, size, found.mtime, found.ctime
        )

    def hold(self, found: _Node) -> int:
        self.next_fd += 1
        self.files[self.next_fd] = (found, [0])
        return self.next_fd

    # The native calls.
    def stat(self, path: str, *, dir_fd: int | None = None, follow_symlinks: bool = True) -> _Stat:
        assert follow_symlinks is False
        return self.result(self.lookup(path, dir_fd))

    def fstat(self, fd: int) -> _Stat:
        return self.result(self.files[fd][0])

    def open(self, path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        parent, name = self.parent(path, dir_fd)
        found = parent.children.get(name)
        if flags & self.O_CREAT:
            if found is not None:
                raise FileExistsError(errno.EEXIST, path)
            found = self.add(parent, name, stat.S_IFREG | mode, (0, 0))
            self.effects.append("create " + name)
        elif found is None:
            raise FileNotFoundError(errno.ENOENT, path)
        if flags & self.O_DIRECTORY and not stat.S_ISDIR(found.mode):
            raise NotADirectoryError(errno.ENOTDIR, path)
        return self.hold(found)

    def close(self, fd: int) -> None:
        if self.files.pop(fd, None) is None and self.timers.pop(fd, None) is None:
            raise OSError(errno.EBADF, "not open")

    def listdir(self, fd: int) -> list[str]:
        return list(self.files[fd][0].children)

    def read(self, fd: int, size: int) -> bytes:
        found, offset = self.files[fd]
        block = bytes(found.data[offset[0] : offset[0] + size])
        offset[0] += len(block)
        return block

    def write(self, fd: int, data: memoryview) -> int:
        found = self.files[fd][0]
        found.data.extend(bytes(data))
        found.mtime = found.ctime = self.tick()
        self.effects.append(f"write {found.ino}")
        return len(data)

    def mkdir(self, path: str, mode: int = 0o777, *, dir_fd: int | None = None) -> None:
        parent, name = self.parent(path, dir_fd)
        if name in parent.children:
            raise FileExistsError(errno.EEXIST, path)
        self.add(parent, name, stat.S_IFDIR | mode, (0, 0))
        self.effects.append("mkdir " + name)

    def fchown(self, fd: int, uid: int, gid: int) -> None:
        found = self.files[fd][0]
        found.uid, found.gid, found.ctime = uid, gid, self.tick()
        self.effects.append(f"chown {found.ino}")

    def fchmod(self, fd: int, mode: int) -> None:
        found = self.files[fd][0]
        found.mode, found.ctime = stat.S_IFMT(found.mode) | mode, self.tick()
        self.effects.append(f"chmod {found.ino}")

    def fsync(self, fd: int) -> None:
        self.effects.append(f"fsync {self.files[fd][0].ino}")

    def unlink(self, path: str, *, dir_fd: int | None = None) -> None:
        parent, name = self.parent(path, dir_fd)
        if stat.S_ISDIR(self.lookup(path, dir_fd).mode):
            raise IsADirectoryError(errno.EISDIR, path)
        self.drop(parent, name)
        self.effects.append("unlink " + name)

    def rmdir(self, path: str, *, dir_fd: int | None = None) -> None:
        parent, name = self.parent(path, dir_fd)
        found = self.lookup(path, dir_fd)
        if not stat.S_ISDIR(found.mode):
            raise NotADirectoryError(errno.ENOTDIR, path)
        if found.children:
            raise OSError(errno.ENOTEMPTY, path)
        self.drop(parent, name)
        self.effects.append("rmdir " + name)

    def statvfs(self, _path: str) -> _Vfs:
        return _Vfs(1 << 40, 4096)

    @staticmethod
    def getresuid() -> tuple[int, int, int]:
        return (0, 0, 0)

    def timerfd_create(self, _clock: int, *, flags: int = 0) -> int:
        assert flags == self.TFD_CLOEXEC | self.TFD_NONBLOCK
        self.next_fd += 1
        self.timers[self.next_fd] = 0
        return self.next_fd

    def timerfd_settime_ns(self, fd: int, *, initial: int, interval: int) -> None:
        assert interval == 0
        self.timers[fd] = initial

    def timerfd_gettime_ns(self, fd: int) -> tuple[int, int]:
        return (max(0, self.timers[fd] - 1_000_000), 0)

    # The user's and the roles' acts (never native effects).
    def add(self, parent: _Node, name: str, mode: int, owner: tuple[int, int]) -> _Node:
        child = self.node(mode, owner)
        parent.children[name] = child
        parent.mtime = parent.ctime = self.tick()
        return child

    def drop(self, parent: _Node, name: str) -> _Node:
        child = parent.children.pop(name)
        parent.mtime = parent.ctime = self.tick()
        return child

    def put(self, path: str, mode: int, owner: tuple[int, int], data: bytes = b"") -> _Node:
        parent, name = self.parent(path, None)
        assert name not in parent.children
        child = self.add(parent, name, mode, owner)
        child.data.extend(data)
        return child

    def snapshot(self) -> dict[str, tuple[int, int, int, int, int, int, bytes]]:
        found: dict[str, tuple[int, int, int, int, int, int, bytes]] = {}

        def walk(here: _Node, rel: str) -> None:
            for name, child in here.children.items():
                key = rel + "/" + name
                found[key] = (
                    child.ino,
                    child.mode,
                    child.uid,
                    child.gid,
                    child.mtime,
                    child.ctime,
                    bytes(child.data),
                )
                walk(child, key)

        walk(self.root, "")
        return found


class _FakeProc:
    """The gather's two /proc reads (DATA): trader-test's uid map and MemAvailable."""

    def __init__(self, raw: str) -> None:
        self.raw = raw

    def open(self, mode: str) -> io.BytesIO:
        assert (self.raw, mode) == ("/proc/self/uid_map", "rb")
        return io.BytesIO(b"         0      32768 1878523903\n")

    def read_bytes(self) -> bytes:
        assert self.raw == "/proc/meminfo"
        return b"MemTotal:       16000000 kB\nMemAvailable:    9000000 kB\n"


class _FakeTime:
    CLOCK_MONOTONIC = 1


def _fake_native(fs: _FakeOs) -> dict[str, Any]:
    """The pinned native functions compiled like the harness (the same nodes, compile flag and
    closed names) over the in-memory tree instead of the kernel: DATA, never native evidence."""
    nodes = [
        node for node in _tree().body if isinstance(node, ast.FunctionDef) and node.name in _NATIVE
    ]
    assert len(nodes) == len(_NATIVE)
    flags = __import__("__future__").annotations.compiler_flag
    code = compile(
        ast.Module(body=list[ast.stmt](nodes), type_ignores=[]), __file__, "exec", flags=flags
    )
    namespace: dict[str, Any] = {
        "__builtins__": __import__("builtins"),
        "ROOT": ROOT,
        "Path": _FakeProc,
        "os": fs,
        "stat": stat,
        "json": json,
        "hashlib": hashlib,
        "sys": sys,
        "time": _FakeTime,
        "re": re,
    }
    assert set(namespace) == _NAMESPACE
    exec(code, namespace)  # noqa: S102 -- The exact pinned native functions over DATA only.
    return namespace


def _fake_route(*, opaque_retired: bool = True) -> tuple[_FakeOs, dict[str, Any], dict[str, Any]]:
    """trader-test /data with the user's transfer, the pinned si9b-prepare's own run (PREPARED,
    its creation record written by the original owner) and the accepted transitions to O6 as
    the roles and RouterOS leave them (producer-shaped names, FRESH's measured mode)."""
    tables = _TEST_TABLES
    fs = _FakeOs()
    transfer = (1000, 1000)
    box = "/data/" + tables["xfer"]
    fs.put("/data", stat.S_IFDIR | 0o750, transfer)
    fs.put(box, stat.S_IFDIR | 0o755, transfer)
    fs.put(box + "/" + tables["tar"], stat.S_IFREG | 0o644, transfer, b"tar" * 64)
    fs.put(box + "/kit", stat.S_IFDIR | 0o755, transfer)
    for name in tables["kit_stage1"]:
        fs.put(box + "/kit/" + name, stat.S_IFREG | 0o644, transfer, b"# " + name.encode() + b"\n")
    native = _fake_native(fs)
    prepared = native["_si9b_prepare"](tables)
    assert prepared["outcome"] == "PREPARED", prepared["failure"]
    for name in tables["kit"]:
        if name not in tables["kit_stage1"]:
            fs.put(
                box + "/kit/" + name, stat.S_IFREG | 0o644, transfer, b"# " + name.encode() + b"\n"
            )
    transfer_capture = native["_si9b_gather"](tables)
    six = _synthetic(6, socket_left=True)["census"]
    for rel in sorted(six, key=lambda item: (item.count("/"), item)):
        row = six[rel]
        try:
            fs.lookup("/data/" + rel)
        except FileNotFoundError:
            ident = row["id"]
            body = row["text"].encode("ascii") if "text" in row else bytes(ident[6])
            fs.put("/data/" + rel, ident[2], (ident[3], ident[4]), body * stat.S_ISREG(ident[2]))
    observed = native["_si9b_gather"](tables)
    assert observed["words"] == {name: allowed[-1] for name, allowed in _O6.items()}
    # The actuator unit receives an already authenticated channel at its caller boundary.
    # These are actual original fake-native captures, not a boolean or a native/operator ACK.
    acceptance = {
        "phase": "RETIRE_O6",
        "owned_sha256": hashlib.sha256(
            observed["census"]["si9b/owned.json"]["text"].encode()
        ).hexdigest(),
        "transfer": native["_si9b_capture_ids"](transfer_capture),
        "o6": native["_si9b_capture_ids"](observed),
        "kit_json": json.dumps(
            {
                "files": {
                    name: hashlib.sha256(b"# " + name.encode() + b"\n").hexdigest()
                    for name in tables["kit"]
                }
            }
        ),
    }
    assert native["_si9b_owned"](tables, observed, acceptance) == []
    if opaque_retired:
        # User/KIT cleanup is a separate owner: this models its exact known absence only.
        fs.drop(fs.lookup("/data"), tables["opaque_root"])
    fs.effects.clear()
    return fs, native, acceptance


def test_retire_removes_the_genuine_owned_route_after_joining_prepares_record() -> None:
    """Positive control: prepare's own tree with every accepted transition to O6 retires."""
    fs, native, acceptance = _fake_route()
    before = native["_si9b_gather"](_TEST_TABLES)
    present = sorted(rel for rel, row in before["census"].items() if row is not None)
    body = native["_si9b_retire"](_TEST_TABLES, acceptance)
    assert (body["outcome"], body["foreign"], body["retained"]) == ("RETIRED", [], [])
    assert body["absent"] == [True, True, True]
    assert body["before"] == before
    assert body["removed"] == len(present)
    assert fs.lookup("/data").children == {}
    removals = [effect for effect in fs.effects if effect.startswith(("unlink ", "rmdir "))]
    assert len(removals) == len(present)
    assert removals[-3:] == ["rmdir si9b-xfer", "unlink owned.json", "rmdir si9b"]


def test_retire_refuses_a_same_shape_replacement_before_any_effect_and_keeps_it() -> None:
    """Hostile control (RB-SOURCE-1): ws-out replaced by a same-shape tree before retire."""
    fs, native, acceptance = _fake_route()
    shape = native["_si9b_gather"](_TEST_TABLES)
    layout, data = fs.lookup("/data/si9b"), fs.lookup("/data")
    original = fs.drop(layout, "ws-out")
    data.children["aside"] = original  # the original kept, renamed out of the layout
    data.mtime = data.ctime = fs.tick()
    fs.put("/data/si9b/ws-out", original.mode, (original.uid, original.gid))
    for name, child in original.children.items():
        fs.put("/data/si9b/ws-out/" + name, child.mode, (child.uid, child.gid), bytes(child.data))
    replaced = native["_si9b_gather"](_TEST_TABLES)
    assert replaced["words"] == shape["words"]  # the same shape: a classifier alone adopts it
    assert replaced["census"]["si9b/ws-out"]["id"][1] != shape["census"]["si9b/ws-out"]["id"][1]
    kept = fs.snapshot()
    body = native["_si9b_retire"](_TEST_TABLES, acceptance)
    assert body["outcome"] == "SI9B_RETIRE_REFUSED"
    assert body["foreign"] == ["si9b", "si9b/ws-out", "si9b/ws-out/bench.identity"]
    assert body["removed"] == 0
    assert body["retained"] == sorted(r for r, row in replaced["census"].items() if row is not None)
    assert body["absent"] == [False, False, True]
    assert body["before"] == replaced
    assert fs.effects == []  # no unlink, rmdir, create, write, chown, chmod or fsync
    assert fs.snapshot() == kept  # the foreign tree and the original aside exactly as found


def test_grow_rows_are_the_cumulative_accepted_transitions_of_the_recorded_rows() -> None:
    tables = _si9b_tables()
    kinds = {"ID5_NEW": "ID5", "ID5_FREE": "ID5", "ID5_MTIME": "ID5", "FRESH": "FRESH"}
    rows = {rel for rel, *_ in tables["rows"]}
    cumulative: dict[str, str] = {}
    for rules in _SI9B_TRANSITIONS.values():
        for key, kind in rules.items():
            rel = key.removeprefix("si9b/")
            if rel in rows:
                cumulative[rel] = kinds[kind]
            else:  # a name born after prepare: inside a recorded growth row
                assert any(rel.startswith(root + "/") for root in tables["grow"]), key
    assert tables["grow"] == cumulative
    assert tables["custody"]["record"] == [0, 0, 0o400]
    assert ["si9b/owned\\.json", "text"] in tables["public"]


@pytest.mark.parametrize("name", ["si9b-sbun", "si9b-sbrw", "si9b-sb"])
@pytest.mark.parametrize("change", ["mode", "source"])
def test_table_judge_refuses_a_stacked_duplicate_destination_before_any_lookup(
    name: str, change: str
) -> None:
    """RB-SOURCE-2: a foreign /data/si-out row stacked before the expected one."""
    o0 = _synthetic(0)
    shas = _image_shas()
    text = _u2(o0, shas)
    source, mode = _SI9B_MOUNT_LISTS[name]["/data/si-out"]
    other = (source, "ro" if mode == "rw" else "rw") if change == "mode" else ("ws-si", mode)
    line = next(row for row in _list_table(name) if " /data/si-out " in row)
    stacked = _mount(39, 24, "259:3", "/test/data/si9b/" + other[0], "/data/si-out", other[1])
    begin = f"SI9B-LOG-WINDOW-BEGIN {_R8} U2 {name}\n"
    end = f"SI9B-LOG-WINDOW-END {_R8} U2 {name} lines "
    assert text.count(begin) == 1
    head, marker, tail = text.partition(begin)
    window, mark, rest = tail.partition(end)
    assert mark == end
    healthy = "SI9B-MI " + line + "\n"
    assert window.count(healthy) == 1
    extra = "SI9B-MI " + stacked + "\n 12:00:01 container,info "
    count, suffix = rest.split("\n", 1)
    damaged = (
        head
        + marker
        + window.replace(healthy, extra + healthy, 1)
        + mark
        + str(int(count) + 1)
        + "\n"
        + suffix
    )
    table = _si9b_tokens(_si9b_windows(damaged)["U2 " + name][-1], "SI9B-MI ")
    assert _si9b_mount_verdicts(table) == _SI9B_VERDICTS[name]  # the whole-table answers hide it
    assert _si9b_table_findings(damaged, o0, shas) == [
        f"{name}: /data/si-out is mounted more than once"
    ]
    restored = damaged.replace(extra + healthy, healthy, 1).replace(
        end + str(int(count) + 1) + "\n", end + count + "\n", 1
    )
    assert restored == text
    assert _si9b_table_findings(restored, o0, shas) == []


@pytest.mark.parametrize(
    "damage", ["extra_stderr", "stdout", "duplicate", "missing", "reordered", "wrong_status"]
)
def test_u6_original_init_stderr_is_exact_and_restores(damage: str) -> None:
    evidence = _route_evidence()
    text = evidence["transcripts"]["U6"].decode("utf-8")
    assert _si9b_u6_stderr_findings(text) == []
    changes = {
        "extra_stderr": ("IMAGE operation refused", "IMAGE operation refused\nUNEXPECTED FAILURE"),
        "stdout": ("SI9B-U6-STDOUT-END", "UNEXPECTED STDOUT\nSI9B-U6-STDOUT-END"),
        "duplicate": ("SI9B-U6-STDERR-BEGIN", "SI9B-U6-STDERR-BEGIN\nSI9B-U6-STDERR-BEGIN"),
        "missing": ("SI9B-U6-STDERR-END", "SI9B-UNFRAMED"),
        "reordered": ("SI9B-U6-STDERR-BEGIN", "SI9B-U6-STDOUT-BEGIN"),
        "wrong_status": ("SI9B-EXIT init 78", "SI9B-EXIT init 0"),
    }
    before, after = changes[damage]
    assert _si9b_u6_stderr_findings(text.replace(before, after))
    assert _si9b_u6_stderr_findings(text) == []


@pytest.mark.parametrize("damage", ["nonzero", "missing", "multiple", "early", "extra_error"])
def test_probe_requires_original_child_wait_result_without_container_exit_claim(
    damage: str,
) -> None:
    lines = ["SI9B-PROBE-BEGIN", "SI9B-ID uid=0", "SI9B-PROBE-END", "SI9B-PROBE-RESULT child 0"]
    assert _si9b_probe_result_findings(lines) == []
    changed = list(lines)
    if damage == "nonzero":
        changed[-1] = "SI9B-PROBE-RESULT child 143"
    elif damage == "missing":
        changed.pop()
    elif damage == "multiple":
        changed.append(changed[-1])
    elif damage == "early":
        changed[-2], changed[-1] = changed[-1], changed[-2]
    else:
        changed.insert(2, "unexpected producer error")
    assert _si9b_probe_result_findings(changed)
    assert _si9b_probe_result_findings(lines) == []


@pytest.mark.parametrize(
    "damage",
    [
        "phase",
        "source",
        "unknown",
        "bool_identity",
        "stage1_hash",
        "carrier_target",
        "late_identity",
    ],
)
def test_closed_root_acceptance_refuses_each_changed_bound_data_and_restores(damage: str) -> None:
    evidence = _route_evidence()
    raw = evidence["acceptance_json"]
    original = _si9b_acceptance(raw, "si9b-observe", evidence["source_files"])
    assert original is not None
    body = json.loads(raw)
    if damage == "phase":
        body["phase"] = "RETIRE_O6"
    elif damage == "source":
        body["source"]["files"]["scripts/linux_gate.py"] = "f" * 64
    elif damage == "unknown":
        body["ready"] = True
    elif damage == "bool_identity":
        body["transfer"]["data"][0] = True
    elif damage == "stage1_hash":
        final = json.loads(body["kit_json"])
        final["stage1_sha256"] = "f" * 64
        body["kit_json"] = json.dumps(final)
    elif damage == "carrier_target":
        cleanup = json.loads(body["cleanup_json"])
        cleanup["carrier"]["container"]["name"] = "trader-vps"
        body["cleanup_json"] = json.dumps(cleanup)
    else:
        path = _TEST_TABLES["opaque_root"]
        body["transfer"]["census"][path][1] += 1
    changed = json.dumps(body, sort_keys=True, separators=(",", ":"))
    with pytest.raises(AssertionError):
        _si9b_acceptance(changed, "si9b-observe", evidence["source_files"])
    assert _si9b_acceptance(raw, "si9b-observe", evidence["source_files"]) == original


@pytest.mark.parametrize("damage", ["missing", "count", "duplicate", "unknown", "truncated"])
def test_u2_complete_original_log_windows_refuse_each_loss_and_restore(damage: str) -> None:
    text = _route_evidence()["transcripts"]["U2"].decode()
    windows, findings = _si9b_u2_log_windows(text)
    assert findings == []
    assert len(windows) == len(_SI9B_MOUNT_LISTS)
    lines = text.splitlines()
    if damage == "missing":
        lines.pop(0)
    elif damage == "count":
        at = next(i for i, line in enumerate(lines) if line.startswith("SI9B-LOG-WINDOW-END "))
        lines[at] = lines[at].rsplit(" ", 1)[0] + " 0"
    elif damage == "duplicate":
        lines += lines
    elif damage == "unknown":
        lines[0] = lines[0].replace("si9b-ws", "si9b-foreign")
    else:
        lines.pop()
    assert _si9b_u2_log_windows("\n".join(lines))[1]
    assert _si9b_u2_log_windows(text) == (windows, [])


@pytest.mark.parametrize("damage", ["late_leaf", "no_capture", "opaque_present"])
def test_native_retire_preserves_late_foreign_or_uncertain_objects_before_first_effect(
    damage: str,
) -> None:
    fs, native, acceptance = _fake_route(opaque_retired=damage != "opaque_present")
    if damage == "late_leaf":
        parent = fs.lookup("/data/si9b/ws-out")
        original = fs.drop(parent, "bench.identity")
        fs.put(
            "/data/si9b/ws-out/bench.identity",
            original.mode,
            (original.uid, original.gid),
            bytes(original.data),
        )
    before = fs.snapshot()
    fs.effects.clear()
    body = native["_si9b_retire"](_TEST_TABLES, None if damage == "no_capture" else acceptance)
    assert body["outcome"] == "SI9B_RETIRE_REFUSED"
    assert body["removed"] == 0
    assert body["foreign"]
    assert fs.effects == []
    assert fs.snapshot() == before


@pytest.mark.parametrize(
    "damage", ["healthy", "nonzero", "killed", "missing", "multiple", "extra_error"]
)
def test_actual_probe_wrapper_waits_its_owned_child_and_refuses_bad_completion(damage: str) -> None:
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415 -- Existing functional bound, not a runtime policy.
    from tests.unit.scaffold.test_hypothesis import run_bounded  # noqa: PLC0415 -- Existing own-session child reap; no new runner.

    original = _si9b_tables()["tools"]["probe.sh"]
    start = original.index("(\n") + 2
    stop = original.index(") &\nprobe_pid=$!")
    # Only the child workload is isolated here; the actual source-owned PID/wait/report suffix
    # runs unchanged. Full original metadata/sleep content is pinned separately, not exercised here.
    child = "printf 'SI9B-PROBE-BEGIN\\nSI9B-PROBE-END\\n'\n"
    child += "exit 23\n" if damage == "nonzero" else "exit 0\n"
    if damage == "extra_error":
        child = "printf 'SI9B-PROBE-BEGIN\\nUNEXPECTED ERROR\\nSI9B-PROBE-END\\n'\nexit 0\n"
    if damage == "killed":
        child = "exec sleep 60\n"
    program = original[:start] + child + original[stop:]
    if damage == "killed":
        program = program.replace("probe_pid=$!\n", 'probe_pid=$!\nkill -TERM "$probe_pid"\n', 1)
    elif damage == "missing":
        program = program.replace('printf "SI9B-PROBE-RESULT child %s\\n" "$probe_rc"', ":", 1)
    elif damage == "multiple":
        line = 'printf "SI9B-PROBE-RESULT child %s\\n" "$probe_rc"'
        program = program.replace(line, line + "\n" + line, 1)
    result = run_bounded(
        ["/bin/sh", "-c", program],
        cwd=ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    findings = _si9b_probe_result_findings(result.stdout.splitlines())
    if damage == "healthy":
        assert result.returncode == 0
        assert findings == []
    else:
        assert findings
        if damage == "nonzero":
            assert result.returncode == 23
            assert "SI9B-PROBE-RESULT child 23" in result.stdout
        elif damage == "killed":
            assert result.returncode != 0
            assert "SI9B-PROBE-RESULT child 0" not in result.stdout


@pytest.mark.parametrize(
    "damage", ["healthy", "unknown_slot", "previous", "owner", "mode", "unaccepted"]
)
def test_extra_q3_capture_requires_original_previous_and_accepted_transfer(damage: str) -> None:
    evidence = _route_evidence()
    captured = _synthetic(0)
    final_rows = _synthetic(1)["census"]
    captured["census"].update(
        {name: row for name, row in final_rows.items() if name.startswith(_TEST_TABLES["xfer"])}
    )
    captured["words"] = _si9b_classify(_TEST_TABLES, captured["census"])
    receipt = {
        "format": _TEST_TABLES["receipt_format"],
        "case": "si9b-observe",
        "outcome": "OBSERVED",
        "observation": captured,
    }
    evidence["reports"]["Q3-U2"] = receipt
    original = _si9b_judge(evidence, _TEST_TABLES)
    assert original["verdict"] == "GREEN", original
    assert "Q3-U2" in original["bound"]
    if damage == "healthy":
        return
    if damage == "unknown_slot":
        evidence["reports"]["Q3-U10"] = evidence["reports"].pop("Q3-U2")
    elif damage == "previous":
        del evidence["reports"]["O0"]
    elif damage == "owner":
        captured["census"]["si9b-xfer/kit/02-probe.rsc"]["id"][1] += 1
    elif damage == "mode":
        captured["census"]["si9b-9d92eeda"]["id"][2] = stat.S_IFDIR | 0o777
        captured["words"] = _si9b_classify(_TEST_TABLES, captured["census"])
    else:
        del evidence["acceptance_json"]
    assert _si9b_judge(evidence, _TEST_TABLES)["verdict"] != "GREEN"


def test_si9_route_b_controls_pins_its_subject_constants() -> None:
    # Local import, as the descriptor-pressure test does: this module is also exec'd as the
    # step4 child script, which must not import trader_safebox at module level.
    from trader_safebox.selftest import FD_FREE_MIN, NOFILE  # noqa: PLC0415

    assert FD_FREE_MIN == 900
    assert NOFILE == 1024
    assert adv12_keyowner.BASE_MODE == 493
    assert adv12_keyowner.EXPORT_MODE == 292
    assert adv12_keyowner.FROZEN_KEY_MISSING == "FROZEN_KEY_MISSING"
    assert adv12_keyowner.HELD_EXPORT_TRANSPORT == "HELD_EXPORT_TRANSPORT_REFUSED"
    assert adv12_keyowner.IDENTITY_FORMAT == "trader.adv12-identity.v1"
    assert adv12_keyowner.KEY_BYTES == 32
    assert adv12_keyowner.RECORD_MODE == 256
    assert adv12_pins.EXPORT_MODE == 292
    assert adv12_pins.HELD_BENCH_TRANSPORT == "HELD_BENCH_TRANSPORT_REFUSED"
    assert adv12_pins.RECORD_MODE == 256
    assert adv12_pins.TRUST_MODE == 448
    assert sbox_health.WORDS == ("READY", "KEY_MISSING", "UNRESTORED", "HALT", "LIVE_OFF")
