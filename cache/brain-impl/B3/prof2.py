import cProfile, pstats, sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src"); sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
import tests.integration.brain.test_replay_scores as m
pr = cProfile.Profile(); pr.enable()
m.run_replay(("BTCUSDT",))
pr.disable(); pstats.Stats(pr).sort_stats("tottime").print_stats(12)
