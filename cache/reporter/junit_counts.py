import collections, sys, xml.etree.ElementTree as ET
for path in sys.argv[1:]:
    root = ET.parse(path).getroot()
    c = collections.defaultdict(lambda: collections.Counter())
    total = collections.Counter()
    for tc in root.iter("testcase"):
        cls = tc.get("classname", "")
        parts = cls.split(".")
        # tests.unit.store.test_x -> area
        if len(parts) >= 3 and parts[0] == "tests" and parts[1] == "unit":
            area = "unit/" + parts[2]
        elif len(parts) >= 2 and parts[0] == "tests":
            area = parts[1]
        else:
            area = cls
        st = "passed"
        for ch in tc:
            if ch.tag == "failure": st = "failed"
            elif ch.tag == "error": st = "error"
            elif ch.tag == "skipped": st = "skipped"
        c[area][st] += 1
        total[st] += 1
    print(path, dict(total), "time", root.get("time") or [s.get("time") for s in root.iter("testsuite")][0])
    for a in sorted(c): print(f"  {a:28s}", dict(c[a]), sum(c[a].values()))
