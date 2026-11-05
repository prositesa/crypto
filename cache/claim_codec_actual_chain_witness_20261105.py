from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();text=' SUCCESSORCLAIM BEFOREcacheedit Rootp8 author e11_integrated_review SAMEPR85@8c6bb70d3732f03f01268e4e22d60119fc4fca6d closesClaude MAJORtestgap: existingchainrefusalcases alterhead/zero-prefix butneveractualstoredrow. LeaseONLYappendnewfocusedcases to WHOLEtests/unit/service/test_control_fallback_codec.py, productioncodec unchanged; originalmodule/functions/assertions/767PASS EACH retained owninputs, notrerunwithoutchangedconcern. Mutateactualserializedcanonicalrow bytes underunchangedgenuineencodedhead andassertclosedCONTROL_FALLBACK_CHAIN, preservingvalidcontrol/no admission/filesystem/nativeauthorityclaim. CACHEONLYproposal/originals/AST/pins/static/sourcecount<=400orHELD; no native/Docker/router/trackedbranch edits untilRootadoption. SameP5a370E16/E17/AM3/AM5/sourcepreflight beforecode, fullcurrentgate/independentbatchreview/source/finalsize/verifiedmerge/full5/6 remainOPEN.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 E17 control fallback codec ') or line.startswith('| P5 E17 control fallback codec |'):
  if line.startswith('|'):
   c=line.split('|');c[3]=c[3].rstrip()+text+' ';lines[i]='|'.join(c)
  else:lines[i]=line+text
  hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]+=' عُيّن استكمال اختبار تلف الصف الحقيقي في PR85؛ الشاهد السابق لا يختبر هذا التلف، والمصدر الإنتاجي محفوظ.'
assert hits==2;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim actual serialized chain witness gap in existing codec PR'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
