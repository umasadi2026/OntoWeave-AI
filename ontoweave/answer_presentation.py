"""Deterministic business presentation of verified A07 artifacts, without inference or I/O.

This layer formats existing facts. It never plans queries, calculates new totals,
decodes source codes, approves knowledge or replaces original source evidence.
"""
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath


def label(key):
    return str(key).replace('_', ' ').strip().capitalize()


def source_label(locator):
    name=PurePosixPath(locator.get('path','Unknown source').replace('\\','/')).name
    if locator.get('page') is not None:return f"{name}, page {locator['page']}"
    if locator.get('physical_row') is not None:return f"{name}, row {locator['physical_row']}"
    if locator.get('record_key') is not None:return f"{name}, {locator.get('table') or 'record'} {locator['record_key']}"
    return name+(', '+str(locator['table']) if locator.get('table') else '')


def format_value(value,kind='text',property_name=''):
    """Format only explicit types/unambiguous dates; never guess currency or locale."""
    if value is None:return 'Unknown'
    if isinstance(value,list):return '; '.join(format_value(v,kind,property_name) for v in value)
    if isinstance(value,dict):return '; '.join(label(k)+': '+format_value(v) for k,v in value.items())
    if kind=='decimal':
        try:
            number=Decimal(str(value))
            if number.is_finite():return format(number,',f')
        except (ValueError,InvalidOperation):pass
    if kind=='date' or 'date' in property_name.split('_'):
        try:
            parsed=date.fromisoformat(str(value))
            return f'{parsed.day} {parsed:%b %Y}'
        except ValueError:pass  # Locale-ambiguous original values remain verbatim.
    return str(value)


def refs(numbers):
    return ' '.join(f'[{n}]' for n in sorted(set(numbers)))


def explicit_amount_symbol(value,eids,citations):
    """Keep a symbol only when the same amount explicitly carries it in its evidence."""
    if value is None:return ''
    try:amount=Decimal(str(value))
    except InvalidOperation:return ''
    symbols=set()
    for eid in eids:
        text=citations[eid].get('observed_content',{}).get('text','')
        for match in re.finditer(r'([$€£¥])\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)(?![\d.,])',text):
            if Decimal(match[2].replace(',',''))==amount:symbols.add(match[1])
    return next(iter(symbols)) if len(symbols)==1 else ''


def excerpt(text,question,limit=420):
    """Choose a bounded, contiguous original line by lexical overlap; no paraphrase."""
    terms=set(re.findall(r'\w{4,}',question.casefold()))-{'what','does','which','with','that','this','from','have','show','about'}
    lines=[line.strip() for line in text.splitlines() if line.strip()]
    chosen=max(lines,key=lambda line:len(terms & set(re.findall(r'\w{4,}',line.casefold()))),default='')
    return chosen[:limit],len(chosen)>limit


def source_excerpts(text,question):
    """Cover separate requested terms with separate original lines, not joined prose."""
    first,truncated=excerpt(text,question)
    results=[(first,truncated)] if first else []
    remaining=set(re.findall(r'\w{4,}',question.casefold()))-set(re.findall(r'\w{4,}',first.casefold()))-{'what','does','which','with','that','this','from','have','show','about'}
    if remaining:
        lines=[line.strip() for line in text.splitlines() if line.strip() and line.strip()!=first]
        second=max(lines,key=lambda line:len(remaining & set(re.findall(r'\w{4,}',line.casefold()))),default='')
        if remaining & set(re.findall(r'\w{4,}',second.casefold())):results.append((second[:420],len(second)>420))
    return results


def present_answer(answer,catalog=None,retrieval=None):
    """Return a UI-independent view model; historical artifacts are never mutated.

    Counts come from verified calculations/connections, or the same question's
    persisted retrieval, never from the five-row answer preview. Every fact keeps
    its original evidence IDs as numbered human-readable source references.
    """
    catalog=catalog or {};concepts=catalog.get('concepts',{})
    name=lambda key:concepts.get(key,{}).get('name',label(key))
    view=dict(status=answer.get('status'),lead='',scope=[],metrics=[],record_groups=[],connections=[],excerpts=[],notes=[],sources=[],source_numbers={},kind='unavailable')
    if answer.get('status')=='Planning failed':
        view.update(kind='planning_error',lead='We could not create a valid retrieval plan. No source query was executed. The saved error is available in Execution details.')
        return view
    if answer.get('status')=='Needs clarification':
        view.update(kind='clarification',lead=answer.get('plan',{}).get('clarification') or 'More information is needed to answer this question from approved knowledge.')
        return view
    proof=answer.get('verification',{})
    citations=answer.get('citations',{})
    if answer.get('status') not in ('Answered','Partial answer') or not all(proof.get(k) is True for k in ('graph_version_pinned','source_fingerprints_valid','read_only')) or proof.get('citations_verified')!=len(citations):
        view.update(lead='This saved result does not contain the required verification. Inspect its execution details before using it.')
        return view
    if retrieval is not None and retrieval.get('version')!=answer.get('graph_version'):
        raise ValueError('Presentation retrieval belongs to a different graph version')
    records=answer.get('records',[]);plan=answer.get('plan',{})
    connections=answer.get('connections',[])
    if 'connections' not in answer and retrieval is not None and plan.get('traversals'):
        # Older verified answers predate connection summaries. Reuse the existing
        # bounded, pure path formatter on their already persisted actual edges.
        # No new query or semantic mapping is introduced.
        if retrieval.get('paths')!=answer.get('graph_paths'):raise ValueError('Saved graph paths disagree with retrieval')
        from types import SimpleNamespace
        from ontoweave.qa_models import QuestionPlan
        from ontoweave.qa_retrieval import connection_groups
        connections=connection_groups(SimpleNamespace(catalog=catalog),QuestionPlan.model_validate(plan),retrieval)
    focus=list(dict.fromkeys(d['concept'] for d in plan.get('display_properties',[])))
    if not focus:focus=list(dict.fromkeys(r['concept'] for r in records))
    document_coverage=answer.get('document_coverage')
    document_statements=answer.get('document_statements',[])
    if document_coverage is not None:
        # Original-page statements are the primary document answer. Sparse graph
        # projections and related source reports remain separate technical context.
        request=plan.get('request') or {}
        focus=list(dict.fromkeys(d['concept'] for d in request.get('fields',[]))) if request.get('task')=='hybrid' else []
    priority={e for r in records if r['concept'] in focus for e in r.get('evidence_ids',[])}
    primary=set()
    if document_statements:primary.update(s['evidence_id'] for s in document_statements[:4])
    elif answer.get('calculations'):primary.update(answer['calculations'][0].get('evidence_ids',[])[:3])
    elif plan.get('mode')=='document' and answer.get('document_matches'):primary.add(answer['document_matches'][0]['evidence_id'])
    elif len(focus)==1:primary.update(next((r.get('evidence_ids',[]) for r in records if r['concept']==focus[0]),[]))
    elif connections:
        primary.update(e for example in connections[0].get('examples',[])[:1] for e in example.get('evidence_ids',[]))
    order=sorted(citations,key=lambda eid:(0 if eid in primary else 1 if eid in priority else 2,citations[eid]['locator'].get('kind')!='pdf_page',source_label(citations[eid]['locator']),eid))
    for number,eid in enumerate(order,1):
        view['source_numbers'][eid]=number
        view['sources'].append(dict(number=number,evidence_id=eid,label=source_label(citations[eid]['locator']),path=citations[eid]['locator'].get('path',''),locator=citations[eid]['locator']))
    # Same basenames in different folders must remain distinguishable.
    names=defaultdict(set)
    for source in view['sources']:names[PurePosixPath(source['path']).name].add(source['path'])
    for source in view['sources']:
        if len(names[PurePosixPath(source['path']).name])>1:source['label']+=' ('+str(PurePosixPath(source['path']).parent)+')'
    def numbers(eids):return [view['source_numbers'][e] for e in eids if e in view['source_numbers']]
    def require_sources(eids):
        if not eids or any(e not in citations for e in eids):raise ValueError('Presented fact lacks verified source citations')
        return numbers(eids)
    scopes=[(plan.get('root_concept'),plan.get('filters',[]),plan.get('filter_groups',[]))]+[(s['concept'],s.get('filters',[]),s.get('filter_groups',[])) for s in plan.get('additional_scopes',[])]+[(s['to_concept'],s.get('filters',[]),s.get('filter_groups',[])) for s in plan.get('traversals',[])]
    if plan.get('document'):scopes.append((plan['document']['concept'],plan['document'].get('filters',[]),plan['document'].get('filter_groups',[])))
    operations={'eq':'','ne':'not ','contains':'contains ','starts_with':'starts with ','gte':'at least ','lte':'at most ','date_eq':'','date_gte':'on or after ','date_lte':'on or before ','is_missing':'unknown'}
    for concept,filters,groups in scopes:
        def predicate_label(predicate):
            prop=predicate['property'];kind=concepts.get(concept,{}).get('properties',{}).get(prop,{}).get('type','text')
            value='' if predicate['operator']=='is_missing' else format_value(predicate['value'],'date' if predicate['operator'].startswith('date_') else kind,prop)
            return ('Original wording' if prop=='@text' else label(prop))+': '+operations[predicate['operator']]+value
        for predicate in filters:view['scope'].append(name(concept)+' — '+predicate_label(predicate))
        for group in groups:view['scope'].append(name(concept)+' — ('+(' OR ' if group['junction']=='any' else ' AND ').join(predicate_label(p) for p in group['filters'])+')')
    view['scope']=list(dict.fromkeys(view['scope']))
    financial=False;unknown=False
    selected_concepts=set()
    for concept in focus:
        rows=[]
        for record in [r for r in records if r['concept']==concept]:
            source_refs=require_sources(record.get('evidence_ids',[]));facts=[]
            for key,value in record['values'].items():
                kind=concepts.get(concept,{}).get('properties',{}).get(key,{}).get('type','text')
                tokens=set(key.split('_'));money=kind=='decimal' and bool(tokens & {'amount','payment','charge','balance','responsibility','adjustment','cost','fee'})
                category='amount' if money else 'date' if kind=='date' or 'date' in tokens else 'outcome' if tokens & {'outcome','status','decision','disposition','result'} else 'detail'
                financial|=money;unknown|=value is None
                displayed=format_value(value,kind,key)
                if money and value is not None:displayed=explicit_amount_symbol(value,record['evidence_ids'],citations)+displayed
                facts.append(dict(label=label(key),value=displayed,category=category,source_refs=source_refs,property=key,missing=value is None))
            rows.append(dict(facts=facts,source_refs=source_refs))
        if rows:
            selected_concepts.add(concept)
            count=len(retrieval['selections'].get(concept,[])) if retrieval is not None else None
            if count is not None and count<len(rows):raise ValueError('Presentation record count contradicts persisted retrieval')
            view['record_groups'].append(dict(concept=concept,name=name(concept),rows=rows,count=count,preview=len(rows)))
    if document_coverage is not None:
        grouped=defaultdict(list)
        for statement in document_statements:
            source_refs=require_sources([statement['evidence_id']]);facts=[]
            for field,value in statement['values'].items():
                display=format_value(value)
                if field=='@text' and value:
                    quote,truncated=excerpt(value,answer.get('question',''));display=quote+(' …' if truncated else '')
                facts.append(dict(label='Original wording' if field=='@text' else label(field),value=display,category='detail',source_refs=source_refs,property=field,missing=value is None))
                unknown|=value is None
            grouped[statement['concept']].append(dict(facts=facts,source_refs=source_refs))
        for concept,rows in grouped.items():
            selected_concepts.add(concept)
            view['record_groups'].append(dict(concept=concept,name=name(concept)+' — original page statements',rows=rows,count=len(rows),preview=len(rows)))
        view['notes'].append(f"Reviewed {document_coverage['pages_scanned']} of {document_coverage['pages_expected']} authorized pages; {document_coverage['matched_pages']} pages matched the requested conditions.")
        if not document_coverage['complete']:view['notes'].append('Document coverage or requested field completeness is partial. Ranked retrieval and missing/ambiguous fields cannot establish an exhaustive answer.')
        for difference in answer.get('source_differences',[]):
            primary_ref=require_sources([difference['document_evidence_id']]);context_ref=require_sources(difference['context_evidence_ids'])
            context=citations[difference['context_evidence_ids'][0]]
            view['notes'].append('Separate source statements differ: the document reports “'+format_value(difference['document_value'])+'” '+refs(primary_ref)+'; '+source_label(context['locator'])+' reports “'+format_value(difference['context_value'])+'” '+refs(context_ref)+'. These are source-specific reports; neither replaces the other.')
    for calc in answer.get('calculations',[]):
        source_refs=numbers(calc.get('evidence_ids',[]))
        if calc.get('rows',0)>0:source_refs=require_sources(calc.get('evidence_ids',[]))
        operation={'sum':'Total','mean':'Average','count':'Count','count_distinct':'Distinct values','min':'Minimum','max':'Maximum'}[calc['operation']]
        field=label(calc['property']) if calc.get('property') else name(calc['concept'])+' records'
        text=('Number of '+field if calc['operation']=='count' else 'Distinct values of '+field if calc['operation']=='count_distinct' else field if calc['operation']=='sum' and field.lower().startswith('total ') else operation+' '+field.lower())
        group=(label(calc['group_by'])+': '+format_value(calc['group'])) if calc.get('group_by') else ''
        view['metrics'].append(dict(label=text,value=format_value(calc['value'],'decimal'),group=group,source_refs=source_refs,note=calc['qualification'],rows=calc['rows'],unknown_values=calc.get('unknown_values',0)))
        selected_concepts.add(calc['concept']);unknown|=bool(calc.get('unknown_values')) or calc['value'] is None
        financial|=bool(set((calc.get('property') or '').split('_')) & {'amount','payment','charge','balance','responsibility','adjustment','cost','fee'})
    for connection in connections:
        steps=connection['route'];route=[connection['from_name']]+[name(step['to_concept']) for step in steps]
        source_refs=numbers([eid for example in connection.get('examples',[]) for eid in example.get('evidence_ids',[])])
        if connection['matched_paths']>0 and not source_refs:raise ValueError('Connection lacks source evidence')
        selected_concepts.update([connection['from_concept'],connection['to_concept']]+[s['to_concept'] for s in steps])
        view['connections'].append(dict(title=connection['from_name']+' to '+connection['to_name'],route=' → '.join(route),paths=connection['matched_paths'],source_records=connection['distinct_source_records'],target_records=connection['distinct_target_records'],source_name=connection['from_name'],target_name=connection['to_name'],source_refs=source_refs))
    for match in answer.get('document_matches',[]):
        original=citations.get(match['evidence_id'],{}).get('observed_content',{}).get('text','')
        if match['text'] not in original:raise ValueError('Presented document wording is not original source evidence')
        source_refs=require_sources([match['evidence_id']])
        for quote,truncated in source_excerpts(match['text'],answer.get('question','')):
            item=dict(text=quote,truncated=truncated,source_refs=source_refs)
            if item not in view['excerpts']:view['excerpts'].append(item)
    pdf_groups=[group for group in view['record_groups'] if any(citations[e]['locator'].get('kind')=='pdf_page' for r in records if r['concept']==group['concept'] for e in r.get('evidence_ids',[]))]
    empty=retrieval is not None and not any(retrieval.get('selections',{}).values()) and not retrieval.get('documents')
    if document_coverage is not None and not view['metrics']:
        if document_statements:
            items=[]
            for statement in document_statements[:4]:
                items.append('; '.join(('Original wording' if field=='@text' else label(field))+': '+format_value(value)[:420] for field,value in statement['values'].items())+' '+refs(numbers([statement['evidence_id']])))
            view.update(kind='report',lead='The original document evidence reports: '+'; '.join(items))
        else:
            view.update(kind='empty',lead='No original document statements matched the requested conditions in the reviewed scope.' if document_coverage['complete'] else 'The saved document evidence cannot establish a complete answer for the requested conditions.')
    elif empty:
        view.update(kind='empty',lead='No matching records or document evidence were found in this saved scope.')
        view['notes'].append('No match does not establish absence from every source system, denial, or a zero amount.')
    elif view['metrics']:
        first=view['metrics'][0];view.update(kind='calculation',lead=first['label']+': '+first['value']+(' — '+first['group'] if first['group'] else '')+'. '+refs(first['source_refs'][:3]))
    elif plan.get('mode')=='document' and view['excerpts']:
        first=view['excerpts'][0];view.update(kind='document',lead='One retrieved source states: “'+first['text']+(' …' if first['truncated'] else '')+'” '+refs(first['source_refs']))
    elif pdf_groups and any(f['category'] in ('outcome','amount','date') and not f['missing'] for g in pdf_groups for row in g['rows'] for f in row['facts']):
        group=pdf_groups[0];outcomes=[fact for fact in group['rows'][0]['facts'] if fact['category']=='outcome']
        outcomes=[f for f in outcomes if not f['missing']]
        text='; '.join(f['label']+': '+f['value'] for f in outcomes) if outcomes else 'the cited details below'
        lead='The '+group['name']+' reports '+text if len(group['rows'])==1 else 'The retrieved '+group['name']+' records contain the cited reported details shown below'
        view.update(kind='report',lead=lead+'. '+refs(group['rows'][0]['source_refs']))
        view['record_groups'].sort(key=lambda g:g is not group)
    elif view['connections']:
        c=view['connections'][0];view.update(kind='connection',lead=c['source_name']+' records connect to '+c['target_name']+' records'+(' through '+', '.join(c['route'].split(' → ')[1:-1])+' records' if len(c['route'].split(' → '))>2 else ' through an approved association')+'. '+refs(c['source_refs'][:3]))
    elif view['record_groups']:
        group=view['record_groups'][0]
        text=f"{group['count']} matching {group['name']} records were retrieved" if group['count'] is not None else 'Retrieved '+group['name']+' record examples'
        view.update(kind='records',lead=text+'. '+refs(group['rows'][0]['source_refs']))
    elif view['excerpts']:
        view.update(kind='document',lead='Relevant original source wording was retrieved. The excerpt below is quoted directly, without an inferred explanation.')
    else:view.update(kind='empty',lead='No matching evidence was found in this saved result.')
    if financial:view['notes'].append('Amounts retain explicit source symbols where available; no currency is assumed or converted. Reported payments do not establish bank receipt or patient collection.')
    if unknown:view['notes'].append('Missing values are unknown in this saved result, not zero. They do not establish that the original source lacks the information. Calculations with missing amounts are incomplete.')
    if view['connections'] and view['kind']!='report':view['notes'].append('Associations apply to the approved snapshot. An association alone does not prove identity, adjudication or receipt; those facts need their own source evidence.')
    if view['metrics']:view['notes'].append('Each calculation retains its original source-record grain: linked rows do not make the same source record count twice.')
    for exception in answer.get('exceptions',[]):
        content=exception.get('content',{})
        if exception.get('status') in ('open','quarantined','pending') and selected_concepts & set(content.get('affected',[])):
            description=content.get('description','An unresolved issue affects the selected scope.')
            view['notes'].append(description if not re.search(r'\{|:[a-f0-9]{40}',description) else 'An unresolved issue affects this scope. See Scope and all limitations.')
    view['notes']=list(dict.fromkeys(view['notes']))
    return view
