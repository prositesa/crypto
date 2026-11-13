from pathlib import Path

E=Path(__file__).parent
p=E/'query_store_methods.py.txt'
t=p.read_text(encoding='utf-8')
t=t.replace('# noqa: C901, PLR0912, PLR0915, TRY301 --','# noqa: C901, PLR0912, PLR0915 --')
rows=[]
for line in t.splitlines(keepends=True):
    if any('raise '+kind+'("'+code+'")' in line for kind,code in (
        ('RepositoryConflictError','PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT'),
        ('RepositoryConflictError','PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD'),
        ('RepositoryError','PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED'),
    )):
        prefix=line[:len(line)-len(line.lstrip())]
        expr=line.strip().split('  #')[0]
        kind,code=expr.removeprefix('raise ').split('(',1)
        rows.append(prefix+'raise '+kind+'(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.\n')
        rows.append(prefix+'    '+code[:-1]+'\n'+prefix+')\n')
    elif 'raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")' in line and len(line)-len(line.lstrip())>=16:
        prefix=line[:len(line)-len(line.lstrip())]
        rows.extend((prefix+'raise RepositoryError(  # noqa: TRY301 -- Preserve actual post-FULL supplier refusal for physical accounting.\n',prefix+'    "PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED"\n',prefix+')\n'))
    else:
        rows.append(line)
p.write_text(''.join(rows),encoding='utf-8')
p=E/'query_source_methods.py.txt'
t=p.read_text(encoding='utf-8')
t=t.replace('        await ready.wait()\n        outcome = _EconomicOutcome()\n        life = key.lifecycle\n        try:\n','        await ready.wait()\n        outcome = _EconomicOutcome()\n        try:\n')
p.write_text(t,encoding='utf-8')
print('cache exact-line FULL exception comments and unused local corrected')
