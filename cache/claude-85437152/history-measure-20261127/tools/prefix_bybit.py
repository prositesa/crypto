import glob
import os
import sys
import zlib

for p in sorted(glob.glob(os.path.join(sys.argv[1], "raw", "bybit", "*", "*.bin"))):
    t = zlib.decompressobj(31).decompress(open(p, "rb").read())
    lines = t.split(b"\n")
    rows = [ln.decode().split(",") for ln in lines[1:-1]]
    ts = [r[0] for r in rows]
    frac = sum("." in x for x in ts)
    fd = max((len(x.split(".")[1]) for x in ts if "." in x), default=0)
    f = [float(x) for x in ts]
    asc = all(a <= b for a, b in zip(f, f[1:]))
    desc = all(a >= b for a, b in zip(f, f[1:]))
    sci = sum("e" in r[7] for r in rows)
    ncols = sorted({len(r) for r in rows})
    side = sorted({r[2] for r in rows})
    rpi = sorted({r[10] for r in rows}) if len(rows[0]) > 10 else None
    name = os.path.basename(p).split(".csv")[0]
    print(name, "rows", len(rows), "ncol", ncols, "frac_rows", frac, "max_frac_digits", fd,
          "asc", asc, "desc", desc, "sci_grossValue", sci, "side", side, "RPI", rpi)
