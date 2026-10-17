"""``python -m trader.admin.ctl <group> <command> ...``: the Phase 2 command line.

Owner document: SECURITY.md SC-D03, DEPLOYMENT_DESKTOP.md DP-W2.
Filled in: Phase 2 (AR-P-02). The same entry point is declared as a console script when the
project metadata lists one (``trader.admin.ctl.entry:main``).
"""

from trader.admin.ctl.entry import main

if __name__ == "__main__":
    raise SystemExit(main())
