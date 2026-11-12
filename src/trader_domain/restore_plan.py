"""Pure FN32 restore plan: verified backup, manifest diff and typed confirmation.

This module reads nothing and writes nothing (no I/O, no clock, no secret). It receives the
chunk verification result of an off-router ``.tbk1`` backup as plain DATA (the ``.tbk1``
container code is not imported) together with the current installation's manifest, and it
computes what a restore would change and the exact phrase the user must type before anything
happens.

Plan sources (P17 PLAN FN32 :1550-1561 as amended by P17 AMENDMENT 3 :1932-1951):

- "Restore: verifies every chunk; shows a diff; typed confirmation; core restarts and
  reconciles before any entry." A backup whose chunks are not all verified is refused; the diff
  is sorted; the confirmation phrase is bound to the backup id and a short hash of the whole
  plan; the returned steps are fixed: stop entries, stop core, restore the files, start core,
  reconcile, and only then may entries resume (after a MATCH reconcile only, see RestoreStep).
  The restart is split around the file restore because FN27 ("Restore: only while core is
  stopped (SW-5)") and ARCHITECTURE SW-5 forbid replacing core.db under a running core.
- Contents. FN32 (:1554) lists the daily snapshot, vault.tv1 and the portal CA and leaf keys.
  P17 AMENDMENT 3 leaves only the daily snapshot in a ``.tbk1``, so a ``.tbk1`` that holds the
  daily snapshot alone is complete:
  - the CA key: a ``.tbk1`` "never contains a CA key" and the old CA key files are excluded
    from it (FN32 :1942, FN17 TLS :1938);
  - vault.tv1: the vault leaves trader-vps at SI9 (si-design :374, V8 :2114) and travels only
    in sbox's own sealed export (FN32 :1942, si-design :370), restored through
    ``trader-safebox restore`` and his act on the safe-box page, never by a ``.tbk1``;
  - the portal leaf key: root makes it in trader-vps, 0600, and it never leaves trader-vps
    (FN17 TLS :1938, si-design :818, :2123). After a restore the trader-vps supervisor gets a
    fresh key and leaf through tls.portal_leaf, so neither the key nor its certificate is
    restored.
- The daily snapshot is exactly ONE entry ``snapshot/daily/<name>`` (FN32 says "the daily
  snapshot"). Its file name is NOT bound here: no FN27 snapshot producer exists yet
  (src/trader/sys/recovery/snapshots.py is absent and src/trader_domain/backup_model.py names
  no files), so binding the exact name is open debt of the FN27 owner.
- Not included: "brain logins (Q14), the archive (re-downloadable; its manifests are inside),
  the tape". The archive data is never restored, but its manifests are restored so the archive
  can be downloaded again and verified after a restore. Their only accepted paths are the files
  the archive mirror writes, ``archive/manifests/stage<N><suffix>`` with the stages 1, 2 and
  daily (numbered stages in general) and the suffixes .tsv, .summary.json, .complete and .retry;
  every other ``archive/`` path, the mirror's .tmp files included, stays never-restored. They
  are optional: the mirror writes them only after its first listing, so a backup without them
  is still complete.
- The release is ``major.minor.patch`` with each part in 0..65535: the ``.tbk1`` header carries
  the three parts as u16 fields. The bound is written here as plain data; the container code
  is not imported.
- P17 AMENDMENT 4 (kr-design :2415-2434) is checked and changes no FN31 or FN32 row. Its storage
  line (:2434) makes P17 :1555 follow the STORAGE GOVERNOR (no 90-day raw-tape prune) and names
  no backup content, so the tape stays never-restored.

Staleness needs the current manifest observed when the phrase is typed, so ``confirm`` takes
it as a keyword: the plan is recomputed from its own backup and must come out unchanged.

Routing. A confirmed restore sequence is DATA: it opens no entry and grants no authority. The
rest of this paragraph is the NARROW reading of P17 AMENDMENT 3 FN32 (:1942), pending owner
question Q2 below; this module settles neither reading. A ``.tbk1`` is restored by the root
wrapper ``trader-vault backup restore <file>`` (P17 :556, :1551), and the ``trader-vault`` root
wrappers run in trader-sbox (si-design :376). ``trader-safebox restore`` is a different path: it
restores sbox's own sealed export, the vault included (si-design :370).

(Q2) Does P17 AMENDMENT 3 FN32 (:1942), "a restore runs only through `trader-safebox restore`
and his act on the safe-box page", cover only sbox's own sealed export, or every restore? If
only that export, a `.tbk1` stays on the root wrapper ``trader-vault backup restore`` (P17 :556,
:1551). If every restore, the `.tbk1` restore, restore_plan's typed confirmation and
release_status's STUCK_SAFE "restore the pre-update snapshot" typed portal action (P17 :1542)
also need his act on the safe-box page. Compare P17 AMENDMENT 3 FN4 (:1933), which moved GO
LIVE, resumes and START there, and C19 (si-design :233), which keeps the one-confirmation parent
rollback on the portal too. web.sock (si-design :519-527) lists no restore verb today; its
nearest act is release.rollback_parent (:522), and adding a verb is LOCKED (:517).
"""

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

SHA256_HEX_LENGTH: Final = 64
SHORT_HASH_LENGTH: Final = 12
PATH_MAX_LENGTH: Final = 255
DAILY_SNAPSHOT_DEPTH: Final = 3
DAILY_SNAPSHOTS_PER_BACKUP: Final = 1
ARCHIVE_MANIFEST_DEPTH: Final = 3
RELEASE_PART_MAX: Final = 65535
_HEX: Final = frozenset("0123456789abcdef")
_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_ID_FIELDS: Final = ("backup_id", "key_id")
_SEGMENT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_VERSION: Final = re.compile(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}")
_DAILY_PREFIX: Final = ("snapshot", "daily")
_ARCHIVE_MANIFEST_PREFIX: Final = ("archive", "manifests")
_ARCHIVE_MANIFEST_NAME: Final = re.compile(
    r"stage(?:[1-9][0-9]{0,2}|daily)(?:\.tsv|\.summary\.json|\.complete|\.retry)"
)
_DIGEST_DOMAIN: Final = "trader-restore-plan-v1"


class RestoreItem(StrEnum):
    """What a ``.tbk1`` restore puts back: the daily snapshot and the archive manifests."""

    DAILY_SNAPSHOT = "DAILY_SNAPSHOT"
    ARCHIVE_MANIFESTS = "ARCHIVE_MANIFESTS"


class NeverRestored(StrEnum):
    """What a ``.tbk1`` restore never puts back (FN32 Not included and P17 AMENDMENT 3).

    VAULT_TV1 travels only in sbox's sealed export (``trader-safebox restore``); the portal
    leaf key and its certificate are issued again through tls.portal_leaf; a ``.tbk1`` never
    contains a CA key.
    """

    BRAIN_LOGINS = "BRAIN_LOGINS"
    ARCHIVE = "ARCHIVE"
    TAPE = "TAPE"
    VAULT_TV1 = "VAULT_TV1"
    PORTAL_CA_KEY = "PORTAL_CA_KEY"
    PORTAL_LEAF_KEY = "PORTAL_LEAF_KEY"
    PORTAL_LEAF_CERT = "PORTAL_LEAF_CERT"


RESTORED_ITEMS: Final[tuple[RestoreItem, ...]] = (
    RestoreItem.DAILY_SNAPSHOT,
    RestoreItem.ARCHIVE_MANIFESTS,
)
REQUIRED_ITEMS: Final[tuple[RestoreItem, ...]] = (RestoreItem.DAILY_SNAPSHOT,)
NEVER_RESTORED: Final[tuple[NeverRestored, ...]] = (
    NeverRestored.BRAIN_LOGINS,
    NeverRestored.ARCHIVE,
    NeverRestored.TAPE,
    NeverRestored.VAULT_TV1,
    NeverRestored.PORTAL_CA_KEY,
    NeverRestored.PORTAL_LEAF_KEY,
    NeverRestored.PORTAL_LEAF_CERT,
)

_NEVER_PREFIXES: Final = MappingProxyType(
    {
        "brain": NeverRestored.BRAIN_LOGINS,
        "archive": NeverRestored.ARCHIVE,
        "tape": NeverRestored.TAPE,
    }
)
_NEVER_EXACT: Final = MappingProxyType(
    {
        "vault/vault.tv1": NeverRestored.VAULT_TV1,
        "portal/ca.key": NeverRestored.PORTAL_CA_KEY,
        "portal/leaf.key": NeverRestored.PORTAL_LEAF_KEY,
        "portal/leaf.crt": NeverRestored.PORTAL_LEAF_CERT,
    }
)


class RestoreStep(StrEnum):
    """The confirmed restore steps: files only while core is stopped, entries after RECONCILE.

    RESUME_ENTRIES_ALLOWED applies only after a MATCH reconcile. A reconciliation mismatch is a
    HUMAN-only stop (P17 AMENDMENT 1 :1914): entries stay stopped until he acts. The steps are
    DATA: they open no entry and grant no authority.
    """

    STOP_ENTRIES = "STOP_ENTRIES"
    STOP_CORE = "STOP_CORE"
    RESTORE_FILES = "RESTORE_FILES"
    START_CORE = "START_CORE"
    RECONCILE = "RECONCILE"
    RESUME_ENTRIES_ALLOWED = "RESUME_ENTRIES_ALLOWED"


RESTORE_STEP_ORDER: Final[tuple[RestoreStep, ...]] = (
    RestoreStep.STOP_ENTRIES,
    RestoreStep.STOP_CORE,
    RestoreStep.RESTORE_FILES,
    RestoreStep.START_CORE,
    RestoreStep.RECONCILE,
    RestoreStep.RESUME_ENTRIES_ALLOWED,
)


class RestoreRefusalCode(StrEnum):
    PATH_GRAMMAR = "PATH_GRAMMAR"
    PATH_OUTSIDE_SET = "PATH_OUTSIDE_SET"
    PATH_NEVER_RESTORED = "PATH_NEVER_RESTORED"
    DUPLICATE_PATH = "DUPLICATE_PATH"
    MANIFEST_ORDER = "MANIFEST_ORDER"
    HASH_GRAMMAR = "HASH_GRAMMAR"
    SIZE_RANGE = "SIZE_RANGE"
    IDENTIFIER_GRAMMAR = "IDENTIFIER_GRAMMAR"
    VERSION_GRAMMAR = "VERSION_GRAMMAR"
    CREATED_RANGE = "CREATED_RANGE"
    UNVERIFIED_BACKUP = "UNVERIFIED_BACKUP"
    INCOMPLETE_BACKUP = "INCOMPLETE_BACKUP"
    DAILY_SNAPSHOT_COUNT = "DAILY_SNAPSHOT_COUNT"
    PLAN_INCONSISTENT = "PLAN_INCONSISTENT"
    STALE_PLAN = "STALE_PLAN"
    WRONG_PHRASE = "WRONG_PHRASE"


class RestoreRefusalError(ValueError):
    """A fixed refusal code; the refused value is never copied into the error."""

    def __init__(self, code: RestoreRefusalCode) -> None:
        self.code = code
        super().__init__(code.value)


def _native_str(value: object, what: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{what} must be a native str")
    return value


def _hex64(value: object, what: str) -> str:
    text = _native_str(value, what)
    if len(text) != SHA256_HEX_LENGTH or any(char not in _HEX for char in text):
        raise RestoreRefusalError(RestoreRefusalCode.HASH_GRAMMAR)
    return text


def _release_ok(text: str) -> bool:
    """``major.minor.patch`` without leading zeros, each part 0..65535 (the u16 header fields)."""
    if _VERSION.fullmatch(text) is None:
        return False
    return all(int(part) <= RELEASE_PART_MAX for part in text.split("."))


def _segments_ok(path: str) -> bool:
    if not 0 < len(path) <= PATH_MAX_LENGTH:
        return False
    return all(_SEGMENT.fullmatch(part) is not None for part in path.split("/"))


def _is_archive_manifest(parts: list[str]) -> bool:
    """Exactly ``archive/manifests/<name>`` with a name the archive mirror writes."""
    return (
        len(parts) == ARCHIVE_MANIFEST_DEPTH
        and tuple(parts[: len(_ARCHIVE_MANIFEST_PREFIX)]) == _ARCHIVE_MANIFEST_PREFIX
        and _ARCHIVE_MANIFEST_NAME.fullmatch(parts[-1]) is not None
    )


def classify_path(path: object) -> RestoreItem:
    """Map one logical manifest path to its restored item, or refuse it with a fixed code."""
    text = _native_str(path, "path")
    if not _segments_ok(text):
        raise RestoreRefusalError(RestoreRefusalCode.PATH_GRAMMAR)
    parts = text.split("/")
    if _is_archive_manifest(parts):
        return RestoreItem.ARCHIVE_MANIFESTS
    if text in _NEVER_EXACT or parts[0] in _NEVER_PREFIXES:
        raise RestoreRefusalError(RestoreRefusalCode.PATH_NEVER_RESTORED)
    if len(parts) == DAILY_SNAPSHOT_DEPTH and tuple(parts[: len(_DAILY_PREFIX)]) == _DAILY_PREFIX:
        return RestoreItem.DAILY_SNAPSHOT
    raise RestoreRefusalError(RestoreRefusalCode.PATH_OUTSIDE_SET)


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """One logical file: its closed-set path, byte size and lowercase sha256 hex."""

    path: str
    size: int
    sha256: str

    def __post_init__(self) -> None:
        classify_path(self.path)
        if type(self.size) is not int:
            raise TypeError("size must be a native int")
        if self.size < 0:
            raise RestoreRefusalError(RestoreRefusalCode.SIZE_RANGE)
        _hex64(self.sha256, "sha256")

    @property
    def item(self) -> RestoreItem:
        return classify_path(self.path)


def _entry_tuple(value: object) -> None:
    if type(value) is not tuple or any(type(entry) is not ManifestEntry for entry in value):
        raise TypeError("entries must be a native tuple of ManifestEntry")


@dataclass(frozen=True, slots=True)
class Manifest:
    """A frozen manifest: unique paths in strictly ascending order (``Manifest.of`` sorts)."""

    entries: tuple[ManifestEntry, ...]

    def __post_init__(self) -> None:
        _entry_tuple(self.entries)
        paths = [entry.path for entry in self.entries]
        if len(set(paths)) != len(paths):
            raise RestoreRefusalError(RestoreRefusalCode.DUPLICATE_PATH)
        if paths != sorted(paths):
            raise RestoreRefusalError(RestoreRefusalCode.MANIFEST_ORDER)

    @classmethod
    def of(cls, entries: tuple[ManifestEntry, ...]) -> Self:
        _entry_tuple(entries)
        return cls(tuple(sorted(entries, key=lambda entry: entry.path)))


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifiedBackup:
    """The verification summary of one ``.tbk1`` backup, delivered as plain DATA."""

    backup_id: str
    key_id: str
    release: str
    created_utc_ms: int
    manifest: Manifest
    all_chunks_verified: bool

    def __post_init__(self) -> None:
        for name in _ID_FIELDS:
            if _ID.fullmatch(_native_str(getattr(self, name), name)) is None:
                raise RestoreRefusalError(RestoreRefusalCode.IDENTIFIER_GRAMMAR)
        if not _release_ok(_native_str(self.release, "release")):
            raise RestoreRefusalError(RestoreRefusalCode.VERSION_GRAMMAR)
        if type(self.created_utc_ms) is not int:
            raise TypeError("created_utc_ms must be a native int")
        if self.created_utc_ms < 0:
            raise RestoreRefusalError(RestoreRefusalCode.CREATED_RANGE)
        if type(self.manifest) is not Manifest:
            raise TypeError("manifest must be a Manifest")
        if type(self.all_chunks_verified) is not bool:
            raise TypeError("all_chunks_verified must be a native bool")


def _entry_line(tag: str, entry: ManifestEntry) -> str:
    return f"{tag} {entry.path} {entry.size} {entry.sha256}"


def _plan_digest(backup: VerifiedBackup, current: Manifest) -> str:
    """The sha256 hex of the canonical plan inputs; any change gives a different digest."""
    lines = [
        _DIGEST_DOMAIN,
        backup.backup_id,
        backup.key_id,
        backup.release,
        str(backup.created_utc_ms),
        *(_entry_line("B", entry) for entry in backup.manifest.entries),
        *(_entry_line("C", entry) for entry in current.entries),
    ]
    return hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()


def confirmation_phrase(backup_id: str, digest: str) -> str:
    """The exact phrase to type: bound to the backup id and a short hash of the plan."""
    return f"RESTORE {backup_id} {digest[:SHORT_HASH_LENGTH]}"


def _sorted_paths(value: object) -> tuple[str, ...]:
    if type(value) is not tuple or any(type(path) is not str for path in value):
        raise TypeError("a diff list must be a native tuple of str")
    if list(value) != sorted(set(value)):
        raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class RestorePlan:
    """What a restore of ``backup`` would change; DATA until confirmed, never an approval."""

    backup: VerifiedBackup
    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed: tuple[str, ...]
    unchanged_count: int
    restored_items: tuple[RestoreItem, ...]
    never_restored: tuple[NeverRestored, ...]
    digest: str
    phrase: str

    def __post_init__(self) -> None:
        if type(self.backup) is not VerifiedBackup:
            raise TypeError("backup must be a VerifiedBackup")
        added = set(_sorted_paths(self.added))
        removed = set(_sorted_paths(self.removed))
        changed = set(_sorted_paths(self.changed))
        if added & removed or added & changed or removed & changed:
            raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)
        if type(self.unchanged_count) is not int:
            raise TypeError("unchanged_count must be a native int")
        if self.unchanged_count < 0:
            raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)
        if self.restored_items != RESTORED_ITEMS or self.never_restored != NEVER_RESTORED:
            raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)
        digest = _hex64(self.digest, "plan digest")
        expected = confirmation_phrase(self.backup.backup_id, digest)
        if _native_str(self.phrase, "phrase") != expected:
            raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)


def plan_restore(backup: VerifiedBackup, current: Manifest) -> RestorePlan:
    """Diff a fully verified backup against the current installation; refuse anything else.

    The backup must hold exactly one daily snapshot; the archive manifests are optional.
    """
    if type(backup) is not VerifiedBackup:
        raise TypeError("backup must be a VerifiedBackup")
    if type(current) is not Manifest:
        raise TypeError("current must be a Manifest")
    if backup.all_chunks_verified is not True:
        raise RestoreRefusalError(RestoreRefusalCode.UNVERIFIED_BACKUP)
    items = [entry.item for entry in backup.manifest.entries]
    present_items = set(items)
    if any(item not in present_items for item in REQUIRED_ITEMS):
        raise RestoreRefusalError(RestoreRefusalCode.INCOMPLETE_BACKUP)
    if items.count(RestoreItem.DAILY_SNAPSHOT) != DAILY_SNAPSHOTS_PER_BACKUP:
        raise RestoreRefusalError(RestoreRefusalCode.DAILY_SNAPSHOT_COUNT)
    restored = {entry.path: entry for entry in backup.manifest.entries}
    present = {entry.path: entry for entry in current.entries}
    added = tuple(sorted(path for path in restored if path not in present))
    removed = tuple(sorted(path for path in present if path not in restored))
    both = [path for path in restored if path in present]
    changed = tuple(sorted(path for path in both if restored[path] != present[path]))
    digest = _plan_digest(backup, current)
    return RestorePlan(
        backup=backup,
        added=added,
        removed=removed,
        changed=changed,
        unchanged_count=len(both) - len(changed),
        restored_items=RESTORED_ITEMS,
        never_restored=NEVER_RESTORED,
        digest=digest,
        phrase=confirmation_phrase(backup.backup_id, digest),
    )


@dataclass(frozen=True, slots=True)
class RestoreSequence:
    """The confirmed, ordered restore steps: entries resume only after RECONCILE.

    Its last step, RESUME_ENTRIES_ALLOWED, holds only once RECONCILE ends in a MATCH; a mismatch
    is a HUMAN-only stop and entries stay stopped. The sequence is DATA: it opens no entry and
    grants no authority.
    """

    backup_id: str
    digest: str
    steps: tuple[RestoreStep, ...]

    def __post_init__(self) -> None:
        if _ID.fullmatch(_native_str(self.backup_id, "backup_id")) is None:
            raise RestoreRefusalError(RestoreRefusalCode.IDENTIFIER_GRAMMAR)
        _hex64(self.digest, "sequence digest")
        if type(self.steps) is not tuple or any(type(s) is not RestoreStep for s in self.steps):
            raise TypeError("steps must be a native tuple of RestoreStep")
        if self.steps != RESTORE_STEP_ORDER:
            raise RestoreRefusalError(RestoreRefusalCode.PLAN_INCONSISTENT)


def confirm(plan: RestorePlan, typed: object, *, current: Manifest) -> RestoreSequence:
    """Accept the exact typed phrase for a plan that still matches ``current``.

    The plan is recomputed from its own backup and the current manifest observed now; any
    change in the diff or the inputs makes it STALE. The phrase is compared byte for byte.
    """
    if type(plan) is not RestorePlan:
        raise TypeError("plan must be a RestorePlan")
    if type(typed) is not str:
        raise TypeError("typed must be a native str")
    if plan_restore(plan.backup, current) != plan:
        raise RestoreRefusalError(RestoreRefusalCode.STALE_PLAN)
    if typed != plan.phrase:
        raise RestoreRefusalError(RestoreRefusalCode.WRONG_PHRASE)
    return RestoreSequence(plan.backup.backup_id, plan.digest, RESTORE_STEP_ORDER)
