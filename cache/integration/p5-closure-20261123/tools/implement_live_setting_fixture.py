import ast
from pathlib import Path
repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
path=repo/'tests/unit/service/test_native_paper_system_journal.py'
text=path.read_text(encoding='utf-8')
name='test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history'
node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name==name)
lines=text.splitlines(keepends=True)
body=''.join(lines[node.lineno-1:node.end_lineno])
start=body.index('            intake = await original.intake.evaluate(')
end_line='            result = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)\n'
end=body.index(end_line,start)+len(end_line)
old=body[start:end]
new=('            # The real exchange stays live through intake and the setting write.\n'
     '            # Pausing this fixture previously aged funding past its actual 4s limit.\n'
     '            await actor_cases._resume_declared_peer(original)\n'
     '            try:\n'+''.join('    '+line for line in old.splitlines(keepends=True))+
     '            finally:\n'
     '                active.case.peer_quiet[0] = True\n'
     '                active.case.peer_emitting[0] = False\n')
body=body[:start]+new+body[end:]
lines[node.lineno-1:node.end_lineno]=[body]
text=''.join(lines)
ast.parse(text)
path.write_text(text,encoding='utf-8',newline='')
print('Applied measured live-peer fix only to paired-history genuine positive scenario; all negative controls unchanged.')
