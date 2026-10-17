import json, sys, datetime
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M:%S')
for f in sys.argv[1:]:
    j = json.load(open(f, encoding='utf-8'))
    print("==", f.split('/')[-1], type(j).__name__, len(j) if hasattr(j,'__len__') else '')
    if isinstance(j, list) and j and isinstance(j[0], list):
        print("   first", j[0]); print("   last ", j[-1]); print("   types", [type(x).__name__ for x in j[0]])
        gaps = {}
        for a, b in zip(j, j[1:]): gaps[b[0]-a[0]] = gaps.get(b[0]-a[0], 0) + 1
        print("   open-time gaps (ms:count)", gaps, "first", ts(j[0][0]), "last", ts(j[-1][0]), "last closeTime", ts(j[-1][6]))
    else:
        print("  ", json.dumps(j)[:600])
