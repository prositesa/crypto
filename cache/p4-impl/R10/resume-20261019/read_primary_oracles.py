"""Read retained evidence only; no imports of project code or test execution."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
RUN=HERE/'mutation-executions/run-0002'
data=json.loads((RUN/'results.json').read_bytes())
for row in data['results'][:29]:
    print('\n'+row['id']+' '+row['status'])
    if 'junit' not in row:
        print(row.get('proof')); continue
    baseline=data['baselines'][row['baseline']]
    print('baseline',baseline['status'],'tests',row['tests'],'proof',row['runtime_proof_valid'],
          'restored',row['byte_exact_restored'],'samecases',row['case_inventory_sha256']==baseline['case_inventory_sha256'])
    root=ET.parse(RUN/row['junit']).getroot()
    for case in root.iter('testcase'):
        failed=case.find('failure')
        if failed is not None:
            print('CASE',case.attrib['name'])
            lines=(failed.text or '').splitlines()
            for line in lines[:5]: print(line[:220])
    print('TARGETS',row['test_targets'])
print('\nCANONICAL',data['canonical_unchanged'],'PRIVATE',data['private_original_sha256_restored'],data['summary'])
