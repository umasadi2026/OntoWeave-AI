"""Independent read-only source oracles for the two explicitly requested replays."""
import csv,json,re,sqlite3
from collections import Counter,defaultdict
from pathlib import Path
import pymupdf

def independent_prefix_names(knowledge,plan):
 ontology=knowledge.ontology;concept=plan.root_concept;scope=plan.request.scopes[0];group=scope.filter_groups[0]
 assert group.junction=='any' and all(f.operator=='starts_with' for f in group.filters)
 field=group.filters[0].property;assert all(f.property==field for f in group.filters)
 attrs={a['property_name']:a for a in ontology['attributes'] if a['concept']==concept}
 target=attrs[field];asset=knowledge.nodes[ontology['provenance']['assets'][target['asset']]]['props']
 columns=plan.display_properties[0].properties
 assert all(attrs[key]['asset']==target['asset'] for key in columns)
 ident=lambda name:'"'+name.replace('"','""')+'"'
 table=asset['physical_name'].split('/',1)[-1]
 terms=[];params=[]
 for f in group.filters:
  assert f.value.isascii()  # Original-source replay uses the user's literal ASCII prefixes.
  terms.append('lower(substr('+ident(target['field'])+',1,length(?)))=lower(?)');params.extend([f.value,f.value])
 sql='SELECT '+','.join(ident(attrs[key]['field']) for key in columns)+' FROM '+ident(table)+' WHERE '+' OR '.join('('+t+')' for t in terms)
 with sqlite3.connect((knowledge.root/asset['path']).resolve().as_uri()+'?mode=ro',uri=True) as db:
  db.execute('PRAGMA query_only=ON');rows=db.execute(sql,params).fetchall()
 return Counter(tuple(row) for row in rows),dict(method='independent parameterized SQLite substr/lower query against original source; no graph results or production matcher used',path=asset['path'],table=table,columns=[attrs[key]['field'] for key in columns],prefixes=[f.value for f in group.filters])

def independent_document_reasons(knowledge,plan):
 request=plan.document;assert len(request.filters)==1 and request.filters[0].operator=='eq' and len(request.fields)==1
 condition=request.filters[0];field=request.fields[0]
 paths=sorted({json.loads(n['props']['locator_json'])['path'] for n in knowledge.nodes.values() if n['kind']=='Entity' and n['props']['concept_key']==request.concept and (not plan.source_ids or n['props']['source_id'] in plan.source_ids)})
 expected={};scanned=[]
 for path in paths:
  with pymupdf.open(knowledge.root/path) as pdf:
   for number,page in enumerate(pdf,1):
    text=page.get_text(sort=True);scanned.append((path,number))
    # Independent PDF extraction: literal source labels split directly, rather
    # than production labeled_spans or published graph attribute values.
    condition_values=[line.split(condition.property+':',1)[1].strip() for line in text.splitlines() if condition.property+':' in line]
    if not any(value.casefold()==condition.value.casefold() for value in condition_values):continue
    values=[line.split(field+':',1)[1].strip() for line in text.splitlines() if field+':' in line]
    assert len(values)==1
    expected[(path,number)]=values[0]
 return expected,scanned

def independent_related_differences(knowledge,plan,document_expected,saved_wrong_plan):
 doc_concept=plan.document.concept
 display=next(d for d in saved_wrong_plan['display_properties'] if d['concept']!=doc_concept)
 concept=display['concept'];field=display['properties'][0]
 attrs={a['property_name']:a for a in knowledge.ontology['attributes'] if a['concept']==concept}
 attr=attrs[field];asset=knowledge.nodes[knowledge.ontology['provenance']['assets'][attr['asset']]]['props']
 # The approved correspondence contract supplies the document/current-claim
 # identity; original CSV data supplies the separate source statement.
 reference=next(a for key,a in attrs.items() if 'claim' in key and 'reference' in key)
 by_claim=defaultdict(list)
 with (knowledge.root/asset['path']).open(encoding='utf-8-sig',newline='') as f:
  for row in csv.DictReader(f):by_claim[row[reference['field']]].append(row[attr['field']])
 document_claim={loc['path']:candidate['observed_claim_reference'] for candidate in knowledge.ontology['document_link_contract']['candidates'] for loc in candidate['page_locators']}
 differences=Counter()
 for (path,page),primary in document_expected.items():
  for context in by_claim[document_claim[path]]:
   if primary.strip().casefold()!=context.strip().casefold():differences[(path,page,primary,context)]+=1
 return differences
