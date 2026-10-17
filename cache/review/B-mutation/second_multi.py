"""Second chance for several mutant modules: python second_multi.py <targets_csv> mod:ID mod:ID ..."""
import sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation")
import importlib
import mut
targets = sys.argv[1].split(",")
chosen = []
for spec in sys.argv[2:]:
    modname, mid = spec.split(":")
    mod = importlib.import_module(modname)
    for m in mod.MUTANTS:
        if m["id"] == mid:
            d = dict(m)
            d["id"] = mid + "b"
            d["tests"] = targets
            d["timeout"] = 420
            chosen.append(d)
mut.run_mutants(chosen)
