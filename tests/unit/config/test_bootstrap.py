"""``bootstrap.toml``: the one configuration file (DEPLOYMENT_DESKTOP.md section 6, DP-05)."""

import json
import ntpath
import os
import re
import subprocess
import sys
from pathlib import Path, PureWindowsPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import VALID_PATHS, bootstrap_text
from trader.config import ConfigError, IssueKind, load_bootstrap, parse_bootstrap
from trader.config.bootstrap import (
    DASHBOARD_PORT_MAX,
    DASHBOARD_PORT_MIN,
    MAX_BOOTSTRAP_BYTES,
    MAX_DIRECTORY_CHARS,
    TCP_PORT_MAX,
    BootstrapConfig,
    DashboardSection,
    IpcSection,
    PathsSection,
    ReleaseSection,
    check_directory,
    parse_excluded_port_ranges,
    refuse_excluded_port,
)
from trader.config.secret_scan import MAX_TREE_DEPTH
from trader.config.vocab import IpcKind


def refused(text: str) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        parse_bootstrap(text)
    return caught.value


def with_data_dir(value: str) -> str:
    return bootstrap_text(paths={**VALID_PATHS, "data_dir": value})


# --- a valid file -----------------------------------------------------------------------------
def test_a_valid_file_is_parsed() -> None:
    config = parse_bootstrap(bootstrap_text())
    assert config.paths.data_dir == VALID_PATHS["data_dir"]
    assert config.dashboard.port == 8765
    assert config.ipc.kind is IpcKind.NAMED_PIPE
    assert config.release.current == "0.0.0.dev0"
    assert config.data_path() == Path(VALID_PATHS["data_dir"])


def test_the_schema_holds_paths_port_ipc_kind_and_release_and_nothing_else() -> None:
    """DP section 6: no secret, no key, no limit, no trading setting."""
    assert set(BootstrapConfig.model_fields) == {"paths", "dashboard", "ipc", "release"}
    assert set(PathsSection.model_fields) == {"data_dir", "backups_dir", "logs_dir", "run_dir"}
    assert set(DashboardSection.model_fields) == {"port"}
    assert set(IpcSection.model_fields) == {"kind"}
    assert set(ReleaseSection.model_fields) == {"current"}


def test_both_ipc_kinds_are_accepted() -> None:
    for kind in ("named_pipe", "loopback_tcp"):
        assert parse_bootstrap(bootstrap_text(kind=f'"{kind}"')).ipc.kind.value == kind


def test_the_validated_object_is_frozen() -> None:
    config = parse_bootstrap(bootstrap_text())
    with pytest.raises(ValueError, match="frozen"):
        config.dashboard.port = 1


# --- required keys (REQUIRED_NO_DEFAULT) --------------------------------------------------------
REQUIRED = [
    "paths.data_dir",
    "paths.backups_dir",
    "paths.logs_dir",
    "paths.run_dir",
    "dashboard.port",
    "ipc.kind",
    "release.current",
]


@pytest.mark.parametrize("dotted", REQUIRED)
def test_a_missing_required_key_refuses_the_start(dotted: str) -> None:
    table, name = dotted.split(".")
    text = "\n".join(
        line for line in bootstrap_text().splitlines() if not re.match(rf"^{name}\s*=", line)
    )
    error = refused(text)
    assert error.kinds == {IssueKind.MISSING_REQUIRED}
    assert [issue.key for issue in error.issues] == [f"{table}.{name}"]


def test_a_missing_table_is_reported_by_its_name() -> None:
    error = refused("")
    assert {issue.key for issue in error.issues} == {"paths", "dashboard", "ipc", "release"}
    assert error.kinds == {IssueKind.MISSING_REQUIRED}


def test_all_missing_keys_are_reported_together() -> None:
    error = refused("[paths]\n[dashboard]\n[ipc]\n[release]\n")
    assert {issue.key for issue in error.issues} == set(REQUIRED)


# --- unknown keys and tables ----------------------------------------------------------------
@pytest.mark.parametrize(
    "extra",
    [
        '[dashboard.extra]\nhost = "0.0.0.0"\n',
        '[secrets]\napi_key = "x"\n',
        "[risk]\nmax_leverage = 3\n",
        "[trading]\nenabled = true\n",
        "[paths.extra]\nx = 1\n",
    ],
)
def test_an_unknown_table_refuses_the_start(extra: str) -> None:
    error = refused(bootstrap_text() + extra)
    assert error.kinds == {IssueKind.UNKNOWN_KEY}


@pytest.mark.parametrize("line", ['mode = "LIVE"', "live_authorized = true", 'secret = "x"'])
def test_an_unknown_top_level_key_refuses_the_start(line: str) -> None:
    error = refused(line + "\n" + bootstrap_text())
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert [issue.key for issue in error.issues] == [line.split(" = ", 1)[0]]


@pytest.mark.parametrize(
    ("table", "key"),
    [("paths", "tmp_dir"), ("dashboard", "host"), ("ipc", "token"), ("release", "channel")],
)
def test_an_extra_key_in_a_known_table_is_unknown(table: str, key: str) -> None:
    text = bootstrap_text().replace(f"[{table}]\n", f'[{table}]\n{key} = "x"\n')
    error = refused(text)
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert [issue.key for issue in error.issues] == [f"{table}.{key}"]


# --- types are strict: no coercion ---------------------------------------------------------------
@pytest.mark.parametrize("port", ['"8765"', "8765.0", "true", "[8765]", "1e4"])
def test_a_port_that_is_not_an_integer_refuses_the_start(port: str) -> None:
    assert refused(bootstrap_text(port=port)).kinds == {IssueKind.WRONG_TYPE}


def test_a_hex_integer_is_still_an_integer_and_nothing_else_is_guessed() -> None:
    assert parse_bootstrap(bootstrap_text(port="0x2B8D")).dashboard.port == 0x2B8D


@pytest.mark.parametrize(
    "port",
    [
        str(DASHBOARD_PORT_MIN - 1),
        "0",
        "80",
        "-1",
        str(DASHBOARD_PORT_MAX + 1),
        "99999999999999999999",
    ],
)
def test_a_port_outside_the_user_range_refuses_the_start(port: str) -> None:
    assert refused(bootstrap_text(port=port)).kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize("port", [str(DASHBOARD_PORT_MIN), "8765", str(DASHBOARD_PORT_MAX)])
def test_the_port_range_includes_both_ends(port: str) -> None:
    assert parse_bootstrap(bootstrap_text(port=port)).dashboard.port == int(port)


def test_the_port_range_is_the_rfc_6335_user_range() -> None:
    assert (DASHBOARD_PORT_MIN, DASHBOARD_PORT_MAX) == (1024, 49151)


@pytest.mark.parametrize("port", ["49152", "50000", "52000", "65535"])
def test_the_dynamic_port_range_is_refused(port: str) -> None:
    """SWSC-11: 49152-65535 is the OS ephemeral range; a fixed dashboard port must not sit in it."""
    error = refused(bootstrap_text(port=port))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == ["dashboard.port"]


@pytest.mark.parametrize("kind", ['"tcp"', '"NAMED_PIPE"', '"named_pipe "', '""', "1", "true"])
def test_an_unknown_ipc_kind_refuses_the_start(kind: str) -> None:
    assert refused(bootstrap_text(kind=kind)).kinds <= {
        IssueKind.INVALID_VALUE,
        IssueKind.WRONG_TYPE,
    }


@pytest.mark.parametrize(
    "release",
    ['"../releases"', '"a/b"', '"a\\\\b"', '""', '".hidden"', '"v 1"', "1", '"' + "1." * 32 + '1"'],
)
def test_a_release_pointer_must_be_a_plain_version_label(release: str) -> None:
    assert refused(bootstrap_text(release=release)).kinds <= {
        IssueKind.INVALID_VALUE,
        IssueKind.WRONG_TYPE,
    }


@pytest.mark.parametrize(
    "release",
    ['"0.0.0.dev0"', '"1.2.3"', '"2026.10.9+rc1"', '"v1"', '"' + "1." * 31 + '11"', '"console"'],
)
def test_a_plain_version_label_is_accepted(release: str) -> None:
    assert parse_bootstrap(bootstrap_text(release=release)).release.current == release.strip('"')


@pytest.mark.parametrize(
    "release",
    [
        "con",
        "CON",
        "nul",
        "aux",
        "prn",
        "COM1",
        "com9",
        "lpt1",
        "COM1.x",
        "nul.txt",
        "com0",
        "1.",
        "a..",
        "v1.2.",
        "1.2.3.",
    ],
)
def test_a_release_label_is_a_safe_path_segment(release: str) -> None:
    """SWSC-11: the label becomes ``releases/<label>/``. Windows maps a device name to the device
    and strips a trailing dot, so ``1.`` and ``1`` would be the same directory."""
    error = refused(bootstrap_text(release=f'"{release}"'))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == ["release.current"]


# --- directories ---------------------------------------------------------------------------------
def path_of_length(length: int) -> str:
    """A plausible directory of exactly ``length`` characters (short segments)."""
    base = "C:/" + "dir/" * ((length - 3) // 4)
    return base + "x" * (length - len(base))


GOOD_DIRECTORIES = [
    "C:/Users/test/AppData/Local/trader/data",
    "C:\\\\Users\\\\test\\\\AppData\\\\Local\\\\trader\\\\data",  # TOML-escaped backslashes
    "D:/trader/data",
    "c:/trader/data",
    "C:/trader data/with space",
    "C:/Users/\u0645\u062d\u0645\u062f/AppData/Local/trader/data",  # an Arabic profile name
    "\\\\\\\\?\\\\C:\\\\trader\\\\data",  # \\?\C:\trader\data (extended-length prefix)
]


@pytest.mark.parametrize("path", GOOD_DIRECTORIES)
def test_an_absolute_local_directory_is_accepted(path: str) -> None:
    assert parse_bootstrap(with_data_dir(path)).paths.data_dir


BAD_DIRECTORIES = [
    ("", "empty"),
    (" ", "whitespace"),
    (" C:/trader/data", "leading space"),
    ("C:/trader/data ", "trailing space"),
    ("data", "relative"),
    ("./data", "relative"),
    ("../data", "relative"),
    ("/data", "no drive"),
    ("C:data", "drive-relative"),
    ("C:", "drive only"),
    ("C:/trader/../data", "dot-dot"),
    ("C:/trader/./data", "dot"),
    ("C:/trader/data.", "trailing dot"),
    ("C:/trader/con", "reserved device"),
    ("C:/trader/NUL.txt", "reserved device with extension"),
    ("C:/trader/com1", "reserved device"),
    ("C:/trader/LPT9", "reserved device"),
    ("C:/trader/COM0", "reserved device COM0"),
    ("C:/trader/lpt0", "reserved device LPT0"),
    ("C:/trader/CONIN$", "reserved device CONIN$"),
    ("C:/trader/conout$.txt", "reserved device CONOUT$ with extension"),
    ("C:/trader/COM\u00b9", "reserved device with a superscript digit"),
    ("C:/trader/com\u00b2.log", "reserved device with a superscript digit and extension"),
    ("C:/trader/LPT\u00b3", "reserved device with a superscript digit"),
    ("C:/trader/nul .txt", "reserved device with a space before the extension"),
    ("C:/PROGRA~1/trader", "8.3 short name"),
    ("C:/Users/NSDAA~1/AppData/Local/trader/data", "8.3 short name of a profile"),
    ("C:/trader/DOCUME~2.TXT", "8.3 short name with an extension"),
    ("C:/trader/a|b", "illegal char"),
    ("C:/trader/a?b", "illegal char"),
    ("C:/trader/a*b", "illegal char"),
    ("C:/trader/a:b", "alternate data stream syntax"),
    ("C:/trader/%LOCALAPPDATA%/data", "unexpanded variable"),
    ("%LOCALAPPDATA%/trader/data", "unexpanded variable"),
    ("\\\\\\\\server\\\\share\\\\data", "UNC path"),
    ("//server/share/data", "UNC path"),
    ("\\\\\\\\?\\\\UNC\\\\server\\\\share", "extended UNC"),
    ("1:/trader/data", "digit drive"),
    ("CC:/trader/data", "two-letter drive"),
    (path_of_length(MAX_DIRECTORY_CHARS + 1), "too long"),
]


@pytest.mark.parametrize(("path", "why"), BAD_DIRECTORIES, ids=[why for _, why in BAD_DIRECTORIES])
def test_an_unsafe_directory_refuses_the_start(path: str, why: str) -> None:
    error = refused(with_data_dir(path))
    assert IssueKind.INVALID_VALUE in error.kinds, why
    assert [i.key for i in error.issues if i.kind is IssueKind.INVALID_VALUE] == ["paths.data_dir"]


BACKSLASH_BAD = [
    r"C:\\trader\\.\\data",  # C:\trader\.\data (TOML-escaped)
    r"C:\\trader\\..\\data",
    r"C:\\.\\data",
    "C:/trader\\\\.\\\\data",  # mixed separators
]


@pytest.mark.parametrize("path", BACKSLASH_BAD)
def test_dot_segments_are_refused_whatever_the_separator(path: str) -> None:
    assert refused(with_data_dir(path)).kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize(
    "path",
    [r"\\\\server\\share\\data", "//server/share/data", r"\\\\?\\UNC\\server\\share"],
)
def test_network_paths_are_named_as_such(path: str) -> None:
    error = refused(with_data_dir(path))
    assert "network (UNC)" in str(error)


def test_a_control_character_in_a_path_refuses_the_start() -> None:
    assert refused(with_data_dir(r"C:/a\u0007b")).kinds == {IssueKind.INVALID_VALUE}


def test_the_longest_accepted_directory_leaves_room_for_the_database_sidecars() -> None:
    directory = path_of_length(MAX_DIRECTORY_CHARS)
    assert len(directory) == MAX_DIRECTORY_CHARS
    assert parse_bootstrap(with_data_dir(directory)).paths.data_dir == directory
    # core.db-wal and market.db-shm must fit under Windows MAX_PATH (260) behind the directory
    assert len(directory) + len("\\market.db-shm") < 260


@pytest.mark.parametrize(
    "folder",
    [
        "OneDrive",
        "OneDrive - Contoso",
        "Documents",
        "documents",
        "Desktop",
        "Dropbox",
        "Dropbox (Personal)",
        "Dropbox (Business)",
        "Google Drive",
        "My Drive",
        "Shared drives",
        "iCloudDrive",
        "iCloud Drive",
        "Box",
        "Box Sync",
        "MEGA",
        "MEGAsync",
        "pCloudDrive",
        "pCloud Drive",
        "Nextcloud",
        "ownCloud",
        "OneDrive - Personal",
    ],
)
def test_the_database_directory_may_not_be_in_a_synchronised_or_user_folder(folder: str) -> None:
    error = refused(with_data_dir(f"C:/Users/test/{folder}/trader/data"))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert "non-synchronised" in str(error)


def test_the_run_directory_may_not_be_in_a_synchronised_folder_either() -> None:
    """SWSC-11: ``run_dir`` holds the single-instance lock, the heartbeat and the launch token; a
    sync client that recalls or locks those files breaks the single-writer discipline."""
    paths = {**VALID_PATHS, "run_dir": "C:/Users/test/OneDrive/trader/run"}
    error = refused(bootstrap_text(paths=paths))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == ["paths.run_dir"]
    assert "non-synchronised" in str(error)


@pytest.mark.parametrize("field", ["backups_dir", "logs_dir"])
def test_backups_and_logs_may_sit_in_a_user_folder(field: str) -> None:
    """Only the directories with database files and locks are held to the sync-folder rule."""
    paths = {**VALID_PATHS, field: f"C:/Users/test/Documents/{field}"}
    assert getattr(parse_bootstrap(bootstrap_text(paths=paths)).paths, field).endswith(field)


@pytest.mark.parametrize(
    "folder", ["MyDocumentsArchive", "Boxes", "Megabytes", "Mymega", "Sync", "cloud", "drive"]
)
def test_a_folder_name_that_merely_contains_the_word_is_not_a_sync_folder(folder: str) -> None:
    config = parse_bootstrap(with_data_dir(f"C:/Users/test/{folder}/trader/data"))
    assert config.paths.data_dir.endswith(f"{folder}/trader/data")


# --- Windows name rules: the standard library's own list is the oracle ---------------------------
DEVICE_DIGITS = "0123456789¹²³"
NAME_STEMS = [
    "con", "prn", "aux", "nul", "conin$", "conout$",
    "console", "com", "com10", "comx", "lpt", "auxiliary", "nu", "co",
    *(f"com{digit}" for digit in DEVICE_DIGITS),
    *(f"lpt{digit}" for digit in DEVICE_DIGITS),
]  # fmt: skip


def mixed_case(stem: str) -> st.SearchStrategy[str]:
    return st.tuples(*[st.sampled_from([char.lower(), char.upper()]) for char in stem]).map("".join)


EXTENSIONS = st.one_of(
    st.just(""),
    st.text(st.sampled_from(list("abc .$")), max_size=4).map(lambda tail: "." + tail),
)
RESERVED_LOOKING_NAMES = st.builds(
    "".join,
    st.tuples(
        st.sampled_from(NAME_STEMS).flatmap(mixed_case),
        st.sampled_from(["", " ", "  "]),
        EXTENSIONS,
    ),
)


@given(RESERVED_LOOKING_NAMES)
def test_every_name_the_standard_library_calls_reserved_is_refused(name: str) -> None:
    """``ntpath.isreserved`` is Python's list of the Win32 naming rules (CONIN$, COM with a
    superscript digit, trailing dots and spaces, device name plus extension). This module must
    refuse at least everything it refuses; it may refuse more (COM0, LPT0, 8.3 aliases)."""
    path = f"C:/x/{name}/y"  # a trailing "/y" keeps the padding check out of the way
    if ntpath.isreserved(path):
        with pytest.raises(ValueError, match="segment"):
            check_directory(path)


@given(
    st.text(
        st.sampled_from([*"abcnulopxCONULPRMXAUcomlpt0123456789", ".", " ", "$", "~"]),
        min_size=1,
        max_size=9,
    )
)
def test_every_name_windows_would_rewrite_or_redirect_is_refused_for_any_short_text(
    name: str,
) -> None:
    if name in {".", ".."}:
        return
    path = f"C:/x/{name}/y"
    if ntpath.isreserved(path):
        with pytest.raises(ValueError, match="segment"):
            check_directory(path)


def test_the_oracle_itself_can_fail() -> None:
    """The property above is not vacuous: the oracle flags the names the tests rely on, and
    this module refuses each of them."""
    for name in ("CONIN$", "COM\u00b9", "nul .txt", "abc.", "aux.tar.gz"):
        assert ntpath.isreserved(f"C:/x/{name}/y"), name
        with pytest.raises(ValueError, match="segment"):
            check_directory(f"C:/x/{name}/y")
    assert not ntpath.isreserved("C:/x/console/y")
    assert check_directory("C:/x/console/y") == "C:/x/console/y"


# --- the four directories are siblings --------------------------------------------------------
@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("data_dir", "backups_dir"),
        ("data_dir", "logs_dir"),
        ("data_dir", "run_dir"),
        ("backups_dir", "logs_dir"),
        ("backups_dir", "run_dir"),
        ("logs_dir", "run_dir"),
    ],
)
def test_two_equal_directories_refuse_the_start(first: str, second: str) -> None:
    paths = {**VALID_PATHS, second: VALID_PATHS[first]}
    error = refused(bootstrap_text(paths=paths))
    assert error.kinds == {IssueKind.CONTRADICTION}


def test_equality_ignores_case_and_separator_style() -> None:
    paths = {**VALID_PATHS, "logs_dir": VALID_PATHS["data_dir"].upper().replace("/", "\\\\")}
    assert refused(bootstrap_text(paths=paths)).kinds == {IssueKind.CONTRADICTION}


@pytest.mark.parametrize(("outer", "inner"), [("backups_dir", "data_dir"), ("logs_dir", "run_dir")])
def test_a_directory_inside_another_refuses_the_start(outer: str, inner: str) -> None:
    paths = {**VALID_PATHS, inner: VALID_PATHS[outer] + "/sub"}
    assert refused(bootstrap_text(paths=paths)).kinds == {IssueKind.CONTRADICTION}


def test_the_extended_length_prefix_does_not_hide_an_overlap() -> None:
    """SWSC-11: ``\\\\?\\C:\\x`` and ``C:\\x`` are one directory."""
    prefix = "\\\\\\\\?\\\\"  # TOML-escaped \\?\
    same = VALID_PATHS["data_dir"].replace("/", "\\\\")
    assert refused(bootstrap_text(paths={**VALID_PATHS, "logs_dir": prefix + same})).kinds == {
        IssueKind.CONTRADICTION
    }
    inside = VALID_PATHS["run_dir"].replace("/", "\\\\") + "\\\\sub"
    assert refused(bootstrap_text(paths={**VALID_PATHS, "backups_dir": prefix + inside})).kinds == {
        IssueKind.CONTRADICTION
    }


def test_sibling_directories_are_the_layout() -> None:
    parents = {PureWindowsPath(value).parent for value in VALID_PATHS.values()}
    assert len(parents) == 1


# --- secrets never enter the file ----------------------------------------------------------------
@pytest.mark.parametrize(
    "secret", ["A" * 64, "-----BEGIN PRIVATE KEY-----", "Bearer abcdefgh12345678", "api_key=abc"]
)
def test_a_secret_looking_string_anywhere_refuses_the_start_and_is_not_echoed(secret: str) -> None:
    for text in (
        bootstrap_text(release=f'"{secret}"'),
        bootstrap_text(extra=f'[x]\ny = "{secret}"\n'),
        with_data_dir(f"C:/{secret}"),
    ):
        error = refused(text)
        assert IssueKind.CREDENTIAL_SHAPED in error.kinds
        assert secret not in str(error)


SECRET_NAMES = [
    "A" * 64,
    "sk-" + "a" * 30,
    "api_key=abc",
    "Bearer abcdefgh12345678",
    "a1" * 32,
]


@pytest.mark.parametrize("secret", SECRET_NAMES)
@pytest.mark.parametrize("table", ["paths", "dashboard", "release"])
def test_a_secret_looking_key_name_is_refused_and_is_not_echoed(table: str, secret: str) -> None:
    """F8: a pasted API key used as a TOML key name must not land in the log."""
    text = bootstrap_text().replace(f"[{table}]\n", f'[{table}]\n"{secret}" = "x"\n')
    error = refused(text)
    assert error.kinds == {IssueKind.CREDENTIAL_SHAPED}
    assert [issue.key for issue in error.issues] == [f"{table}.***"]
    assert secret not in str(error)
    assert secret not in repr(error.issues)


def test_a_secret_looking_top_level_key_and_table_name_are_not_echoed() -> None:
    secret = "B" * 64
    for extra in (f'"{secret}" = 1\n', f'["{secret}"]\nx = 1\n', f'[x."{secret}"]\ny = 1\n'):
        error = refused(
            bootstrap_text() + extra if extra.startswith("[") else extra + bootstrap_text()
        )
        assert IssueKind.CREDENTIAL_SHAPED in error.kinds
        assert secret not in str(error)


def test_the_value_under_a_secret_looking_key_is_reported_under_a_redacted_name() -> None:
    secret = "C" * 64
    text = bootstrap_text(extra=f'[x]\n"{secret}" = "{secret}"\n')
    error = refused(text)
    assert {issue.key for issue in error.issues} == {"x.***"}
    assert secret not in str(error)


def test_an_ordinary_unknown_key_name_stays_readable() -> None:
    """Only a name that looks like a secret is hidden: a typo must stay findable."""
    text = bootstrap_text().replace("[paths]\n", "[paths]\ndata_dirr = 1\n")
    error = refused(text)
    assert [issue.key for issue in error.issues] == ["paths.data_dirr"]


# --- depth: the scan is iterative and bounded -------------------------------------------------
def nested_tables(depth: int) -> str:
    """``[x]`` holding ``depth`` further tables: one dotted key line, no recursion in tomllib."""
    return "[x]\n" + ".".join(["a"] * depth) + " = 1\n"


def test_a_table_nested_at_the_limit_is_scanned_and_one_level_deeper_is_refused() -> None:
    # The innermost table of nested_tables(n) sits n containers below the root.
    within = refused(bootstrap_text(extra=nested_tables(MAX_TREE_DEPTH - 1)))
    assert within.kinds == {IssueKind.UNKNOWN_KEY}  # only the unknown table [x] is reported
    beyond = refused(bootstrap_text(extra=nested_tables(MAX_TREE_DEPTH)))
    assert IssueKind.PARSE in beyond.kinds
    assert "more deeply" in str(beyond)


@pytest.mark.parametrize("depth", [100, 900, 990, 5000, 30000])
def test_a_hostile_nesting_depth_is_a_config_error_never_a_recursion_error(depth: int) -> None:
    for text in (nested_tables(depth), "a = " + "[" * depth + "]" * depth + "\n"):
        error = refused(text)
        assert error.kinds <= {IssueKind.PARSE, IssueKind.UNKNOWN_KEY}


# --- the port against the ranges the OS excluded ----------------------------------------------
# What `netsh int ipv4 show excludedportrange protocol=tcp` printed on this PC on 2026-10-09
# (an English Windows 11 build; the parser reads digits and the rule of dashes only).
NETSH_OUTPUT = """
Protocol tcp Port Exclusion Ranges

Start Port    End Port
----------    --------
        80          80
      5357        5357
      8443        8443
     28385       28385
     28390       28390
     49729       49828
     50000       50059     *
     50160       50259

* - Administered port exclusions.
"""
NETSH_RANGES = ((80, 80), (5357, 5357), (8443, 8443), (28385, 28385), (28390, 28390),
                (49729, 49828), (50000, 50059), (50160, 50259))  # fmt: skip


def test_the_netsh_table_is_parsed_with_its_administered_mark() -> None:
    assert parse_excluded_port_ranges(NETSH_OUTPUT) == NETSH_RANGES


def test_a_netsh_table_without_rows_means_no_exclusion() -> None:
    empty = "Start Port    End Port\n----------    --------\n\n* - Administered port exclusions.\n"
    assert parse_excluded_port_ranges(empty) == ()


def test_another_language_header_is_read_the_same_way() -> None:
    localised = NETSH_OUTPUT.replace("Start Port    End Port", "من   إلى")
    assert parse_excluded_port_ranges(localised) == NETSH_RANGES


@pytest.mark.parametrize(
    "text",
    [
        "",
        "The requested operation requires elevation.",
        "Start Port End Port\n 8000 8001\n",  # no rule of dashes: not the table
        "----- -----\n 9000 8000\n",  # runs backwards
        f"----- -----\n 70000 70001\n 1 {TCP_PORT_MAX + 1}\n",
    ],
)
def test_text_that_is_not_the_table_is_refused_not_read_as_no_exclusion(text: str) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_excluded_port_ranges(text)
    assert caught.value.kinds == {IssueKind.PARSE}


@pytest.mark.parametrize("port", [8443, 49729, 49828, 5357, 28390])
def test_a_port_inside_an_excluded_range_is_refused_without_naming_it(port: int) -> None:
    with pytest.raises(ConfigError) as caught:
        refuse_excluded_port(port, NETSH_RANGES)
    assert caught.value.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in caught.value.issues] == ["dashboard.port"]
    assert str(port) not in str(caught.value)


@pytest.mark.parametrize("port", [8442, 8444, 8765, 28386, 28389, 49728, 49829, 1024])
def test_a_port_outside_every_excluded_range_passes(port: int) -> None:
    refuse_excluded_port(port, NETSH_RANGES)
    refuse_excluded_port(port, ())


@given(
    st.integers(min_value=DASHBOARD_PORT_MIN, max_value=DASHBOARD_PORT_MAX),
    st.lists(st.tuples(st.integers(0, TCP_PORT_MAX), st.integers(0, TCP_PORT_MAX)), max_size=6),
)
def test_a_port_is_refused_exactly_when_it_lies_in_a_range(
    port: int, pairs: list[tuple[int, int]]
) -> None:
    ranges = [(min(pair), max(pair)) for pair in pairs]
    inside = any(start <= port <= end for start, end in ranges)
    try:
        refuse_excluded_port(port, ranges)
    except ConfigError:
        assert inside
    else:
        assert not inside


# --- TOML has no implicit typing (the "YAML decision") --------------------------------------------
def test_an_unquoted_no_is_a_syntax_error_not_false() -> None:
    error = refused(bootstrap_text(extra="enabled = NO\n"))
    assert error.kinds == {IssueKind.PARSE}


@pytest.mark.parametrize(
    "literal", ["13:00:00", "2026-10-09", "2026-10-09T13:00:00Z", "07:32:00.5"]
)
def test_toml_date_and_time_values_are_refused_not_converted(literal: str) -> None:
    error = refused(bootstrap_text(extra=f"[x]\nwhen = {literal}\n"))
    assert IssueKind.WRONG_TYPE in error.kinds
    assert "quote the text" in str(error)


def test_a_quoted_time_is_text_and_is_judged_by_the_rule_of_its_key() -> None:
    """``"13:00"`` is the string it looks like; a release label may not contain a colon."""
    assert refused(bootstrap_text(release='"13:00"')).kinds == {IssueKind.INVALID_VALUE}


def test_nan_and_inf_floats_are_refused() -> None:
    for literal in ("nan", "inf", "-inf"):
        error = refused(bootstrap_text(extra=f"[x]\nn = {literal}\n"))
        assert IssueKind.WRONG_TYPE in error.kinds


@pytest.mark.parametrize(
    "text",
    [
        "[paths]\nx = 1\nx = 2\n",  # duplicate key
        "[paths]\n[paths]\n",  # duplicate table
        "[a\nb = 1\n",
        "= = =",
        "\x00",
        "a = '''",
    ],
)
def test_invalid_toml_refuses_the_start(text: str) -> None:
    assert refused(text).kinds == {IssueKind.PARSE}


def test_a_toml_syntax_error_does_not_echo_the_text() -> None:
    sentinel = "SENTINEL-VALUE-77"
    for text in (f'x = "{sentinel}" junk', f"[{sentinel}\n", f"{sentinel} = = 1"):
        assert sentinel not in str(refused(text))


def test_very_deep_nesting_is_refused_not_a_crash() -> None:
    assert refused("a = " + "[" * 5000 + "]" * 5000).kinds == {IssueKind.PARSE}


def test_a_text_above_the_size_bound_is_refused() -> None:
    assert refused("#" * (MAX_BOOTSTRAP_BYTES + 1)).kinds == {IssueKind.PARSE}


# --- the file on disk ---------------------------------------------------------------------------
def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_a_valid_file_is_loaded(tmp_path: Path) -> None:
    config = load_bootstrap(write(tmp_path / "bootstrap.toml", bootstrap_text().encode("utf-8")))
    assert config.dashboard.port == 8765


def test_a_utf8_byte_order_mark_is_accepted(tmp_path: Path) -> None:
    data = b"\xef\xbb\xbf" + bootstrap_text().encode("utf-8")
    assert load_bootstrap(write(tmp_path / "b.toml", data)).dashboard.port == 8765


def test_a_missing_file_refuses_the_start(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(tmp_path / "absent.toml")
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_a_directory_is_not_a_bootstrap_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(tmp_path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_an_oversized_file_is_refused_before_it_is_read(tmp_path: Path) -> None:
    path = write(tmp_path / "big.toml", b"#" * (MAX_BOOTSTRAP_BYTES + 1))
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_an_empty_file_is_refused_with_every_required_table_named(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(write(tmp_path / "e.toml", b""))
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}


@pytest.mark.parametrize(
    "data",
    [
        "\u0645\u062d\u0645\u062f".encode("cp1256"),  # Arabic in the Windows default code page
        bootstrap_text().encode("utf-16"),
        b"\xff\xfe\x00",
        b"x = '\xc3\x28'",
    ],
    ids=["cp1256", "utf-16", "binary", "bad-utf8"],
)
def test_a_file_that_is_not_utf8_refuses_the_start(tmp_path: Path, data: bytes) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(write(tmp_path / "x.toml", data))
    assert caught.value.kinds == {IssueKind.PARSE}


# --- encoding is explicit: the result must not depend on the Windows default code page ----------
ARABIC_NAME = "\u0645\u062d\u0645\u062f"
CHILD = (
    "import json, locale, sys\n"
    "from pathlib import Path\n"
    "from trader.config import load_bootstrap\n"
    "config = load_bootstrap(Path(sys.argv[1]))\n"
    "print(json.dumps({'data_dir': config.paths.data_dir,\n"
    "                  'utf8_mode': sys.flags.utf8_mode,\n"
    "                  'locale': locale.getpreferredencoding(False)}))\n"
)


@pytest.mark.parametrize("utf8_flag", ["0", "1"])
def test_loading_gives_the_same_result_in_and_out_of_utf8_mode(
    tmp_path: Path, utf8_flag: str
) -> None:
    """``python -X utf8=0`` uses the locale code page (cp1256 on this PC) for open() defaults."""
    data_dir = f"C:/Users/{ARABIC_NAME}/AppData/Local/trader/data"
    path = write(tmp_path / "bootstrap.toml", with_data_dir(data_dir).encode("utf-8"))
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in {"PYTHONUTF8", "PYTHONIOENCODING", "PYTHONPATH"}
    }
    done = subprocess.run(
        [sys.executable, "-X", f"utf8={utf8_flag}", "-c", CHILD, str(path)],
        capture_output=True,
        text=True,
        encoding="ascii",  # the child prints ASCII-only JSON
        errors="replace",
        check=False,
        cwd=PROJECT_ROOT,
        env=env,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["utf8_mode"] == int(utf8_flag)
    assert result["data_dir"] == data_dir


# --- the shipped example file and the schema agree ----------------------------------------------
def example_keys() -> dict[str, set[str]]:
    """``# key = value`` lines of ``bootstrap.example.toml`` grouped by their ``[table]``."""
    found: dict[str, set[str]] = {}
    table = ""
    text = (PROJECT_ROOT / "bootstrap.example.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        header = re.match(r"^\[(\w+)\]\s*$", line)
        if header:
            table = header.group(1)
            found.setdefault(table, set())
            continue
        commented = re.match(r"^#\s*(\w+)\s*=", line)
        if commented and table:
            found[table].add(commented.group(1))
    return found


def test_the_example_file_names_exactly_the_keys_of_the_schema() -> None:
    expected = {
        "paths": set(PathsSection.model_fields),
        "dashboard": set(DashboardSection.model_fields),
        "ipc": set(IpcSection.model_fields),
        "release": set(ReleaseSection.model_fields),
    }
    assert example_keys() == expected


def test_the_example_file_as_shipped_is_not_a_valid_configuration() -> None:
    """Every value is commented out on purpose: the installer chooses them (Phase 20)."""
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(PROJECT_ROOT / "bootstrap.example.toml")
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}
    assert {i.key for i in caught.value.issues} == set(REQUIRED)


def test_an_os_error_while_reading_refuses_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(tmp_path / "bootstrap.toml", bootstrap_text().encode("utf-8"))

    def refuse(_self: Path) -> bytes:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}
    assert "PermissionError" in str(caught.value)
