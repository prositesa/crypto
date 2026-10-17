# Peak memory of ast.parse on one hostile file just under the F5 1 MiB cap.
import ast, sys, tracemalloc, time
kind = sys.argv[1]
N = 1024 * 1024 - 64
if kind == "list":
    body = "x=[" + "0," * ((N - 4) // 2) + "]\n"
elif kind == "names":
    body = "x=[" + "a," * ((N - 4) // 2) + "]\n"
elif kind == "calls":
    body = "f()\n" * (N // 4)
elif kind == "src_only":
    body = None
src = body.encode()
print(kind, "bytes", len(src))
tracemalloc.start()
t0 = time.perf_counter()
tree = ast.parse(src)
t1 = time.perf_counter()
cur, peak = tracemalloc.get_traced_memory()
print(f"parse_s={t1-t0:.2f} retained_MB={cur/2**20:.1f} peak_MB={peak/2**20:.1f}")
