import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
import common
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work2", "src"))
for m in [m for m in sys.modules if m.startswith("trader")]:
    del sys.modules[m]
import trader.marketdata.session as s
print("using", s.__file__)
with open(os.path.join(HERE, "repro_start_cancel.py")) as f:
    code = f.read().replace("import common\n", "")
exec(code)
