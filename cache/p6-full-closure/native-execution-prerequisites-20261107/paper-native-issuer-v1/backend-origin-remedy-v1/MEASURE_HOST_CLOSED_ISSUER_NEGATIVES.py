import sys,json
sys.path.insert(0,r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer/src")
from trader.risk.native_paper import _issue_native_paper_backend,_make_native_paper_issuer,NativePaperBackend,InvalidCommit
from trader.store.repos.paper import PaperRepository,_NATIVE_PAPER_ISSUER
results=[]
for label,operation in (
 ("COUNTERFEIT_SOURCE",lambda:_issue_native_paper_backend(object())),
 ("UNISSUED_REAL_CLASS",lambda:_issue_native_paper_backend(object.__new__(PaperRepository))),
 ("DIRECT_CONSTRUCTOR_TICKET",lambda:NativePaperBackend(object.__new__(PaperRepository),issuer=_NATIVE_PAPER_ISSUER,ticket=object())),
 ("DUPLICATE_CAPSULE",_make_native_paper_issuer),
):
 try: operation()
 except InvalidCommit:results.append({"case":label,"refused":True})
 else:raise AssertionError(label)
print(json.dumps({"results":results,"Store_or_Writer_created":False,"native_acceptance":False,"SQL_or_network":False}))
