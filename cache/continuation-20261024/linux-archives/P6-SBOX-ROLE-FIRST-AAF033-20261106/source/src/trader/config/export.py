"""Render the registry defaults as a redacted TOML export (the ``ctl config export`` shape).

Owner document: DEPLOYMENT_DESKTOP.md section 6 ("``ctl config export`` writes a redacted TOML of H
    and A keys. Secrets are never keys").
Filled in: Phase 1 (AR-P-01, Step 1b) for the renderer; ``ctl config export`` itself is Phase 5+.

The output is documentation of the defaults, generated from the registry so it cannot drift
(a test compares it with ``config/settings/defaults.export.toml``). It is NOT a settings file: the
application never reads it (DP-05: no settings file). All keys sit in one ``[config]`` table with
quoted dotted names, because a bare dotted key would nest tables.
"""

import json
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Final

from trader.config.keys import default_registry
from trader.config.registry import AnyKey, DefaultKind, Registry

_HEADER: Final = (
    "# Defaults of the Step 1b configuration registry (generated; do not edit by hand).\n"
    "#\n"
    "# This is the shape of `ctl config export` (DEPLOYMENT_DESKTOP.md section 6).\n"
    "# The application does NOT read this file. Mutable configuration lives in core.db as\n"
    "# versioned, class-tagged rows, and the only file it reads is bootstrap.toml (DP-05).\n"
    "# There is no settings.yaml. No secret value exists here or anywhere in the\n"
    "# configuration; `sec.target.*` hold target names only.\n"
    "#\n"
    "# Nothing here states that a phase gate passed. Gate results are not configuration:\n"
    "# they are `phase_gate` rows (ARCHITECTURE.md AR-P-00) and a fresh start has none.\n"
    "# `phase.live_requires` is a required phase count, not a result.\n"
    "# Regenerate: python -m trader.config.export (Linux; see config/README.md)\n"
)


def toml_literal(value: object) -> str:
    """Render a validated value as a TOML literal (bool, int, float, string, array of strings)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, Decimal):
        return json.dumps(str(value))
    if isinstance(value, str):
        return json.dumps(str(value), ensure_ascii=False)
    if isinstance(value, (tuple, list)):
        return "[" + ", ".join(toml_literal(item) for item in value) + "]"
    message = f"no TOML literal for {type(value).__name__}"
    raise TypeError(message)


def _section(key: AnyKey) -> str:
    return key.name.split(".", 1)[0]


def render_defaults_toml(registry: Registry | None = None) -> str:
    """The defaults of every registered key, grouped by first name segment, as TOML text."""
    reg = registry if registry is not None else default_registry()
    lines: list[str] = [_HEADER, "[config]"]
    current = ""
    for key in reg.keys:
        if _section(key) != current:
            current = _section(key)
            lines.append("")
        rule = reg.rule_for(key.name)
        reach = rule.ai_reach.value if rule is not None else "?"
        lines.append(f"# {key.name}: class {key.cls.value}, AI reach {reach}; {key.source}")
        if key.default.kind is DefaultKind.VALUE:
            lines.append(f'"{key.name}" = {toml_literal(key.default.value)}')
        elif key.default.kind is DefaultKind.OPTIONAL_UNSET:
            lines.append(f"# unset by default (no seed value): {key.name}")
        else:
            lines.append(f"# REQUIRED_NO_DEFAULT: {key.name}")
    return "\n".join(lines) + "\n"


def write_defaults_example(path: Path, registry: Registry | None = None) -> None:
    """Write the rendered defaults as UTF-8 with LF line ends."""
    path.write_text(render_defaults_toml(registry), encoding="utf-8", newline="\n")


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m trader.config.export [PATH]``: write the example file (default: the tree's)."""
    arguments = list(argv) if argv is not None else []
    target = Path(arguments[0]) if arguments else Path("config/settings/defaults.export.toml")
    write_defaults_example(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
