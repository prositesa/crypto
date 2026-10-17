"""S2b: the hub stop race with the proposed _open_tracked fix applied by monkeypatch."""
import sys

import e1c_fix_check  # noqa: F401  (patches WebSocketStreamTransport._open_tracked on import)
import s2_stop_race

if __name__ == "__main__":
    sys.exit(s2_stop_race.main())
