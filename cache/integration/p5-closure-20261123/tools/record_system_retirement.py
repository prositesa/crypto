from pathlib import Path
path=Path('docs/HANDOFF.md')
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
lines[idx]=lines[idx].rstrip('\r\n')+(
    ' ROOT TEST CONSUMER REPAIR: exact canceled SYSTEM14 and order/bootstrap7 AST nodes retired '
    '(ten test functions, helpers/constants separately recorded), plus three forged-RAM paired-history '
    'parameters and source/error-map mutation subcontrols. Kept same-SQLite genuine restore, actual '
    'intervening audited commit, all SYSTEM MODEL/P4, full source error injected at actual capture_source '
    'after transaction FULL, machine/source accounting, unchanged physical fingerprint and real reap/close. '
    'S11 _native_journal_source still forwards to capture_source; observer follows that real frame, '
    'no supplier donation remains. Deleted TrapSource-only importer now coherent with S11 file deletion. '
    'Ruff complete-rule AST/format preparation GREEN for allthree Root fixtures; runtime UNRUN. '
    'Per-node retirement metadata is in canonical p5-closure evidence. Preparation RUF100 subset mistake '
    'was caught before commit: full original suppressions restored, no product or gate result claimed.\n')
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=Path('docs/spec/mistakes-ledger.md')
text=path.read_text(encoding='utf-8').rstrip()+('''

### S11 physical-failure test consumers and scoped Ruff preparation (Root,2026-11-23)

The Store simplification deleted a donor-only test module while a fresh-bootstrap test still imported its TrapSource. Root retired that same canceled source-auth subject/import, the three journal/capsule donor tests and canceled checkpoint/actor helpers, plus SYSTEM donor tests/strings and forged-RAM restore parameters. Exact node inventories are saved in p5-closure evidence. Real same-file restart, intervening durable audit change, strict SYSTEM MODEL data and actual post-FULL source failure/accounting/retirement tests remain. The source exception is raised only at the actual capture_source call after the transaction exits; the original Store forwards through _native_journal_source and retains its physical source/error pair until reap.

Preparation caught an unrelated workflow mistake before commit: selecting RUF100 alongside only import rules caused Ruff to treat still-needed suppressions for other configured rules as unused. The helper now restricts import cleanup to F401/I and evaluates suppression cleanup with the entire configured rule set; original suppressions were restored from the exact Git source, then all three files passed full Ruff/format. Never run unused-noqa cleanup under a partial selected rule set. This was static preparation, with no Windows product import or runtime acceptance.
''')
path.write_text(text,encoding='utf-8',newline='')
