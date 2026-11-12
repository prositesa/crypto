"""FN32 pure restore plan tests: goldens, an exact refusal table and source mutants.

Every control runs the model on a concrete input and compares the actual output. Each guard has
at least one source mutant that must turn its control RED (AGENTS lesson 81): the mutant is the
real module source with one exact text replacement, imported from a temporary file.

The contents follow P17 AMENDMENT 3: a ``.tbk1`` restores the daily snapshot (exactly one entry,
its file name not bound yet) and the optional archive manifests; vault.tv1, the portal leaf key
and certificate and the CA key are never restored from it. The daily-snapshot file names below
are neutral fixture names, not the FN27 producer's names.
"""

import ast
import dataclasses
import hashlib
import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import restore_plan

_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "restore_plan.py"
_BACKUP_ID = "bk-20261112-01"
_OTHER_ID = "bk-20261112-02"
_GOLDEN_DIGEST = "0898044c4a589786d7cfee66046e10aafaff8aa0d2ce1bdbc034338d0d0a48d5"
_GOLDEN_PHRASE = "RESTORE bk-20261112-01 0898044c4a58"
_STEPS = (
    "STOP_ENTRIES",
    "STOP_CORE",
    "RESTORE_FILES",
    "START_CORE",
    "RECONCILE",
    "RESUME_ENTRIES_ALLOWED",
)
_RESTORED = ("DAILY_SNAPSHOT", "ARCHIVE_MANIFESTS")
_REQUIRED = ("DAILY_SNAPSHOT",)
_NEVER = (
    "BRAIN_LOGINS",
    "ARCHIVE",
    "TAPE",
    "VAULT_TV1",
    "PORTAL_CA_KEY",
    "PORTAL_LEAF_KEY",
    "PORTAL_LEAF_CERT",
)
# Neutral fixture names: no FN27 snapshot producer exists yet, so no real name is bound.
_DAILY_A = "snapshot/daily/fixture-a"
_DAILY_B = "snapshot/daily/fixture-b"
_STAGE1 = "archive/manifests/stage1.tsv"
_STAGE2 = "archive/manifests/stage2.tsv"
_STAGE3 = "archive/manifests/stage3.tsv"
_STAGEDAILY = "archive/manifests/stagedaily.summary.json"
_VAULT = "vault/vault.tv1"
_LEAF_KEY = "portal/leaf.key"
_LEAF_CERT = "portal/leaf.crt"
# The files the archive mirror writes under /data/archive/manifests (.cache/archive/mirror.py
# stage_file: stage<N> with .tsv, .summary.json, .complete or .retry; CLI stages 1, 2, daily).
_ARCHIVE_MANIFESTS = (
    "archive/manifests/stage1.tsv",
    "archive/manifests/stage1.summary.json",
    "archive/manifests/stage1.complete",
    "archive/manifests/stage1.retry",
    "archive/manifests/stage2.tsv",
    "archive/manifests/stagedaily.summary.json",
)
_NOT_ARCHIVE_MANIFESTS = (
    "archive/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-10.zip",
    "archive/manifests/stage1.tsv.tmp",
    "archive/manifests/stage0.tsv",
    "archive/manifests/notes.txt",
    "archive/manifests/sub/stage1.tsv",
    "archive/manifests",
    "archive/data/stage1.tsv",
    "archive/stage1.tsv",
    "archive/mirror.log",
    "brain/manifests/stage1.tsv",
    "tape/manifests/stage1.tsv",
)
# The .tbk1 header carries release_major/minor/patch as u16 fields (slice r2a).
_U16_RELEASES = ("0.0.0", "0.3.65535", "65535.0.0", "0.65535.0", "65535.65535.65535")
_OVER_U16_RELEASES = ("0.3.65536", "65536.0.0", "0.65536.0", "99999.99999.99999")
# The amended contract sentences each docstring must keep (whitespace-normalised).
_RESUME_RULES = (
    (
        "RestoreStep",
        (
            "RESUME_ENTRIES_ALLOWED applies only after a MATCH reconcile.",
            "A reconciliation mismatch is a HUMAN-only stop",
            "The steps are DATA: they open no entry and grant no authority.",
        ),
    ),
    (
        "RestoreSequence",
        (
            "RESUME_ENTRIES_ALLOWED, holds only once RECONCILE ends in a MATCH;",
            "a mismatch is a HUMAN-only stop",
            "The sequence is DATA: it opens no entry and grants no authority.",
        ),
    ),
)
_ROUTE_RULES = (
    "A ``.tbk1`` is restored by the root wrapper ``trader-vault backup restore <file>``",
    "the ``trader-vault`` root wrappers run in trader-sbox (si-design :376).",
    "``trader-safebox restore`` is a different path: it restores sbox's own sealed export,",
)

Control = Callable[[ModuleType], None]


class _Text(str):
    """A str subclass: not a native str."""

    __slots__ = ()


def _entry(m: ModuleType, path: str, size: int, fill: str) -> Any:
    return m.ManifestEntry(path, size, fill * 32)


def _backup_entries(m: ModuleType) -> tuple[Any, ...]:
    return (
        _entry(m, _STAGE1, 900, "22"),
        _entry(m, _STAGE2, 700, "44"),
        _entry(m, _DAILY_A, 4096, "11"),
    )


def _current_entries(m: ModuleType) -> tuple[Any, ...]:
    return (
        _entry(m, _STAGE1, 900, "22"),
        _entry(m, _STAGEDAILY, 100, "66"),
        _entry(m, _DAILY_A, 4096, "55"),
    )


def _daily_only(m: ModuleType) -> tuple[Any, ...]:
    return (_entry(m, _DAILY_A, 4096, "11"),)


def _backup(m: ModuleType, entries: tuple[Any, ...] | None = None, **changes: Any) -> Any:
    values: dict[str, Any] = {
        "backup_id": _BACKUP_ID,
        "key_id": "tvk1-a",
        "release": "0.3.1",
        "created_utc_ms": 1_794_000_000_000,
        "manifest": m.Manifest.of(_backup_entries(m) if entries is None else entries),
        "all_chunks_verified": True,
    }
    values.update(changes)
    return m.VerifiedBackup(**values)


def _current(m: ModuleType, entries: tuple[Any, ...] | None = None) -> Any:
    return m.Manifest.of(_current_entries(m) if entries is None else entries)


def _plan(m: ModuleType) -> Any:
    return m.plan_restore(_backup(m), _current(m))


def _values(items: tuple[Any, ...]) -> set[str]:
    return {item.value for item in items}


def _flat_doc(owner: object) -> str:
    doc = getattr(owner, "__doc__", None)
    assert type(doc) is str
    return " ".join(doc.split())


def _fake(value: Any, **changes: Any) -> SimpleNamespace:
    fields = {field.name: getattr(value, field.name) for field in dataclasses.fields(value)}
    fields.update(changes)
    return SimpleNamespace(**fields)


def _refused(
    m: ModuleType, code: str, build: Callable[..., object], *args: Any, **kwargs: Any
) -> None:
    with pytest.raises(m.RestoreRefusalError) as caught:
        build(*args, **kwargs)
    assert caught.value.code is m.RestoreRefusalCode(code)
    assert str(caught.value) == code


def _type_refused(build: Callable[..., object], *args: Any, **kwargs: Any) -> None:
    with pytest.raises(TypeError):
        build(*args, **kwargs)


# --- controls: the diff and its golden digest and phrase ------------------------------------


def golden_plan_diff_and_phrase(m: ModuleType) -> None:
    plan = _plan(m)
    assert plan.added == (_STAGE2,)
    assert plan.removed == (_STAGEDAILY,)
    assert plan.changed == (_DAILY_A,)
    assert plan.unchanged_count == 1
    assert plan.digest == _GOLDEN_DIGEST
    assert plan.phrase == _GOLDEN_PHRASE
    assert plan.backup == _backup(m)


def a_hash_only_change_is_changed(m: ModuleType) -> None:
    current = (
        _entry(m, _STAGE1, 900, "22"),
        _entry(m, _STAGE2, 700, "77"),
        _entry(m, _DAILY_A, 4096, "11"),
    )
    plan = m.plan_restore(_backup(m), _current(m, current))
    assert plan.changed == (_STAGE2,)
    assert (plan.added, plan.removed, plan.unchanged_count) == ((), (), 2)


def a_size_only_change_is_changed(m: ModuleType) -> None:
    current = (
        _entry(m, _STAGE1, 900, "22"),
        _entry(m, _STAGE2, 700, "44"),
        _entry(m, _DAILY_A, 4097, "11"),
    )
    plan = m.plan_restore(_backup(m), _current(m, current))
    assert plan.changed == (_DAILY_A,)
    assert (plan.added, plan.removed, plan.unchanged_count) == ((), (), 2)


def diff_lists_are_sorted(m: ModuleType) -> None:
    backup = (
        *_backup_entries(m),
        _entry(m, "archive/manifests/stage9.tsv", 1, "aa"),
        _entry(m, "archive/manifests/stage3.complete", 1, "bb"),
    )
    plan = m.plan_restore(_backup(m, backup), _current(m, ()))
    assert plan.added == tuple(sorted(entry.path for entry in backup))
    assert (plan.removed, plan.changed, plan.unchanged_count) == ((), (), 0)
    _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, added=plan.added[::-1])
    doubled = (*plan.added, plan.added[-1])
    _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, added=doubled)


# --- controls: what is restored and what never is -----------------------------------------


def closed_restored_and_never_lists(m: ModuleType) -> None:
    assert tuple(item.value for item in m.RESTORED_ITEMS) == _RESTORED
    assert tuple(item.value for item in m.REQUIRED_ITEMS) == _REQUIRED
    assert tuple(item.value for item in m.NEVER_RESTORED) == _NEVER
    assert tuple(item.value for item in m.RestoreItem) == _RESTORED
    assert tuple(item.value for item in m.NeverRestored) == _NEVER
    plan = _plan(m)
    assert tuple(item.value for item in plan.restored_items) == _RESTORED
    assert tuple(item.value for item in plan.never_restored) == _NEVER


def a_plan_cannot_change_the_closed_lists(m: ModuleType) -> None:
    plan = _plan(m)
    fewer = tuple(item for item in plan.never_restored if item.value != "BRAIN_LOGINS")
    _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, never_restored=fewer)
    with_brain = (*plan.restored_items, m.NeverRestored.BRAIN_LOGINS)
    _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, restored_items=with_brain)


def the_vault_is_never_restored_by_a_tbk1(m: ModuleType) -> None:
    """P17 AMENDMENT 3 FN32: the vault travels only in sbox's own sealed export."""
    _refused(m, "PATH_NEVER_RESTORED", m.classify_path, _VAULT)
    _refused(m, "PATH_NEVER_RESTORED", _entry, m, _VAULT, 512, "22")
    plan = m.plan_restore(_backup(m, _daily_only(m)), _current(m))
    assert "VAULT_TV1" in _values(plan.never_restored)
    assert "VAULT_TV1" not in _values(plan.restored_items)


def the_portal_leaf_key_and_certificate_are_never_restored(m: ModuleType) -> None:
    """P17 AMENDMENT 3 FN17 TLS: the leaf key never leaves trader-vps; it is issued again."""
    for path in (_LEAF_KEY, _LEAF_CERT):
        _refused(m, "PATH_NEVER_RESTORED", m.classify_path, path)
        _refused(m, "PATH_NEVER_RESTORED", _entry, m, path, 256, "33")
    plan = m.plan_restore(_backup(m, _daily_only(m)), _current(m))
    leaf = {"PORTAL_LEAF_KEY", "PORTAL_LEAF_CERT"}
    assert leaf <= _values(plan.never_restored)
    assert not leaf & _values(plan.restored_items)


def brain_logins_are_never_restored(m: ModuleType) -> None:
    for path in ("brain/claude/credentials.json", "brain/logins.tar", "brain"):
        _refused(m, "PATH_NEVER_RESTORED", m.classify_path, path)
    _refused(m, "PATH_NEVER_RESTORED", _entry, m, "brain/kimi/session", 10, "77")


def archive_and_tape_are_never_restored(m: ModuleType) -> None:
    archive_data = "archive/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-10.zip"
    for path in (archive_data, "archive", "tape/2026-11-12.bin", "tape"):
        _refused(m, "PATH_NEVER_RESTORED", m.classify_path, path)


def archive_manifests_are_restored(m: ModuleType) -> None:
    """P17 PLAN FN32 Not included: the archive is re-downloadable; its manifests are inside."""
    for path in _ARCHIVE_MANIFESTS:
        assert m.classify_path(path) is m.RestoreItem.ARCHIVE_MANIFESTS
    for path in _NOT_ARCHIVE_MANIFESTS:
        _refused(m, "PATH_NEVER_RESTORED", m.classify_path, path)
    manifest = _entry(m, "archive/manifests/stage3.retry", 900, "aa")
    assert manifest.item is m.RestoreItem.ARCHIVE_MANIFESTS
    plan = m.plan_restore(_backup(m, (*_backup_entries(m), manifest)), _current(m))
    assert plan.added == ("archive/manifests/stage2.tsv", "archive/manifests/stage3.retry")
    _refused(m, "PATH_NEVER_RESTORED", _entry, m, _NOT_ARCHIVE_MANIFESTS[0], 10, "77")


def archive_manifests_are_optional(m: ModuleType) -> None:
    plan = m.plan_restore(_backup(m, _daily_only(m)), _current(m))
    assert plan.backup.manifest.entries == _daily_only(m)
    assert (plan.added, plan.changed, plan.unchanged_count) == ((), (_DAILY_A,), 0)
    assert plan.removed == (_STAGE1, _STAGEDAILY)


def the_portal_ca_key_is_never_restored(m: ModuleType) -> None:
    _refused(m, "PATH_NEVER_RESTORED", m.classify_path, "portal/ca.key")
    _refused(m, "PATH_NEVER_RESTORED", _entry, m, "portal/ca.key", 256, "33")


def each_restored_path_maps_to_its_item(m: ModuleType) -> None:
    assert m.classify_path(_DAILY_A) is m.RestoreItem.DAILY_SNAPSHOT
    assert m.classify_path(_STAGE1) is m.RestoreItem.ARCHIVE_MANIFESTS
    assert {entry.path: entry.item.value for entry in _backup_entries(m)} == {
        _STAGE1: "ARCHIVE_MANIFESTS",
        _STAGE2: "ARCHIVE_MANIFESTS",
        _DAILY_A: "DAILY_SNAPSHOT",
    }


def a_path_outside_the_set_is_refused(m: ModuleType) -> None:
    outside = (
        "etc/passwd",
        "vault/other.tv1",
        "vault/vault.tv1.prev",
        "portal/ca.crt",
        "snapshot/weekly/x.db",
        "config/settings.toml",
        "vault",
    )
    for path in outside:
        _refused(m, "PATH_OUTSIDE_SET", m.classify_path, path)


def daily_snapshot_paths_are_exactly_three_segments(m: ModuleType) -> None:
    assert m.classify_path(_DAILY_A) is m.RestoreItem.DAILY_SNAPSHOT
    for path in ("snapshot/daily/sub/fixture-a", "snapshot/daily", "snapshot"):
        _refused(m, "PATH_OUTSIDE_SET", m.classify_path, path)


def a_backup_holds_exactly_one_daily_snapshot(m: ModuleType) -> None:
    """FN32 Contents: 'the daily snapshot'. Its file name is not bound yet (FN27 owner debt)."""
    second = _entry(m, _DAILY_B, 2048, "44")
    third = _entry(m, "snapshot/daily/fixture-c", 1, "99")
    for extra in ((second,), (second, third)):
        many = _backup(m, (*_backup_entries(m), *extra))
        _refused(m, "DAILY_SNAPSHOT_COUNT", m.plan_restore, many, _current(m))
    plan = _plan(m)
    forged = dataclasses.replace(plan, backup=_backup(m, (*_backup_entries(m), second)))
    _refused(m, "DAILY_SNAPSHOT_COUNT", m.confirm, forged, forged.phrase, current=_current(m))
    for name in (_DAILY_B, "snapshot/daily/x", "snapshot/daily/" + "a" * 128):
        single = m.plan_restore(_backup(m, (_entry(m, name, 1, "aa"),)), _current(m))
        assert [entry.path for entry in single.backup.manifest.entries] == [name]


def path_grammar_is_strict(m: ModuleType) -> None:
    bad_paths = (
        "",
        "/vault/vault.tv1",
        "vault/vault.tv1/",
        "vault//vault.tv1",
        "snapshot/daily/..",
        "snapshot/daily/.hidden",
        "snapshot/daily/a b",
        "vault\\vault.tv1",
        "snapshot/daily/café",
        "/".join(["a" * 100] * 3),
        "snapshot/daily/" + "a" * 129,
    )
    for path in bad_paths:
        _refused(m, "PATH_GRAMMAR", m.classify_path, path)
    assert m.classify_path("snapshot/daily/" + "a" * 128) is m.RestoreItem.DAILY_SNAPSHOT


# --- controls: the manifest -----------------------------------------------------------------


def a_duplicate_path_is_refused(m: ModuleType) -> None:
    entry = _entry(m, _STAGE1, 900, "22")
    _refused(m, "DUPLICATE_PATH", m.Manifest.of, (entry, entry))
    other = _entry(m, _STAGE1, 1, "23")
    _refused(m, "DUPLICATE_PATH", m.Manifest, (entry, other))
    _refused(m, "DUPLICATE_PATH", _backup, m, (*_backup_entries(m), other))


def manifest_order_is_strict(m: ModuleType) -> None:
    first = _entry(m, _DAILY_A, 4096, "11")
    second = _entry(m, _STAGE1, 900, "22")
    _refused(m, "MANIFEST_ORDER", m.Manifest, (first, second))
    assert m.Manifest.of((first, second)).entries == (second, first)
    shuffled = tuple(reversed(_backup_entries(m)))
    assert m.plan_restore(_backup(m, shuffled), _current(m)) == _plan(m)


def manifest_holds_only_a_native_tuple_of_entries(m: ModuleType) -> None:
    entries = _current_entries(m)
    fake = SimpleNamespace(path=_DAILY_A, size=1, sha256="aa" * 32)
    for build in (m.Manifest, m.Manifest.of):
        _type_refused(build, list(entries))
        _type_refused(build, (*entries[:1], fake))


def entry_hash_is_lowercase_hex64(m: ModuleType) -> None:
    for bad in ("AA" * 32, "a" * 63, "a" * 65, "g" * 64, "", " " + "a" * 63):
        _refused(m, "HASH_GRAMMAR", m.ManifestEntry, _DAILY_A, 1, bad)
    assert m.ManifestEntry(_DAILY_A, 1, "0123456789abcdef" * 4).size == 1


def entry_size_is_non_negative(m: ModuleType) -> None:
    _refused(m, "SIZE_RANGE", m.ManifestEntry, _DAILY_A, -1, "aa" * 32)
    assert m.ManifestEntry(_DAILY_A, 0, "aa" * 32).size == 0


def entry_size_is_a_native_int(m: ModuleType) -> None:
    for bad in (True, 1.0, "1", None):
        _type_refused(m.ManifestEntry, _DAILY_A, bad, "aa" * 32)


def strings_must_be_native(m: ModuleType) -> None:
    _type_refused(m.classify_path, _Text(_DAILY_A))
    _type_refused(m.classify_path, _DAILY_A.encode("ascii"))
    _type_refused(m.ManifestEntry, _Text(_DAILY_A), 1, "aa" * 32)
    _type_refused(m.ManifestEntry, _DAILY_A, 1, _Text("aa" * 32))
    real = _backup(m)
    for name in ("backup_id", "key_id", "release"):
        _type_refused(_backup, m, **{name: _Text(getattr(real, name))})
        _type_refused(_backup, m, **{name: None})


# --- controls: the verified-backup summary ------------------------------------------------


def identifiers_follow_the_grammar(m: ModuleType) -> None:
    for bad in ("", "bk 1", "-bk", ".bk", "bk/1", "a" * 129):
        _refused(m, "IDENTIFIER_GRAMMAR", _backup, m, backup_id=bad)
        _refused(m, "IDENTIFIER_GRAMMAR", _backup, m, key_id=bad)
    accepted = _backup(m, backup_id="a" * 128, key_id="k:1.b_c-d")
    assert (accepted.backup_id, accepted.key_id) == ("a" * 128, "k:1.b_c-d")


def release_is_strict_version(m: ModuleType) -> None:
    bad_releases = (
        "",
        "0.3",
        "0.3.1.0",
        "0.03.1",
        "v0.3.1",
        "0.3.1-rc1",
        "0.3.123456",
        "0.٣.1",
    )
    for bad in bad_releases:
        _refused(m, "VERSION_GRAMMAR", _backup, m, release=bad)
    assert _backup(m, release="0.3.12345").release == "0.3.12345"


def release_parts_are_u16(m: ModuleType) -> None:
    """Boundary rows: each release part 65535 is accepted and 65536 is refused."""
    for release in _U16_RELEASES:
        assert _backup(m, release=release).release == release
    for release in _OVER_U16_RELEASES:
        _refused(m, "VERSION_GRAMMAR", _backup, m, release=release)


def created_is_non_negative(m: ModuleType) -> None:
    _refused(m, "CREATED_RANGE", _backup, m, created_utc_ms=-1)
    assert _backup(m, created_utc_ms=0).created_utc_ms == 0


def created_must_be_a_native_int(m: ModuleType) -> None:
    for bad in (True, 1.0, "1", None):
        _type_refused(_backup, m, created_utc_ms=bad)


def the_backup_manifest_must_be_a_manifest(m: ModuleType) -> None:
    entries = m.Manifest.of(_backup_entries(m)).entries
    _type_refused(_backup, m, manifest=entries)
    _type_refused(_backup, m, manifest=SimpleNamespace(entries=entries))


def verified_flag_is_native_bool(m: ModuleType) -> None:
    for bad in (1, 0, "yes", None):
        _type_refused(_backup, m, all_chunks_verified=bad)


def an_unverified_backup_is_refused(m: ModuleType) -> None:
    unverified = _backup(m, all_chunks_verified=False)
    _refused(m, "UNVERIFIED_BACKUP", m.plan_restore, unverified, _current(m))
    lone = (_entry(m, _STAGE1, 1, "aa"),)
    both_bad = _backup(m, lone, all_chunks_verified=False)
    _refused(m, "UNVERIFIED_BACKUP", m.plan_restore, both_bad, _current(m))


def an_unverified_twin_cannot_be_confirmed(m: ModuleType) -> None:
    plan = _plan(m)
    twin = dataclasses.replace(plan.backup, all_chunks_verified=False)
    forged = dataclasses.replace(plan, backup=twin)
    _refused(m, "UNVERIFIED_BACKUP", m.confirm, forged, forged.phrase, current=_current(m))


def an_incomplete_backup_is_refused(m: ModuleType) -> None:
    entries = _backup_entries(m)
    for item in _REQUIRED:
        kept = tuple(entry for entry in entries if entry.item.value != item)
        _refused(m, "INCOMPLETE_BACKUP", m.plan_restore, _backup(m, kept), _current(m))
    _refused(m, "INCOMPLETE_BACKUP", m.plan_restore, _backup(m, ()), _current(m))


# --- controls: digest and phrase -----------------------------------------------------------


def the_phrase_is_bound_to_the_backup_id(m: ModuleType) -> None:
    plan_a = _plan(m)
    plan_b = m.plan_restore(_backup(m, backup_id=_OTHER_ID), _current(m))
    assert plan_a.phrase == f"RESTORE {_BACKUP_ID} {plan_a.digest[:12]}"
    assert plan_b.phrase == f"RESTORE {_OTHER_ID} {plan_b.digest[:12]}"
    _refused(m, "WRONG_PHRASE", m.confirm, plan_a, plan_b.phrase, current=_current(m))
    swapped = f"RESTORE {_OTHER_ID} {plan_a.digest[:12]}"
    _refused(m, "WRONG_PHRASE", m.confirm, plan_a, swapped, current=_current(m))


def the_digest_covers_every_backup_field(m: ModuleType) -> None:
    base = _plan(m).digest
    extra = (*_backup_entries(m), _entry(m, _STAGE3, 1, "99"))
    variants = (
        _backup(m, backup_id=_OTHER_ID),
        _backup(m, key_id="tvk1-b"),
        _backup(m, release="0.3.2"),
        _backup(m, created_utc_ms=1_794_000_000_001),
        _backup(m, extra),
    )
    digests = [m.plan_restore(backup, _current(m)).digest for backup in variants]
    assert base not in digests
    assert len(set(digests)) == len(digests)


def the_digest_covers_the_current_manifest(m: ModuleType) -> None:
    grown = (*_current_entries(m), _entry(m, _STAGE3, 1, "99"))
    assert _plan(m).digest != m.plan_restore(_backup(m), _current(m, grown)).digest


def a_plan_with_a_foreign_phrase_is_refused(m: ModuleType) -> None:
    plan = _plan(m)
    foreign = (
        "RESTORE x 000000000000",
        _GOLDEN_PHRASE.lower(),
        f"RESTORE {_OTHER_ID} {_GOLDEN_DIGEST[:12]}",
    )
    for phrase in foreign:
        _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, phrase=phrase)


def plan_fields_are_checked(m: ModuleType) -> None:
    plan = _plan(m)
    _type_refused(dataclasses.replace, plan, backup=_fake(plan.backup))
    _type_refused(dataclasses.replace, plan, added=list(plan.added))
    _type_refused(dataclasses.replace, plan, unchanged_count=True)
    _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, unchanged_count=-1)
    upper = plan.digest.upper()
    phrase = f"RESTORE {_BACKUP_ID} {upper[:12]}"
    _refused(m, "HASH_GRAMMAR", dataclasses.replace, plan, digest=upper, phrase=phrase)


def a_plan_with_overlapping_diff_is_refused(m: ModuleType) -> None:
    plan = _plan(m)
    overlaps = (
        {"removed": plan.added},
        {"changed": plan.added},
        {"changed": plan.removed},
    )
    for change in overlaps:
        _refused(m, "PLAN_INCONSISTENT", dataclasses.replace, plan, **change)


# --- controls: confirmation and the ordered steps -----------------------------------------


def confirm_returns_the_exact_step_order(m: ModuleType) -> None:
    assert tuple(step.value for step in m.RESTORE_STEP_ORDER) == _STEPS
    sequence = m.confirm(_plan(m), _GOLDEN_PHRASE, current=_current(m))
    assert tuple(step.value for step in sequence.steps) == _STEPS
    assert sequence.backup_id == _BACKUP_ID
    assert sequence.digest == _GOLDEN_DIGEST


def a_reordered_or_shortened_sequence_is_refused(m: ModuleType) -> None:
    order = tuple(m.RestoreStep(step) for step in _STEPS)
    swapped = (*order[:4], order[5], order[4])
    dropped = tuple(step for step in order if step.value != "RECONCILE")
    early = (order[0], order[5], *order[1:5])
    for steps in (swapped, dropped, early, order[::-1], (), (*order, order[5])):
        _refused(m, "PLAN_INCONSISTENT", m.RestoreSequence, _BACKUP_ID, _GOLDEN_DIGEST, steps)
    assert m.RestoreSequence(_BACKUP_ID, _GOLDEN_DIGEST, order).steps == order


def core_is_stopped_while_files_are_restored(m: ModuleType) -> None:
    """FN27 and ARCHITECTURE SW-5: a restore runs only while core is stopped."""
    sequence = m.confirm(_plan(m), _GOLDEN_PHRASE, current=_current(m))
    for steps in (m.RESTORE_STEP_ORDER, sequence.steps):
        names = [step.value for step in steps]
        assert names.index("STOP_ENTRIES") < names.index("STOP_CORE")
        assert names.index("STOP_CORE") < names.index("RESTORE_FILES")
        assert names.index("RESTORE_FILES") < names.index("START_CORE")
        assert names.index("START_CORE") < names.index("RECONCILE")
    order = tuple(m.RestoreStep(step) for step in _STEPS)
    files_first = (order[0], order[2], order[1], *order[3:])
    no_core_stop = tuple(step for step in order if step.value != "STOP_CORE")
    start_first = (*order[:2], order[3], order[2], *order[4:])
    for steps in (files_first, no_core_stop, start_first):
        _refused(m, "PLAN_INCONSISTENT", m.RestoreSequence, _BACKUP_ID, _GOLDEN_DIGEST, steps)


def resume_waits_for_a_match_reconcile(m: ModuleType) -> None:
    """P17 AMENDMENT 1: an unresolved reconciliation mismatch is a HUMAN-only stop."""
    for owner, sentences in _RESUME_RULES:
        doc = _flat_doc(getattr(m, owner))
        for sentence in sentences:
            assert sentence in doc, (owner, sentence)
    sequence = m.confirm(_plan(m), _GOLDEN_PHRASE, current=_current(m))
    names = [step.value for step in sequence.steps]
    assert names[-2:] == ["RECONCILE", "RESUME_ENTRIES_ALLOWED"]


def the_tbk1_restore_route_is_documented(m: ModuleType) -> None:
    """P17 :556, :1551 and si-design :370, :376: the wrapper and where it runs."""
    doc = _flat_doc(m)
    for sentence in _ROUTE_RULES:
        assert sentence in doc, sentence


def sequence_fields_are_checked(m: ModuleType) -> None:
    order = m.RESTORE_STEP_ORDER
    _refused(m, "IDENTIFIER_GRAMMAR", m.RestoreSequence, "bk 1", _GOLDEN_DIGEST, order)
    upper = _GOLDEN_DIGEST.upper()
    _refused(m, "HASH_GRAMMAR", m.RestoreSequence, _BACKUP_ID, upper, order)
    _type_refused(m.RestoreSequence, _BACKUP_ID, _GOLDEN_DIGEST, list(order))
    as_text = tuple(step.value for step in order)
    _type_refused(m.RestoreSequence, _BACKUP_ID, _GOLDEN_DIGEST, as_text)


def a_wrong_phrase_is_refused(m: ModuleType) -> None:
    plan = _plan(m)
    wrong = (
        _GOLDEN_PHRASE.lower(),
        f" {_GOLDEN_PHRASE}",
        f"{_GOLDEN_PHRASE} ",
        f"{_GOLDEN_PHRASE}\n",
        _GOLDEN_PHRASE[:-1],
        "RESTORE",
        "",
    )
    for typed in wrong:
        _refused(m, "WRONG_PHRASE", m.confirm, plan, typed, current=_current(m))
    assert m.confirm(plan, _GOLDEN_PHRASE, current=_current(m)).digest == _GOLDEN_DIGEST


def a_stale_plan_is_refused(m: ModuleType) -> None:
    plan = _plan(m)
    grown = (*_current_entries(m), _entry(m, _STAGE3, 7, "88"))
    _refused(m, "STALE_PLAN", m.confirm, plan, plan.phrase, current=_current(m, grown))
    rehashed = tuple(
        _entry(m, entry.path, entry.size, "99") if entry.path == _STAGE1 else entry
        for entry in _current_entries(m)
    )
    _refused(m, "STALE_PLAN", m.confirm, plan, plan.phrase, current=_current(m, rehashed))
    forged = dataclasses.replace(plan, changed=())
    _refused(m, "STALE_PLAN", m.confirm, forged, forged.phrase, current=_current(m))


def confirm_needs_native_inputs(m: ModuleType) -> None:
    plan = _plan(m)
    _type_refused(m.confirm, _fake(plan), plan.phrase, current=_current(m))
    _type_refused(m.confirm, plan, _Text(plan.phrase), current=_current(m))
    _type_refused(m.confirm, plan, plan.phrase.encode("ascii"), current=_current(m))


def plan_restore_needs_native_inputs(m: ModuleType) -> None:
    real = _backup(m)
    _type_refused(m.plan_restore, _fake(real, all_chunks_verified="yes"), _current(m))
    _type_refused(m.plan_restore, real, SimpleNamespace(entries=_current(m).entries))
    _type_refused(m.plan_restore, real, list(_current_entries(m)))


# --- controls: the refusal table and the vocabulary ----------------------------------------


_REFUSAL_TABLE: tuple[tuple[str, Callable[[ModuleType], object]], ...] = (
    ("PATH_GRAMMAR", lambda m: m.classify_path("../vault.tv1")),
    ("PATH_OUTSIDE_SET", lambda m: m.classify_path("config/settings.toml")),
    ("PATH_NEVER_RESTORED", lambda m: m.classify_path("brain/kimi/session")),
    ("DUPLICATE_PATH", lambda m: m.Manifest.of((_entry(m, _STAGE1, 1, "aa"),) * 2)),
    (
        "MANIFEST_ORDER",
        lambda m: m.Manifest((_entry(m, _DAILY_A, 1, "aa"), _entry(m, _STAGE1, 1, "bb"))),
    ),
    ("HASH_GRAMMAR", lambda m: m.ManifestEntry(_DAILY_A, 1, "AB" * 32)),
    ("SIZE_RANGE", lambda m: m.ManifestEntry(_DAILY_A, -5, "ab" * 32)),
    ("IDENTIFIER_GRAMMAR", lambda m: _backup(m, backup_id="")),
    ("VERSION_GRAMMAR", lambda m: _backup(m, release="1.2")),
    ("CREATED_RANGE", lambda m: _backup(m, created_utc_ms=-1)),
    (
        "UNVERIFIED_BACKUP",
        lambda m: m.plan_restore(_backup(m, all_chunks_verified=False), _current(m)),
    ),
    (
        "INCOMPLETE_BACKUP",
        lambda m: m.plan_restore(_backup(m, (_entry(m, _STAGE1, 1, "aa"),)), _current(m)),
    ),
    (
        "DAILY_SNAPSHOT_COUNT",
        lambda m: m.plan_restore(
            _backup(m, (*_backup_entries(m), _entry(m, _DAILY_B, 1, "aa"))), _current(m)
        ),
    ),
    ("PLAN_INCONSISTENT", lambda m: dataclasses.replace(_plan(m), added=("b", "a"))),
    ("STALE_PLAN", lambda m: m.confirm(_plan(m), _GOLDEN_PHRASE, current=_current(m, ()))),
    ("WRONG_PHRASE", lambda m: m.confirm(_plan(m), "RESTORE", current=_current(m))),
)


def every_refusal_code_is_exact(m: ModuleType) -> None:
    for code, build in _REFUSAL_TABLE:
        _refused(m, code, build, m)


def no_live_or_secret_vocabulary(m: ModuleType) -> None:
    names = {name.upper() for name in vars(m) if not name.startswith("_")}
    for enum in (m.RestoreItem, m.NeverRestored, m.RestoreStep, m.RestoreRefusalCode):
        names.update(member.value for member in enum)
    for model in (m.ManifestEntry, m.Manifest, m.VerifiedBackup, m.RestorePlan, m.RestoreSequence):
        names.update(field.name.upper() for field in dataclasses.fields(model))
    banned = ("LIVE", "APPROV", "AUTHORI", "SECRET", "PASSWORD", "TOKEN", "CREDENTIAL")
    assert [name for name in sorted(names) if any(word in name for word in banned)] == []


_CONTROLS: tuple[Control, ...] = (
    golden_plan_diff_and_phrase,
    a_hash_only_change_is_changed,
    a_size_only_change_is_changed,
    diff_lists_are_sorted,
    closed_restored_and_never_lists,
    a_plan_cannot_change_the_closed_lists,
    the_vault_is_never_restored_by_a_tbk1,
    the_portal_leaf_key_and_certificate_are_never_restored,
    brain_logins_are_never_restored,
    archive_and_tape_are_never_restored,
    archive_manifests_are_restored,
    archive_manifests_are_optional,
    the_portal_ca_key_is_never_restored,
    each_restored_path_maps_to_its_item,
    a_path_outside_the_set_is_refused,
    daily_snapshot_paths_are_exactly_three_segments,
    a_backup_holds_exactly_one_daily_snapshot,
    path_grammar_is_strict,
    a_duplicate_path_is_refused,
    manifest_order_is_strict,
    manifest_holds_only_a_native_tuple_of_entries,
    entry_hash_is_lowercase_hex64,
    entry_size_is_non_negative,
    entry_size_is_a_native_int,
    strings_must_be_native,
    identifiers_follow_the_grammar,
    release_is_strict_version,
    release_parts_are_u16,
    created_is_non_negative,
    created_must_be_a_native_int,
    the_backup_manifest_must_be_a_manifest,
    verified_flag_is_native_bool,
    an_unverified_backup_is_refused,
    an_unverified_twin_cannot_be_confirmed,
    an_incomplete_backup_is_refused,
    the_phrase_is_bound_to_the_backup_id,
    the_digest_covers_every_backup_field,
    the_digest_covers_the_current_manifest,
    a_plan_with_a_foreign_phrase_is_refused,
    plan_fields_are_checked,
    a_plan_with_overlapping_diff_is_refused,
    confirm_returns_the_exact_step_order,
    a_reordered_or_shortened_sequence_is_refused,
    core_is_stopped_while_files_are_restored,
    resume_waits_for_a_match_reconcile,
    the_tbk1_restore_route_is_documented,
    sequence_fields_are_checked,
    a_wrong_phrase_is_refused,
    a_stale_plan_is_refused,
    confirm_needs_native_inputs,
    plan_restore_needs_native_inputs,
    every_refusal_code_is_exact,
    no_live_or_secret_vocabulary,
)

_NATIVE_STR = 'if type(value) is not str:\n        raise TypeError(f"{what} must be a native str")'
_LOOSE_STR = (
    'if not isinstance(value, str):\n        raise TypeError(f"{what} must be a native str")'
)
_STEP_TAIL = (
    "    RestoreStep.START_CORE,\n    RestoreStep.RECONCILE,\n"
    "    RestoreStep.RESUME_ENTRIES_ALLOWED,\n)"
)
_STEP_TAIL_SWAPPED = (
    "    RestoreStep.START_CORE,\n    RestoreStep.RESUME_ENTRIES_ALLOWED,\n"
    "    RestoreStep.RECONCILE,\n)"
)
_STEP_TAIL_DROPPED = "    RestoreStep.START_CORE,\n    RestoreStep.RESUME_ENTRIES_ALLOWED,\n)"
_CORE_STOP_THEN_FILES = "    RestoreStep.STOP_CORE,\n    RestoreStep.RESTORE_FILES,\n"
_FILES_THEN_CORE_START = "    RestoreStep.RESTORE_FILES,\n    RestoreStep.START_CORE,\n"
_ARCHIVE_BRANCH = (
    "    if _is_archive_manifest(parts):\n        return RestoreItem.ARCHIVE_MANIFESTS\n"
)
_ARCHIVE_PREFIX = "tuple(parts[: len(_ARCHIVE_MANIFEST_PREFIX)]) == _ARCHIVE_MANIFEST_PREFIX"
_ARCHIVE_NAME = r'r"stage(?:[1-9][0-9]{0,2}|daily)(?:\.tsv|\.summary\.json|\.complete|\.retry)"'
_REQUIRED_CHECK = "if any(item not in present_items for item in REQUIRED_ITEMS):"
_REQUIRED_LIST = "REQUIRED_ITEMS: Final[tuple[RestoreItem, ...]] = (RestoreItem.DAILY_SNAPSHOT,)"
_RESTORED_TAIL = "    RestoreItem.ARCHIVE_MANIFESTS,\n)"
_DAILY_COUNT = "if items.count(RestoreItem.DAILY_SNAPSHOT) != DAILY_SNAPSHOTS_PER_BACKUP:"
_RELEASE_BOUND = 'return all(int(part) <= RELEASE_PART_MAX for part in text.split("."))'
_OVERLAP = "if added & removed or added & changed or removed & changed:"
_CLOSED = "if self.restored_items != RESTORED_ITEMS or self.never_restored != NEVER_RESTORED:"
_SEQUENCE_RETURN = "return RestoreSequence(plan.backup.backup_id, plan.digest, RESTORE_STEP_ORDER)"
_SEGMENT = '_SEGMENT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")'
_ID = '_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")'
_ENTRY_TUPLE = "if type(value) is not tuple or any(type(entry) is not ManifestEntry"
_DIFF_TYPE = "if type(value) is not tuple or any(type(path) is not str for path in value):"
_ARCHIVE_MEMBER = '    ARCHIVE_MANIFESTS = "ARCHIVE_MANIFESTS"\n'
_RESUME_MEMBER = '    RESUME_ENTRIES_ALLOWED = "RESUME_ENTRIES_ALLOWED"\n'


def _with_required(extra: str) -> str:
    """The REQUIRED_ITEMS line with one more required item (a mutant replacement)."""
    only_daily = "(RestoreItem.DAILY_SNAPSHOT,)"
    return _REQUIRED_LIST.replace(only_daily, f"(RestoreItem.DAILY_SNAPSHOT, {extra})")


# (exact source text, its replacement, the control that must turn RED)
_MUTANTS: tuple[tuple[str, str, Control], ...] = (
    (
        "unchanged_count=len(both) - len(changed),",
        "unchanged_count=len(both),",
        golden_plan_diff_and_phrase,
    ),
    (
        "added = tuple(sorted(path for path in restored if path not in present))",
        "added = ()",
        golden_plan_diff_and_phrase,
    ),
    (
        "removed = tuple(sorted(path for path in present if path not in restored))",
        "removed = ()",
        golden_plan_diff_and_phrase,
    ),
    (
        '_DIGEST_DOMAIN: Final = "trader-restore-plan-v1"',
        '_DIGEST_DOMAIN: Final = "trader-restore-plan-v2"',
        golden_plan_diff_and_phrase,
    ),
    (
        'return f"{tag} {entry.path} {entry.size} {entry.sha256}"',
        'return f"{tag} {entry.path} {entry.sha256}"',
        golden_plan_diff_and_phrase,
    ),
    (
        "SHORT_HASH_LENGTH: Final = 12",
        "SHORT_HASH_LENGTH: Final = 8",
        golden_plan_diff_and_phrase,
    ),
    (
        "both if restored[path] != present[path]",
        "both if restored[path].size != present[path].size",
        a_hash_only_change_is_changed,
    ),
    (
        "both if restored[path] != present[path]",
        "both if restored[path].sha256 != present[path].sha256",
        a_size_only_change_is_changed,
    ),
    (
        "if list(value) != sorted(set(value)):",
        "if len(set(value)) != len(value):",
        diff_lists_are_sorted,
    ),
    (
        "    NeverRestored.BRAIN_LOGINS,\n    NeverRestored.ARCHIVE,",
        "    NeverRestored.ARCHIVE,",
        closed_restored_and_never_lists,
    ),
    (
        _RESTORED_TAIL,
        "    RestoreItem.ARCHIVE_MANIFESTS,\n    NeverRestored.BRAIN_LOGINS,\n)",
        closed_restored_and_never_lists,
    ),
    (
        _REQUIRED_LIST,
        _with_required("NeverRestored.BRAIN_LOGINS"),
        closed_restored_and_never_lists,
    ),
    (
        _ARCHIVE_MEMBER,
        _ARCHIVE_MEMBER + '    VAULT_TV1 = "VAULT_TV1"\n',
        closed_restored_and_never_lists,
    ),
    (_CLOSED, "if self.restored_items != RESTORED_ITEMS:", a_plan_cannot_change_the_closed_lists),
    (
        "if self.restored_items != RESTORED_ITEMS or ",
        "if ",
        a_plan_cannot_change_the_closed_lists,
    ),
    # the vault: never-restored by a .tbk1, never required, never in the restored list
    (
        '        "vault/vault.tv1": NeverRestored.VAULT_TV1,\n',
        "",
        the_vault_is_never_restored_by_a_tbk1,
    ),
    (
        _REQUIRED_LIST,
        _with_required("NeverRestored.VAULT_TV1"),
        the_vault_is_never_restored_by_a_tbk1,
    ),
    (
        _RESTORED_TAIL,
        "    RestoreItem.ARCHIVE_MANIFESTS,\n    NeverRestored.VAULT_TV1,\n)",
        the_vault_is_never_restored_by_a_tbk1,
    ),
    # the portal leaf key and certificate: never restored, never required
    (
        '        "portal/leaf.key": NeverRestored.PORTAL_LEAF_KEY,\n',
        "",
        the_portal_leaf_key_and_certificate_are_never_restored,
    ),
    (
        '        "portal/leaf.crt": NeverRestored.PORTAL_LEAF_CERT,\n',
        "",
        the_portal_leaf_key_and_certificate_are_never_restored,
    ),
    (
        _RESTORED_TAIL,
        "    RestoreItem.ARCHIVE_MANIFESTS,\n    NeverRestored.PORTAL_LEAF_KEY,\n)",
        the_portal_leaf_key_and_certificate_are_never_restored,
    ),
    (
        _REQUIRED_LIST,
        _with_required("NeverRestored.PORTAL_LEAF_KEY"),
        the_portal_leaf_key_and_certificate_are_never_restored,
    ),
    ('        "brain": NeverRestored.BRAIN_LOGINS,\n', "", brain_logins_are_never_restored),
    (
        "raise RestoreRefusalError(RestoreRefusalCode.PATH_NEVER_RESTORED)",
        "return RestoreItem.DAILY_SNAPSHOT",
        brain_logins_are_never_restored,
    ),
    ('        "archive": NeverRestored.ARCHIVE,\n', "", archive_and_tape_are_never_restored),
    ('        "tape": NeverRestored.TAPE,\n', "", archive_and_tape_are_never_restored),
    (_ARCHIVE_BRANCH, "", archive_manifests_are_restored),
    (
        "_ARCHIVE_MANIFEST_NAME.fullmatch(parts[-1])",
        "_ARCHIVE_MANIFEST_NAME.match(parts[-1])",
        archive_manifests_are_restored,
    ),
    (
        "len(parts) == ARCHIVE_MANIFEST_DEPTH\n        and ",
        "",
        archive_manifests_are_restored,
    ),
    (_ARCHIVE_PREFIX, "parts[0] == _ARCHIVE_MANIFEST_PREFIX[0]", archive_manifests_are_restored),
    (_ARCHIVE_PREFIX, "parts[1] == _ARCHIVE_MANIFEST_PREFIX[1]", archive_manifests_are_restored),
    (_ARCHIVE_NAME, r'r"stage[A-Za-z0-9_.-]*"', archive_manifests_are_restored),
    (
        _REQUIRED_CHECK,
        "if any(item not in present_items for item in RESTORED_ITEMS):",
        archive_manifests_are_optional,
    ),
    (
        _REQUIRED_LIST,
        _with_required("RestoreItem.ARCHIVE_MANIFESTS"),
        archive_manifests_are_optional,
    ),
    (
        '        "portal/ca.key": NeverRestored.PORTAL_CA_KEY,\n',
        "",
        the_portal_ca_key_is_never_restored,
    ),
    (
        "if text in _NEVER_EXACT or parts[0] in _NEVER_PREFIXES:",
        "if parts[0] in _NEVER_PREFIXES:",
        the_portal_ca_key_is_never_restored,
    ),
    (
        "        return RestoreItem.DAILY_SNAPSHOT\n",
        "        return RestoreItem.ARCHIVE_MANIFESTS\n",
        each_restored_path_maps_to_its_item,
    ),
    (
        "        return RestoreItem.ARCHIVE_MANIFESTS\n",
        "        return RestoreItem.DAILY_SNAPSHOT\n",
        each_restored_path_maps_to_its_item,
    ),
    (
        "raise RestoreRefusalError(RestoreRefusalCode.PATH_OUTSIDE_SET)",
        "return RestoreItem.DAILY_SNAPSHOT",
        a_path_outside_the_set_is_refused,
    ),
    (
        "tuple(parts[: len(_DAILY_PREFIX)]) == _DAILY_PREFIX",
        "tuple(parts[:1]) == _DAILY_PREFIX[:1]",
        a_path_outside_the_set_is_refused,
    ),
    (
        "len(parts) == DAILY_SNAPSHOT_DEPTH and",
        "len(parts) >= len(_DAILY_PREFIX) and",
        daily_snapshot_paths_are_exactly_three_segments,
    ),
    # two daily snapshots accepted
    (
        _DAILY_COUNT,
        "if items.count(RestoreItem.DAILY_SNAPSHOT) < DAILY_SNAPSHOTS_PER_BACKUP:",
        a_backup_holds_exactly_one_daily_snapshot,
    ),
    (_DAILY_COUNT, "if False:", a_backup_holds_exactly_one_daily_snapshot),
    (
        "DAILY_SNAPSHOTS_PER_BACKUP: Final = 1",
        "DAILY_SNAPSHOTS_PER_BACKUP: Final = 2",
        a_backup_holds_exactly_one_daily_snapshot,
    ),
    ("if not 0 < len(path) <= PATH_MAX_LENGTH:", "if not path:", path_grammar_is_strict),
    (
        _SEGMENT,
        '_SEGMENT: Final = re.compile(r"[A-Za-z0-9_.-]{0,128}")',
        path_grammar_is_strict,
    ),
    (
        _SEGMENT,
        '_SEGMENT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,255}")',
        path_grammar_is_strict,
    ),
    ("_SEGMENT.fullmatch(part)", "_SEGMENT.match(part)", path_grammar_is_strict),
    ("if len(set(paths)) != len(paths):", "if False:", a_duplicate_path_is_refused),
    ("if paths != sorted(paths):", "if False:", manifest_order_is_strict),
    (
        "return cls(tuple(sorted(entries, key=lambda entry: entry.path)))",
        "return cls(entries)",
        manifest_order_is_strict,
    ),
    (
        _ENTRY_TUPLE,
        "if any(type(entry) is not ManifestEntry",
        manifest_holds_only_a_native_tuple_of_entries,
    ),
    (
        "any(type(entry) is not ManifestEntry for entry in value)",
        "False",
        manifest_holds_only_a_native_tuple_of_entries,
    ),
    (
        '_HEX: Final = frozenset("0123456789abcdef")',
        '_HEX: Final = frozenset("0123456789abcdefABCDEF")',
        entry_hash_is_lowercase_hex64,
    ),
    (
        "if len(text) != SHA256_HEX_LENGTH or any(",
        "if any(",
        entry_hash_is_lowercase_hex64,
    ),
    ("if self.size < 0:", "if False:", entry_size_is_non_negative),
    (
        "if type(self.size) is not int:",
        "if not isinstance(self.size, int):",
        entry_size_is_a_native_int,
    ),
    (_NATIVE_STR, _LOOSE_STR, strings_must_be_native),
    (
        "if _ID.fullmatch(_native_str(getattr(self, name), name)) is None:",
        "if False:",
        identifiers_follow_the_grammar,
    ),
    (
        "_ID.fullmatch(_native_str(getattr(self, name), name))",
        "_ID.match(_native_str(getattr(self, name), name))",
        identifiers_follow_the_grammar,
    ),
    (
        '_ID_FIELDS: Final = ("backup_id", "key_id")',
        '_ID_FIELDS: Final = ("backup_id",)',
        identifiers_follow_the_grammar,
    ),
    (
        _ID,
        '_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,128}")',
        identifiers_follow_the_grammar,
    ),
    (
        _ID,
        '_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}")',
        identifiers_follow_the_grammar,
    ),
    (
        'if not _release_ok(_native_str(self.release, "release")):',
        "if False:",
        release_is_strict_version,
    ),
    ("_VERSION.fullmatch(", "_VERSION.match(", release_is_strict_version),
    # release parts beyond the u16 header fields
    (
        "RELEASE_PART_MAX: Final = 65535",
        "RELEASE_PART_MAX: Final = 99999",
        release_parts_are_u16,
    ),
    ("int(part) <= RELEASE_PART_MAX", "int(part) < RELEASE_PART_MAX", release_parts_are_u16),
    (_RELEASE_BOUND, "return True", release_parts_are_u16),
    ('for part in text.split("."))', 'for part in text.split(".")[2:])', release_parts_are_u16),
    ("if self.created_utc_ms < 0:", "if False:", created_is_non_negative),
    (
        "if type(self.created_utc_ms) is not int:",
        "if not isinstance(self.created_utc_ms, int):",
        created_must_be_a_native_int,
    ),
    (
        "if type(self.manifest) is not Manifest:",
        "if False:",
        the_backup_manifest_must_be_a_manifest,
    ),
    (
        "if type(self.all_chunks_verified) is not bool:",
        "if False:",
        verified_flag_is_native_bool,
    ),
    (
        "if backup.all_chunks_verified is not True:",
        "if False:",
        an_unverified_backup_is_refused,
    ),
    (
        "if backup.all_chunks_verified is not True:",
        "if False:",
        an_unverified_twin_cannot_be_confirmed,
    ),
    (_REQUIRED_CHECK, "if False:", an_incomplete_backup_is_refused),
    (
        'return f"RESTORE {backup_id} {digest[:SHORT_HASH_LENGTH]}"',
        'return f"RESTORE {digest[:SHORT_HASH_LENGTH]}"',
        the_phrase_is_bound_to_the_backup_id,
    ),
    ("        backup.backup_id,\n", "", the_digest_covers_every_backup_field),
    ("        backup.key_id,\n", "", the_digest_covers_every_backup_field),
    ("        backup.release,\n", "", the_digest_covers_every_backup_field),
    ("        str(backup.created_utc_ms),\n", "", the_digest_covers_every_backup_field),
    (
        '        *(_entry_line("B", entry) for entry in backup.manifest.entries),\n',
        "",
        the_digest_covers_every_backup_field,
    ),
    (
        '        *(_entry_line("C", entry) for entry in current.entries),\n',
        "",
        the_digest_covers_the_current_manifest,
    ),
    (
        'if _native_str(self.phrase, "phrase") != expected:',
        "if False:",
        a_plan_with_a_foreign_phrase_is_refused,
    ),
    ("if type(self.backup) is not VerifiedBackup:", "if False:", plan_fields_are_checked),
    (_DIFF_TYPE, "if False:", plan_fields_are_checked),
    ("if type(self.unchanged_count) is not int:", "if False:", plan_fields_are_checked),
    ("if self.unchanged_count < 0:", "if False:", plan_fields_are_checked),
    (
        'digest = _hex64(self.digest, "plan digest")',
        "digest = self.digest",
        plan_fields_are_checked,
    ),
    (
        _OVERLAP,
        "if added & changed or removed & changed:",
        a_plan_with_overlapping_diff_is_refused,
    ),
    (
        _OVERLAP,
        "if added & removed or removed & changed:",
        a_plan_with_overlapping_diff_is_refused,
    ),
    (
        _OVERLAP,
        "if added & removed or added & changed:",
        a_plan_with_overlapping_diff_is_refused,
    ),
    (_STEP_TAIL, _STEP_TAIL_SWAPPED, confirm_returns_the_exact_step_order),
    (_STEP_TAIL, _STEP_TAIL_DROPPED, confirm_returns_the_exact_step_order),
    (
        _SEQUENCE_RETURN,
        'return RestoreSequence(plan.backup.backup_id, "0" * 64, RESTORE_STEP_ORDER)',
        confirm_returns_the_exact_step_order,
    ),
    (
        "if self.steps != RESTORE_STEP_ORDER:",
        "if False:",
        a_reordered_or_shortened_sequence_is_refused,
    ),
    (
        _CORE_STOP_THEN_FILES,
        "    RestoreStep.RESTORE_FILES,\n    RestoreStep.STOP_CORE,\n",
        core_is_stopped_while_files_are_restored,
    ),
    (
        _CORE_STOP_THEN_FILES,
        "    RestoreStep.RESTORE_FILES,\n",
        core_is_stopped_while_files_are_restored,
    ),
    (
        _FILES_THEN_CORE_START,
        "    RestoreStep.START_CORE,\n    RestoreStep.RESTORE_FILES,\n",
        core_is_stopped_while_files_are_restored,
    ),
    (
        "if self.steps != RESTORE_STEP_ORDER:",
        "if RestoreStep.RECONCILE not in self.steps:",
        core_is_stopped_while_files_are_restored,
    ),
    # the MATCH-only resume and the HUMAN-only mismatch stop, as documented
    (
        "RESUME_ENTRIES_ALLOWED applies only after a MATCH reconcile.",
        "RESUME_ENTRIES_ALLOWED applies after RECONCILE.",
        resume_waits_for_a_match_reconcile,
    ),
    (
        "mismatch is a\n    HUMAN-only stop (P17 AMENDMENT 1 :1914)",
        "mismatch is a\n    stop (P17 AMENDMENT 1 :1914)",
        resume_waits_for_a_match_reconcile,
    ),
    (
        "holds only once RECONCILE ends in a MATCH;",
        "holds once RECONCILE ends;",
        resume_waits_for_a_match_reconcile,
    ),
    (
        "The sequence is DATA: it opens no entry and\n    grants no authority.",
        "The sequence opens entries.",
        resume_waits_for_a_match_reconcile,
    ),
    (
        "``trader-vault backup restore <file>``",
        "``trader-safebox restore``",
        the_tbk1_restore_route_is_documented,
    ),
    (
        "run in trader-sbox (si-design :376)",
        "run in trader-vps (si-design :376)",
        the_tbk1_restore_route_is_documented,
    ),
    (
        'if _ID.fullmatch(_native_str(self.backup_id, "backup_id")) is None:',
        "if False:",
        sequence_fields_are_checked,
    ),
    ('        _hex64(self.digest, "sequence digest")\n', "", sequence_fields_are_checked),
    ("if type(self.steps) is not tuple or any(", "if any(", sequence_fields_are_checked),
    (
        "type(s) is not RestoreStep for s in self.steps",
        "False for s in self.steps",
        sequence_fields_are_checked,
    ),
    (
        "if typed != plan.phrase:",
        "if typed.strip().lower() != plan.phrase.lower():",
        a_wrong_phrase_is_refused,
    ),
    ("if plan_restore(plan.backup, current) != plan:", "if False:", a_stale_plan_is_refused),
    ("if type(plan) is not RestorePlan:", "if False:", confirm_needs_native_inputs),
    ("if type(typed) is not str:", "if False:", confirm_needs_native_inputs),
    ("if type(backup) is not VerifiedBackup:", "if False:", plan_restore_needs_native_inputs),
    ("if type(current) is not Manifest:", "if False:", plan_restore_needs_native_inputs),
    (
        "raise RestoreRefusalError(RestoreRefusalCode.UNVERIFIED_BACKUP)",
        "raise RestoreRefusalError(RestoreRefusalCode.INCOMPLETE_BACKUP)",
        every_refusal_code_is_exact,
    ),
    (
        "raise RestoreRefusalError(RestoreRefusalCode.DAILY_SNAPSHOT_COUNT)",
        "raise RestoreRefusalError(RestoreRefusalCode.INCOMPLETE_BACKUP)",
        every_refusal_code_is_exact,
    ),
    (
        _RESUME_MEMBER,
        _RESUME_MEMBER + '    OPEN_LIVE = "OPEN_LIVE"\n',
        no_live_or_secret_vocabulary,
    ),
)


def _load_mutant(tmp_path: Path, old: str, new: str) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    assert source.count(old) == 1, f"mutation anchor is not unique: {old!r}"
    name = "restore_plan_mutant"
    path = tmp_path / f"{name}.py"
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    return module


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_holds_on_the_real_model(control: Control) -> None:
    control(restore_plan)


@pytest.mark.parametrize(
    ("old", "new", "control"),
    _MUTANTS,
    ids=[f"{index:02d}-{row[2].__name__}" for index, row in enumerate(_MUTANTS)],
)
def test_each_guard_mutant_turns_its_control_red(
    tmp_path: Path, old: str, new: str, control: Control
) -> None:
    mutant = _load_mutant(tmp_path, old, new)
    with pytest.raises((Exception, pytest.fail.Exception)):
        control(mutant)


def test_every_control_has_a_mutant() -> None:
    assert {row[2] for row in _MUTANTS} == set(_CONTROLS)
    assert len(set(_CONTROLS)) == len(_CONTROLS)
    assert all(old != new for old, new, _ in _MUTANTS)


def test_an_unchanged_copy_passes_every_control(tmp_path: Path) -> None:
    """The mutant loader itself breaks nothing: an identical copy stays GREEN."""
    anchor = "SHORT_HASH_LENGTH: Final = 12"
    copy = _load_mutant(tmp_path, anchor, anchor)
    assert copy is not restore_plan
    for control in _CONTROLS:
        control(copy)


def test_golden_digest_matches_the_documented_canonical_text() -> None:
    """Independent recomputation of the golden digest from the canonical lines."""
    lines = [
        "trader-restore-plan-v1",
        _BACKUP_ID,
        "tvk1-a",
        "0.3.1",
        "1794000000000",
        f"B archive/manifests/stage1.tsv 900 {'22' * 32}",
        f"B archive/manifests/stage2.tsv 700 {'44' * 32}",
        f"B snapshot/daily/fixture-a 4096 {'11' * 32}",
        f"C archive/manifests/stage1.tsv 900 {'22' * 32}",
        f"C archive/manifests/stagedaily.summary.json 100 {'66' * 32}",
        f"C snapshot/daily/fixture-a 4096 {'55' * 32}",
    ]
    expected = hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()
    assert expected == _GOLDEN_DIGEST
    assert f"RESTORE {_BACKUP_ID} {expected[:12]}" == _GOLDEN_PHRASE


@pytest.mark.parametrize(
    ("code", "build"), _REFUSAL_TABLE, ids=[code for code, _ in _REFUSAL_TABLE]
)
def test_refusal_table(code: str, build: Callable[[ModuleType], object]) -> None:
    _refused(restore_plan, code, build, restore_plan)


def test_refusal_table_covers_every_code() -> None:
    codes = [code for code, _ in _REFUSAL_TABLE]
    assert codes == [code.value for code in restore_plan.RestoreRefusalCode]


def test_models_are_immutable() -> None:
    plan = restore_plan.plan_restore(_backup(restore_plan), _current(restore_plan))
    sequence = restore_plan.confirm(plan, plan.phrase, current=_current(restore_plan))
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.phrase = "x"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.backup.all_chunks_verified = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.backup.manifest.entries[0].sha256 = "00" * 32  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        sequence.steps = ()  # type: ignore[misc]
    assert sequence.steps == restore_plan.RESTORE_STEP_ORDER


def test_refusal_error_carries_only_its_code() -> None:
    with pytest.raises(restore_plan.RestoreRefusalError) as caught:
        restore_plan.classify_path("brain/secret-login-token")
    assert caught.value.args == ("PATH_NEVER_RESTORED",)
    assert "secret-login-token" not in repr(caught.value)


def test_restore_plan_is_pure_and_does_not_import_the_container() -> None:
    source = _SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {"dataclasses", "enum", "hashlib", "re", "types", "typing"}
    assert "backup_container" not in source
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"open", "print", "input", "exec", "eval", "__import__"}
