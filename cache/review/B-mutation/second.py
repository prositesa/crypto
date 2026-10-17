"""Second chance: rerun survivors of a mutant module against a wider test target list."""
import sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation")
import mut
modname, targets_csv, *ids = sys.argv[1:]
mod = __import__(modname)
targets = targets_csv.split(",")
chosen = []
for m in mod.MUTANTS:
    if m["id"] in ids:
        d = dict(m)
        d["id"] = m["id"] + "b"
        d["tests"] = targets
        d["timeout"] = 420
        chosen.append(d)
mut.run_mutants(chosen)
