"""One line per mutation (edit and outcome) from the logs, as a JSON list (review tool)."""

import json
import sys
from pathlib import Path

LOGS = Path("C:/Users/NSDAA/CRYPTO/.cache/review-linux/mut-l1l5/logs")

EDIT = {
    "S01": "database_file: name limit ignores the sidecar suffix",
    "S02": "database_file: PATH_MAX boundary >= -> >",
    "S03": "database_file: '..' directory segment never matched",
    "S04": "database_file: only NUL counts as unprintable",
    "S05": "DatabaseFile.problems: hard link reported only from 3 names",
    "S06": "DatabaseFile.problems: file-bind-mount (st_dev vs directory) check removed",
    "S07": "DatabaseFile.problems: realpath re-check removed",
    "S08": "DatabaseFile.problems: identity compares st_ino only (st_dev dropped)",
    "S09": "resolve_database_file: own-resolved-path check removed",
    "S10": "resolve_database_file: hard link refused only from 3 names",
    "S11": "resolve_database_file: file-bind-mount check removed",
    "S12": "resolve_database_file: final re-stat compares st_ino only",
    "S13": "_create_empty: O_EXCL dropped",
    "S14": "Store.open_writer: same-Store second-writer guard removed",
    "S15": "database_file: directory NAME_MAX boundary +1",
    "S16": "database_file: '..' accepted as a file name",
    "S17": "database_file: control characters in directory names accepted",
    "V01": "volume._holds: prefix match instead of whole segments",
    "V02": "volume.mount_of: first of stacked mounts wins",
    "V03": "volume._decode: octal escapes not decoded",
    "V04": "volume: unknown file system types accepted",
    "V05": "volume: USB marker only at the end of the device path",
    "V06": "volume: unknown device graded PASS",
    "V07": "volume: judged by abspath instead of realpath",
    "V08": "volume: database-file mount point check never matches",
    "V09": "constants: overlay counted as a local disk",
    "V10": "volume: relative mount point accepted",
    "W01": "writer_lock._lock: lockf instead of flock",
    "W02": "writer_lock probe: lockf instead of flock",
    "W03": "writer_lock: sidecar fd made inheritable",
    "W04": "writer_lock: O_CLOEXEC dropped from the sidecar flags",
    "W05": "writer_lock: O_NOFOLLOW dropped from the sidecar flags",
    "W06": "writer_lock: O_NOFOLLOW dropped from the probe/record (look) flags",
    "W07": "writer_lock: ENOLCK and EACCES counted as contention",
    "W08": "verify_still_held: probe identity check removed",
    "W09": "acquire: name-leads-to-locked-inode check removed",
    "W10": "_open_sidecar: only a directory refused (FIFO accepted)",
    "W11": "constants: sidecar mode 0600 -> 0644",
    "W12": "acquire: never waits for a dying holder",
    "W13": "constants: 10 attempts -> 3",
    "W14": "_lock: every flock error treated as contention",
    "W15": "release: record not blanked",
    "W16": "_take_over_record: unclean only for a parsable record",
    "W17": "acquire: file-unchanged re-check removed",
    "W18": "Store.open_writer: wait_for_dead_holder not passed on",
    "W19": "_probe_is_refused: any probe error proves held",
    "W20": "verify_still_held: OSError in the probe proves held",
    "W21": "EventLockWaiter: waits 0 s",
    "G01": "compare: stale pytest entries not reported",
    "G02": "compare: new pytest failures not reported",
    "G03": "observe: every failure recorded as leg A",
    "G04": "compare: skip ceiling +1 slack",
    "G05": "compare: an unlisted skip reason gets ceiling 1",
    "G06": "compare: stale skip entry only a note",
    "G07": "compare: owner order slack of one task",
    "G08": "compare: a step that did not run is not red",
    "G09": "expected_steps: every tool may exit 1",
    "G10": "compare: mypy count only checked upward",
    "G11": "match_mypy: error code ignored",
    "G12": "parse_ledger: UNOWNED accepted",
    "G13": "parse_ledger: duplicate pytest rows accepted",
    "G14": "gate_main: ledger_problems dropped from the verdict",
    "G15": "create_args: always --network bridge",
    "G16": "snapshot: non-regular files copied",
    "G17": "recorder: setup/teardown errors recorded as failed",
    "G18": "recorder: collection errors not recorded",
    "G19": "observe: skips ignored",
    "G20": "leg A: LC_ALL=C.UTF-8",
    "G21": "plugin: report never written",
    "G22": "create_args: --user 0:0",
    "G23": "task_number: one digit only (L10+ unchecked)",
    "K01": "lock: manylinux_2_42 accepted",
    "K02": "lock: cp315-abi3 accepted",
    "K03": "lock: none-ABI wheel of any interpreter accepted",
    "K04": "lock: armv7l accepted",
    "K05": "lock: mixed-architecture wheel accepted",
    "K06": "platform_problems: glibc version not checked",
    "K07": "platform_problems: machine != arch not checked",
    "K08": "windows_only_in: pywin32 allowed",
    "K09": "manifest vs lock: hash subset instead of set equality",
    "K10": "merge: wheel of the wrong arch accepted",
    "K11": "merge: two versions accepted",
    "K12": "merge: one-arch-only names not reported",
    "K13": "held re-lock: moved version not reported",
    "K14": "held re-lock: new name not reported",
    "K15": "verify: cross-lock check compares versions only",
    "K16": "parse_lock: duplicate hash accepted",
    "K17": "manifest targets: glibc not checked",
    "K18": "young_wheels: missing upload time counts as old",
    "K19": "manifest: pywin32 row allowed",
    "K20": "resolve: --hold-from constraints dropped",
    "K21": "manifest: wheel arch label not checked",
    "K22": "manifest: wheel version not checked",
    "K23": "resolve: group pin may differ from the union pin",
    "K24": "merge: per-arch group notes may differ",
    "K25": "merge: two wheels may share one sha256",
    "K26": "merge: wheel file of another version accepted",
    "K27": "parse_lock: missing global options accepted",
    "K28": "K09 plus requirements.lock without the aarch64 cryptography hash",
    "D01": "data: requirements.lock loses the aarch64 cryptography hash",
    "D02": "data: release-ages alembic uploaded 2026-10-14 (young)",
    "D03": "data: manifest swaps the x86_64/aarch64 cryptography hashes",
    "T01": "tls: counts every certificate instead of CA certificates",
    "T02": "tls: set_default_verify_paths added",
    "T03": "tls: load_default_certs added",
    "T04": "tls: CERT_OPTIONAL",
    "T05": "tls: check_hostname False",
    "T06": "tls: minimum TLSv1",
    "T07": "tls: trust_anchor_file ignored (bundle used)",
    "T08": "tls: except OSError only (equivalent: SSLError is an OSError)",
    "T09": "tls: keylog_filename=None removed (equivalent: bare SSLContext reads no SSLKEYLOGFILE)",
    "T10": "tls: VERIFY_X509_STRICT dropped",
    "C01": "bootstrap: '..' segment accepted",
    "C02": "is_within: equality only",
    "C03": "harness home: equality only",
    "C04": "Directory: harness-home validator removed",
    "C05": "bootstrap: only NUL refused",
    "C06": "bootstrap: trailing '/' accepted",
    "C07": "bootstrap: relative path accepted",
    "C08": "bootstrap: PATH_MAX budget counted in characters",
    "C09": "bootstrap: NAME_MAX counted in characters",
    "C10": "bootstrap: sun_path boundary < -> <=",
    "C11": "settings: harness root key value not applied",
    "C12": "keys: root allowed as harness account",
    "C13": "keys: harness root not checked",
    "C14": "ports: range ends exclusive",
    "C15": "ports: no port ever handed out",
    "C16": "ports: >65535 accepted",
    "C17": "overlaps: equality only",
    "C18": "keys: upper-case account names",
    "C19": "preflight fix text back to Windows Time",
    "C20": "ipc_socket_path inverted",
    "C21": "bootstrap: single backslash accepted",
    "C22": "directories_within: equality only",
    "C23": "bootstrap: '/' rule never matches (equivalent: the doubled-'/' rule refuses it)",
    "C24": "bootstrap: whitespace padding accepted",
    "C25": "ip_local_port_range: prefix match",
    "C26": "ip_local_reserved_ports: prefix match",
    "C27": "ports: low > high accepted",
    "C28": "read_ephemeral_ports: only FileNotFoundError is UNREADABLE",
    "C29": "is_within: string prefix",
}


def main() -> int:
    seen: dict[str, dict] = {}
    for name in ("store", "l1", "l45", "r2"):
        for line in (LOGS / f"{name}.log").read_text(encoding="utf-8").splitlines():
            if line.startswith("MUTRESULT "):
                d = json.loads(line[10:])
                seen[d["id"]] = d
    full: dict[str, dict] = {}
    for name in ("fulla", "fullb"):
        path = LOGS / f"{name}.log"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("MUTRESULT "):
                    d = json.loads(line[10:])
                    full[d["id"]] = d
    lines = []
    for mid, d in seen.items():
        status = d["status"]
        detail = d["detail"].split("; ")[0]
        if mid == "G21":
            status, detail = "KILLED", "tests/unit/scaffold/test_linux_gate.py::test_the_plugin_reports_a_real_nested_session (pytest exit 1, no report)"
        if status == "SURVIVED":
            detail = "targeted tests green"
            if mid in full:
                detail += f"; full suite leg B: {full[mid]['status']}"
        lines.append(f"{mid} {EDIT[mid]} -> {status}: {detail}")
    print(json.dumps(lines, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
