import sys, json
from types import SimpleNamespace
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer/src")
from trader.risk.native_paper import NativePaperBackend, _issue_native_paper_backend
class CounterfeitBackendData:
    def __init__(self):
        self.owner=SimpleNamespace(clock=object(),closed=False,settings=object(),schema=object())
        self.financial=SimpleNamespace(owner=self.owner,policy=object())
        self.calls=[]
    def restore(self): self.calls.append("RESTORE"); raise AssertionError("NO_RESTORE_ALLOWED")
    def publish(self,work): self.calls.append("PUBLISH"); raise AssertionError("NO_PUBLISH_ALLOWED")
    def bind(self,owner,backend): self.calls.append("BIND")
    def verify(self): self.calls.append("VERIFY")
    def current(self,work): self.calls.append("CURRENT")
    def capture(self,work): self.calls.append("CAPTURE"); raise AssertionError("NO_CAPTURE_ALLOWED")
    def committed(self,work,receipt): self.calls.append("COMMITTED")
    def retire(self,work,receipt): self.calls.append("RETIRE")
    def returned(self,work,result): self.calls.append("RETURNED")
source=CounterfeitBackendData()
backend=_issue_native_paper_backend(source.restore,source.publish,source.bind,source.verify,source.current,source.capture,source.committed,source.retire,source.returned)
assert type(backend) is NativePaperBackend
backend.check_metadata()
assert source.calls == []
print(json.dumps({"observation":"COUNTERFEIT_METADATA_ACCEPTED","actual_backend_class":type(backend) is NativePaperBackend,"callbacks_invoked":source.calls,"native_store_created":False,"sql_or_network_or_effect":False,"native_acceptance":False,"owner_issued_source_registration":False}))
