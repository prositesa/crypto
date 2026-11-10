from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-quality-copy-baseline')
p=R/'src/trader_domain/market_source.py'
lines=p.read_text(encoding='utf-8').splitlines()
for start,end in [(245,310),(1050,1138),(1145,1215),(1290,1340),(1490,1588)]:
    print('\n' + str(p.relative_to(R)) + ':' + str(start))
    print('\n'.join(f'{i+1}: {lines[i]}' for i in range(start-1,min(end,len(lines)))))
