from __future__ import annotations
from pathlib import Path

OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-hyg-owner-repair-01a20b61/receiver')
rel='tests/unit/service/test_native_paper_receiver_reads.py'
before='''        assert loan.method == "order_by_client_id"
        self.loans.append(loan)
'''
after='''        assert loan.method == "order_by_client_id"
        queries = _key.lifecycle.read_queries
        assert loan.lifecycle() is _key.lifecycle
        assert scope.queries is queries and queries.get(loan) is scope
        duplicate = defining_reads.receiver_reads(self.source, loan)._binding
        assert type(duplicate) is defining_reads._ReceiverQuery
        with pytest.raises(InvalidCommit, match=r"^PAPER_PRIMARY_QUERY_ONE_ACTIVE_READ_REQUIRED$"):
            defining_reads._query_enter(duplicate)
        assert queries.get(loan) is scope and scope.reads == 1
        assert duplicate.reads == 0 and not duplicate.used and duplicate.queries is None
        self.loans.append(loan)
'''
for label in ['root','p5']:
    path=OUT/label/'source'/rel;text=path.read_text(encoding='utf-8');assert text.count(before)==1
    path.write_text(text.replace(before,after,1),encoding='utf-8',newline='\n')
print('Prepared same-Task genuine issued-loan duplicate-scope negative; runtime UNRUN')
