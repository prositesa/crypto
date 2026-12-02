"""Original local HTTPS portal entry; no provider, key or trading argument."""

import sys

from trader_dash.server import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
