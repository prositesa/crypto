"""Named constants of the Store. Every value cites the document id that fixes it.

No numeric literal other than 0 and 1 appears in the logic of the Store modules; they use the
names below (code rule "no magic numbers"). Values marked "proposed default" are configuration
defaults of the owner document and are passed in through ``DatabaseSettings``.
"""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from trader_domain.clock import NS_PER_S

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

# ---------------------------------------------------------------------------
# One file, one name, one lock (AR-D-07 SW-1: the writer lock and the -wal and -shm names derive
# from the file NAME, so a second name of one file would get a second writer). The product is
# Linux only (readme-answers "Windows dropped", 2026-10-15); the limits are the kernel's.
# ---------------------------------------------------------------------------
# NAME_MAX of <linux/limits.h>: the bytes of one path component. The database file name plus its
# longest sidecar suffix must fit, or the lock or the WAL cannot be created next to the file.
NAME_MAX: Final = 255
# PATH_MAX of <linux/limits.h>: the bytes of a path INCLUDING the terminating NUL. The database
# path plus its longest sidecar suffix must stay below it.
PATH_MAX: Final = 4096
# A path segment that names the parent directory: a second spelling of a path (POSIX.1-2024 XBD
# 4.16, "Pathname Resolution").
PARENT_SEGMENT: Final = ".."
# The mode of a database file the Store creates: SQLITE_DEFAULT_FILE_PERMISSIONS of the SQLite
# unix VFS (0644; the umask applies), the mode SQLite itself gives a database it creates. The -wal
# and -shm files take the mode of the database file.
DATABASE_FILE_MODE: Final = 0o644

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
# OS-level writer lock (AR-D-07 SW-1, SW-5; D-01 single-instance lock is a separate lock). The
# lock is ``flock`` on the whole sidecar file (Linux port task L3), so no byte region is named.
# ---------------------------------------------------------------------------
# The mode of a sidecar the Store creates (chmod(2); the umask applies): read and write for the
# owner only. ``flock`` needs no write access, so an account that could merely open the sidecar
# could take the lock and keep ``core`` from starting; the diagnostic record is for the owner.
WRITER_LOCK_FILE_MODE: Final = 0o600
# ``acquire(wait_for_dead_holder=True)``: attempts before the refusal stands, and the pause between
# two of them. Ten attempts one second apart is what the Windows lock did (the C runtime's
# ``LK_LOCK``, measured in docs/evidence/step-1b/ar-vp-experiments.md section 4; review finding
# SWSC-15); the Linux port keeps the ten attempts (task L3). The pause itself is an implementation
# choice that no document fixes: accepted engineering bound EB-13
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
WRITER_LOCK_ATTEMPTS: Final = 10
WRITER_LOCK_RETRY_INTERVAL_NS: Final = NS_PER_S
# Upper bound for the diagnostic record read back from a lock file. No document fixes it: accepted
# engineering bound EB-04 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
HOLDER_RECORD_MAX_BYTES: Final = 4096

# ---------------------------------------------------------------------------
# Volume classification (research/runtime.md DB-01, DB-09, DB-10; GL 1.10 "Location";
# readme-answers "USB HDD dropped" of 2026-10-15, which withdrew decision D4 of the Linux port)
# ---------------------------------------------------------------------------
# The kernel's mount table of the calling process (proc(5), /proc/pid/mountinfo).
MOUNTINFO_PATH: Final = "/proc/self/mountinfo"
# proc(5): "(3) major:minor", "(4) root", "(5) mount point"; zero-based field positions. The
# optional fields end with a single hyphen, after which come the file system type and the source.
MOUNTINFO_DEVICE_FIELD: Final = 2
MOUNTINFO_ROOT_FIELD: Final = 3
MOUNTINFO_MOUNT_POINT_FIELD: Final = 4
MOUNTINFO_OPTIONS_FIELD: Final = 5
# The first position the hyphen can take: after the six fields that precede the optional ones.
MOUNTINFO_FIRST_SEPARATOR_FIELD: Final = 6
MOUNTINFO_SEPARATOR: Final = b"-"
# proc(5): type, source and super options follow the hyphen.
MOUNTINFO_TAIL_FIELDS: Final = 3
MOUNTINFO_SUPER_OPTIONS_FIELD: Final = 2
# The kernel writes a space, tab, newline and backslash in a path as a backslash and three octal
# digits (``\040`` for a space; fs/proc_namespace.c, ``mangle``).
MOUNTINFO_ESCAPE: Final = re.compile(rb"\\([0-7]{3})")
OCTAL_BASE: Final = 8
# The root of the directory tree: the mount point every path is under.
ROOT_DIRECTORY: Final = "/"
# sysfs: the device of a block device by number, and by name (Documentation/ABI/stable/sysfs-dev,
# sysfs-block). The link resolves to the device's place on its bus.
SYS_DEV_BLOCK: Final = "/sys/dev/block"
SYS_CLASS_BLOCK: Final = "/sys/class/block"
DEVICE_DIRECTORY: Final = "/dev/"
# A block device attached through a USB bus has a USB host controller in its sysfs device path
# (``.../usb2/2-1/...``): the removable-media class of DB-10, refused (the router's internal NVMe
# is the only disk; readme-answers "USB HDD dropped").
USB_DEVICE_MARKER: Final = "/usb"
# The file systems on a local block device that the Store accepts (plan L2; DB-01: WAL needs a
# local file system with working shared memory and POSIX locks).
LOCAL_DISK_FILE_SYSTEMS: Final = frozenset({"ext4", "xfs", "btrfs"})
# Refused, by kind (DB-01, DB-09, DB-10; every other type is refused as well: fail closed).
NETWORK_FILE_SYSTEMS: Final = frozenset(
    {"nfs", "nfs4", "cifs", "smb3", "smbfs", "ceph", "glusterfs", "afs", "lustre", "9p", "virtiofs"}
)
FUSE_FILE_SYSTEMS: Final = frozenset({"fuse", "fuseblk"})
FUSE_SUBTYPE_PREFIX: Final = "fuse."
MEMORY_FILE_SYSTEMS: Final = frozenset({"tmpfs", "ramfs", "devtmpfs"})
UNION_FILE_SYSTEMS: Final = frozenset({"overlay", "aufs"})
IMAGE_FILE_SYSTEMS: Final = frozenset({"squashfs", "erofs", "iso9660"})
# The label of the only WARN grade of a volume (the health check shows it): a block device that
# cannot be identified. Unknown is never PASS. Removable media have no WARN grade: a device
# attached through USB is refused (decision D4 and its permanent WARN are withdrawn).
VOLUME_DEVICE_UNKNOWN_LABEL: Final = "VOLUME_DEVICE_UNKNOWN"
