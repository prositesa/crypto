import gzip, json, sys
p = sys.argv[1]
n = 0
with gzip.open(p, "rt", encoding="utf-8") as f:
    for line in f:
        n += 1
        if n <= 3:
            print(line[:500])
print("lines", n)
