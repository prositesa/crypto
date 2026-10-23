from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
original = p.read_bytes()
text = original.decode('utf-8')
assert text.count('<<<<<<< HEAD') == 1
before, rest = text.split('<<<<<<< HEAD\n', 1)
ours, rest = rest.split('=======\n', 1)
theirs, after = rest.split('>>>>>>> main\n', 1)
text = before + theirs + '\n' + ours + after
assert '<<<<<<<' not in text and '>>>>>>>' not in text
assert ours.strip() in text and theirs.strip() in text
assert p.read_bytes() == original
p.write_bytes(text.encode('utf-8'))
print('Preserved both HANDOFF sides in chronological order.')
