from pathlib import Path

p = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_live-sync.md')
old = p.read_bytes()
s = old.decode('utf-8')
assert '**Immutable ACK (lesson 30):**' not in s
s += '\n**Immutable ACK (lesson 30):** pending means the exact full batch actually read and answered, not every line printed by another poll. Never fetch at ACK, extend/overwrite its pending set, or treat a failed fetch/show as no messages. Serialize the short pending/seen read-write-clear transaction (not Git/network), so a background loop and a manual once cannot replace each other\'s batch. ACK only that batch, then immediately poll again and handle later arrivals. Watcher files remain separately owned; coordinate corrections in HANDOFF without editing the other assistant\'s watcher or copying its seen state.\n'
assert p.read_bytes() == old
p.write_text(s, encoding='utf-8', newline='\n')
print('Updated existing shared live-sync note in place; no new memory store.')
