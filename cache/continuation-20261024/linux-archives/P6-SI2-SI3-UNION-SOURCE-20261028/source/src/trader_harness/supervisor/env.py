"""B6 environment preflight from the pinned provider spec, never the parent environment.

AMENDMENT 6 keeps the actual CLI environment under attestd's frozen launch profile.
This pure builder checks the runner's local expectation; it never grants an override
to the execution port, reads a directory, or stages a run.
"""

from pathlib import Path

from trader_domain.brain_specs import ProviderSpec, render_env


def _account_path(path: Path) -> str:
    if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
        raise ValueError("an account/run path must be absolute without traversal or NUL")
    return str(path)


def build_env(
    spec: ProviderSpec,
    account_home: Path,
    run_dir: Path,
    *,
    api_timeout_ms: int | None = None,
) -> dict[str, str]:
    """Build a fresh constant-only expectation, without resolving any account path.

    Claude's API timeout is the explicit positive preflight value; the privileged
    executor independently owns and enforces its actual outer-timeout policy.
    """
    values = {"home": _account_path(account_home), "tmp": _account_path(run_dir / "tmp")}
    if api_timeout_ms is not None:
        if type(api_timeout_ms) is not int or api_timeout_ms <= 0:
            raise ValueError("api_timeout_ms must be a positive integer")
        values["api_timeout_ms"] = str(api_timeout_ms)
    return dict(render_env(spec, values))
