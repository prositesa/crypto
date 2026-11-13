"""``python -m trader.admin.ctl <group> <command> ...``: the Phase 2 command line.

Owner document: SECURITY.md SC-D03, DEPLOYMENT_DESKTOP.md DP-W2.
Filled in: Phase 2 (AR-P-02). The same entry point is declared as a console script when the
project metadata lists one (``trader.admin.ctl.entry:main``).
Task R12 (decision D-R12-2): the ``risk`` group goes to ``trader.admin.ctl.risk.main``, so its
route never imports the Vault, the store, signing or an adapter (``entry`` does at import).
Task E17 (Phase 5): the ``core`` group goes to ``trader.admin.ctl.core.main`` the same way.
"""

import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["risk"]:
        from trader.admin.ctl.risk import main
    elif sys.argv[1:2] == ["core"]:
        from trader.admin.ctl.core import main
    else:
        from trader.admin.ctl.entry import main
    raise SystemExit(main())
