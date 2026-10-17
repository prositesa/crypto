"""Write the mutation batches (JSON) next to this file. Review of L1-L5; not part of the tree."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

DBF = "src/trader/store/database_file.py"
VOL = "src/trader/store/volume.py"
WL = "src/trader/store/writer_lock.py"
SC = "src/trader/store/constants.py"
ST = "src/trader/store/store.py"
GATE = "scripts/linux_gate.py"
LOCK = "scripts/lock.py"
TLS = "src/trader/adapters/base/transport/tls.py"
BS = "src/trader/config/bootstrap.py"
KEYS = "src/trader/config/keys.py"
SETTINGS = "src/trader/config/settings.py"
FACTS = "src/trader/sys/preflight/facts.py"

STORE_ID = [
    "tests/unit/store/test_database_names.py",
    "tests/unit/store/test_database_aliases.py",
    "tests/unit/store/test_settings.py",
    "tests/unit/store/test_opener.py",
]
STORE_VOL = ["tests/unit/store/test_volume.py", "tests/unit/store/test_opener.py"]
STORE_LOCK = [
    "tests/unit/store/test_writer_lock.py",
    "tests/unit/store/test_faults_inprocess.py",
    "tests/unit/store/test_fail_closed_paths.py",
    "tests/unit/store/test_single_writer.py",
    "tests/unit/store/test_fault_kill.py",
    "tests/unit/store/test_database_aliases.py",
]
T_GATE = ["tests/unit/scaffold/test_linux_gate.py"]
T_LOCK = ["tests/unit/scaffold/test_lock.py"]
T_TLS = ["tests/unit/transport/test_wire_and_tls.py", "tests/contract/transport/test_contract.py"]
T_CONFIG = ["tests/unit/config", "tests/unit/ctl/test_preflight_checks.py"]


def m(mid, file, old, new, tests, **extra):
    return {"id": mid, "file": file, "old": old, "new": new, "tests": tests, **extra}


STORE = [
    # --- L2: names, paths, identity -------------------------------------------------------------
    m("S01", DBF, "    if len(encoded) + LONGEST_SIDECAR_SUFFIX > NAME_MAX:",
      "    if len(encoded) > NAME_MAX:", STORE_ID),
    m("S02", DBF, "    if len(encoded) + LONGEST_SIDECAR_SUFFIX >= PATH_MAX:",
      "    if len(encoded) + LONGEST_SIDECAR_SUFFIX > PATH_MAX:", STORE_ID),
    m("S03", DBF, "    if part == PARENT_SEGMENT:\n", "    if part == PARENT_SEGMENT + '/':\n",
      STORE_ID),
    m("S04", DBF, "    return sorted({char for char in text if not char.isprintable()})",
      "    return sorted({char for char in text if char == '\\x00'})", STORE_ID),
    m("S05", DBF, "        if status.st_nlink != 1:\n            found",
      "        if status.st_nlink > 2:\n            found", STORE_ID),
    m("S06", DBF, "        if directory_device != status.st_dev:\n            found",
      "        if directory_device != directory_device:\n            found", STORE_ID),
    m("S07", DBF, "        if resolved != str(self.path):", "        if resolved != resolved:",
      STORE_ID),
    m("S08", DBF, "        if (status.st_dev, status.st_ino) != self.key:",
      "        if status.st_ino != self.inode:", STORE_ID),
    m("S09", DBF, "    resolved = os.path.realpath(path)\n    if resolved != str(path):",
      "    resolved = os.path.realpath(path)\n    if resolved != os.path.realpath(path):",
      STORE_ID),
    m("S10", DBF, "    if status.st_nlink != 1:\n        raise",
      "    if status.st_nlink > 2:\n        raise", STORE_ID),
    m("S11", DBF, "    if directory_device != status.st_dev:\n        raise",
      "    if directory_device != directory_device:\n        raise", STORE_ID),
    m("S12", DBF, "    if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):",
      "    if found.st_ino != status.st_ino:", STORE_ID),
    m("S13", DBF, "    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC",
      "    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC", STORE_ID),
    m("S14", ST, "        if key in self._writers:",
      "        if key in self._writers and key not in self._writers:", STORE_ID + STORE_LOCK),
    # --- L2: the volume ---------------------------------------------------------------------------
    m("V01", VOL,
      '    return path == mount_point or path.startswith(mount_point.rstrip("/") + "/")',
      "    return path == mount_point or path.startswith(mount_point)", STORE_VOL),
    m("V02", VOL, "len(entry.mount_point) >= len(found.mount_point)",
      "len(entry.mount_point) > len(found.mount_point)", STORE_VOL),
    m("V03", VOL,
      "    raw = MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), field)",
      "    raw = field", STORE_VOL),
    m("V04", VOL, '    return "not one of the local disk file systems ext4, xfs and btrfs"',
      "    return None", STORE_VOL),
    m("V05", VOL, "    if USB_DEVICE_MARKER in device_path:",
      "    if device_path.endswith(USB_DEVICE_MARKER):", STORE_VOL),
    m("V06", VOL, "        return VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL, unknown",
      "        return VolumeGrade.PASS, VOLUME_DEVICE_UNKNOWN_LABEL, unknown", STORE_VOL),
    m("V07", VOL, "    resolved = os.path.realpath(path)\n    try:",
      "    resolved = os.path.abspath(path)\n    try:", STORE_VOL),
    m("V08", VOL, "    if entry.mount_point == resolved:",
      "    if entry.mount_point == resolved + '/':", STORE_VOL),
    m("V09", SC, 'LOCAL_DISK_FILE_SYSTEMS: Final = frozenset({"ext4", "xfs", "btrfs"})',
      'LOCAL_DISK_FILE_SYSTEMS: Final = frozenset({"ext4", "xfs", "btrfs", "overlay"})',
      STORE_VOL),
    # --- L3: the writer lock ----------------------------------------------------------------------
    m("W01", WL, "                fcntl.flock(fd, _EXCLUSIVE)",
      "                fcntl.lockf(fd, _EXCLUSIVE)", STORE_LOCK),
    m("W02", WL, "            fcntl.flock(probe, _EXCLUSIVE)",
      "            fcntl.lockf(probe, _EXCLUSIVE)", STORE_LOCK),
    m("W03", WL, "        fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)\n",
      "        fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)\n"
      "        os.set_inheritable(fd, True)\n", STORE_LOCK),
    m("W04", WL, "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC",
      "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW", STORE_LOCK),
    m("W05", WL, "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC",
      "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC", STORE_LOCK),
    m("W06", WL, "_LOOK_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC",
      "_LOOK_FLAGS = os.O_RDONLY | os.O_CLOEXEC", STORE_LOCK),
    m("W07", WL, "_CONTENTION_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})",
      "_CONTENTION_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN, errno.ENOLCK,"
      " errno.EACCES})", STORE_LOCK),
    m("W08", WL,
      "            return _identity(probe) == _identity(self._fd) and self._probe_is_refused(probe)",
      "            return self._probe_is_refused(probe)", STORE_LOCK),
    m("W09", WL, "            _require_name_leads_to(fd, path)\n", "            _identity(fd)\n",
      STORE_LOCK),
    m("W10", WL, "    if not stat.S_ISREG(mode):", "    if stat.S_ISDIR(mode):", STORE_LOCK),
    m("W11", SC, "WRITER_LOCK_FILE_MODE: Final = 0o600", "WRITER_LOCK_FILE_MODE: Final = 0o644",
      STORE_LOCK),
    m("W12", WL, "attempts=WRITER_LOCK_ATTEMPTS if wait_for_dead_holder else 1", "attempts=1",
      STORE_LOCK),
    m("W13", SC, "WRITER_LOCK_ATTEMPTS: Final = 10", "WRITER_LOCK_ATTEMPTS: Final = 3",
      STORE_LOCK),
    m("W14", WL, "                if exc.errno not in _CONTENTION_ERRNOS:",
      "                if exc.errno in ():", STORE_LOCK),
    m("W15", WL,
      "            os.ftruncate(fd, 0)\n        finally:\n            self._unlock_and_close(fd)",
      "            os.fsync(fd)\n        finally:\n            self._unlock_and_close(fd)",
      STORE_LOCK),
    m("W16", WL, "        unclean = bool(raw.strip(_BLANK_RECORD_BYTES))",
      "        unclean = previous is not None", STORE_LOCK),
    m("W17", WL, "            self._require_file_unchanged(database)\n",
      "            database.problems()\n", STORE_LOCK),
    m("W18", ST, "        acquisition = lock.acquire(wait_for_dead_holder=wait_for_dead_holder)",
      "        acquisition = lock.acquire()", STORE_LOCK),
    m("W19", WL, "            return exc.errno in _CONTENTION_ERRNOS",
      "            return True", STORE_LOCK),
]

L1 = [
    # --- the gate's verdict and the ledger ----------------------------------------------------------
    m("G01", GATE, "        for node, kind, leg in sorted(listed - observed.failures)",
      "        for node, kind, leg in sorted(listed - observed.failures - listed)", T_GATE),
    m("G02", GATE, "        for node, kind, leg in sorted(observed.failures - listed)",
      "        for node, kind, leg in sorted(observed.failures - listed - observed.failures)",
      T_GATE),
    m("G03", GATE,
      '                observed.failures |= {(f["id"], f["kind"], leg) for f in report["failures"]}',
      '                observed.failures |= {(f["id"], f["kind"], "A") for f in report["failures"]}',
      T_GATE),
    m("G04", GATE, "            if count > ceiling:", "            if count > ceiling + 1:", T_GATE),
    m("G05", GATE, "        ceiling = ceilings.get(reason, 0)",
      "        ceiling = ceilings.get(reason, 1)", T_GATE),
    m("G06", GATE,
      '            findings.append(f"skip entry {reason!r} now has no skip: delete this entry")',
      '            notes.append(f"skip entry {reason!r} now has no skip: delete this entry")',
      T_GATE),
    m("G07", GATE, "is not None and number < task\n", "is not None and number < task - 1\n",
      T_GATE),
    m("G08", GATE, '            findings.append(f"step {step} did not run")', "            continue",
      T_GATE),
    m("G09", GATE,
      '    steps += [(s, MYPY_OK if s == "mypy" else EXIT_ZERO) for s in TOOL_STEPS]',
      "    steps += [(s, MYPY_OK) for s in TOOL_STEPS]", T_GATE),
    m("G10", GATE, "        elif seen != entry.count:", "        elif seen > entry.count:", T_GATE),
    m("G11", GATE, "                and entry.code == error.code\n",
      "                and entry.code in {error.code, entry.code}\n", T_GATE),
    m("G12", GATE, "    if owner not in OWNER_TASKS:",
      "    if owner not in (*OWNER_TASKS, UNOWNED):", T_GATE),
    m("G13", GATE, "        for k in _duplicates(e.key for e in ledger.pytest)",
      "        for k in _duplicates(())", T_GATE),
    m("G14", GATE, "    findings = ledger_problems + findings", "    findings = [*findings]",
      T_GATE),
    m("G15", GATE, '"--network", "bridge" if spec.network else "none",',
      '"--network", "bridge",', T_GATE),
    m("G16", GATE, "            if not stat.S_ISREG(status.st_mode):",
      "            if stat.S_ISDIR(status.st_mode):", T_GATE),
    m("G17", GATE, '            kind = "failed" if when == "call" else "error"',
      '            kind = "failed"', T_GATE),
    m("G18", GATE,
      '            self.failures.append({"id": str(getattr(report, "nodeid", "")), '
      '"kind": "collect"})',
      "            pass", T_GATE),
    m("G19", GATE, '                observed.skips[leg] = Counter(report["skips"])',
      "                observed.skips[leg] = Counter()", T_GATE),
    m("G20", GATE, '    "A": {"PYTHONUTF8": "0", "LC_ALL": "C"},',
      '    "A": {"PYTHONUTF8": "0", "LC_ALL": "C.UTF-8"},', T_GATE),
    m("G21", GATE, "    if _PLUGIN.path is not None:\n        document",
      "    if _PLUGIN.path is None:\n        document", T_GATE),
    m("G22", GATE, '"--user", spec.user,', '"--user", "0:0",', T_GATE),
    m("G23", GATE, '_TASK_RE: Final = re.compile(r"^L(\\d+)(?!\\d)")',
      '_TASK_RE: Final = re.compile(r"^L(\\d)")', T_GATE),
    # --- lock.py ------------------------------------------------------------------------------------
    m("K01", LOCK, "and minor <= MAX_GLIBC_MINOR else None",
      "and minor <= MAX_GLIBC_MINOR + 1 else None", T_LOCK),
    m("K02", LOCK, 'int(m["minor"]) <= MAX_ABI3_MINOR', 'int(m["minor"]) <= MAX_ABI3_MINOR + 1',
      T_LOCK),
    m("K03", LOCK, '    if tags.abis == {"none"} and "py3" in tags.pythons:',
      '    if tags.abis == {"none"}:', T_LOCK),
    m("K04", LOCK, "    return arch if arch in ARCHES and minor",
      '    return arch if arch in (*ARCHES, "armv7l") and minor', T_LOCK),
    m("K05", LOCK,
      "    elif len(arches) != 1 or (ANY_ARCH in arches and len(tags.platforms) != 1):",
      "    elif ANY_ARCH in arches and len(tags.platforms) != 1:", T_LOCK),
    m("K06", LOCK, "    if tuple(libc) != TARGET_LIBC:",
      "    if tuple(libc)[0] != TARGET_LIBC[0]:", T_LOCK),
    m("K07", LOCK, "    if machine != arch:", "    if machine not in ARCHES:", T_LOCK),
    m("K08", LOCK,
      "    return sorted({canonical(name) for name in names} & WINDOWS_ONLY_NAMES)",
      '    return sorted({canonical(name) for name in names} & (WINDOWS_ONLY_NAMES - {"pywin32"}))',
      T_LOCK),
    m("K09", LOCK, "        if sorted(hashes) != sorted(listed) or",
      "        if not set(hashes) <= set(listed) or", T_LOCK),
    m("K10", LOCK, "        if found not in {arch, ANY_ARCH}:",
      "        if found not in {*ARCHES, ANY_ARCH}:", T_LOCK),
    m("K11", LOCK, "    if len(versions) != 1:", "    if len(versions) > 2:", T_LOCK),
    m("K12", LOCK, 'for n in sorted(names - everywhere)]', 'for n in sorted(names - names)]',
      T_LOCK),
    m("K13", LOCK, "        if expected[name] != resolved[name]\n",
      "        if expected[name] != expected[name]\n", T_LOCK),
    m("K14", LOCK, "        for name in sorted(set(resolved) - set(expected))\n",
      "        for name in sorted(set(resolved) - set(resolved))\n", T_LOCK),
    m("K15", LOCK, "            if prior[:2] != (version, frozenset(hashes)):",
      "            if prior[0] != version:", T_LOCK),
    m("K16", LOCK, "        if len(set(hashes)) != len(hashes):",
      "        if len(set(hashes)) > len(hashes):", T_LOCK),
    m("K17", LOCK, '        elif target["glibc"] != TARGET_LIBC[1]:',
      '        elif target["glibc"] != target["glibc"]:', T_LOCK),
    m("K18", LOCK,
      "        if not isinstance(uploaded, str) or start - datetime.fromisoformat(uploaded) < limit:",
      "        if isinstance(uploaded, str) and start - datetime.fromisoformat(uploaded) < limit:",
      T_LOCK),
    m("K19", LOCK, "            if name in WINDOWS_ONLY_NAMES:",
      '            if name in WINDOWS_ONLY_NAMES - {"pywin32"}:', T_LOCK),
    m("K20", LOCK, "if name not in WINDOWS_ONLY_NAMES}", "if name in WINDOWS_ONLY_NAMES}", T_LOCK),
    # --- data -----------------------------------------------------------------------------------------
    m("D01", "requirements.lock",
      "cryptography==50.0.2 \\\n"
      "    --hash=sha256:9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079 \\\n"
      "    --hash=sha256:87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04\n",
      "cryptography==50.0.2 \\\n"
      "    --hash=sha256:9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079\n",
      T_LOCK),
    m("D02", "deps/release-ages.json", '"upload_time": "2026-09-11T19:09:12.880981Z"',
      '"upload_time": "2026-10-14T19:09:12.880981Z"', T_LOCK),
    {
        "id": "D03",
        "tests": T_LOCK,
        "edits": [
            {
                "file": "deps/lock-manifest.json",
                "old": '"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl",\n'
                '            "sha256": "9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079"',
                "new": '"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl",\n'
                '            "sha256": "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"',
                "count": 4,
            },
            {
                "file": "deps/lock-manifest.json",
                "old": '"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",\n'
                '            "sha256": "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"',
                "new": '"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",\n'
                '            "sha256": "9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079"',
                "count": 4,
            },
        ],
    },
]

L45 = [
    # --- L4 TLS -------------------------------------------------------------------------------------
    m("T01", TLS, "    if context.cert_store_stats()[_CA_CERTIFICATES] == 0:",
      '    if context.cert_store_stats()["x509"] == 0:', T_TLS),
    m("T02", TLS, "        context.load_verify_locations(cafile=str(source))\n",
      "        context.load_verify_locations(cafile=str(source))\n"
      "        context.set_default_verify_paths()\n", T_TLS),
    m("T03", TLS, "        context.load_verify_locations(cafile=str(source))\n",
      "        context.load_verify_locations(cafile=str(source))\n"
      "        context.load_default_certs()\n", T_TLS),
    m("T04", TLS, "    context.verify_mode = ssl.CERT_REQUIRED",
      "    context.verify_mode = ssl.CERT_OPTIONAL", T_TLS),
    m("T05", TLS, "    context.check_hostname = True", "    context.check_hostname = False",
      T_TLS),
    m("T06", TLS, "    context.minimum_version = ssl.TLSVersion.TLSv1_2",
      "    context.minimum_version = ssl.TLSVersion.TLSv1", T_TLS),
    m("T07", TLS, '        source, name = trust_anchor_file, "trust anchor file"',
      '        source, name = ca_bundle, "trust anchor file"', T_TLS),
    m("T08", TLS, "    except (OSError, ssl.SSLError):", "    except OSError:", T_TLS),
    m("T09", TLS, "    context.keylog_filename = None  # type: ignore[assignment]\n", "", T_TLS),
    m("T10", TLS,
      "    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN",
      "    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN", T_TLS),
    # --- L5 configuration ---------------------------------------------------------------------------
    m("C01", BS, '_DOT_SEGMENTS: Final = frozenset({".", ".."})',
      '_DOT_SEGMENTS: Final = frozenset({"."})', T_CONFIG),
    m("C02", BS, "    return path == base or path.is_relative_to(base)", "    return path == base",
      T_CONFIG),
    m("C03", BS, "    if is_within(text, HARNESS_HOME):", "    if text == HARNESS_HOME:", T_CONFIG),
    m("C04", BS, "    AfterValidator(check_not_in_harness_home),\n]", "]", T_CONFIG),
    m("C05", BS,
      "    if any(unicodedata.category(char) == _CONTROL_CATEGORY for char in text):",
      "    if '\\x00' in text:", T_CONFIG),
    m("C06", BS, '    if "" in segments:', '    if "" in segments[:-1]:', T_CONFIG),
    m("C07", BS, "    if not text.startswith(_SEPARATOR):",
      "    if not text.startswith(_SEPARATOR) and False:", T_CONFIG),
    m("C08", BS, "    if len(encoded) > MAX_DIRECTORY_BYTES:",
      "    if len(text) > MAX_DIRECTORY_BYTES:", T_CONFIG),
    m("C09", BS, "    if any(len(_utf8(segment)) > NAME_MAX for segment in segments):",
      "    if any(len(segment) > NAME_MAX for segment in segments):", T_CONFIG),
    m("C10", BS, "    if socket is None or len(_utf8(str(socket))) < SUN_PATH_MAX:",
      "    if socket is None or len(_utf8(str(socket))) <= SUN_PATH_MAX:", T_CONFIG),
    m("C11", SETTINGS,
      "        issues.extend(directories_within(bootstrap, values.get(HARNESS_ROOT_KEY)))",
      "        issues.extend(directories_within(bootstrap, HARNESS_ROOT_KEY))", T_CONFIG),
    m("C12", KEYS, '_PROGRAM_ACCOUNTS: Final = frozenset({"root", "core", "portal", "deploy"})',
      '_PROGRAM_ACCOUNTS: Final = frozenset({"core", "portal", "deploy"})', T_CONFIG),
    m("C13", KEYS, "        check_directory(value)\n    except ValueError as exc:",
      "        str(value)\n    except ValueError as exc:", T_CONFIG),
    m("C14", BS, "        if not start <= port <= end:", "        if not start < port < end:",
      T_CONFIG),
    m("C15", BS, "        return not any(low <= port <= high for low, high in self.reserved)",
      "        return False", T_CONFIG),
    m("C16", BS, "    if low > high or high > TCP_PORT_MAX:", "    if low > high:", T_CONFIG),
    m("C17", BS, "            if is_within(one, two) or is_within(two, one):",
      "            if one == two:", T_CONFIG),
    m("C18", KEYS, '_LINUX_ACCOUNT: Final = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")',
      '_LINUX_ACCOUNT: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,31}$")', T_CONFIG),
    m("C19", FACTS, '"(RouterOS /system/ntp/client), repeat (BX-TIME-02, BX-TIME-04)",',
      '"(Windows Time), repeat (BX-TIME-02, BX-TIME-04)",', T_CONFIG),
    m("C20", BS, "        if self.ipc.kind is not IpcKind.UNIX_SOCKET:",
      "        if self.ipc.kind is IpcKind.UNIX_SOCKET:", T_CONFIG),
    m("C21", BS, '    if "\\\\" in text:', '    if "\\\\\\\\" in text:', T_CONFIG),
    m("C22", BS, "        if is_within(getattr(config.paths, name), root)",
      "        if getattr(config.paths, name) == root", T_CONFIG),
    m("C23", BS, "    if text == _SEPARATOR:", "    if text == _SEPARATOR + _SEPARATOR:", T_CONFIG),
]


R2 = [
    m("S15", DBF, "    if len(encoded) > NAME_MAX:\n        return f\"a directory name",
      "    if len(encoded) > NAME_MAX + 1:\n        return f\"a directory name", STORE_ID),
    m("S16", DBF, '_NOT_A_FILE_NAME = frozenset({"", ".", PARENT_SEGMENT})',
      '_NOT_A_FILE_NAME = frozenset({"", "."})', STORE_ID),
    m("S17", DBF, "    bad = _unprintable(part)\n", "    bad = _unprintable('')\n", STORE_ID),
    m("W20", WL, "        except OSError:\n            return False\n        finally:",
      "        except OSError:\n            return True\n        finally:", STORE_LOCK),
    m("W21", WL, "        self._never_set.wait(duration_ns / NS_PER_S)",
      "        self._never_set.wait(0)", STORE_LOCK),
    m("V10", VOL, "        if not mount_point.startswith(ROOT_DIRECTORY) or not tail[0]:",
      "        if not tail[0]:", STORE_VOL),
    m("K21", LOCK, '        if not found and wheel_arch(filename) != wheel["arch"]:',
      "        if not found and wheel_arch(filename) != wheel_arch(filename):", T_LOCK),
    m("K22", LOCK, "        if tags.name != name or tags.version != version:",
      "        if tags.name != name:", T_LOCK),
    m("K23", LOCK, "            if other is not None and other != pin:",
      "            if other is not None and other != other:", T_LOCK),
    m("K24", LOCK, "        if any(note != group_notes[0] for note in group_notes):",
      "        if any(note != note for note in group_notes):", T_LOCK),
    m("K25", LOCK, "    if len({wheel.sha256 for wheel in wheels.values()}) != len(wheels):",
      "    if len({wheel.sha256 for wheel in wheels.values()}) > len(wheels):", T_LOCK),
    m("K26", LOCK, "        if tags.name != name or tags.version not in versions:",
      "        if tags.name != name:", T_LOCK),
    m("K27", LOCK, "    if sorted(options) != sorted(GLOBAL_OPTIONS):",
      "    if set(options) - set(GLOBAL_OPTIONS):", T_LOCK),
    {
        "id": "K28",
        "tests": T_LOCK,
        "edits": [
            {"file": LOCK, "old": "        if sorted(hashes) != sorted(listed) or",
             "new": "        if not set(hashes) <= set(listed) or"},
            {"file": "requirements.lock",
             "old": "cryptography==50.0.2 \\\n"
             "    --hash=sha256:9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079 \\\n"
             "    --hash=sha256:87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04\n",
             "new": "cryptography==50.0.2 \\\n"
             "    --hash=sha256:9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079\n"},
        ],
    },
    m("C24", BS, "    if not text or text != text.strip():", "    if not text:", T_CONFIG),
    m("C25", BS, "    match = _LOCAL_RANGE_TEXT.fullmatch(text)",
      "    match = _LOCAL_RANGE_TEXT.match(text)", T_CONFIG),
    m("C26", BS, "        match = _RESERVED_ITEM.fullmatch(item)",
      "        match = _RESERVED_ITEM.match(item)", T_CONFIG),
    m("C27", BS, "    if low > high or high > TCP_PORT_MAX:", "    if high > TCP_PORT_MAX:",
      T_CONFIG),
    m("C28", BS, "        except OSError as exc:\n            raise single_issue(\n"
      "                IssueKind.UNREADABLE, _PROC,",
      "        except FileNotFoundError as exc:\n            raise single_issue(\n"
      "                IssueKind.UNREADABLE, _PROC,", T_CONFIG),
    m("C29", BS, "    return path == base or path.is_relative_to(base)",
      "    return str(path).startswith(str(base))", T_CONFIG),
]

FULL_SUITE = [
    "tests",
    "--ignore=tests/unit/ctl/test_entry.py",
    "--ignore=tests/unit/ctl/test_key_model_wiring.py",
    "--ignore=tests/unit/ctl/test_market_entry.py",
    "--deselect=tests/unit/vault/test_commands.py::test_main_runs_a_command_with_the_pieces_it_composes",
    "--deselect=tests/unit/vault/test_commands.py::test_main_without_a_terminal_stores_nothing",
    "--deselect=tests/unit/vault/test_commands.py::test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing",
    "--deselect=tests/unit/vault/test_commands.py::test_python_dash_m_without_arguments_prints_usage_and_exits_2",
    "--deselect=tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries",
]


def full(mutants: list[dict], ids: list[str]) -> list[dict]:
    chosen = [dict(x, tests=FULL_SUITE) for x in mutants if x["id"] in ids]
    assert len(chosen) == len(ids), ids
    return chosen


PROBE_OF = {
    "S08": "identity_device", "S12": "resolve_device", "W06": "look_nofollow",
    "C08": "directory_bytes", "K09": "manifest_hash_set", "K15": "cross_lock_hashes",
    "K16": "duplicate_hash",
}


def probes(mutants: list[dict]) -> list[dict]:
    chosen = []
    for x in mutants:
        if x["id"] in PROBE_OF:
            probe = {k: v for k, v in x.items() if k != "tests"}
            probe["id"] = "P-" + x["id"]
            probe["cmd"] = ["/opt/venv/bin/python", "/src/_wf/mutation/probes.py",
                            PROBE_OF[x["id"]]]
            chosen.append(probe)
    assert len(chosen) == len(PROBE_OF)
    return chosen


def main() -> None:
    fulla = full(STORE + L45, ["S08", "S12", "W06", "C08"])
    fullb = full(L1, ["K09", "K15", "K16"])
    for name, mutants in (("store", STORE), ("l1", L1), ("l45", L45), ("r2", R2),
                          ("fulla", fulla), ("fullb", fullb),
                          ("probes", probes(STORE + L1 + L45))):
        ids = [x["id"] for x in mutants]
        assert len(ids) == len(set(ids)), name
        (HERE / f"{name}.json").write_text(
            json.dumps({"timeout_s": 2400 if name.startswith("full") else 1200,
                        "mutants": mutants}, indent=1), encoding="utf-8"
        )
        print(name, len(mutants))


if __name__ == "__main__":
    main()
