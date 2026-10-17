import sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation")
import importlib, mut
specs = ["m_t11:T11-58", "m_t8:T8-41", "m_t8:T8-42", "m_t13:T13-10"]
chosen = []
for spec in specs:
    mod, mid = spec.split(":")
    for m in importlib.import_module(mod).MUTANTS:
        if m["id"] == mid:
            d = dict(m); d["id"] = mid + "-S"; d["tests"] = ["review_tests/test_stronger.py"]; chosen.append(d)
mut.run_mutants(chosen)
