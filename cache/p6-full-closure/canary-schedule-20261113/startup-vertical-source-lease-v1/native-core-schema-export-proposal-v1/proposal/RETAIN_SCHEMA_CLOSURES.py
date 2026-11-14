from pathlib import Path
import ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal')
for name,table in [('src/trader/store/runtime.py','_RELEASE_SCHEMA_READER_TABLE'),('src/trader/sys/service/admin_reads.py','_SCHEMA_OPERATIONS')]:
    p=P/'target'/name;s=p.read_text(encoding='utf-8')
    # Both tables contain only selected original native Python functions. Retain
    # actual cells and values, not merely the mutable closure tuple identity.
    if name.endswith('/runtime.py'):
        s=s.replace('        operation.__closure__,\n    )\n    for binding, kind, name in (','        operation.__closure__,\n        tuple(cell.cell_contents for cell in operation.__closure__ or ()),\n    )\n    for binding, kind, name in (',1)
    else:
        old='''        operation.__closure__,
    )
    for binding, kind, name in ('''.replace('+','')
        if old in s:
            s=s.replace(old,old.replace('        operation.__closure__,','        operation.__closure__,\n        tuple(cell.cell_contents for cell in operation.__closure__ or ()),'),1)
        else:
            s=s.replace('(binding, kind, name, operation, operation.__code__, operation.__globals__, operation.__closure__)','(binding, kind, name, operation, operation.__code__, operation.__globals__, operation.__closure__, tuple(cell.cell_contents for cell in operation.__closure__ or ()))',1)
    s=s.replace('and operation.__closure__ is cells\n        for binding, kind, name, operation, code, namespace, cells in '+table,
        'and operation.__closure__ is cells\n        and all(cell.cell_contents is value for cell, value in zip(cells or (), values, strict=True))\n        for binding, kind, name, operation, code, namespace, cells, values in '+table)
    # Remaining inline caller loop in StoreAdminReads is the same finite table.
    s=s.replace('for binding, kind, name, operation, code, namespace, cells in '+table+':','for binding, kind, name, operation, code, namespace, cells, values in '+table+':')
    if name.endswith('/admin_reads.py'):
        s=s.replace('or operation.__closure__ is not cells\n                ):','or operation.__closure__ is not cells\n                    or any(cell.cell_contents is not value for cell, value in zip(cells or (), values, strict=True))\n                ):')
    ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
print('Finite operation closure cells retained. AST parse PASS')
