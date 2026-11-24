from pathlib import Path

OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-hyg-owner-repair-01a20b61/receiver')
for label in ['root','p5']:
    path=OUT/label/'source/tests/unit/service/test_native_paper_receiver_reads.py'
    text=path.read_text(encoding='utf-8')
    text=text.replace('        assert scope.queries is queries and queries.get(loan) is scope\n','        assert scope.queries is queries\n        assert queries.get(loan) is scope\n')
    text=text.replace('        assert queries.get(loan) is scope and scope.reads == 1\n','        assert queries.get(loan) is scope\n        assert scope.reads == 1\n')
    text=text.replace('        assert duplicate.reads == 0 and not duplicate.used and duplicate.queries is None\n','        assert duplicate.reads == 0\n        assert not duplicate.used\n        assert duplicate.queries is None\n')
    path.write_text(text,encoding='utf-8',newline='\n')
