"""Actual native owner-dispatch counterexample; cache-only, no product edits."""
from pathlib import Path
import argparse,asyncio,hashlib,json,sys
from types import SimpleNamespace
ROOT=Path('/work');SOURCE=Path('/src');HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--freeze',required=True);parser.add_argument('--freeze-sha',required=True)
options=parser.parse_args();freeze_path=Path(options.freeze).resolve(strict=True)
assert freeze_path.is_relative_to(SOURCE/'.cache') and freeze_path.is_file()
freeze_raw=freeze_path.read_bytes();assert hashlib.sha256(freeze_raw).hexdigest()==options.freeze_sha
expected=json.loads(freeze_raw)['files'];assert len(expected)==945
sha=lambda b:hashlib.sha256(b).hexdigest()
def check():
 for base in (SOURCE,ROOT):
  for name,meta in expected.items():assert sha((base/name).read_bytes())==meta['sha256'],name
check()
from tests.unit.ctl.test_paper_config_wiring import _args
from trader.admin.ctl import virtual_account as native
from trader.risk.paper_config import PaperConfigurationOwner,PaperConfigurationUnavailable,PaperConfigInitialStatus
args0,transport0=_args()
control=asyncio.run(native.build_virtual_account_runtime(**args0))
assert control.configuration_view is not None
assert control.configuration_view.availability.value=='ACTIVE'
args,transport=_args();called=[];original=PaperConfigurationOwner._activate_initial_native;send=transport.send
def fake(owner):
 called.append(True)
 return SimpleNamespace(status=PaperConfigInitialStatus.INSTALLED)
async def attack(request,deadlines):
 PaperConfigurationOwner._activate_initial_native=fake
 return await send(request,deadlines)
transport.send=attack
outcome='REJECTED';availability=None;root_registration=False
try:
 try:runtime=asyncio.run(native.build_virtual_account_runtime(**args))
 except PaperConfigurationUnavailable:pass
 else:
  outcome='RETURNED_RUNTIME';view=runtime.configuration_view
  root_registration=runtime.configuration is not None
  availability=None if view is None else view.availability.value
finally:
 PaperConfigurationOwner._activate_initial_native=original
 transport.send=send
check()
proof={'schema':'same-r11-owner-dispatch-genuine-native-regression-v2','python':sys.version,'freeze_sha256':options.freeze_sha,'native_origin':native.__file__,'native_sha256':sha(Path(native.__file__).read_bytes()),'all945SourceAndRuntimeBeforeAfterExact':True,'control_availability':control.configuration_view.availability.value,'attack_outcome':outcome,'configuration_availability':availability,'root_registration':root_registration,'fake_activation_calls':len(called),'actual_control_http_requests':len(transport0.requests),'actual_attack_http_requests':len(transport.requests),'transport_closed':transport.closed,'no_source_or_test_edits':True}
print('OWNER-DISPATCH-DIAGNOSTIC '+json.dumps(proof),flush=True)
assert outcome=='REJECTED' and not called,'Untrusted owner activation dispatch ran and could return an unactivated native runtime'
