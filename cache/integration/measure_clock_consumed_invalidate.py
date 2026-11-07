from pathlib import Path
import ast
import hashlib
import json

r=Path('C:/Users/NSDAA/CRYPTO');p=r/'.claude/worktrees/p5-native-paper-clock/src/trader/sys/service/paper_clock.py'
tree=ast.parse(p.read_text(encoding='utf-8'))
wrapper=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_ClockService')
methods=next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_SERVICE_METHODS' for t in n.targets))
names=ast.literal_eval(methods.args[0].generators[0].iter)
module=ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),wrapper],type_ignores=[])
ast.fix_missing_locations(module)
events=[]
class Original:
    def invalidate(self):events.append('ORIGINAL_INVALIDATION_CALLED')
class DeclaredHostLifetime:
    def require_current_metadata(self):events.append('DECLARED_HOST_METADATA_CHECK')
ns={'__name__':'__main__','_SERVICE_METHODS':{'invalidate':Original.invalidate}}
exec(compile(module,'EXACT_CLOCK_SERVICE_AST_DECLARED_HOST_SEMANTICS','exec'),ns)
service=ns['_ClockService'](DeclaredHostLifetime(),Original())
service.invalidate()
first=list(events);events.clear()
Original.invalidate=lambda _self:events.append('DECLARED_CLASS_REPLACEMENT_CALLED')
service.invalidate()
result={'scope':'Exact consumed wrapper AST/declared host functions and actual captured-name list; NOT native owner/guard acceptance','source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'captured_service_method_names':names,'invalidate_is_captured':'invalidate' in names,'before_replacement':first,'after_replacement':events}
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/combined-interrupt-close-v1'
name='INVALIDATE_AFTER_HOST_MEASUREMENT.json' if result['invalidate_is_captured'] else 'INVALIDATE_BEFORE_HOST_MEASUREMENT.json'
out=q/name;assert not out.exists();out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
