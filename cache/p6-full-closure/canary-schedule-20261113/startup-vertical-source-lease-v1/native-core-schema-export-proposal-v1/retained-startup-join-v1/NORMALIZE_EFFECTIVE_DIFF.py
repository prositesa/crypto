from pathlib import Path
import difflib,hashlib,json
J=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1');O=J/'author-v1/effective-current'
old=(J/'metadata-before/effective/docs/spec/readme-answers.md').read_text(encoding='utf-8').splitlines();new=(O/'readme-answers.md').read_text(encoding='utf-8').splitlines()
# newline inflation is explicit formatting-only; retain exact raw snapshots too.
old=[x for x in old if x.strip()];new=[x for x in new if x.strip()]
diff='\n'.join(difflib.unified_diff(old,new,fromfile='preflight_nonempty',tofile='current_nonempty'))+'\n';(O/'normalized.diff').write_text(diff,encoding='utf-8')
print(diff)
pins=json.loads((O/'PINS.json').read_text(encoding='utf-8'));pins.update({'normalized_diff_sha256':hashlib.sha256(diff.encode()).hexdigest(),'disposition':'Nonempty lines differ only by explicit Nov17 P7/P8 continuation decisions, preserving5/6 ownership/gates/sign-in rule; no schema/Core/Meta/startup/authority requirement changes. Raw file also has newline inflation retained. Reuse six effective plans with currentreadme amendment pinned; .3 custody governed by Root, no native task here.'});(O/'QUALIFICATION.json').write_text(json.dumps(pins,indent=2)+'\n',encoding='utf-8')
