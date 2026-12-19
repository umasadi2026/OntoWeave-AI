"""Deterministic, bounded structural tools. All semantics remain proposals."""
import csv
import json
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from itertools import combinations
from ontoweave.contracts import AttributeMetadata, RelationshipCandidate
from ontoweave.sources import Sources, bounded, fingerprint, stable_id

MAX_SCAN_ROWS = 5000
MAX_COLUMNS = 64


def numeric(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def profile(values):
    present = [v for v in values if v is not None and v != '']
    distinct = set(map(str, present))
    numbers = [numeric(v) for v in present]
    is_numeric = bool(present) and all(n is not None for n in numbers)
    return dict(rows=len(values), null_or_empty=len(values)-len(present), distinct=len(distinct),
        unique_non_null=len(distinct)==len(present), candidate_key=bool(present) and len(distinct)==len(values),
        inferred_type='decimal' if is_numeric else ('text' if present else 'unknown'),
        minimum=str(min(numbers)) if is_numeric else None, maximum=str(max(numbers)) if is_numeric else None,
        total=str(sum(numbers, Decimal(0))) if is_numeric else None,
        value_examples=list(dict.fromkeys(map(str, present)))[:4])


class StructuredTools:
    def __init__(self, sources, store):
        self.sources, self.store = sources, store
        self.datasets = {}

    def read_table(self, table):
        if self.sources.paths['S01'].stat().st_size>20_000_000:
            raise ValueError('SQLite exceeds bounded scan byte limit')
        schema = self.sources.schema(table)
        quoted = self.sources._table(table)
        if len(schema['columns']) > MAX_COLUMNS or schema['row_count'] > MAX_SCAN_ROWS:
            raise ValueError('Source scan exceeds configured coverage limit')
        primary = [c['name'] for c in sorted(schema['columns'], key=lambda c:c['pk']) if c['pk']]
        with self.sources.sqlite() as db:
            if primary:
                rows = [dict(r) for r in db.execute(f'SELECT * FROM {quoted} LIMIT ?', (MAX_SCAN_ROWS+1,))]
                keys = [{k:r[k] for k in primary} for r in rows]
            else:
                raw = [dict(r) for r in db.execute(f'SELECT rowid AS "__ow_rowid__", * FROM {quoted} LIMIT ?', (MAX_SCAN_ROWS+1,))]
                keys = [{'rowid':r.pop('__ow_rowid__')} for r in raw]
                rows = raw
        if len(rows)>MAX_SCAN_ROWS:
            raise ValueError('Source scan limit exceeded')
        return schema, rows, keys

    def scan(self, include_csv=True):
        for table in self.sources.tables():
            schema, rows, keys = self.read_table(table)
            path = self.sources.paths['S01']
            key = 'S01/' + table
            self._persist(key, 'S01', path, schema, rows, [dict(kind='sqlite_record', path=path.relative_to(self.sources.root).as_posix(),
                table=table, record_key=k) for k in keys], dict(kind='sqlite_schema', path=path.relative_to(self.sources.root).as_posix(),table=table))
        if include_csv:
            for path in sorted(self.sources.paths['S02'].iterdir()):
                path = self.sources.file('S02', path.name)
                if path.stat().st_size>5_000_000: raise ValueError('CSV exceeds bounded scan byte limit')
                rows, locators = [], []
                with path.open(encoding='utf-8-sig', newline='') as handle:
                    reader = csv.DictReader(handle)
                    fields = reader.fieldnames or []
                    if len(fields)>MAX_COLUMNS or len(set(fields))!=len(fields):
                        raise ValueError('Invalid or oversized CSV header')
                    while True:
                        line = reader.line_num + 1
                        row = next(reader, None)
                        if row is None: break
                        if None in row or len(rows)>=MAX_SCAN_ROWS:
                            raise ValueError('Malformed or oversized CSV')
                        rows.append(row)
                        locators.append(dict(kind='csv_row', path=path.relative_to(self.sources.root).as_posix(), physical_row=line))
                schema = {'columns':[dict(name=f,type=None,notnull=None,pk=0) for f in fields], 'foreign_keys':[], 'row_count':len(rows)}
                self._persist('S02/'+path.name, 'S02', path, schema, rows, locators,
                    dict(kind='csv_header', path=path.relative_to(self.sources.root).as_posix()))
        self.store.event('tool', name='scan_structured', datasets=len(self.datasets))
        return self.catalog()

    def _persist(self, key, source_id, path, schema, rows, locators, schema_locator):
        digest = fingerprint(path)
        asset = self.store.asset(key, source_id, path.relative_to(self.sources.root).as_posix(), digest,
            'sqlite_table' if source_id=='S01' else 'csv', len(rows))
        schema_tag = self.store.observe('schema:'+key, asset, schema_locator, schema, 'sqlite_pragma' if source_id=='S01' else 'csv_header')
        row_tags=[]
        for index,(row, locator) in enumerate(zip(rows,locators)):
            row_tags.append(self.store.observe('record:'+str(index), asset, locator, row, 'readonly_scan'))
        profiles={}
        for column in schema['columns']:
            field = column['name']
            stats = profile([r[field] for r in rows])
            profiles[field]=stats
            tag = self.store.observe('profile:'+field, asset, schema_locator,
                {'field':field, 'statistics':stats, 'scope':'complete bounded scan', 'row_count':len(rows)}, 'deterministic_profile')
            constraints=[]
            if column.get('pk'): constraints.append('declared_primary_key_position:'+str(column['pk']))
            if column.get('notnull'): constraints.append('declared_not_null')
            if self.store.agent_id=='A02':
                self.store.repo.put(AttributeMetadata(run_id=self.store.run_id,
                    attribute_id=stable_id('AttributeMetadata',asset.asset_id,field), asset_id=asset.asset_id,
                    original_field_name=field, declared_type=column.get('type'), inferred_type=stats['inferred_type'],
                    nullable=(not bool(column['notnull'])) if column.get('notnull') is not None else None,
                    declared_constraints=constraints, profile_statistics=stats,
                    evidence_ids=[self.store.evidence[tag].evidence_id, self.store.evidence[schema_tag].evidence_id]))
        self.datasets[key]=dict(asset=asset, schema=schema, rows=rows, profiles=profiles,
            schema_tag=schema_tag, row_tags=row_tags, schema_locator=schema_locator)

    def catalog(self):
        return bounded({key:dict(rows=len(d['rows']), schema_evidence=d['schema_tag'],
            columns={field:dict(type=p['inferred_type'], distinct=p['distinct'], missing=p['null_or_empty'],
                key=p['candidate_key'], examples=p['value_examples'][:2]) for field,p in d['profiles'].items()},
            declared_foreign_keys=d['schema']['foreign_keys']) for key,d in self.datasets.items()})

    def overlap(self, left: str, left_column: str, right: str, right_column: str,
                event_column=None, event_value=None):
        a,b=self.datasets[left],self.datasets[right]
        if left_column not in a['profiles'] or right_column not in b['profiles']:
            raise ValueError('Unknown column')
        left_rows=a['rows']
        if event_column is not None:
            if event_column not in a['profiles']: raise ValueError('Unknown event column')
            left_rows=[r for r in left_rows if str(r[event_column])==event_value]
            if not left_rows: raise ValueError('Unknown event value')
        x=[str(r[left_column]) for r in left_rows if r[left_column] not in (None,'')]
        y=[str(r[right_column]) for r in b['rows'] if r[right_column] not in (None,'')]
        shared=set(x)&set(y)
        result=dict(left=left, left_column=left_column, right=right, right_column=right_column,
            left_distinct=len(set(x)),right_distinct=len(set(y)),shared_distinct=len(shared),
            matched_left_rows=sum(v in set(y) for v in x),left_rows=len(x),right_rows=len(y),
            left_unique=len(x)==len(set(x)),right_unique=len(y)==len(set(y)),
            shared_examples=sorted(shared)[:4], meaning='Structural overlap only; not semantic identity')
        result['event_scope']={'column':event_column,'value':event_value} if event_column else None
        tag=self.store.observe('overlap:'+left_column+':'+right+':'+right_column,a['asset'],a['schema_locator'],result,'deterministic_exact_value_overlap')
        if shared:
            cardinality=('one' if result['left_unique'] else 'many')+'-to-'+('one' if result['right_unique'] else 'many')
            self.store.repo.put(RelationshipCandidate(run_id=self.store.run_id,
                relationship_id=stable_id('RelationshipCandidate',a['asset'].asset_id,left_column,b['asset'].asset_id,right_column,result['event_scope']),
                from_reference=a['asset'].asset_id,to_reference=b['asset'].asset_id,
                relationship_type='structural_value_overlap:'+left_column+'->'+right_column+(' scoped to '+str(result['event_scope']) if event_column else ''),
                cardinality=cardinality,discovery_method='deterministic_full_scan_overlap',
                evidence_ids=[self.store.evidence[tag].evidence_id,self.store.evidence[b['schema_tag']].evidence_id],
                confidence_rationale=f"Observed {len(shared)} shared distinct nonempty values; no business equivalence established"))
        return bounded(dict(result,evidence=tag))

    def composite_key(self, dataset, columns):
        d=self.datasets[dataset]
        if not 1<=len(columns)<=4 or len(set(columns))!=len(columns) or any(c not in d['profiles'] for c in columns):
            raise ValueError('Choose one to four distinct observed columns')
        values=[tuple(str(r[c]) for c in columns) for r in d['rows']]
        missing=sum(any(r[c] in (None,'') for c in columns) for r in d['rows'])
        result=dict(dataset=dataset,columns=columns,rows=len(values),distinct=len(set(values)),
                    missing_rows=missing,candidate_key=bool(values) and not missing and len(values)==len(set(values)))
        tag=self.store.observe('composite_key:'+','.join(columns),d['asset'],d['schema_locator'],result,'deterministic_tuple_uniqueness')
        return dict(result,evidence=tag)

    def candidate_overlaps(self):
        # No name-based joins. Compare observed domains, retaining only overlaps
        # with a unique side; low-cardinality code coincidences remain inspectable.
        columns=[(key,field) for key,d in self.datasets.items() for field in d['profiles']]
        if len(columns)>256: raise ValueError('Too many columns for bounded pair analysis')
        candidates=[]
        for (left,lc),(right,rc) in combinations(columns,2):
            if left==right: continue
            a,b=self.datasets[left],self.datasets[right]
            pa,pb=a['profiles'][lc],b['profiles'][rc]
            if not (pa['candidate_key'] or pb['candidate_key']): continue
            x={str(r[lc]) for r in a['rows'] if r[lc] not in (None,'')}
            y={str(r[rc]) for r in b['rows'] if r[rc] not in (None,'')}
            shared=len(x&y)
            if shared>=2: candidates.append((shared/max(1,min(len(x),len(y))),shared,left,lc,right,rc))
        selected=sorted(candidates,reverse=True)[:30]
        if len(candidates)>30:
            first=next(iter(self.datasets.values()))
            self.store.exception('Structural overlap candidates exceed 30-result cap; additional pairs need targeted investigation',
                [first['asset'].asset_id],[first['schema_tag']])
        return [self.overlap(*c[2:]) for c in selected]

    def sample(self, dataset: str, limit: int = 3):
        self.sources.limit(limit)
        d=self.datasets[dataset]
        return bounded([dict(evidence=t, locator=self.store.evidence[t].locator.model_dump(), values=r)
            for r,t in zip(d['rows'][:limit],d['row_tags'][:limit])])

    def operational(self, dataset: str, event_column: str, time_column: str, message_column: str):
        if not dataset.startswith('S01/'): raise ValueError('Operational evidence must come from registered SQLite')
        d=self.datasets[dataset]
        for field in (event_column,time_column,message_column):
            if field not in d['profiles']: raise ValueError('Unknown operational column')
        groups={}
        invalid_time=0
        parsed_times=[]
        for row,tag in zip(d['rows'],d['row_tags']):
            value=str(row[event_column])
            groups.setdefault(value,[]).append((row,tag))
            try: parsed_times.append(datetime.fromisoformat(str(row[time_column])).isoformat())
            except ValueError: invalid_time+=1
        result=[]
        for value, entries in sorted(groups.items()):
            result.append(dict(event_type=value,count=len(entries),examples=[dict(evidence=tag,
                locator=self.store.evidence[tag].locator.model_dump(),record=row) for row,tag in entries[:3]]))
        output=dict(dataset=dataset,event_column=event_column,time_column=time_column,message_column=message_column,
            groups=result,invalid_timestamp_count=invalid_time,timestamp_min=min(parsed_times) if parsed_times else None,
            timestamp_max=max(parsed_times) if parsed_times else None,
            interpretation='Event meaning requires inference; acknowledgement is not adjudication')
        output['reference_candidates']=self.event_reference_candidates(dataset,event_column,time_column,message_column)
        tag=self.store.observe('event_profile:'+dataset,d['asset'],d['schema_locator'],output,'deterministic_event_grouping')
        self.store.event('tool',name='operational_profile',dataset=dataset,evidence=tag)
        return bounded(dict(output,evidence=tag))

    def event_reference_candidates(self,dataset,event_column,time_column,message_column):
        """Observed event scope, measured domains; no business equivalence asserted."""
        d=self.datasets[dataset]
        results=[]
        for event_value in sorted({str(r[event_column]) for r in d['rows']}):
            rows=[r for r in d['rows'] if str(r[event_column])==event_value]
            for field in d['profiles']:
                if field in (event_column,time_column,message_column): continue
                values={str(r[field]) for r in rows if r[field] not in (None,'')}
                for target,other in self.datasets.items():
                    if target==dataset: continue
                    for column,p in other['profiles'].items():
                        if not p['candidate_key'] or p['distinct']<2: continue
                        target_values={str(r[column]) for r in other['rows'] if r[column] not in (None,'')}
                        if values & target_values:
                            if len(results)>=20: raise ValueError('Event reference candidate limit exceeded')
                            results.append(self.overlap(dataset,field,target,column,event_column,event_value))
        self.store.event('tool',name='event_reference_candidates',dataset=dataset,count=len(results))
        return results


def extract_pdfs(sources, store):
    import pymupdf
    pages=[]
    for path in sorted(sources.paths['S03'].iterdir()):
        path=sources.file('S03',path.name)
        if path.stat().st_size>10_000_000: raise ValueError('PDF exceeds file size limit')
        asset=store.asset('S03/'+path.name,'S03',path.relative_to(sources.root).as_posix(),fingerprint(path),'pdf')
        file_tag=store.observe('file:pdf',asset,dict(kind='file',path=asset.source_location),{'bytes':path.stat().st_size},'file_inventory')
        try:
            with pymupdf.open(path) as document:
                if document.page_count>50: raise ValueError('PDF exceeds page limit')
                for number,page in enumerate(document,1):
                    text=page.get_text('text',sort=True)
                    if len(text.encode())>16000: raise ValueError('PDF page exceeds text limit')
                    tag=store.observe('page:'+str(number),asset,dict(kind='pdf_page',path=asset.source_location,page=number),
                        {'text':text,'page_count':document.page_count},'pymupdf_text_sorted')
                    pages.append(dict(evidence=tag,asset='S03/'+path.name,page=number,text=text))
                    if not text.strip(): store.exception('Page has no extractable text; OCR is outside approved scope',[asset.asset_id],[tag])
        except Exception as exc:
            store.event('error',operation='extract_pdf',asset=asset.asset_id,error_type=type(exc).__name__)
            store.exception('PDF extraction incomplete: '+type(exc).__name__,[asset.asset_id],[file_tag])
    store.event('tool',name='extract_pdf_pages',pages=len(pages))
    return bounded(pages)
