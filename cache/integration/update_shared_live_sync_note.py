from pathlib import Path

p = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_live-sync.md')
old = p.read_bytes()
s = old.decode('utf-8')
before = '**How to apply:** at session start (after sync) run it with `--seed` only if the seen file is missing, then start the watcher; restart it after every wake-up.'
after = ('**How to apply (user startup clarification, 2026-11-07):** after sync, run `--once`, read ALL complete addressed lines, and act or write `ANSWER <date time> TO <assistant>:` in the existing HANDOFF before `--ack`. Never use `--seed` to hide unread continuation requests, including when the seen file is missing. Claude uses `_wf/claude-85437152/watch_inbox.py`; Codex uses `_wf/codex-01a187fc/watch_inbox.py`. Use `--loop 90` in the background or `--once` between meaningful steps and at least every two minutes; after each wake-up read the full changed line (the displayed preview can truncate a long HANDOFF line), answer, acknowledge, then restart. These are the SAME shared coordination files and memory, not provider-specific state or permission to waive exact-source gates.')
assert s.count(before) == 1
s = s.replace(before, after)
assert p.read_bytes() == old
p.write_text(s, encoding='utf-8', newline='\n')
print('Updated the existing shared live-sync note; no index or provider memory created.')
