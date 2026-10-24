from pathlib import Path
import sys
sys.stdout.reconfigure(encoding="utf-8")
root=Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e1-vocabulary")
for name,first,last in [("src/trader_domain/exchange_models.py",150,251),("src/trader_domain/risk_intent.py",170,300),("src/trader_domain/guard_wire.py",585,677),("src/trader_domain/risk_verdict.py",360,459),("src/trader_domain/outcomes.py",45,117)]:
    lines=(root/name).read_text(encoding="utf-8").splitlines()
    print(name,first,last)
    for index in range(first-1,min(last,len(lines))):
        print(f"{index+1}: {lines[index]}")
