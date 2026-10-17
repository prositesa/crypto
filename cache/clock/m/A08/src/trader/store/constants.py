"""Named constants of the Store. Every value cites the document id that fixes it.

No numeric literal other than 0 and 1 appears in the logic of the Store modules; they use the
names below (code rule "no magic numbers"). Values marked "proposed default" are configuration
defaults of the owner document and are passed in through ``DatabaseSettings``.
"""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

# ---------------------------------------------------------------------------
# Release grading (ARCHITECTURE.md AR-D-07, GLOSSARY.md 1.10, DEPLOYMENT_DESKTOP.md DP-HC01,
# research/runtime.md DB-04). The WAL-reset bug is present in 3.7.0 through 3.51.2.
# ---------------------------------------------------------------------------
SqliteVersion = tuple[int, int, int]

# First release of the main line that carries the fix.
MAINLINE_FIRST_FIXED: Final[SqliteVersion] = (3, 51, 3)
# Backport lines: (major, minor) -> first patch level that carries the fix (3.50.7, 3.44.6).
BACKPORT_FIRST_FIXED_PATCH: Final[Mapping[tuple[int, int], int]] = MappingProxyType(
    {(3, 50): 7, (3, 44): 6}
)
# Health-check label of the WARN grade (GL 1.10, DP-HC01).
WAL_RESET_EXPOSURE_LABEL: Final = "WAL_RESET_EXPOSURE"
# STRICT tables exist since SQLite 3.37.0 (research/runtime.md DB-08, GL 1.10 "STRICT tables").
# An older engine cannot run the schema at all, whatever the grade says.
MIN_STRICT_RELEASE: Final[SqliteVersion] = (3, 37, 0)
# Writers per database file that the single-writer design allows (AR-D-07 SW-1, AR-DB-02).
SINGLE_WRITER_COUNT: Final = 1

# Invariant ids of AR-D-07, in table order.
INVARIANT_IDS: Final = ("SW-1", "SW-2", "SW-3", "SW-4", "SW-5")

# ---------------------------------------------------------------------------
# Files (GL 1.10 "Engine and files", AR-S-14, AR-S-15)
# ---------------------------------------------------------------------------
CORE_DB_FILENAME: Final = "core.db"
MARKET_DB_FILENAME: Final = "market.db"
# Sidecar next to the database file that carries the OS-level writer lock (AR-D-07 SW-1, SW-5).
WRITER_LOCK_SUFFIX: Final = ".writer-lock"
# SQLite sidecar suffixes (research/runtime.md DB-01, DB-09). Only their length matters here.
SQLITE_WAL_SUFFIX: Final = "-wal"
SQLITE_SHM_SUFFIX: Final = "-shm"
# Windows MAX_PATH. LongPathsEnabled is 0 on the target PC (docs/evidence/step-1b/environment.md
# section 1); the database file plus its longest sidecar suffix must stay below it.
WINDOWS_MAX_PATH: Final = 260

# ---------------------------------------------------------------------------
# One file, one name, one lock (AR-D-07 SW-1: the writer lock and the -wal and -shm names derive
# from the file NAME, so a second spelling of one file would get a second writer).
# Windows rules (Win32 file naming conventions):
# ---------------------------------------------------------------------------
# Win32 strips trailing dots and spaces from a path component, so ``core.db.`` and ``core.db ``
# open ``core.db`` while their sidecars (``core.db..writer-lock``) are different files.
WINDOWS_STRIPPED_TRAILING_CHARS: Final = ". "
# ``:`` starts an NTFS alternate data stream (``core.db::$DATA`` is the main stream of core.db);
# the others are reserved characters of the Win32 naming rules.
WINDOWS_STREAM_SEPARATOR: Final = ":"
WINDOWS_RESERVED_NAME_CHARS: Final = frozenset('<>"|?*')
# The superscript digits one, two and three are device-name suffixes too.
_DEVICE_SUFFIXES: Final = "0123456789¹²³"
# Reserved device names: ``CON.db`` opens the console, not a file named CON.db.
RESERVED_DEVICE_NAMES: Final = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        *(f"COM{suffix}" for suffix in _DEVICE_SUFFIXES),
        *(f"LPT{suffix}" for suffix in _DEVICE_SUFFIXES),
    }
)
# 8.3 short names (``A_LONG~1.DB``): NTFS answers to them for the file with the long name.
SHORT_NAME_PATTERN: Final = re.compile(r"[^.~]{1,6}~[0-9]+(?:\.[^.]*)?")

# ---------------------------------------------------------------------------
# Pragmas (GL 1.10 "Engine and files" and "Access", research/runtime.md section 9)
# ---------------------------------------------------------------------------
JOURNAL_MODE_WAL: Final = "wal"
# research/runtime.md 9.2: runtime.db.busy_timeout_ms, "proposed default - to be calibrated by
# evidence".
DEFAULT_BUSY_TIMEOUT_MS: Final = 5000
# research/runtime.md 9.2: runtime.db.wal_autocheckpoint_pages; DB-03 "leave default" (1000).
DEFAULT_WAL_AUTOCHECKPOINT_PAGES: Final = 1000
# SQLite documents PRAGMA synchronous as 0 OFF, 1 NORMAL, 2 FULL, 3 EXTRA. OFF is never used
# (DB-03, DB-02); EXTRA equals FULL in WAL (DB-02).
SYNCHRONOUS_NORMAL_CODE: Final = 1
SYNCHRONOUS_FULL_CODE: Final = 2
FOREIGN_KEYS_ON: Final = 1
QUERY_ONLY_ON: Final = 1
QUERY_ONLY_OFF: Final = 0
MS_PER_S: Final = 1000

# ---------------------------------------------------------------------------
# OS-level writer lock (AR-D-07 SW-1, SW-5; D-01 single-instance lock is a separate lock)
# ---------------------------------------------------------------------------
# One byte at a fixed offset far beyond the diagnostic record, so that other processes can read
# the record while the byte is locked (Windows byte-range locks are mandatory). The offset itself
# is an implementation choice that no document fixes: accepted engineering bound EB-13
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
LOCK_REGION_OFFSET: Final = 1 << 20
LOCK_REGION_LENGTH: Final = 1
# Upper bound for the diagnostic record read back from a lock file. No document fixes it: accepted
# engineering bound EB-04 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
HOLDER_RECORD_MAX_BYTES: Final = 4096

# ---------------------------------------------------------------------------
# Volume classification (research/runtime.md DB-01, DB-09, DB-10; GL 1.10 "Location")
# ---------------------------------------------------------------------------
# GetDriveTypeW return values (Win32 documentation).
DRIVE_UNKNOWN: Final = 0
DRIVE_NO_ROOT_DIR: Final = 1
DRIVE_REMOVABLE: Final = 2
DRIVE_FIXED: Final = 3
DRIVE_REMOTE: Final = 4
DRIVE_CDROM: Final = 5
DRIVE_RAMDISK: Final = 6
DRIVE_KIND_NAMES: Final[Mapping[int, str]] = MappingProxyType(
    {
        DRIVE_UNKNOWN: "unknown",
        DRIVE_NO_ROOT_DIR: "no root directory",
        DRIVE_REMOVABLE: "removable",
        DRIVE_FIXED: "fixed",
        DRIVE_REMOTE: "remote (network)",
        DRIVE_CDROM: "optical",
        DRIVE_RAMDISK: "RAM disk",
    }
)
EXTENDED_PATH_PREFIX: Final = "\\\\?\\"
EXTENDED_UNC_PREFIX: Final = "\\\\?\\UNC\\"
UNC_PREFIX: Final = "\\\\"
PATH_SEPARATOR: Final = "\\"
