"""Capture only original defining primitives; edit cache template as text."""
from pathlib import Path
import re

E=Path(__file__).parent
p=E/'query_unknown_supplier.py.txt'
t=p.read_text(encoding='utf-8')
header,body=t.split('\n',1)
body=body.replace('globals()', 'paper_scope')
body=body.replace('sys.modules.get(', 'mapping_get(modules, ')
body=body.replace('vars(', 'fields_of(')
for old,new in [('type','kind_of'),('any','any_true'),('dict','dict_of'),('zip','paired')]:
    body=re.sub(r'\b'+old+r'\(',new+'(',body)
body=body.replace('RepositoryError(', 'error_kind(')
body=body.replace('is not ModuleType', 'is not module_kind')
body=body.replace('is list and', 'is list_kind and')
body=body.replace('paper_scope.get(', 'mapping_get(paper_scope, ')
body=body.replace('native_scope.get(', 'mapping_get(native_scope, ')
body=body.replace('scope.get(', 'mapping_get(scope, ')
at=body.index('    def supplied(')
call=body.index('        item = original(ledger, record, order)\n',at)
auth=body[at:call]
auth=auth[auth.index('\n')+1:]
auth=auth.replace('            or mapping_get(modules, "trader_domain.risk_reservations") is not module\n', '            or any_true(mapping_get(paper_scope, name, absent) is not value for name, value in lookup_aliases)\n            or mapping_get(fields_of(system), "modules") is not modules\n            or mapping_get(modules, "trader_domain.risk_reservations") is not module\n')
tail=body[call:body.index('    return supplied\n',call)]
body=body[:at]+'''    def authenticate() -> None:
'''+auth+'''    def supplied(ledger: ReservationLedger, record: DispatchRecord, order: OrderRecord) -> bool:
        authenticate()
'''+tail+'''    return authenticate, supplied


_primary_reservation_originals, _primary_unknown_reservation = _make_primary_unknown_reservation()


'''
body=body.replace('    getter, unknown = phase.fget, phase_kind.UNKNOWN\n','''    getter, unknown = phase.fget, phase_kind.UNKNOWN
    lookup_aliases = tuple((name, mapping_get(paper_scope, name, absent)) for name in (
        "globals", "type", "vars", "any", "dict", "zip", "list", "sys", "RepositoryError",
    ))
''')
prefix='''    paper_scope = globals()
    kind_of, fields_of, any_true, dict_of, paired = type, vars, any, dict, zip
    list_kind, module_kind, error_kind = list, ModuleType, RepositoryError
    mapping_get = dict.get
    absent = object()
    system, modules = sys, sys.modules
'''
doc_end=body.index('\n',body.index('    """'))+1
body=body[:doc_end]+prefix+body[doc_end:]
header='def _make_primary_unknown_reservation() -> tuple[Callable[[], None], Callable[[ReservationLedger, DispatchRecord, OrderRecord], bool]]:'
p.write_text(header+'\n'+body,encoding='utf-8')
print('IR09 cache supplier now uses retained scope/maps/primitives/error and separate original entry guard')
