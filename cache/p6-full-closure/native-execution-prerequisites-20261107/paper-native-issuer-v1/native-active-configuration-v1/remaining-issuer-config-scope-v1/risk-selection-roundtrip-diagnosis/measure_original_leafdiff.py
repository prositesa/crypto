from pathlib import Path
import sys,json,hashlib,dataclasses
from decimal import Decimal
from enum import Enum
ROOT=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
sys.path.insert(0,str(ROOT/"src"))
OUT=Path(__file__).parent
try:
 from pydantic import BaseModel
 from trader.admin.ctl.virtual_account import _NativePaperConfiguration
 from trader.config.bootstrap import parse_bootstrap
 from trader_domain.risk_intent import RiskBook
 from trader_domain.paper_config import native_paper_risk_selection_record,native_paper_risk_selection_from_record,same_paper_risk_selection
 from trader_domain.canonical_json import canonical_bytes,loads_strict
 bootstrap=parse_bootstrap('[paths]\ndata_dir="/data/state"\nbackups_dir="/data/backups"\nlogs_dir="/data/logs"\nrun_dir="/data/run"\n[dashboard]\nport=8765\n[ipc]\nkind="unix_socket"\n[release]\ncurrent="0.0.0.dev0"\n')
 compiler=_NativePaperConfiguration(bootstrap,(),RiskBook.PAPER)
 original=compiler.risk_selection
 raw=canonical_bytes(native_paper_risk_selection_record(original))
 decoded=native_paper_risk_selection_from_record(loads_strict(raw))
 diffs=[]
 def walk(a,b,path):
  if type(a)is not type(b):diffs.append({"path":path,"difference":"TYPE","a":type(a).__name__,"b":type(b).__name__});return
  if isinstance(a,Decimal):
   if a.as_tuple()!=b.as_tuple():diffs.append({"path":path,"difference":"DECIMAL_REPRESENTATION","original":str(a),"decoded":str(b),"equal_value":a==b,"original_tuple":list(a.as_tuple()),"decoded_tuple":list(b.as_tuple())})
  elif isinstance(a,float):
   if a.hex()!=b.hex():diffs.append({"path":path,"difference":"FLOAT_HEX","original":a.hex(),"decoded":b.hex()})
  elif isinstance(a,BaseModel):
   for name in type(a).model_fields:walk(getattr(a,name),getattr(b,name),path+"."+name)
  elif dataclasses.is_dataclass(a):
   for f in dataclasses.fields(a):walk(getattr(a,f.name),getattr(b,f.name),path+"."+f.name)
  elif isinstance(a,tuple):
   if len(a)!=len(b):diffs.append({"path":path,"difference":"TUPLE_LENGTH"});return
   for i,(aa,bb)in enumerate(zip(a,b,strict=True)):walk(aa,bb,path+"["+str(i)+"]")
  elif a!=b:diffs.append({"path":path,"difference":"VALUE","original":str(a),"decoded":str(b)})
 walk(original,decoded,"risk_selection")
 result={"status":"HOST_ORIGINAL_PURE_COMPILER_CODEC_METADATA_ONLY_NOT_NATIVE_STORE_ACCEPTANCE","python":sys.version,"compiler_stage":compiler.stage,"compiler_no_bundle_account_genesis":compiler.bundle is None and compiler.account is None and compiler.genesis is None,"same_original_function":same_paper_risk_selection(decoded,original),"canonical_record_roundtrip_equal":canonical_bytes(native_paper_risk_selection_record(decoded))==raw,"diffs":diffs,"source_pins":{x:hashlib.sha256((ROOT/x).read_bytes()).hexdigest()for x in ["src/trader_domain/paper_config.py","src/trader/admin/ctl/virtual_account.py","src/trader/config/keys.py"]}}
except BaseException as error:
 result={"status":"HOST_BEFORE_TARGET_UNQUALIFIED","exception_class":type(error).__name__,"message":str(error),"native_acceptance":False}
(OUT/"HOST_ORIGINAL_LEAFDIFF.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,indent=2))
