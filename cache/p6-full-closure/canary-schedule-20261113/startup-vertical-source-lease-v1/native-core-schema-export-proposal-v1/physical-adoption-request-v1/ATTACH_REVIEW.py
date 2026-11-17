from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1');O=E/'physical-adoption-request-v1';review=E/'retained-startup-join-v1/author-v1/freeze-v3/independent-current-join3-review-v1/RESULT.json'
def sha(raw):return hashlib.sha256(raw).hexdigest()
raw=review.read_bytes();assert sha(raw)=='a88094a80e05f992140414f2671b65b8bd5bc934602ad20039033be3ae015b9c'
(O/'CURRENT_JOIN3_REVIEW.json').write_bytes(raw)
data=json.loads(raw.decode('utf-8'));print(json.dumps(data,indent=2)[:11000])
classification=json.loads((O/'PATH_CLASSIFICATION.json').read_text(encoding='utf-8'));row=classification['paths22']['AGENTS.md']
out={'at':datetime.now(timezone.utc).isoformat(),'status':'EXACT_CURRENT_JOIN3_REVIEW_ATTACHED_READONLY','review':{'path':str(review),'sha256':sha(raw)},'review_local_copy':str(O/'CURRENT_JOIN3_REVIEW.json'),'scopeproof_sha256':'8b6d4638591f210d16d32541d78fc693204f912f4eb584df34e78ac9fa64d552','original_request_sha256':sha((O/'ADOPTION_REQUEST.json').read_bytes()),'current_AGENTS_only_drift':{'current_sha256':row['current']['sha256'],'description':'Current P5 adds Nov17 Core fixture/retained-absence lessons after Consumed callback completeness; incoming old20 adds bounded-schema-producer lesson at end. Owner must append only incoming original lesson, preserving current Nov17 paragraph. No joined AGENTS bytes authored here.'},'whole_scope':'Independent C0 sources only; physical adoption/gates/default native still OPEN'}
p=O/'REVIEW_ATTACHMENT.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
cp={'status':'READONLY_ADOPTION_PACKET_WITH_EXACT_REVIEW_FINAL','base_checkpoint':{'path':str(O/'CHECKPOINT.json'),'sha256':sha((O/'CHECKPOINT.json').read_bytes())},'review_attachment':{'path':str(p),'sha256':sha(p.read_bytes())},'request':{'path':str(O/'ADOPTION_REQUEST.json'),'sha256':sha((O/'ADOPTION_REQUEST.json').read_bytes())},'classification':{'path':str(O/'PATH_CLASSIFICATION.json'),'sha256':sha((O/'PATH_CLASSIFICATION.json').read_bytes())}}
final=O/'FINAL_CHECKPOINT.json';final.write_text(json.dumps(cp,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(final),'sha256':sha(final.read_bytes()),'attachment_sha256':sha(p.read_bytes())},indent=2))
