"""H1r: same as topcheck_replay but with the ticker history horizon widened (HISTORY_FACTOR patched)."""
import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
import trader.marketdata.topcheck as tc
tc.HISTORY_FACTOR = int(sys.argv[1])
import topcheck_replay
topcheck_replay.main()
