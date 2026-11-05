"""Cache-only confirmed one-use race remedy; no source imports or tests."""
from pathlib import Path
out=Path(__file__).parent/'high3-repair/v2'
p=out/'files/src/trader/execution/ejournal.py';s=p.read_text(encoding='utf-8')
a=s.index('class JournalCustody:');z=s.index('class EmergencyJournal:',a)
part=s[a:z]
part=part.replace('''    def __init__(self, directory: Path, owner_uid: int) -> None:
''','''    def __init__(self, directory: Path, owner_uid: int) -> None:
        self._state = threading.Lock()
''')
part=part.replace('''        self = cls.__new__(cls)
        self._directory''','''        self = cls.__new__(cls)
        self._state = threading.Lock()
        self._directory''')
for name,nextname in [('_duplicate_from','take'),('take','close')]:
    start=part.index('    def '+name+'(');end=part.index('    def '+nextname+'(',start)
    segment=part[start:end];lines=segment.splitlines(True)
    # These exact existing signatures each occupy one physical line.
    assert lines[0].rstrip().endswith(':')
    part=part[:start]+lines[0]+'        with self._state:\n'+''.join('    '+line if line.strip() else line for line in lines[1:])+part[end:]
start=part.index('    def close(');segment=part[start:];lines=segment.splitlines(True)
part=part[:start]+lines[0]+'        with self._state:\n'+''.join('    '+line if line.strip() else line for line in lines[1:])
p.write_text(s[:a]+part+s[z:],encoding='utf-8')
print('JournalCustody per-instance synchronization only')
