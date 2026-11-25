"""Closed test entry staged by the original Root case; no public runner/UID/path ABI."""

from __future__ import annotations

import sys


def main() -> int:
    # The original case owns and exported these literal paths before any child.
    sys.path[:0] = [
        "/run/trader-trade-portal-control/packages",
        "/run/trader-trade-portal-control/source/src",
        "/run/trader-trade-portal-control/source",
    ]
    if tuple(sys.argv[1:]) == ("--issuer",):
        from tests.unit.service.default_ca_native_issuer import run_issuer  # noqa: PLC0415 -- Fixed declared child.

        return run_issuer()
    if tuple(sys.argv[1:]) == ("--owner",):
        from tests.unit.service.default_ca_native_controls import owner_role  # noqa: PLC0415 -- Fixed nativeRoot child.

        return owner_role()
    if tuple(sys.argv[1:]) == ("--owner-cancel",):
        from tests.unit.service.default_ca_native_controls import owner_role  # noqa: PLC0415 -- Same fixed Root role; actual owned issuer is paused by its parent.

        return owner_role(cancel_inflight=True)
    if tuple(sys.argv[1:]) == ("--portal-init",):
        from tests.unit.service.default_ca_native_controls import portal_init_role  # noqa: PLC0415 -- Fixed once-only native1002 initialization.

        return portal_init_role()
    if tuple(sys.argv[1:]) == ("--portal",):
        from tests.unit.service.default_ca_native_controls import portal_role  # noqa: PLC0415 -- Fixed native1002 child.

        return portal_role()
    return 78


if __name__ == "__main__":
    raise SystemExit(main())
