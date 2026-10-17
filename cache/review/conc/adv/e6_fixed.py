import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
import common
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work2", "src"))
for m in [m for m in sys.modules if m.startswith("trader")]:
    del sys.modules[m]
sys.argv = ["x", "I"]
import trader.marketdata.supervisor as sup
print("using", sup.__file__)
with open(os.path.join(HERE, "e6_rotation.py")) as f:
    code = f.read().replace("import common\n", "")
exec(code)
