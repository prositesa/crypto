import ast, os, sys, tracemalloc, time
root = sys.argv[1]
files = []
for top in ("src", "tests", "scripts"):
    for dp, dn, fn in os.walk(os.path.join(root, top)):
        for f in fn:
            if f.endswith(".py"):
                files.append(os.path.join(dp, f))
lines = 0
tracemalloc.start()
t0 = time.perf_counter()
keep = []
for p in files:
    with open(p, "rb") as fh:
        src = fh.read()
    lines += src.count(b"\n")
    keep.append(ast.parse(src, p))
t1 = time.perf_counter()
cur, peak = tracemalloc.get_traced_memory()
print(f"files={len(files)} lines={lines} parse_s={t1-t0:.2f} retained_MB={cur/2**20:.1f} peak_MB={peak/2**20:.1f}")
keep = None
tracemalloc.reset_peak()
t0 = time.perf_counter()
for p in files:
    with open(p, "rb") as fh:
        tree = ast.parse(fh.read(), p)
    imps = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    tree = None
t1 = time.perf_counter()
cur, peak = tracemalloc.get_traced_memory()
print(f"streaming parse+walk_s={t1-t0:.2f} peak_MB={peak/2**20:.1f}")
