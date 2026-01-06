from api_classifier.classifier import classify_change
import json, pprint
c=json.load(open('api_changes.json'))
p = [x for x in c if x['id']=='CHG-003'][0]
pprint.pprint(p)
print('--- classification ---')
pprint.pprint(classify_change(p))
