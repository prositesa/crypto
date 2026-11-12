
import sys, types, pytest
src = open(sys.argv[1], encoding="utf-8").read()
mod = types.ModuleType("trader_domain.learn_gate")
mod.__file__ = "MUTANT"
sys.modules["trader_domain.learn_gate"] = mod
exec(compile(src, "MUTANT", "exec"), mod.__dict__)
import trader_domain
trader_domain.learn_gate = mod
sys.exit(pytest.main(["tests/unit/learn/test_learn_gate.py", "-q", "-x", "-p", "no:cacheprovider", "--no-header", "--basetemp", sys.argv[2]]))
