"""Prospective test3 metadata operation; author never executes this native program."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import select
import stat
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    class _ScopeType:
        directory: int | None

        def __init__(self, run: str) -> None: ...
        def verify(self) -> None: ...
        def close(self) -> None: ...


# Exact original Gate/control helpers, composed without altering their guards.
ORIGINAL_HELPERS = (
    'ROOT_ROLE_RUNS="/scratch/linux-gate-installed-role'
    '"\nROOT_ROLE_MODE=0o700\nROLE_UID=1010\nPROC_UID_FIEL'
    'DS=4\n_ROOT_ROLE_RUN_RE=re.compile(r"^[A-Za-z0-9][A'
    '-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}$")\nSTAT_STAR'
    "TTIME=19\nSTAT_PGRP=2\n\n\ndef _native_namespace_view("
    '):\n    """Fixed native self view. Metadata only; o'
    'uter Root/birth/boot checks remain mandatory."""\n '
    "   import ctypes\n    import errno\n    import os\n  "
    "  import re\n    import stat\n\n    held = []\n    dir"
    "ectories = []\n    proc_magic, ns_magic = 0x9FA0, 0"
    "x6E736673\n\n    def refuse():\n        raise ValueEr"
    'ror("NATIVE_NAMESPACE_VIEW_REFUSED")\n\n    def iden'
    "tity(meta):\n        return (meta.st_dev, meta.st_i"
    "no, meta.st_mode, meta.st_uid, meta.st_gid)\n\n    d"
    "ef filesystem(fd, expected):\n        library = cty"
    "pes.CDLL(None, use_errno=True)\n        storage = c"
    "types.create_string_buffer(256)\n        if (ctypes"
    ".sizeof(ctypes.c_long) != 8\n                or lib"
    "rary.fstatfs(fd, ctypes.byref(storage)) != 0\n     "
    "           or ctypes.c_long.from_buffer(storage).v"
    "alue != expected):\n            refuse()\n\n    def d"
    "irectory(name, parent=None):\n        flags = os.O_"
    "RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLO"
    "EXEC\n        fd = os.open(name, flags) if parent i"
    "s None else os.open(name, flags, dir_fd=parent)\n  "
    "      held.append(fd)\n        filesystem(fd, proc_"
    "magic)\n        before = os.fstat(fd)\n        named"
    " = os.stat(name, follow_symlinks=False) if parent "
    "is None else os.stat(\n            name, dir_fd=par"
    "ent, follow_symlinks=False)\n        if not stat.S_"
    "ISDIR(before.st_mode) or identity(before) != ident"
    "ity(named):\n            refuse()\n        directori"
    "es.append((fd, name, parent, identity(before)))\n  "
    "      return fd\n\n    def check_directories():\n    "
    "    for fd, name, parent, expected in directories:"
    "\n            named = os.stat(name, follow_symlinks"
    "=False) if parent is None else os.stat(\n          "
    "      name, dir_fd=parent, follow_symlinks=False)\n"
    "            if identity(os.fstat(fd)) != expected "
    "or identity(named) != expected:\n                re"
    "fuse()\n\n    def link_identity(parent, name):\n     "
    "   before = os.stat(name, dir_fd=parent, follow_sy"
    "mlinks=False)\n        if not stat.S_ISLNK(before.s"
    "t_mode):\n            refuse()\n        fd = os.open"
    "(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)\n"
    "        held.append(fd)\n        filesystem(fd, ns_"
    "magic)\n        native = os.fstat(fd)\n        if no"
    "t stat.S_ISREG(native.st_mode) or native.st_dev < "
    "0 or native.st_ino <= 0:\n            refuse()\n    "
    "    named = os.stat(name, dir_fd=parent)\n        i"
    "f ((native.st_dev, native.st_ino) != (named.st_dev"
    ", named.st_ino)\n                or identity(before"
    ") != identity(os.stat(name, dir_fd=parent, follow_"
    "symlinks=False))\n                or identity(nativ"
    "e) != identity(os.fstat(fd))):\n            refuse("
    ')\n        return {"dev": native.st_dev, "ino": nat'
    "ive.st_ino}\n\n    def missing(parent, name):\n      "
    "  try:\n            os.stat(name, dir_fd=parent, fo"
    "llow_symlinks=False)\n        except FileNotFoundEr"
    "ror as error:\n            if error.errno != errno."
    "ENOENT:\n                raise\n            return T"
    "rue\n        return False\n\n    def offsets(parent):"
    '\n        fd = os.open("timens_offsets", os.O_RDONL'
    "Y | os.O_NOFOLLOW | os.O_CLOEXEC |\n               "
    "      os.O_NONBLOCK, dir_fd=parent)\n        held.a"
    "ppend(fd)\n        filesystem(fd, proc_magic)\n     "
    "   before = os.fstat(fd)\n        if not stat.S_ISR"
    "EG(before.st_mode) or before.st_nlink != 1:\n      "
    "      refuse()\n        raw = bytearray()\n        w"
    "hile len(raw) <= 4096:\n            piece = os.read"
    "(fd, min(4097 - len(raw), 4096))\n            if no"
    "t piece:\n                break\n            raw.ext"
    "end(piece)\n        if (len(raw) > 4096 or identity"
    "(before) != identity(os.fstat(fd))\n               "
    ' or identity(before) != identity(os.stat("timens_o'
    'ffsets", dir_fd=parent,\n                          '
    "                              follow_symlinks=Fals"
    "e))):\n            refuse()\n        result = {}\n   "
    '     for line in raw.decode("ascii").splitlines():'
    "\n            parts = line.split()\n            if ("
    'len(parts) != 3 or parts[0] not in {"monotonic", "'
    'boottime"}\n                    or parts[0] in resu'
    'lt or re.fullmatch(r"-?(?:0|[1-9][0-9]*)", parts[1'
    ']) is None\n                    or re.fullmatch(r"('
    '?:0|[1-9][0-9]*)", parts[2]) is None):\n           '
    "     refuse()\n            seconds, nanoseconds = i"
    "nt(parts[1]), int(parts[2])\n            if not 0 <"
    "= nanoseconds < 1000000000:\n                refuse"
    '()\n            result[parts[0]] = {"seconds": seco'
    'nds, "nanoseconds": nanoseconds}\n        if set(re'
    'sult) != {"monotonic", "boottime"}:\n            re'
    "fuse()\n        return result\n\n    try:\n        pro"
    'c = directory("/proc")\n        process = directory'
    '(str(os.getpid()), proc)\n        ns = directory("n'
    's", process)\n        mandatory = {name: link_ident'
    'ity(ns, name) for name in ("pid", "user", "mnt")}\n'
    '        absent = (missing(ns, "time"), missing(ns,'
    ' "time_for_children"),\n                  missing(p'
    'rocess, "timens_offsets"))\n        if all(absent):'
    '\n            time_view = {"state": "LSTAT_ABSENT",'
    ' "paths": ["ns/time", "ns/time_for_children",\n    '
    "                                                  "
    '      "timens_offsets"]}\n        elif any(absent):'
    "\n            refuse()\n        else:\n            cu"
    'rrent, children = link_identity(ns, "time"), link_'
    'identity(ns, "time_for_children")\n            if c'
    "urrent != children:\n                refuse()\n     "
    '       time_view = {"state": "OBSERVED", "time": c'
    'urrent, "time_for_children": children,\n           '
    '              "offsets": offsets(process)}\n       '
    " check_directories()\n        if mandatory != {name"
    ': link_identity(ns, name) for name in ("pid", "use'
    'r", "mnt")}:\n            refuse()\n        final_ab'
    'sent = (missing(ns, "time"), missing(ns, "time_for'
    '_children"),\n                        missing(proce'
    'ss, "timens_offsets"))\n        if final_absent != '
    "absent:\n            refuse()\n        if not any(ab"
    'sent):\n            if (time_view["time"] != link_i'
    'dentity(ns, "time")\n                    or time_vi'
    'ew["time_for_children"] != link_identity(ns, "time'
    '_for_children")\n                    or time_view["'
    'offsets"] != offsets(process)):\n                re'
    "fuse()\n        check_directories()\n        result "
    '= {"format": "linux-gate.native-namespace-view.v1"'
    ', "mandatory": mandatory,\n                  "time_'
    'interface": time_view}\n    finally:\n        failur'
    "e = None\n        for fd in reversed(held):\n       "
    "     try:\n                os.close(fd)\n           "
    " except OSError as error:\n                failure "
    "= failure or error\n        if failure is not None:"
    '\n            raise ValueError("NATIVE_NAMESPACE_FD'
    '_RETIREMENT_UNCONFIRMED") from failure\n    return '
    'result\n\n\nclass InfraError(Exception):\n    """Docke'
    "r, the image or a container failed; the gate canno"
    't judge the tree."""\n\n\nclass UsageError(Exception)'
    ':\n    """The command line asks for something the g'
    'ate cannot do."""\n\n\ndef validate_root_role_run(run'
    ': str) -> str:\n    """Only the closed installed-ro'
    "le courier uses a nonce-named protected directory."
    '"""\n    if _ROOT_ROLE_RUN_RE.fullmatch(run) is Non'
    'e:\n        raise UsageError("invalid installed-rol'
    'e run name")\n    return run\n\n\nclass _RootRoleScope'
    ':\n    """Read-only native custody of the fixed pro'
    'tected nonce namespace."""\n\n    def __init__(self,'
    " run: str) -> None:\n        validate_root_role_run"
    "(run)\n        self.run = run\n        self.fds: lis"
    "t[int] = []\n        self.edges: list[tuple[int, st"
    "r, int]] = []\n        self.directory: int | None ="
    ' None\n        try:\n            current = os.open("'
    '/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |'
    " os.O_CLOEXEC)\n            self.fds.append(current"
    ')\n            for name in (None, "scratch", "linux'
    '-gate-installed-role", run):\n                if na'
    "me is not None:\n                    try:\n         "
    "               child = os.open(\n                  "
    "          name,\n                            os.O_R"
    "DONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOE"
    "XEC,\n                            dir_fd=current,\n "
    "                       )\n                    excep"
    "t FileNotFoundError:\n                        if na"
    'me == "scratch":\n                            raise'
    ' InfraError("installed-role native ancestor is abs'
    'ent") from None\n                        self.verif'
    "y()\n                        return  # Genuine abse"
    "nce under already verified, held Root ancestors.\n "
    "                   self.fds.append(child)\n        "
    "            self.edges.append((current, name, chil"
    "d))\n                    current = child\n          "
    "      self.check_directory(current, private=name i"
    'n ("linux-gate-installed-role", run))\n            '
    "self.directory = current\n            self.verify()"
    "\n        except BaseException:\n            self.cl"
    "ose()\n            raise\n\n    @staticmethod\n    def"
    " check_directory(fd: int, *, private: bool) -> Non"
    "e:\n        meta = os.fstat(fd)\n        if (\n      "
    "      not stat.S_ISDIR(meta.st_mode)\n            o"
    "r (meta.st_uid, meta.st_gid) != (0, 0)\n           "
    " or meta.st_mode & 0o022\n        ):\n            ra"
    'ise InfraError("installed-role native ancestor is '
    'unsafe")\n        if private and stat.S_IMODE(meta.'
    "st_mode) != ROOT_ROLE_MODE:\n            raise Infr"
    'aError("installed-role private ancestor mode is un'
    'safe")\n\n    def verify(self) -> None:\n        if n'
    'ot self.fds:\n            raise InfraError("install'
    'ed-role ancestor scope is retired")\n        self.c'
    "heck_directory(self.fds[0], private=False)\n       "
    " for parent, name, child in self.edges:\n          "
    '  self.check_directory(child, private=name in ("li'
    'nux-gate-installed-role", self.run))\n            b'
    "efore = os.fstat(child)\n            after = os.sta"
    "t(name, dir_fd=parent, follow_symlinks=False)\n    "
    '        fields = ("st_dev", "st_ino", "st_mode", "'
    'st_uid", "st_gid")\n            if any(getattr(befo'
    "re, key) != getattr(after, key) for key in fields)"
    ':\n                raise InfraError("installed-role'
    ' native ancestor changed")\n\n    def close(self) ->'
    " None:\n        closing, self.fds = self.fds, []\n  "
    "      self.directory = None\n        failure: OSErr"
    "or | None = None\n        for fd in reversed(closin"
    "g):\n            try:\n                os.close(fd)\n"
    "            except OSError as error:\n             "
    "   failure = failure or error\n        if failure i"
    's not None:\n            raise InfraError("installe'
    'd-role ancestor retirement is unconfirmed") from f'
    "ailure\n\n\ndef _root_role_boot_id(raw: str) -> str:\n"
    '    """Parse native boot DATA with the original AS'
    'CII/strip grammar."""\n    if not raw.isascii():\n  '
    '      raise InfraError("installed-role initial nat'
    'ive owner binding refused")\n    return raw.strip()'
    "\n\n\ndef _stat_fields(pid: int) -> list[str] | None:"
    '\n    """The fields of /proc/<pid>/stat after the c'
    "ommand name; None when there is no such process\n  "
    '  or it has ended (a zombie)."""\n    try:\n        '
    'text = Path(f"/proc/{pid}/stat").read_text(encodin'
    'g="utf-8", errors="replace")\n    except OSError:\n '
    '       return None\n    fields = text[text.rfind(")'
    '") + 2 :].split()\n    return fields if len(fields)'
    ' > STAT_STARTTIME and fields[0] not in {"Z", "X"} '
    "else None\n\n\ndef process_start(pid: int) -> int | N"
    'one:\n    """The start time of a live process (cloc'
    'k ticks since boot; no clock is read), or None."""'
    "\n    fields = _stat_fields(pid)\n    return int(fie"
    "lds[STAT_STARTTIME]) if fields else None\n\n\ndef gro"
    'up_members(pgid: int) -> list[int]:\n    """The liv'
    'e processes of the process group ``pgid``."""\n    '
    'members: list[int] = []\n    for entry in Path("/pr'
    'oc").iterdir():\n        if entry.name.isdigit():\n '
    "           fields = _stat_fields(int(entry.name))\n"
    "            if fields and fields[STAT_PGRP] == str"
    "(pgid):\n                members.append(int(entry.n"
    "ame))\n    return members\n\n\ndef group_alive(record:"
    ' Mapping[str, Any]) -> bool:\n    """Whether the pr'
    "ocess group a record names still has a live proces"
    "s. A leader with another\n    start time means the "
    "id went to a new process after the whole group had"
    " ended (an id stays\n    taken while any process of"
    ' its group lives)."""\n    pgid, start = record.get'
    '("pgid"), record.get("leader_start")\n    if type(p'
    "gid) is not int or pgid <= 1 or type(start) is not"
    " int:\n        return False\n    leader = process_st"
    "art(pgid)\n    if leader is not None and leader != "
    "start:\n        return False\n    return bool(group_"
    "members(pgid))\n\n\nclass ControlError(Exception):\n  "
    '  """A native observation or owned-resource retire'
    'ment failed."""\n\n\ndef require(condition: object) -'
    "> None:\n    if not condition:\n        raise Contro"
    'lError("SI9_ROOT_CONTROL_REFUSED")\n\n\ndef _role_clo'
    "se(fds: tuple[int, ...]) -> None:\n    failure: OSE"
    "rror | None = None\n    for fd in fds:\n        if f"
    "d >= 0:\n            try:\n                os.close("
    "fd)\n            except OSError as error:\n         "
    "       failure = failure or error\n    if failure i"
    's not None:\n        raise ControlError("SBOX_ROLE_'
    'FD_RETIREMENT_UNCONFIRMED") from failure\n\n\ndef _ro'
    'le_parent(path: Path) -> int:\n    """Only fixed na'
    "tive Root parents; never create or follow an ances"
    'tor."""\n    require(str(path) in {"/usr/local/lib"'
    ', "/opt", "/run"})\n    fds: list[int] = []\n    res'
    'ult = -1\n    try:\n        current = os.open("/", o'
    "s.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O"
    "_CLOEXEC)\n        fds.append(current)\n        for "
    "part in (None, *path.parts[1:]):\n            if pa"
    "rt is not None:\n                child = os.open(\n "
    "                   part,\n                    os.O_"
    "RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLO"
    "EXEC,\n                    dir_fd=current,\n        "
    "        )\n                fds.append(child)\n      "
    "          opened = os.fstat(child)\n               "
    " named = os.stat(part, dir_fd=current, follow_syml"
    "inks=False)\n                require((opened.st_dev"
    ", opened.st_ino) == (named.st_dev, named.st_ino))\n"
    "                current = child\n            meta ="
    " os.fstat(current)\n            require(stat.S_ISDI"
    "R(meta.st_mode) and (meta.st_uid, meta.st_gid) == "
    "(0, 0))\n            require(meta.st_mode & 0o022 ="
    "= 0)\n        result = fds.pop()\n    finally:\n     "
    "   try:\n            _role_close(tuple(reversed(fds"
    ")))\n        except ControlError:\n            if re"
    "sult >= 0:\n                _role_close((result,))\n"
    "            raise\n    return result\n\n\ndef _role_ui"
    "d_preabsence(uids: frozenset[int] = frozenset({ROL"
    'E_UID})) -> None:\n    """No pre-existing process o'
    "f a fixed UID (default 1010) may act in the handed"
    '-off state."""\n    for path in Path("/proc").iterd'
    "ir():\n        if not path.name.isdecimal():\n      "
    "      continue\n        try:\n            text = (pa"
    'th / "status").read_text(encoding="utf-8")\n       '
    " except FileNotFoundError:\n            continue  #"
    " A native process exited; no inferred owner or num"
    "eric kill.\n        # Preserve original ASCII split"
    "lines boundaries; Unicode separators\n        # rem"
    "ain process-name DATA or make the whole Uid contro"
    'l row refuse.\n        for separator in ("\\r", "\\v"'
    ', "\\f", "\\x1c", "\\x1d", "\\x1e"):\n            text '
    '= text.replace(separator, "\\n")\n        lines = te'
    'xt.split("\\n")\n        uid_lines = [line for line '
    'in lines if line.startswith("Uid:")]\n        requi'
    "re(all(line.isascii() for line in uid_lines))\n    "
    "    rows = [line.split()[1:] for line in uid_lines"
    "]\n        require(len(rows) == 1 and len(rows[0]) "
    "== PROC_UID_FIELDS)\n        require(all(word.isdec"
    "imal() for word in rows[0]))\n        require(uids."
    "isdisjoint(int(word) for word in rows[0]))\n\n\ndef _"
    "role_active(timer: int) -> None:\n    if select.sel"
    "ect([timer], [], [], 0)[0]:\n        raise ControlE"
    'rror("SBOX_ROLE_DEADLINE_EXPIRED")\n\n\ndef _timer(se'
    'conds: int) -> int:\n    """Arm once: the kernel ow'
    "ns expiration; no host-clock read or deadline rene"
    'wal."""\n    fd = os.timerfd_create(time.CLOCK_MONO'
    "TONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)\n   "
    " try:\n        os.timerfd_settime_ns(fd, initial=se"
    "conds * 1_000_000_000, interval=0)\n    except Base"
    "Exception:\n        os.close(fd)\n        raise\n    "
    "return fd\n"
)
_original = {**globals(), "time": time}
exec(compile(ORIGINAL_HELPERS, "<original-gate-parent-metadata>", "exec"), _original)  # noqa: S102 -- Fixed original stdlib helpers; no supplied code.
_timer = cast("Callable[[int], int]", _original["_timer"])
_role_active = cast("Callable[[int], None]", _original["_role_active"])
_role_close = cast("Callable[[tuple[int, ...]], None]", _original["_role_close"])
_role_parent = cast("Callable[[Path], int]", _original["_role_parent"])
_role_uid_preabsence = cast("Callable[[frozenset[int]], None]", _original["_role_uid_preabsence"])
_native_namespace_view = cast("Callable[[], dict[str, Any]]", _original["_native_namespace_view"])
_root_role_boot_id = cast("Callable[[str], str]", _original["_root_role_boot_id"])
group_alive = cast("Callable[[Mapping[str, Any]], bool]", _original["group_alive"])
_RootRoleScope = cast("type[_ScopeType]", _original["_RootRoleScope"])


RUN = "DIAG-P5-H3-GATE-A39083-NATIVE--role-5ecc9859ac6c2ed00caed8ef2b109640"
BOOT = "bf5edb1e-b251-441e-b85f-64aefc464634"
NAMESPACES = {
    "format": "linux-gate.native-namespace-view.v1",
    "mandatory": {
        "mnt": {"dev": 4, "ino": 4026533562},
        "pid": {"dev": 4, "ino": 4026533564},
        "user": {"dev": 4, "ino": 4026533389},
    },
    "time_interface": {
        "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
        "state": "LSTAT_ABSENT",
    },
}
IMAGE_SHA256 = "bd45de8ef26c94aa18c7ab685bcf4187323a955d4b14b58479bfb1d0937f5f6b"
IMAGE_PROOF_SHA256 = "c07109d8553ce8a24a722594ffff809490ff9b85bb22b0eab32f3641f8ae3d92"
OWNER_PID = 18407
OWNER_BIRTH = 41374840

RECORD_LIMIT = 4096
PROC_GROUP_FIELDS = 4
BAD_MODE = 0o777
IMAGE_MODE = 0o755
EXPECTED_BAD_PARENTS = {
    "/usr": {"dev": 21, "ino": 1705640, "from_mode": "0777", "to_mode": "0755"},
    "/usr/local": {"dev": 21, "ino": 1705641, "from_mode": "0777", "to_mode": "0755"},
}
ARGC = 3
FIELDS = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_mtime_ns",
    "st_ctime_ns",
)
PARENTS = ("/", "/usr", "/usr/local", "/usr/local/lib", "/opt", "/run")


def needed(condition: object, reason: str) -> None:
    if not condition:
        raise RuntimeError("CANONICAL_PARENT_REFUSED:" + reason)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def metadata(info: os.stat_result) -> dict[str, int]:
    return {field: int(getattr(info, field)) for field in FIELDS}


def owner_absent(timer: int) -> None:
    _role_active(timer)
    try:
        fd = os.pidfd_open(OWNER_PID)
    except ProcessLookupError:
        pass
    else:
        try:
            needed(bool(select.select([fd], [], [], 0)[0]), "ORIGINAL_OWNER_LIVE_OR_REUSED")
        finally:
            os.close(fd)
    for path in Path("/proc").iterdir():
        _role_active(timer)
        if not path.name.isdecimal():
            continue
        try:
            raw = (path / "stat").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            continue
        fields = raw.rpartition(b") ")[2].split()
        needed(len(raw) <= RECORD_LIMIT and len(fields) >= PROC_GROUP_FIELDS, "PROC_GROUP_DATA")
        needed(fields[2].isdigit() and fields[3].isdigit(), "PROC_GROUP_NUMBERS")
        needed(OWNER_PID not in (int(fields[2]), int(fields[3])), "ORIGINAL_GROUP_OR_SESSION_LIVE")
    _role_uid_preabsence(frozenset({1000, 1001, 1010}))
    _role_active(timer)


def witness(timer: int) -> None:
    _role_active(timer)
    needed(
        _root_role_boot_id(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii"))
        == BOOT,
        "BOOT_CHANGED",
    )
    needed(_native_namespace_view() == NAMESPACES, "NAMESPACE_CHANGED")
    _role_active(timer)


def namespace_absent(timer: int) -> bool:
    _role_active(timer)
    scope = _RootRoleScope(RUN)
    try:
        scope.verify()
        absent = scope.directory is None
    finally:
        scope.close()
    _role_active(timer)
    return absent


def run(phase: str, ack: str) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One original lease/FD/two-parent effect/retirement lifetime.
    needed(phase in {"observe", "restore"}, "PHASE")
    needed(
        (phase == "observe" and ack == "-")
        or (phase == "restore" and re.fullmatch(r"[0-9a-f]{64}", ack)),
        "ROOT_ACK",
    )
    needed(os.getresuid() == os.getresgid() == (0, 0, 0), "ROOT_CREDENTIALS")
    needed(os.uname().nodename == "trader-test3" and os.uname().machine == "aarch64", "TARGET")
    needed(sys.version_info[:3] == (3, 14, 8), "RUNTIME")
    owned: list[int] = []
    entries: dict[str, tuple[int, int | None, str, dict[str, int]]] = {}
    timer = -1
    result: dict[str, Any] = {}
    failure: BaseException | None = None

    def opened(path: str, parent: int | None, name: str, *, regular: bool = False) -> int:
        _role_active(timer)
        flags = (
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_CLOEXEC
            | (os.O_NONBLOCK if regular else os.O_DIRECTORY)
        )
        before = (
            Path(name).stat(follow_symlinks=False)
            if parent is None
            else os.stat(name, dir_fd=parent, follow_symlinks=False)
        )
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        owned.append(fd)
        current = os.fstat(fd)
        needed(metadata(before) == metadata(current), "FD_LSTAT_CHANGED:" + path)
        needed(
            stat.S_ISREG(current.st_mode) if regular else stat.S_ISDIR(current.st_mode),
            "TYPE:" + path,
        )
        needed(not current.st_mode & 0o7000, "FOREIGN_MODE_BITS:" + path)
        entries[path] = (fd, parent, name, metadata(current))
        return fd

    def recheck() -> None:
        _role_active(timer)
        for path, (fd, parent, name, before) in entries.items():
            named = (
                Path(name).stat(follow_symlinks=False)
                if parent is None
                else os.stat(name, dir_fd=parent, follow_symlinks=False)
            )
            needed(
                metadata(os.fstat(fd)) == metadata(named) == before, "HELD_PARENT_CHANGED:" + path
            )
        needed(
            os.pread(entries["lock"][0], RECORD_LIMIT + 1, 0) == lock_bytes, "LEASE_BYTES_CHANGED"
        )
        _role_active(timer)

    try:
        # Same original administrative kernel deadline, armed once, never renewed.
        timer = _timer(2)
        owned.append(timer)
        root = opened("/", None, "/")
        root_meta = os.fstat(root)
        needed(
            (root_meta.st_uid, root_meta.st_gid) == (0, 0) and not root_meta.st_mode & 0o022,
            "ROOT_PARENT",
        )
        data = opened("data", root, "data")
        info = os.fstat(data)
        needed(
            (info.st_uid, info.st_gid) == (1000, 1000) and not info.st_mode & 0o022, "DATA_PARENT"
        )
        runs = opened("runs", data, "test-runs")
        info = os.fstat(runs)
        needed(
            (info.st_uid, info.st_gid) in {(0, 0), (1000, 1000)} and not info.st_mode & 0o022,
            "RUNS_PARENT",
        )
        lock = opened("lock", runs, ".runner.lock", regular=True)
        info = os.fstat(lock)
        needed(
            info.st_nlink == 1
            and (info.st_uid, info.st_gid) in {(0, 0), (1000, 1000)}
            and not info.st_mode & 0o022
            and info.st_size <= RECORD_LIMIT,
            "LEASE_METADATA",
        )
        # Never call RouterLock.acquire/release: neither truncate nor rewrite the record.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock_bytes = os.pread(lock, RECORD_LIMIT + 1, 0)
        needed(len(lock_bytes) == info.st_size, "LEASE_READ_BOUND")
        witness(timer)
        usr = opened("/usr", root, "usr")
        local = opened("/usr/local", usr, "local")
        opened("/usr/local/lib", local, "lib")
        opened("/opt", root, "opt")
        opened("/run", root, "run")
        for path in PARENTS:
            info = os.fstat(entries[path][0])
            needed((info.st_uid, info.st_gid) == (0, 0), "FOREIGN_PARENT_OWNER:" + path)
            allowed = {IMAGE_MODE, BAD_MODE} if path in EXPECTED_BAD_PARENTS else {IMAGE_MODE}
            needed(stat.S_IMODE(info.st_mode) in allowed, "UNPROVED_PARENT_MODE:" + path)
        for path, expected in EXPECTED_BAD_PARENTS.items():
            info = os.fstat(entries[path][0])
            needed(
                (info.st_dev, info.st_ino) == (expected["dev"], expected["ino"]),
                "MEASURED_PARENT_REPLACED:" + path,
            )
        observed_bad = {
            path: expected
            for path, expected in EXPECTED_BAD_PARENTS.items()
            if stat.S_IMODE(entries[path][3]["st_mode"]) == BAD_MODE
        }
        recheck()
        parent_state = {
            "lease_metadata": entries["lock"][3],
            "lease_sha256": hashlib.sha256(lock_bytes).hexdigest(),
            "format": "p5.canonical-image-parent-state.v1",
            "target": "test3",
            "run": RUN,
            "boot": BOOT,
            "namespaces": NAMESPACES,
            "image_sha256": IMAGE_SHA256,
            "image_proof_sha256": IMAGE_PROOF_SHA256,
            "parents": {path: entries[path][3] for path in PARENTS},
            "approved_measured_bad_set": EXPECTED_BAD_PARENTS,
            "expected_bad_set": observed_bad,
        }
        state_digest = hashlib.sha256(canonical(parent_state)).hexdigest()
        absent = namespace_absent(timer)
        result = {
            "format": "p5.canonical-image-parent-report.v1",
            "phase": phase,
            "parent_state": parent_state,
            "parent_state_sha256": state_digest,
            "owned_namespace_absent": absent,
            "kernel_flock": "EXCLUSIVE_ACTUALLY_ACQUIRED_READONLY_RECORD",
            "lease_metadata": entries["lock"][3],
            "lease_sha256": hashlib.sha256(lock_bytes).hexdigest(),
            "effects": [],
            "native_case_accepted": False,
            "phase_accepted": False,
        }
        if phase == "restore":
            needed(state_digest == ack, "ROOT_ACK_STATE_CHANGED")
            needed(absent, "ORIGINAL_NAMESPACE_NOT_RETIRED")
            needed(bool(observed_bad), "NO_CURRENT_MEASURED_BAD_PARENT")
            for path in observed_bad:
                needed(
                    stat.S_IMODE(os.fstat(entries[path][0]).st_mode) == BAD_MODE,
                    "ONLY_MEASURED_BAD_PARENT:" + path,
                )
            record = json.loads(lock_bytes or b"{}")
            needed(type(record) is dict, "LEASE_RECORD_DATA")
            if record:
                needed(
                    type(record.get("pgid")) is int
                    and record["pgid"] > 1
                    and type(record.get("leader_start")) is int,
                    "LEASE_RECORD_OWNER",
                )
            needed(not group_alive(record), "LEASE_GROUP_LIVE")
            owner_absent(timer)
            witness(timer)
            needed(namespace_absent(timer), "ORIGINAL_NAMESPACE_REAPPEARED")
            recheck()
            _role_active(timer)
            for path, expected in observed_bad.items():
                _role_active(timer)
                recheck()
                fd, parent_fd, basename, before = entries[path]
                info = os.fstat(fd)
                needed(
                    (info.st_dev, info.st_ino, info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode))
                    == (expected["dev"], expected["ino"], 0, 0, BAD_MODE),
                    "FRESH_MEASURED_BAD_PARENT:" + path,
                )
                before_atime = info.st_atime_ns
                os.fchmod(fd, IMAGE_MODE)
                result["effects"].append(
                    {
                        "path": path,
                        "dev": expected["dev"],
                        "ino": expected["ino"],
                        "from_mode": "0777",
                        "to_mode": "0755",
                        "fchmod_completed": True,
                        "fsync_completed": False,
                    }
                )
                print(
                    "CANONICAL-PARENT-EFFECT " + canonical(result["effects"][-1]).decode("ascii"),
                    flush=True,
                )
                _role_active(timer)
                os.fsync(fd)
                result["effects"][-1]["fsync_completed"] = True
                after = metadata(os.fstat(fd))
                needed(stat.S_IMODE(after["st_mode"]) == IMAGE_MODE, "RESTORED_MODE:" + path)
                needed(
                    all(
                        after[key] == value
                        for key, value in before.items()
                        if key not in {"st_mode", "st_ctime_ns"}
                    ),
                    "NONMODE_ATTRIBUTE_CHANGED:" + path,
                )
                needed(os.fstat(fd).st_atime_ns == before_atime, "PARENT_ATIME_CHANGED:" + path)
                entries[path] = (fd, parent_fd, basename, after)
                recheck()
            witness(timer)
            owner_absent(timer)
            needed(namespace_absent(timer), "POST_NAMESPACE_REAPPEARED")
            for path in ("/usr/local/lib", "/opt", "/run"):
                _role_active(timer)
                fd = _role_parent(Path(path))
                _role_close((fd,))
            _role_active(timer)
            recheck()
            result["after_parents"] = {path: entries[path][3] for path in PARENTS}
            result["original_parent_guard"] = "PASSED_UNCHANGED"
        else:
            recheck()
            witness(timer)
        _role_active(timer)
    except BaseException as error:  # noqa: BLE001 -- Retain partial metadata effects then re-raise the original failure.
        failure = error
        print(
            "CANONICAL-PARENT-REFUSED "
            + canonical(
                {
                    "phase": phase,
                    "exception_type": type(error).__name__,
                    "effects": result.get("effects", []),
                    "observed_parents": {
                        path: entries[path][3] for path in PARENTS if path in entries
                    },
                    "native_case_accepted": False,
                    "phase_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
    finally:
        try:
            # Closing our held FD drops only our own flock; never explicitly unlock another holder.
            _role_close(tuple(reversed(owned)))
        except BaseException as close_error:
            if failure is not None:
                raise BaseExceptionGroup(
                    "parent body and own FD retirement failed", [failure, close_error]
                ) from None
            raise
    if failure is not None:
        raise failure
    return result


if __name__ == "__main__":
    needed(len(sys.argv) == ARGC, "ARGV")
    report = run(sys.argv[1], sys.argv[2])
    print("CANONICAL-PARENT-REPORT " + canonical(report).decode("ascii"), flush=True)
