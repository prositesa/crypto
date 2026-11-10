"""Create the Root adapter for the unchanged scope-enforcing receipt command."""
from pathlib import Path
import ast

R=Path('C:/Users/NSDAA/CRYPTO')
old=(R/'_wf/codex-01a187fc/run_current_bounded_diagnostic.py').read_text(encoding='utf-8')
new=old.replace('Root bounded measurement through the unchanged shared receipt tool.',
                'Root current full affected leg through the unchanged scope-enforcing receipt tool.',1)
token="'--diagnostic', "
assert new.count(token)==1
new=new.replace(token,'',1)
token="'DIAGNOSTIC_NOT_QUALIFYING'"
assert new.count(token)==2
new=new.replace(token,"'FULL_CURRENT_IMPORT_GRAPH_AFFECTED'")
anchor='assert isinstance(selectors, list) and selectors and len(set(selectors)) == len(selectors)'
assert new.count(anchor)==1
new=new.replace(anchor,anchor+"\nassert mode == 'pytest' and selectors == pg['actual_affected_paths']",1)
ast.parse(new)
p=R/'_wf/codex-01a187fc/run_current_focused_leg.py'
assert not p.exists()
p.write_text(new,encoding='utf-8')
print('CURRENT_SCOPE_ENFORCING_HELPER_PREPARED_SHARED845_UNCHANGED')
