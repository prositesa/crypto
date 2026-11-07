import importlib.util, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("pregate", "C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py")
pg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pg)
F = pg.async_loop_findings

def run(files, scan):
    return F(scan, set(files), lambda p: files[p])

cases = {
 "direct": ({"tests/t.py": "import asyncio\nasync def t():\n    asyncio.run(x())\n"}, 1),
 "local helper": ({"tests/t.py": "import asyncio\ndef rig():\n    return asyncio.run(m())\nasync def t():\n    r = rig()\n"}, 1),
 "from-import helper": ({"tests/t.py": "from tests.support import rig\nasync def t():\n    rig()\n",
                         "tests/support.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "relative import": ({"tests/unit/t.py": "from .support import rig\nasync def t():\n    rig()\n",
                      "tests/unit/support.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "relative level 2": ({"tests/unit/a/t.py": "from ..support import rig\nasync def t():\n    rig()\n",
                       "tests/unit/support.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "module alias attr": ({"tests/t.py": "from tests import support as s\nasync def t():\n    s.rig()\n",
                        "tests/support.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "import as alias": ({"tests/t.py": "import tests.support as s\nasync def t():\n    s.rig()\n",
                      "tests/support.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "re-export __init__": ({"tests/t.py": "from tests.pkg import rig\nasync def t():\n    rig()\n",
                         "tests/pkg/__init__.py": "from tests.pkg.impl import rig\n",
                         "tests/pkg/impl.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "transitive": ({"tests/t.py": "from tests.support import outer\nasync def t():\n    outer()\n",
                 "tests/support.py": "import asyncio\ndef inner():\n    asyncio.run(m())\ndef outer():\n    return inner()\n"}, 1),
 "src helper": ({"tests/t.py": "from trader.x import rig\nasync def t():\n    rig()\n",
                 "src/trader/x.py": "import asyncio\ndef rig():\n    asyncio.run(m())\n"}, 1),
 "from asyncio import run": ({"tests/t.py": "from asyncio import run as go\ndef rig():\n    go(m())\nasync def t():\n    rig()\n"}, 1),
 "run_until_complete": ({"tests/t.py": "import asyncio\ndef rig():\n    asyncio.new_event_loop().run_until_complete(m())\nasync def t():\n    rig()\n"}, 1),
 "in async method": ({"tests/t.py": "import asyncio\ndef rig():\n    asyncio.run(m())\nclass T:\n    async def test(self):\n        rig()\n"}, 1),
 "argument position": ({"tests/t.py": "import asyncio\ndef rig():\n    return asyncio.run(m())\nasync def t():\n    use(rig())\n"}, 1),
 # negatives
 "nested def": ({"tests/t.py": "import asyncio\nasync def t():\n    def inner():\n        asyncio.run(m())\n    await asyncio.to_thread(inner)\n"}, 0),
 "lambda": ({"tests/t.py": "import asyncio\ndef rig():\n    asyncio.run(m())\nasync def t():\n    await loop.run_in_executor(None, lambda: rig())\n"}, 0),
 "to_thread reference": ({"tests/t.py": "import asyncio\ndef rig():\n    asyncio.run(m())\nasync def t():\n    await asyncio.to_thread(rig)\n"}, 0),
 "sync test": ({"tests/t.py": "import asyncio\ndef rig():\n    asyncio.run(m())\ndef t():\n    rig()\n"}, 0),
 "await async helper": ({"tests/t.py": "import asyncio\nasync def rig():\n    return 1\nasync def t():\n    await rig()\n"}, 0),
 "recursion cycle": ({"tests/t.py": "def a():\n    b()\ndef b():\n    a()\nasync def t():\n    a()\n"}, 0),
 "other .run attr": ({"tests/t.py": "def rig():\n    subprocess.run(['x'])\nasync def t():\n    rig()\n"}, 0),
}
bad = 0
for name, (files, want) in cases.items():
    scan = sorted(p for p in files if p.startswith("tests/"))
    got = run(files, scan)
    ok = len(got) == want
    bad += not ok
    print(("ok  " if ok else "BAD ") + name, got[:2])
print("unit cases:", len(cases) - bad, "/", len(cases))

# positive control: Root's measured case before (b95e8b3a) and after (d7f0c65d) his fix, real trees
repo = "C:/Users/NSDAA/CRYPTO"
target = "tests/unit/service/test_native_recon_algo_receiver.py"
for rev, want in (("b95e8b3a", True), ("d7f0c65d", False)):
    tracked = set(subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", rev], capture_output=True, text=True, check=True).stdout.split())
    cache = {}
    def text(p, rev=rev):
        if p not in cache:
            cache[p] = subprocess.run(["git", "-C", repo, "show", f"{rev}:{p}"], capture_output=True, check=True).stdout.decode("utf-8")
        return cache[p]
    got = F([target], tracked, text)
    print(rev, "flagged" if got else "GREEN", "(expected", "flagged)" if want else "GREEN)", got)
    bad += bool(got) != want

# baseline: every tracked test file on the canonical main tree
tracked = set(subprocess.run(["git", "-C", repo, "ls-files"], capture_output=True, text=True, check=True).stdout.split())
tests = sorted(p for p in tracked if p.startswith("tests/") and p.endswith(".py"))
t0 = time.time()
got = F(tests, tracked, lambda p: open(f"{repo}/{p}", encoding="utf-8").read())
print(f"main baseline: {len(tests)} test files, {len(got)} findings, {time.time()-t0:.1f}s")
for g in got[:20]:
    print("  ", g)
sys.exit(1 if bad else 0)
