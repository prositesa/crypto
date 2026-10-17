"""L5 mutation run: applied to the container's snapshot /work only, never to the working tree."""

import json
import os
import subprocess
import sys
from pathlib import Path

WORK = Path("/work")
CF = "tests/unit/config"
BOOT = f"{CF}/test_bootstrap.py"
LOADER = f"{CF}/test_loader_fail_closed.py"
PRE = "tests/unit/ctl/test_preflight_checks.py"

MUTATIONS = [
    (
        "M1 no AI-home validator on the directories",
        "src/trader/config/bootstrap.py",
        "    AfterValidator(check_not_in_harness_home),\n]",
        "]",
        [f"{BOOT}::test_no_directory_of_the_program_may_lie_in_the_home_of_the_ai_tools"],
    ),
    (
        "M2 doubled or trailing slash accepted",
        "src/trader/config/bootstrap.py",
        '    if "" in segments:\n',
        "    if False:\n",
        [f"{BOOT}::test_an_unsafe_directory_refuses_the_start",
         f"{BOOT}::test_a_directory_is_accepted_exactly_when_it_is_canonical_and_absolute"],
    ),
    (
        "M3 dot segments accepted",
        "src/trader/config/bootstrap.py",
        "    if any(segment in _DOT_SEGMENTS for segment in segments):\n",
        "    if False:\n",
        [f"{BOOT}::test_a_second_spelling_cannot_hide_an_overlap"],
    ),
    (
        "M4 control characters accepted",
        "src/trader/config/bootstrap.py",
        "    if any(unicodedata.category(char) == _CONTROL_CATEGORY for char in text):\n",
        "    if False:\n",
        [f"{BOOT}::test_an_unsafe_directory_refuses_the_start"],
    ),
    (
        "M5 NAME_MAX not checked",
        "src/trader/config/bootstrap.py",
        "    if any(len(_utf8(segment)) > NAME_MAX for segment in segments):\n",
        "    if False:\n",
        [f"{BOOT}::test_an_unsafe_directory_refuses_the_start"],
    ),
    (
        "M6 NAME_MAX counted in characters, not bytes",
        "src/trader/config/bootstrap.py",
        "    if any(len(_utf8(segment)) > NAME_MAX for segment in segments):\n",
        "    if any(len(segment) > NAME_MAX for segment in segments):\n",
        [f"{BOOT}::test_an_unsafe_directory_refuses_the_start"],
    ),
    (
        "M7 backslash accepted",
        "src/trader/config/bootstrap.py",
        '    if "\\\\" in text:\n',
        "    if False:\n",
        [f"{BOOT}::test_an_unsafe_directory_refuses_the_start"],
    ),
    (
        "M8 sun_path bound off by one",
        "src/trader/config/bootstrap.py",
        "len(_utf8(str(socket))) < SUN_PATH_MAX",
        "len(_utf8(str(socket))) <= SUN_PATH_MAX",
        [f"{BOOT}::test_a_run_directory_too_long_for_the_socket_refuses_the_start"],
    ),
    (
        "M9 reserved ports ignored",
        "src/trader/config/bootstrap.py",
        "        return not any(low <= port <= high for low, high in self.reserved)\n",
        "        return True\n",
        [f"{BOOT}::test_a_reserved_port_inside_the_range_passes_and_its_neighbour_does_not"],
    ),
    (
        "M10 an unreadable /proc file read as no range",
        "src/trader/config/bootstrap.py",
        "        except OSError as exc:\n            raise single_issue(\n"
        '                IssueKind.UNREADABLE, _PROC, f"{path} cannot be read',
        "        except OSError as exc:\n            texts[path] = ''\n            raise single_issue(\n"
        '                IssueKind.PARSE, _PROC, f"{path} cannot be read',
        [f"{BOOT}::test_a_file_that_cannot_be_read_is_unreadable_never_no_range"],
    ),
    (
        "M11 backwards local range accepted",
        "src/trader/config/bootstrap.py",
        "    if low > high or high > TCP_PORT_MAX:\n",
        "    if high > TCP_PORT_MAX:\n",
        [f"{BOOT}::test_text_that_is_not_the_range_is_refused_not_read_as_no_range"],
    ),
    (
        "M12 loader does not hold the directories out of runtime.harness.root",
        "src/trader/config/settings.py",
        "        issues.extend(directories_within(bootstrap, values.get(HARNESS_ROOT_KEY)))\n",
        "",
        [f"{LOADER}::test_no_bootstrap_directory_may_lie_in_the_configured_harness_root"],
    ),
    (
        "M13 the harness may run as core",
        "src/trader/config/keys.py",
        '_PROGRAM_ACCOUNTS: Final = frozenset({"root", "core", "portal", "deploy"})',
        '_PROGRAM_ACCOUNTS: Final = frozenset({"root", "portal", "deploy"})',
        [f"{LOADER}::test_the_harness_account_is_a_linux_name_and_never_an_account_of_the_program"],
    ),
    (
        "M14 the harness root takes any text",
        "src/trader/config/keys.py",
        "    check=_harness_directory,\n",
        "",
        [f"{LOADER}::test_the_harness_root_is_an_absolute_canonical_directory"],
    ),
    (
        "M15 the Windows Time fix text comes back",
        "src/trader/sys/preflight/checks.py",
        '                f"{reasons}. Fix: sync the router\'s clock (RouterOS /system/ntp/client, "\n'
        '                "BX-TIME-04), repeat"\n',
        '                f"{reasons}. Fix: start the Windows Time service and sync (BX-TIME-04), "\n'
        '                "repeat"\n',
        [f"{PRE}::test_clock_over_the_alarm_fails_with_the_fix"],
    ),
    (
        "M16 the -1021 hint names Windows Time again",
        "src/trader/sys/preflight/facts.py",
        "the clock; sync the router's clock \"\n        \"(RouterOS /system/ntp/client), repeat",
        "the clock; start the Windows Time \"\n        \"service, sync, repeat",
        [f"{PRE}::test_the_clock_refusal_hint_names_the_router_ntp_client"],
    ),
    (
        "M17 named_pipe comes back as an IPC kind",
        "src/trader/config/vocab.py",
        '    UNIX_SOCKET = "unix_socket"\n',
        '    UNIX_SOCKET = "unix_socket"\n    NAMED_PIPE = "named_pipe"\n',
        [f"{BOOT}::test_an_unknown_ipc_kind_refuses_the_start"],
    ),
]


def main() -> int:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    results = []
    for name, relative, old, new, tests in MUTATIONS:
        path = WORK / relative
        original = path.read_text(encoding="utf-8")
        if original.count(old) != 1:
            results.append({"mutation": name, "result": "NOT APPLIED (anchor not unique)"})
            continue
        path.write_text(original.replace(old, new), encoding="utf-8")
        try:
            done = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                 "-p", "no:randomly", "--basetemp=/scratch/mut", *tests],
                cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8",
                errors="replace", check=False,
            )
        finally:
            path.write_text(original, encoding="utf-8")
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED")]
        results.append({
            "mutation": name,
            "exit": done.returncode,
            "killed": done.returncode == 1,
            "failed": failed[:2],
        })
    for result in results:
        print("MUTATION " + json.dumps(result))
    return 0 if all(r.get("killed") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
