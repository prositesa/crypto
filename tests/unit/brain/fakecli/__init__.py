"""Fake official AI CLIs for the brain tests: one generic driver plus JSON behaviours (task B6).

``write_fake(tmp_path, provider, scenario, behaviour, observe)`` writes, into ``tmp_path``, a
config file and a launcher (mode 0755) for the generic driver ``fake_cli.py``. The launcher is a
Python file whose ``#!`` line names the absolute ``sys.executable`` with ``-I`` and whose body
runs the driver with the config path baked in, so the kernel starts it directly: no shell sits
between the caller and the fake, and the fake sees exactly the environment it was given. The
config names the fixture ``tests/fixtures/brain/<provider>/<scenario>-*.json`` that the fake
replays directly (no second copy of its bytes), the observation path, the behaviour and the
environment names whose values the fake may record (``BASE_ENV`` plus the provider's own
``env_required``, brain plan 5.2: the child's allow-list). ``fake_argv(launcher)`` is the command
that starts it: the launcher itself, or ``sys.executable -I <launcher>`` on Windows, which has no
``#!``.

``behaviours.json`` holds the process behaviours keyed by provider and scenario (``default`` for
every scenario of the provider): ``sleep_s``, ``ignore_sigterm``, ``grandchild_setsid``,
``stderr_flood_bytes``, ``stdout_flood_bytes``, ``read_stdin`` and ``raise_signal``. A call the
runner stops (S18-S21) and agy's live-stop watch (S11) wait to be stopped, so their rows give a
``sleep_s``; Claude reads its prompt on standard input (brain plan 5.2), so its default reads it;
S21 writes more than the 4 MiB stdout cap after its fixture lines.

Owner document: the brain plan of 2026-10-15, task B6 ("tests/unit/brain/fakecli/ (one generic
driver, fake_cli.py, plus JSON scenarios)"; "fake CLIs only, generated into tmp_path with mode 0755,
observation path baked in") and AMENDMENT 6; the P78-2 design note, task T1.
"""

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from tests.unit.brain.cli_fixtures import FIXTURES, Fixture, load
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import BASE_ENV, SPECS, env_name_forbidden

FAKECLI: Final = Path(__file__).resolve().parent
FAKE_CLI: Final = FAKECLI / "fake_cli.py"
"""The generic driver (standard library only)."""
BEHAVIOURS_PATH: Final = FAKECLI / "behaviours.json"
FAKE_PROVIDERS: Final = (ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI)
BEHAVIOUR_KEYS: Final = frozenset(
    {
        "sleep_s",
        "ignore_sigterm",
        "grandchild_setsid",
        "stderr_flood_bytes",
        "stdout_flood_bytes",
        "read_stdin",
        "raise_signal",
        "rss_allocate_bytes",
        "hold_on_stdout_close",
    }
)
PROCESS_KINDS: Final = frozenset({"call", "watch", "status", "version"})
"""The fixture kinds that are a process run (model, not_applicable and owned_tool_fault are not)."""
DEFAULT_ROW: Final = "default"
CONFIG_SUFFIX: Final = ".json"
LAUNCHER_MODE: Final = 0o755
SHEBANG_MAX_BYTES: Final = 256
"""Linux 5.1 and later read at most 256 bytes of a ``#!`` line (BINPRM_BUF_SIZE)."""
_BOOLEAN_KEYS: Final = frozenset(
    {"ignore_sigterm", "grandchild_setsid", "read_stdin", "hold_on_stdout_close"}
)
_COUNT_KEYS: Final = frozenset({"stderr_flood_bytes", "stdout_flood_bytes", "rss_allocate_bytes"})

type Behaviour = dict[str, object]


RSS_ALLOCATION_MAX_BYTES: Final = 1537 * 1024 * 1024


def _checked_behaviour(row: object, where: str) -> Behaviour:
    if not isinstance(row, dict) or not all(isinstance(key, str) for key in row):
        raise ValueError(f"{where}: a behaviour is a JSON object")
    unknown = sorted(set(row) - BEHAVIOUR_KEYS)
    if unknown:
        raise ValueError(f"{where}: unknown behaviour keys {unknown}")
    for key, value in row.items():
        if key in _BOOLEAN_KEYS:
            valid = type(value) is bool
        elif key in _COUNT_KEYS:
            valid = type(value) is int and value >= 0
        elif key == "sleep_s":
            valid = isinstance(value, int | float) and type(value) is not bool and value >= 0
        else:
            valid = type(value) is int and value > 0
        if key == "rss_allocate_bytes" and type(value) is int:
            valid = valid and value <= RSS_ALLOCATION_MAX_BYTES
        if not valid:
            raise ValueError(f"{where}: {key} has the wrong type or range")
    return dict(row)


def behaviours() -> dict[ProviderId, dict[str, Behaviour]]:
    """The behaviour rows of ``behaviours.json``, checked: known providers, scenarios and keys."""
    body = json.loads(BEHAVIOURS_PATH.read_text(encoding="utf-8"))
    if not isinstance(body, dict) or body.get("format") != 1:
        raise ValueError("behaviours.json is not format 1")
    rows: dict[ProviderId, dict[str, Behaviour]] = {}
    for name, table in body.items():
        if name == "format":
            continue
        provider = ProviderId(name)
        if provider not in FAKE_PROVIDERS or not isinstance(table, dict):
            raise ValueError(f"behaviours.json: no fake for {name}")
        if DEFAULT_ROW not in table:
            raise ValueError(f"behaviours.json: {name} has no default row")
        rows[provider] = {
            scenario: _checked_behaviour(row, f"{name}/{scenario}")
            for scenario, row in table.items()
        }
    return rows


def behaviour_of(provider: ProviderId, scenario: str) -> Behaviour:
    """The provider's default row, then the scenario's own row on top of it."""
    table = behaviours()[provider]
    return {**table[DEFAULT_ROW], **table.get(scenario, {})}


def fixture_path(provider: ProviderId, scenario: str) -> Path:
    """The one corpus file of ``(provider, scenario)``; anything else is an error."""
    found = sorted((FIXTURES / provider.value).glob(f"{scenario.lower()}-*.json"))
    if len(found) != 1:
        raise ValueError(f"no single fixture for {provider.value} {scenario}: {len(found)}")
    return found[0]


def waits_to_be_stopped(fixture: Fixture) -> bool:
    """True when the fixture ends by the runner's stop or never ends by itself (a watch)."""
    if fixture.exit_code is not None:
        return False
    return fixture.signal is None or fixture.stop is not None


def env_allow(provider: ProviderId) -> tuple[str, ...]:
    """The names a child of this provider may have: ``BASE_ENV`` plus its ``env_required``."""
    return tuple(name for name, _ in (*BASE_ENV, *SPECS[provider].env_required))


def write_fake(  # noqa: PLR0913 -- Explicit optional fixture observers keep legacy call arguments unchanged.
    tmp_path: Path,
    provider: ProviderId,
    scenario: str,
    behaviour: Mapping[str, object] | None = None,
    observe: Path | None = None,
    *,
    ready_fd: int | None = None,
    ready_path: Path | None = None,
    public_canaries: Mapping[str, str] | None = None,
) -> Path:
    """Write the config and the launcher of one fake into ``tmp_path``; return the launcher.

    ``behaviour`` ``None`` takes the row of ``behaviours.json``; a mapping is used as it is.
    ``ready_fd`` names a descriptor the caller passes to the fake (``pass_fds``): the fake writes
    one byte to it once all its output is written.

    Raises:
        ValueError: no fake for the provider, no single fixture, a fixture that is not a process
            run, an unknown or mistyped behaviour, or a fixture that waits to be stopped with no
            ``sleep_s`` (it would end at once with the fake's ``UNSTOPPED_EXIT``).
    """
    if provider not in FAKE_PROVIDERS:
        raise ValueError(f"no fake CLI for {provider.value}")
    path = fixture_path(provider, scenario)
    fixture = load(path)
    if fixture.kind not in PROCESS_KINDS:
        raise ValueError(f"{path.name}: a {fixture.kind} fixture is not a process run")
    chosen = (
        behaviour_of(provider, scenario)
        if behaviour is None
        else _checked_behaviour(dict(behaviour), "behaviour")
    )
    if waits_to_be_stopped(fixture) and not chosen.get("sleep_s"):
        raise ValueError(f"{path.name} waits to be stopped: give it a sleep_s")
    shebang = f"#!{sys.executable} -I"
    if len(shebang.encode("utf-8")) >= SHEBANG_MAX_BYTES or any(map(str.isspace, sys.executable)):
        raise ValueError("the interpreter path cannot be named on a #! line")
    stem = f"fake-{provider.value}-{scenario.lower()}"
    config = tmp_path / f"{stem}{CONFIG_SUFFIX}"
    document: dict[str, object] = {
        "format": 1,
        "fixture": str(path),
        "observe": None if observe is None else str(observe),
        "behaviour": chosen,
        "env_allow": list(env_allow(provider)),
        "ready_fd": ready_fd,
    }
    if ready_path is not None:
        if not ready_path.is_absolute():
            raise ValueError("ready_path must be an absolute public test notice")
        document["ready_path"] = str(ready_path)
    if public_canaries is not None:
        if provider is not ProviderId.CLAUDE_CLI or not chosen.get("read_stdin"):
            raise ValueError("the bounded public-canary observer requires Claude stdin")
        if not 0 < len(public_canaries) <= 64 or any(
            not env_name_forbidden(name)
            or re.fullmatch(r"P7_B6_PUBLIC_CANARY_[0-9]{3}", value) is None
            for name, value in public_canaries.items()
        ):
            raise ValueError("only bounded declared public fixture canaries are allowed")
        document["public_canaries"] = dict(public_canaries)
    config.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")
    launcher = tmp_path / stem
    clock_import = ""
    clock_argument = ""
    if public_canaries is not None:
        source_root = FAKECLI.parents[3]
        clock_import = (
            f"sys.path[:0] = {[str(source_root / 'src'), str(source_root.parent / 'packages')]!r}\n"
            "from trader_domain.clock import SystemClock\n"
        )
        clock_argument = ", init_globals={'public_observation_clock': SystemClock()}"
    launcher.write_text(
        f"{shebang}\n"
        f'"""The fake {provider.value} {scenario}, written by tests.unit.brain.fakecli."""\n'
        "import runpy\n"
        "import sys\n"
        f"sys.argv[1:1] = ['--config', {str(config)!r}]\n"
        f"{clock_import}"
        f"runpy.run_path({str(FAKE_CLI)!r}, run_name='__main__'{clock_argument})\n",
        encoding="utf-8",
    )
    launcher.chmod(LAUNCHER_MODE)
    return launcher


def fake_argv(launcher: Path) -> list[str]:
    """The command that starts the fake: the launcher itself where the kernel reads ``#!``."""
    if sys.platform == "win32":
        return [sys.executable, "-I", str(launcher)]
    return [str(launcher)]


def read_observation(path: Path) -> dict[str, object]:
    """The observation record a fake wrote."""
    body = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(body, dict):
        raise TypeError("an observation is a JSON object")
    return body
