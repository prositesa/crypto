from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
old=root/'.cache/continuation-20261024/checkpoint_focused_l6_integration.py'
p=root/'.cache/continuation-20261024/checkpoint_focused_l6_integration_v2.py'
assert not p.exists()
text=old.read_text(encoding='utf-8')
text=text.replace("out=base/'linux-runtime-reconciliation/focused-l6-integration-source-checkpoint'","out=base/'linux-runtime-reconciliation/focused-l6-integration-source-checkpoint-v2'")
a="old='  ActualWT typecheck and first native metadata controls PENDING.\\n'"
b="old='ActualWT typecheck and first native metadata controls PENDING.'"
assert text.count(a)==1
text=text.replace(a,b,1)
text=text.replace("new='  Actual167 nativePASS","new='Actual167 nativePASS",1)
needle="    now=now.replace('- **NEXT:**',extra+'- **NEXT:**',1)"
addition="    now=now.replace('weakened; two new regression controls await native.', 'weakened; both new regression controls passed in the retained133.')\n"+needle
assert text.count(needle)==1
text=text.replace(needle,addition,1)
p.write_text(text,encoding='utf-8',newline='\n')
print(str(p),flush=True)