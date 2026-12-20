"""Streamlit workspaces over reusable, governed Python services."""
import json
from html import escape
from pathlib import Path
from uuid import uuid4
import pandas as pd
import streamlit as st
from ontoweave.ui_style import header,metrics,details_id,source_card,context_banner,graph_legend,icon
from ontoweave.ui_service import UIService,GROUPS,AGENTS,candidate_label
from ontoweave.ui_answers import render_business_answer
from ontoweave.ui_graph_styles import DOMAINS,SHAPE_LABELS,explorer_styles,explorer_layout
from ontoweave.ui_workflow import workflow_diagram

ROOT=Path(__file__).resolve().parents[1]
WORKSPACES=['Source Ecosystem','Agent Discovery Center','Ontology Studio','Knowledge Graph Explorer','Ask Enterprise AI']


AGENT_RESPONSIBILITIES={
    'A01':'Coordinates discovery branches and preserves the human-review checkpoint.',
    'A02':'Examines structured schemas, source profiles and evidence-backed relationship candidates.',
    'A03':'Examines original documents and retains document and page-level source evidence.',
    'A04':'Examines operational events and preserves their observed context and uncertainty.',
    'A05':'Converges discovery evidence into semantic proposals for human review.',
    'A06':'Publishes only approved knowledge through versioned, guarded graph operations.',
}
AGENT_SYMBOLS={'A01':'shield','A02':'database','A03':'document','A04':'operations','A05':'spark','A06':'graph'}


def service():return UIService(ROOT)
def go(page):st.session_state['_goto']=page;st.rerun()
def safe_error(exc):st.error(f'The operation could not complete ({type(exc).__name__}). Refresh the current version or inspect the recorded execution details. No automatic retry was made.')
def active_info(svc):
    try:
        result=svc.active();st.session_state['graph_connection']='Connected';return result
    except Exception:
        st.session_state['graph_connection']='Offline / unavailable';return None
def choose_run(svc,key='run_selection'):
    runs=svc.runs()
    if not runs:st.info('No persisted discovery workflow yet. Start one explicitly from Source Ecosystem.');return None
    ids=[r['thread_id'] for r in runs]
    if st.session_state.get('selected_thread') in ids and key not in st.session_state:st.session_state[key]=st.session_state['selected_thread']
    thread=st.selectbox('Discovery run',ids,format_func=lambda k:next(f"{r['created_at'][:16]} · {r['status']} · {r['thread_id']}" for r in runs if r['thread_id']==k),key=key)
    st.session_state['selected_thread']=thread
    return next(r for r in runs if r['thread_id']==thread)


def evidence_view(evidence,svc,key='evidence'):
    locator=evidence.get('locator',{})
    st.caption('Original source evidence · '+locator.get('path','Unknown source'))
    if locator.get('page'):st.caption(f"Page {locator['page']}")
    elif locator.get('physical_row'):st.caption(f"Physical row {locator['physical_row']}")
    elif locator.get('record_key'):st.caption(str(locator.get('table',''))+' · '+str(locator['record_key']))
    content=evidence.get('observed_content',{})
    if isinstance(content,dict) and 'text' in content:
        st.text_area('Verbatim source text',content['text'],height=230,disabled=True,key=key+'_text')
    elif isinstance(content,dict) and all(not isinstance(v,(dict,list)) for v in content.values()):
        st.dataframe([content],hide_index=True,width='stretch')
    else:
        with st.expander('Observed schema / profile / measurement'):st.json(content)
    with st.expander('Source locator and evidence identity'):st.json(dict(locator=locator,evidence_id=evidence.get('evidence_id'),fingerprint=evidence.get('fingerprint'),producer=evidence.get('agent_id')))
    if locator.get('kind')=='pdf_page' and st.checkbox('Show original PDF page',key=key+'_preview'):
        try:
            preview=svc.evidence_preview(locator);st.image(preview['image'],caption=f"Original source · page {locator['page']}",width='stretch')
        except Exception as exc:safe_error(exc)


def discovery_confirmation(svc):
    if not st.session_state.get('discovery_confirm'):return
    with st.container(border=True):
        st.subheader('Start a new discovery run')
        st.write('This starts the actual WF01 agents, creates a new source snapshot and pauses for human review. The current published graph stays available.')
        budget=svc.budget('stage3_usage.sqlite3')
        st.caption(f"Recorded discovery charge ceiling: ${budget['ceiling']}. New execution allowance: at most $0.20, within the backend $0.50 cumulative guard. Unknown requests still block execution.")
        with st.form('discovery_authorization'):
            consent=st.checkbox('I authorize one new on-demand discovery execution and its bounded API budget.')
            send=st.form_submit_button('Confirm & Run Discovery',type='primary')
        if send:
            if not consent:st.warning('Confirm the execution budget before starting.');return
            try:
                with st.status('Running the actual discovery workflow; this is synchronous, not a replay.',expanded=True) as status:
                    result=svc.start_discovery(True,uuid4().hex);status.update(label='Execution reached its persisted checkpoint',state='complete')
                st.session_state['selected_thread']=result['thread_id'];st.session_state['discovery_confirm']=False;go('Agent Discovery Center')
            except Exception as exc:safe_error(exc)


def sources_page():
    svc=service();header('Source Ecosystem','Inspect registered systems and evidence before discovery.','Original sources are read-only')
    if st.button('Run Discovery',type='primary',icon=':material/play_arrow:'):st.session_state['discovery_confirm']=True
    discovery_confirmation(svc)
    data=svc.source_overview();runs=svc.runs()
    if runs:
        st.caption('Latest persisted snapshot · '+runs[0]['snapshot_id'].split(':')[-1][:18]+' · '+runs[0]['status'])
        with st.expander('Snapshot identity'):st.code(runs[0]['snapshot_id'],language=None)
    metrics([('Registered systems',len(data['registered'])),('Physical source files',len(data['files'])),('Structured records',data['structured_rows']),('EOB documents',data['documents'])])
    st.write('')
    names={'S01':('Clinical System','SQLite database · operational evidence included'),'S02':('Revenue Cycle','Read-only CSV files'),'S03':('Payer Correspondence','Original PDF documents')}
    for col,sid in zip(st.columns(3),names):
        assets=[a for a in data['assets'] if a['source']==sid];title,description=names[sid]
        with col:
            state='Registered' if sid in data['registered'] else 'Not registered'
            units=f"{len(assets)} tables" if sid=='S01' else f"{len(assets)} files"
            count=sum(a['rows'] or 0 for a in assets)
            summary=f'{count:,} structured rows' if sid!='S03' else 'Page-level source evidence'
            source_card(sid,state,title,description,units,summary)
    st.image(str(ROOT/'assets/ecosystem.svg'),width='stretch')
    st.caption('Illustrated evidence journey. The inventory and metrics above come from registered source data.')
    st.write('')
    left,right=st.columns([2.7,1.1])
    with left:
        with st.container(border=True):
            sid=st.segmented_control('Source system',list(names),format_func=lambda k:names[k][0],default='S01',key='source_system')
            sid=sid or 'S01';assets=[a for a in data['assets'] if a['source']==sid]
            st.subheader(names[sid][0]+' — source inventory')
            st.dataframe(assets,hide_index=True,width='stretch')
            name=st.selectbox('Inspect source asset',[a['name'] for a in assets],key='asset_'+sid)
            preview=svc.preview(sid,name)
            if sid=='S01':
                st.caption('Observed schema');st.dataframe(preview['schema']['columns'],hide_index=True,width='stretch')
                st.caption('Read-only sample · at most 10 source rows');st.dataframe(preview['sample'],hide_index=True,width='stretch')
            elif sid=='S02':st.caption('Read-only sample with original physical-row locators');st.dataframe([dict(row=x['physical_row'],**x['values']) for x in preview['rows']],hide_index=True,width='stretch')
            else:
                page=st.number_input('Document page',min_value=1,max_value=preview['pages'],value=1,key='pdf_page_'+name)
                if page!=1:preview=svc.preview(sid,name,int(page))
                st.image(preview['image'],caption=f'{name} · original page {page}',width='stretch')
                with st.expander('Extracted original page text'):st.text(preview['text'])
    with right:
        with st.container(border=True):
            st.subheader('Evidence types')
            st.write('Structured source records');st.divider();st.write('Operational audit events');st.divider();st.write('Document and page evidence')
            st.info('Source values are preserved. Observations are distinct from proposed and approved knowledge.')
            file=next(f for f in data['files'] if f['source_id']==sid and (sid=='S01' or Path(f['path']).name==name))
            with st.expander('Source fingerprint and path'):st.json(file)
            if runs:
                profiled=[r for r in svc.records(runs[0]['run_id'],'A02') if r['kind']=='AttributeMetadata']
                st.caption(f"{len(profiled)} profiling metadata records in the latest persisted run; shared source metadata is labelled separately in Discovery Center.")


def agents_page():
    svc=service();header('Agent Discovery Center','Inspect genuine discovery activity and its persisted human-review checkpoint.','WF01 · on demand')
    run=choose_run(svc,'agents_run')
    if not run:return
    context_banner('Saved discovery run', 'Inspect recorded events and the saved checkpoint. Viewing this workspace does not start or replay agents.', 'operations', 'indigo')
    events=svc.events(run['run_id']);proposal=None
    try:proposal=svc.proposal(run['thread_id'])
    except ValueError:pass
    registry=svc.registry();approved=sum(r['status']=='approved' for rows in registry.values() for r in rows)
    metrics([('Agents with stored events',len({r['agent_id'] for r in events})),('Proposed concepts',len(proposal['plan']['concepts']) if proposal else '—'),('Approved registry versions',approved),('Saved workflow status',run['status'])])
    with st.container(border=True):
        st.subheader('Discovery workflow')
        st.markdown(workflow_diagram(run,events,svc.question_history()),unsafe_allow_html=True)
        st.caption('A02, A03 and A04 fan out in parallel and converge at A05. Human approval and A06 publication remain separately gated. Historical event labels are not a live execution indicator.')
        if run['status']=='Review Required':
            st.warning('Discovery is paused for human review. The previous graph remains active.')
            if st.button('Open human review',type='primary'):st.session_state['studio_mode']='Human review';go('Ontology Studio')
    left,right=st.columns([2.7,1.2])
    with left:
        with st.container(border=True):
            agent=st.selectbox('Inspect agent',list(AGENTS),format_func=lambda a:a+' · '+AGENTS[a])
            context_banner(agent+' / '+AGENTS[agent], AGENT_RESPONSIBILITIES.get(agent,'Inspect the recorded evidence and activity for this agent.'), AGENT_SYMBOLS.get(agent,'spark'), 'indigo')
            rows=svc.records(run['run_id'],agent)
            tabs=st.tabs(['Findings','Evidence','Exceptions','Activity','Metadata'])
            with tabs[0]:
                findings=[r for r in rows if r['kind'] in ('SemanticCandidate','RelationshipCandidate')]
                if findings:
                    st.dataframe([dict(Interpretation=r['record'].get('proposed_business_name',r['record'].get('relationship_type','Candidate')),Cardinality=r['record'].get('cardinality','—'),Lifecycle=(r['disposition'] or {}).get('state','Proposed'),Scope='Shared inspection' if r['shared'] else 'Selected run') for r in findings[:100]],hide_index=True,width='stretch')
                    key=st.selectbox('Finding details',[r['record_id'] for r in findings],format_func=lambda k:next(r['record'].get('proposed_business_name',r['record'].get('relationship_type',k)) for r in findings if r['record_id']==k))
                    chosen=next(r for r in findings if r['record_id']==key)
                    st.caption('Inferred candidate · approval is a separate governed action')
                    st.write(chosen['record'].get('confidence_rationale','Uncertainty is retained in the original candidate.'))
                    with st.expander('Candidate interpretation and lifecycle'):st.json(chosen)
                else:st.info('No candidate records produced by this agent in the selected run. Inspect its activity or metadata.')
            with tabs[1]:
                evidence=[r['record'] for r in rows if r['kind']=='EvidenceRecord']
                types=sorted({e['evidence_type'] for e in evidence})
                if types:
                    kind=st.selectbox('Evidence type',types);pool=[e for e in evidence if e['evidence_type']==kind]
                    index=st.selectbox('Evidence record',range(len(pool)),format_func=lambda i:json.dumps(pool[i]['locator'],ensure_ascii=False),key='agent_evidence')
                    evidence_view(pool[index],svc,'agent_'+agent+'_'+str(index))
                else:st.info('No direct evidence records for this agent; shared upstream evidence remains available through candidate details.')
            with tabs[2]:
                issues=[r for r in rows if r['kind']=='KnowledgeException']
                for issue in issues[:25]:
                    state=(issue['disposition'] or {}).get('state',issue['record'].get('resolution_status','Unknown'))
                    with st.expander(state+' · '+issue['record'].get('description','Exception')[:100]):st.json(issue)
                for q in svc.quarantined(run['run_id'],agent):
                    with st.expander('Quarantined · '+q['reason'][:90]):st.write(q['reason']);st.json(json.loads(q['payload']))
                if not issues:st.caption('No direct exception records; quarantined item history is shown when present.')
            with tabs[3]:
                available=svc.events(run['run_id'],agent)
                st.dataframe([dict(Time=e['timestamp'],Elapsed_seconds=round(e['elapsed_seconds'],3),Activity=e['event_type'],Details=e['payload']) for e in available],hide_index=True,width='stretch')
            with tabs[4]:
                metadata=[r for r in rows if r['kind'] in ('SourceAsset','AttributeMetadata')]
                st.dataframe([dict(Type=r['kind'],Name=r['record'].get('original_field_name',r['record'].get('physical_name')),Observed_type=r['record'].get('inferred_type'),Provenance='Shared source inspection' if r['shared'] else 'Selected run') for r in metadata],hide_index=True,width='stretch')
    with right:
        with st.container(border=True):
            st.subheader('Run & governance')
            st.caption('Current saved checkpoint');st.write(run['status']);st.caption('Run created '+run['created_at']);details_id('Snapshot and execution IDs',run)
            if proposal:st.write(f"Proposal Version {proposal['version']}");st.caption('Candidate knowledge is not approved by matching values alone.')
            cost=svc.budget('stage3_usage.sqlite3');st.metric('Discovery ledger ceiling','$'+format(float(cost['ceiling']),'.4f'));st.caption(f"{cost['requests']} actual request attempts; {cost['uncertain']} unreconciled. This is the cumulative ledger, not a fabricated per-run spend.")
            st.divider();st.subheader('A07 · separate WF02');st.caption(f"{len(svc.question_history())} persisted question executions available.")
            if st.button('Inspect question history'):go('Ask Enterprise AI')
    if st.button('Reload persisted activity'):st.rerun()
    if run['status'] in ('Failed','Running'):
        with st.expander('Resume a persisted workflow checkpoint'):
            st.write('Only unfinished checkpoint work is resumed. A missing human decision or an uncertain API charge remains blocked by the existing backend.')
            consent=st.checkbox('I authorize resuming this saved discovery checkpoint within at most $0.20 additional API budget.')
            if st.button('Resume saved checkpoint',disabled=not consent):
                try:
                    with st.spinner('Resuming the persisted workflow…'):svc.resume_discovery(run['thread_id'],True,uuid4().hex)
                    st.rerun()
                except Exception as exc:safe_error(exc)


def semantic_model(active):
    o=active['ontology'];refs=o['registry_bindings'];concepts={c['key']:dict(c,id=refs[c['key']]['stable_id']) for c in o['concepts']}
    relations=[]
    for r in o['relationships']:
        if r['key'] in refs:relations.append(dict(r,id=refs[r['key']]['stable_id']))
        else:
            contract=o.get('document_link_contract',{});candidates=contract.get('candidates',[])
            ids={v['id']:k for k,v in concepts.items()}
            endpoints={(i['document_concept_id'],i['claim_concept_id']) for i in candidates}
            if len(endpoints)==1:
                start,end=next(iter(endpoints))
                if start in ids and end in ids:relations.append(dict(r,id=r['key'],from_concept=ids[start],to_concept=ids[end],cardinality=contract['cardinality'],sidecar=True))
    return concepts,relations


def review_page(svc,run):
    packet=svc.proposal(run['thread_id']);plan=packet['plan']
    decisions=svc.decisions(run['thread_id'])
    if run['status']!='Review Required':
        st.info('This run is not awaiting a new human decision. Its current proposal and immutable decisions are available for inspection.')
        st.dataframe(decisions,hide_index=True,width='stretch')
        with st.expander('Current proposal scope'):st.write({g:len(plan[g]) for g in GROUPS});st.write(plan['limitations'])
        if any(d['version']==packet['version'] and d['action']=='approve' for d in decisions):
            with st.container(border=True):
                st.subheader('Separate graph publication')
                st.caption('Approval never publishes automatically. Existing version/snapshot guards and cached-vector checks remain in force.')
                if st.button('Check publication readiness',key='check_publication'):
                    try:st.session_state['publish_readiness']=svc.publication_readiness(run['thread_id'])
                    except Exception as exc:safe_error(exc)
                ready=st.session_state.get('publish_readiness')
                if ready:
                    st.info(ready['reason'])
                    confirm=st.checkbox('I authorize publication of this exact approved scope using cached embeddings only.',key='publication_consent')
                    if st.button('Publish Knowledge Graph',type='primary',disabled=not ready.get('ready') or not confirm):
                        try:
                            with st.spinner('Staging, validating and safely activating the approved graph…'):svc.publish(run['thread_id'],ready,True,uuid4().hex)
                            st.success('The guarded publisher completed. Refresh the active graph to inspect it.')
                        except Exception as exc:safe_error(exc)
        return
    st.warning(f"Discovery paused · review required for Version {packet['version']}. Publication is blocked; the previous published graph stays available.")
    state_key=run['thread_id']+'_v'+str(packet['version'])
    confirmation=st.session_state.get('review_confirmation')
    if confirmation and confirmation['thread']==run['thread_id']:
        if (confirmation['version'],confirmation['content_hash'])!=(packet['version'],packet['content_hash']):
            st.error('This confirmation is stale. Reload and review the current version.');st.session_state.pop('review_confirmation',None);return
        included=sum(len(confirmation['plan'][g]) for g in GROUPS)
        metrics([('Included knowledge',included),('Deferred items',len(confirmation['deferred'])),('Proposal version',packet['version'])])
        st.subheader('Confirm the exact reviewed scope')
        st.write('The next action approves this complete displayed version, not a hidden subset or a different proposal.')
        st.dataframe([dict(Category=g,Candidate=candidate_label(i)) for g in GROUPS for i in confirmation['plan'][g]],hide_index=True,width='stretch',height=280)
        with st.expander('Consequential limitations and conflicts',expanded=True):
            for text in plan['limitations']:st.write('• '+text)
            for e in plan['exceptions']:st.warning(e['description'])
            if confirmation['deferred']:st.write('Deferred items and dependency reasons');st.write(confirmation['deferred'])
        reviewer=st.text_input('Reviewer identity',key='final_reviewer',value=st.session_state.get('reviewer_identity',''))
        checked=st.checkbox('I reviewed the included knowledge, source evidence, limitations and identity / financial safeguards.',key='approve_confirmation_'+state_key)
        cols=st.columns([1,1,2])
        if cols[0].button('Approve Knowledge',type='primary',disabled=not checked or not reviewer.strip()):
            try:
                svc.decide(run['thread_id'],packet['version'],packet['content_hash'],reviewer,'approve',True)
                st.session_state.pop('review_confirmation',None);st.session_state['review_notice']='Knowledge approved by the human reviewer. Graph publication remains a separate authorization.';st.rerun()
            except Exception as exc:safe_error(exc)
        if cols[1].button('Back to selection'):st.session_state.pop('review_confirmation',None);st.rerun()
        details_id('Exact proposal / snapshot references',dict(version=packet['version'],hash=packet['content_hash'],snapshot=run['snapshot_id']))
        return
    flat=[dict(Category=g,ID=i['key'],Candidate=candidate_label(i),Evidence=len(i['citations']),Include=True) for g in GROUPS for i in plan[g]]
    proof_state={r['record_id']:(r['disposition'] or {}).get('state') for r in svc.records(run['run_id'])}
    blocked={i['key'] for g in GROUPS for i in plan[g] if proof_state.get(packet['manifest']['candidates'].get(i.get('discovery_candidate'))) in ('quarantined','rejected','superseded')}
    selection=st.session_state.setdefault('selection_'+state_key,{r['ID']:True for r in flat})
    for k in blocked:selection[k]=False
    edits=st.session_state.setdefault('corrections_'+state_key,{})
    chosen_keys={k for k,v in selection.items() if v}
    metrics([('Proposed knowledge',len(flat)),('Included',len(chosen_keys)),('Deferred',len(flat)-len(chosen_keys)),('Open proposal exceptions',len(plan['exceptions']))])
    left,right=st.columns([2.2,1.4])
    with left:
        with st.container(border=True):
            st.subheader('Review candidates')
            group=st.selectbox('Candidate category',['All']+list(GROUPS),format_func=lambda k:k.replace('_',' ').title())
            visible=[dict(r,Include=selection[r['ID']]) for r in flat if (group=='All' or r['Category']==group) and r['ID'] not in blocked]
            if visible:
                data=st.data_editor(pd.DataFrame(visible),disabled=['Category','ID','Candidate','Evidence'],hide_index=True,width='stretch',height=365,key='review_editor_'+state_key+'_'+group,column_config={'Include':st.column_config.CheckboxColumn('Include')})
                for row in data.to_dict('records'):selection[row['ID']]=bool(row['Include'])
            else:st.info('No eligible selectable candidates in this category.')
            if blocked:
                with st.expander('Ineligible proof references — deferred, not selectable'):st.write(sorted(blocked))
            st.caption('Uncheck to defer. Dependent mappings, relationships and rules are explicitly listed before final approval. Quarantined history is never selectable as approved knowledge.')
            reviewer=st.text_input('Reviewer identity',key='reviewer_identity',placeholder='Your name')
            if st.button('Review & Continue →',type='primary'):
                try:
                    updated=svc.review_continue(run['thread_id'],packet['version'],packet['content_hash'],{k for k,v in selection.items() if v},edits,reviewer)
                    st.session_state['review_confirmation']=dict(updated,thread=run['thread_id']);st.rerun()
                except Exception as exc:safe_error(exc);st.info('Supported corrections keep source citations intact. Evidence-scope blockers need the existing governed remediation path before approval.')
            reject=st.checkbox('I intend to reject this entire proposal version.',key='reject_confirm_'+state_key)
            if st.button('Reject version',disabled=not reject or not reviewer.strip()):
                try:svc.decide(run['thread_id'],packet['version'],packet['content_hash'],reviewer,'reject',True);st.rerun()
                except Exception as exc:safe_error(exc)
    with right:
        with st.container(border=True):
            items={i['key']:i for g in GROUPS for i in plan[g]}
            key=st.selectbox('Inspect candidate',[r['ID'] for r in (visible or flat)],format_func=lambda k:candidate_label(items[k]))
            item=items[key];st.subheader(candidate_label(item));st.caption('Proposed knowledge · review, not automatic trust')
            st.write(item.get('definition') or item.get('description') or item.get('statement') or item.get('uncertainty'))
            if item.get('cardinality'):st.write('Proposed cardinality: '+item['cardinality'])
            for n,cite in enumerate(item['citations']):
                eid=packet['manifest']['evidence'].get(cite['evidence']);record=svc.record(eid,run['run_id']) if eid else None
                with st.expander('Supporting source '+str(n+1)):
                    if record:evidence_view(record,svc,'review_'+key+'_'+str(n))
                    else:st.warning('Source reference cannot be resolved; approval validation will block it.')
            with st.expander('Supported wording correction'):
                fields=[k for k in ('name','definition','description','statement','scope','uncertainty','limitations','property_name') if k in item and isinstance(item[k],str)]
                if fields:
                    field=st.selectbox('Field',fields,key='edit_field_'+key)
                    text=st.text_area('Reviewed wording',value=edits.get(key,{}).get(field,item[field]),key='edit_text_'+key+'_'+field)
                    if st.button('Keep correction',key='keep_'+key):edits.setdefault(key,{})[field]=text;st.success('Correction retained for Review & Continue; source values and citations are unchanged.')
            with st.expander('Candidate technical details'):st.json(item)
    with st.expander('Unresolved exceptions — retained, not automatically approved as facts'):
        for e in plan['exceptions']:st.warning(e['description']);st.caption(e['recommended_action'])


def ontology_page():
    svc=service();active=active_info(svc);header('Ontology Studio','Inspect approved semantics, source mappings and governed human review.','Active publication' if active else 'Graph unavailable')
    if st.session_state.get('review_notice'):st.success(st.session_state.pop('review_notice'))
    run=choose_run(svc,'ontology_run')
    default='Human review' if run and run['status']=='Review Required' else 'Published ontology'
    if 'studio_mode' not in st.session_state:st.session_state['studio_mode']=default
    mode=st.segmented_control('Studio view',['Published ontology','Human review','Review history'],key='studio_mode')
    if mode=='Human review':
        if run:review_page(svc,run)
        return
    if mode=='Review history':
        if run:
            st.subheader('Immutable human decisions');st.dataframe(svc.decisions(run['thread_id']),hide_index=True,width='stretch')
            versions=svc._rows('SELECT version,created_at FROM workflow_proposals WHERE thread_id=? ORDER BY version DESC',(run['thread_id'],))
            v=st.selectbox('Inspect proposal version',[x['version'] for x in versions])
            packet=svc.proposal(run['thread_id'],v)
            st.write({g:len(packet['plan'][g]) for g in GROUPS})
            with st.expander('Reviewed version contents'):st.json(packet)
            st.caption('Historical proposals are not newly eligible review candidates. Viewing history never submits a decision.')
        return
    if not active:st.warning('No active graph can currently be verified. Pending proposals remain available through Human review.');return
    o=active['ontology'];concepts,relations=semantic_model(active)
    metrics([('Business concepts',len(concepts)),('Source mappings',len(o['attributes'])),('Approved relationships',len(relations)),('Business rules',len(o['rules']))])
    st.write('')
    left,center,right=st.columns([1.05,2.5,1.35])
    with left:
        with st.container(border=True):
            st.subheader('Concepts');search=st.text_input('Search concepts',placeholder='Find a concept…')
            options=[k for k,c in sorted(concepts.items(),key=lambda t:t[1]['name']) if search.casefold() in c['name'].casefold()]
            if not options:st.info('No matching concept.');return
            chosen=st.radio('Business concept',options,format_func=lambda k:concepts[k]['name'],label_visibility='collapsed')
    concept=concepts[chosen];related=[r for r in relations if chosen in (r['from_concept'],r['to_concept'])]
    with center:
        with st.container(border=True):
            st.markdown(icon('graph','indigo'),unsafe_allow_html=True)
            st.subheader(concept['name']);st.write(concept['definition'])
            tabs=st.tabs(['Mappings','Relationships','Rules','Evidence'])
            with tabs[0]:
                st.caption('Connected source fields for this concept. Reference fields do not establish interchangeable identities.')
                mappings=[]
                for a in o['attributes']:
                    if a['concept']!=chosen:continue
                    asset=svc.record(o['provenance']['assets'][a['asset']]) or {}
                    mappings.append(dict(Property=a['property_name'],Source=asset.get('physical_name',a['asset']),Field=a['field'] or 'Document content',Type=a['value_type'],Transformation=a['transform']))
                st.dataframe(mappings,hide_index=True,width='stretch')
            with tabs[1]:
                for r in related:
                    st.write(concepts[r['from_concept']]['name']+' → '+concepts[r['to_concept']]['name'])
                    st.caption(r['name'].replace('_',' ')+' · '+('separately approved document contract' if r.get('sidecar') else str(r['cardinality'])))
                    with st.expander('Details · '+r['name']):
                        st.json({k:v for k,v in r.items() if k not in ('citations',)})
            with tabs[2]:
                for rule in o['rules']:
                    if rule['relation'] is None or rule['relation'] in {r['key'] for r in related}:
                        st.write(rule['description']);st.caption('Approved through the bound registry version; original proposal uncertainty is retained in source details.')
            with tabs[3]:
                for index,cite in enumerate(concept['citations']):
                    eid=o['provenance']['evidence'][cite['evidence']];record=svc.record(eid)
                    with st.expander('Source evidence '+str(index+1)):
                        if record:evidence_view(record,svc,'concept_'+chosen+'_'+str(index))
            details_id('Concept / publication identity',dict(concept=concept['id'],version=active['version']))
    with right:
        with st.container(border=True):
            context_banner('Human governance','Knowledge approval and graph publication are separate decisions. Original evidence remains traceable.','shield','indigo')
            st.subheader('Governance');registry=svc.registry()
            st.write(str(sum(r['status']=='approved' for rows in registry.values() for r in rows))+' approved registry versions')
            st.caption('Approved by '+o['approval']['reviewer'])
            for name,rows in registry.items():st.caption(name.replace('_',' ').title()+': '+str(sum(r['status']=='approved' for r in rows)))
            conflicts=[text for text in o['limitations'] if 'account' in text.casefold() or 'identity' in text.casefold()]
            if conflicts:st.warning('Identity safeguards\n\n'+'\n\n'.join(conflicts))
            with st.expander('Conflicts, exceptions and limitations'):
                for issue in o['exceptions']:st.write(issue['status']+' · '+issue['content']['description'])
                st.write(o['limitations'])
            if o.get('document_link_contract'):
                with st.expander('Separately approved document linkage',expanded=True):
                    st.write(str(active['stats']['document_links'])+' actual active document associations')
                    st.caption('Human contract approval: '+o['document_link_approval']['reviewer'])
                    st.write('Cached embeddings; exact-manifest authorization is separate from base proposal approval.')
                    st.caption('This active sidecar is already approved and published. Freshly discovered document candidates are not automatically included.')
                    with st.expander('Contract, approval and exact scope'):st.json(o['document_link_contract']);st.json(o['document_link_approval'])
    sidecar=svc.document_contract()
    if sidecar:
        with st.expander('Document-link contract and separate publication authorization'):
            st.write('Only this separately reviewed contract is eligible. Source observations or new document candidates do not inherit its approval.')
            with st.expander('Actual contract, approval and saved dry run'):st.json(sidecar)
            if not sidecar.get('approval'):
                st.info('A sidecar draft needs an explicit governed contract approval through the supported operator path. This UI cannot silently approve it.')
            elif run:
                if st.button('Validate document-link manifest'):
                    try:st.session_state['document_readiness']=svc.document_readiness(run['thread_id'])
                    except Exception as exc:safe_error(exc)
                ready=st.session_state.get('document_readiness')
                if ready:
                    st.info(ready['reason']);st.write('Manifest scope: '+str(len(ready['manifest']['association_pairs']))+' exact association pairs; zero new source entities.')
                    name=st.text_input('Document publication reviewer')
                    consent=st.checkbox('I reviewed this exact manifest and authorize its cached-vector-only publication and activation.')
                    if st.button('Publish Approved Document Links',disabled=not ready['ready'] or not consent or not name.strip(),type='primary'):
                        try:svc.publish_document_links(run['thread_id'],ready,name,True,uuid4().hex);st.success('Guarded document publication completed.');st.rerun()
                        except Exception as exc:safe_error(exc)


def concept_domain(concept,ontology,svc):
    if 'operational' in concept['definition'].casefold() or 'audit' in concept['definition'].casefold():return 'Operational'
    sources=[]
    for a in concept['assets']:
        record=svc.record(ontology['provenance']['assets'][a]) or {};sources.append(record.get('source_id'))
    return 'Document' if 'S03' in sources else ('Revenue' if 'S02' in sources else 'Clinical')


def entity_name(row,concepts):
    p=row['props'];values=json.loads(p['values_json']);concept=p['concept_key']
    candidates=[k for k in values if any(tag in k for tag in ('identifier','number','_id','_key'))]
    candidates.sort(key=lambda k:(not k.startswith(concept.split('_')[0]),len(k)))
    value=next((str(values[k]) for k in candidates if values[k] is not None),row['id'].split(':')[-1][:8])
    return concepts[concept]['name']+' · '+value


def graph_page():
    svc=service();active=active_info(svc);header('Knowledge Graph Explorer','Explore approved concepts and bounded neighborhoods of actual source entities.','Read-only · active version')
    if not active:st.warning('Local Neo4j is unavailable. No draft or historical graph is substituted as active.');return
    o=active['ontology'];concepts,relations=semantic_model(active);metrics([('Active nodes',active['stats']['nodes']),('Active relationships',active['stats']['relationships']),('Document–claim links',active['stats']['document_links'])])
    st.caption('Counts are scoped to the active publication and exclude its shared control node. Historical versions remain preserved.')
    mode=st.segmented_control('Graph mode',['Concept graph','Entity instances'],default='Concept graph') or 'Concept graph'
    filt=st.columns([2.1,1.3,2])
    included=filt[0].multiselect('Concept filters',list(concepts),default=list(concepts),format_func=lambda k:concepts[k]['name'])
    source_ids=filt[1].multiselect('Source filters',['S01','S02','S03'],default=['S01','S02','S03'])
    roles=filt[2].multiselect('Relationship roles',[r['id'] for r in relations],default=[r['id'] for r in relations],format_func=lambda k:next(r['name'].replace('_',' ') for r in relations if r['id']==k))
    search=st.text_input('Search concepts or business identifiers',placeholder='Search this active graph…')
    domain={k:concept_domain(c,o,svc) for k,c in concepts.items()}
    allowed=[]
    for k in included:
        aids=[o['provenance']['assets'][a] for a in concepts[k]['assets']]
        sids={(svc.record(a) or {}).get('source_id') for a in aids}
        if sids & set(source_ids):allowed.append(k)
    config=json.dumps([active['version'],mode,included,source_ids,roles,search])
    if st.session_state.get('graph_config')!=config:
        st.session_state['graph_config']=config;st.session_state['graph_extra']=[];st.session_state['graph_event']=None;st.session_state['graph_reset']=st.session_state.get('graph_reset',0)+1
        if mode=='Entity instances':st.session_state['graph_rows']=svc.graph_entities(active['version'],allowed,source_ids,search,24)
    if mode=='Concept graph':
        visible={k for k in allowed if not search or search.casefold() in concepts[k]['name'].casefold()}|set(st.session_state.get('graph_extra',[]))
        rows=[dict(id=c['id'],props=dict(concept_key=k,definition=c['definition'])) for k,c in concepts.items() if k in visible]
        labels={row['id']:concepts[row['props']['concept_key']]['name'] for row in rows}
        links=[dict(id=r['id'],start=concepts[r['from_concept']]['id'],end=concepts[r['to_concept']]['id'],props=dict(semantic_id=r['id'])) for r in relations if r['id'] in roles and r['from_concept'] in visible and r['to_concept'] in visible]
    else:
        rows=st.session_state.get('graph_rows',[]);labels={row['id']:entity_name(row,concepts) for row in rows}
        links=svc.graph_links(active['version'],list(labels),roles)
    if len(links)>200:
        st.info('This graph view is limited to 200 relationships. Refine filters to inspect another neighborhood.')
        links=links[:200]
    if not rows:st.info('No nodes match this bounded graph view. Adjust the filters or identifier search.');return
    ids=list(labels)
    if st.session_state.get('graph_inspect') not in ids:st.session_state['graph_inspect']=ids[0]
    def expand(node):
        if mode=='Concept graph':
            key=next(k for k,c in concepts.items() if c['id']==node)
            neighbors={r['to_concept'] if r['from_concept']==key else r['from_concept'] for r in relations if r['id'] in roles and key in (r['from_concept'],r['to_concept'])}
            st.session_state['graph_extra']=sorted(set(st.session_state['graph_extra'])|(neighbors & set(allowed)))
        else:
            neighbors=svc.neighbors(active['version'],node,allowed,source_ids,roles)
            merged={r['id']:r for r in rows}
            for n in neighbors[:15]:
                if len(merged)<80:merged[n['id']]=n
            st.session_state['graph_rows']=list(merged.values())
        st.rerun()
    left,right=st.columns([2.6,1.2])
    with left:
        with st.container(border=True):
            actions=st.columns([2,1,1])
            actions[0].caption(f'{len(rows)} nodes · {len(links)} directed roles in this view')
            if actions[1].button('Expand selected'):expand(st.session_state['graph_inspect'])
            if actions[2].button('Reset view'):st.session_state.pop('graph_config',None);st.rerun()
            from st_link_analysis import st_link_analysis
            from st_link_analysis.component.events import Event
            elements=dict(nodes=[dict(data=dict(id=r['id'],label=domain[r['props']['concept_key']],name=labels[r['id']].replace(' \u00b7 ','\n'),concept=concepts[r['props']['concept_key']]['name']),selected=r['id']==st.session_state['graph_inspect']) for r in rows],edges=[dict(data=dict(id=e['id'],source=e['start'],target=e['end'],label='Approved role',role=next(r['name'].replace('_',' ') for r in relations if r['id']==e['props']['semantic_id']))) for e in links[:200]])
            graph_legend(DOMAINS,SHAPE_LABELS)
            node_styles,edge_styles=explorer_styles(mode)
            event=st_link_analysis(elements,layout=explorer_layout(mode),node_styles=node_styles,edge_styles=edge_styles,height=650,key='knowledge_graph_'+str(st.session_state.get('graph_reset',0)),events=[Event('inspect_node','tap','node')],node_actions=['expand'])
            if event and event!=st.session_state.get('graph_event'):
                st.session_state['graph_event']=event
                target=(event.get('data') or {}).get('target_id') or next(iter((event.get('data') or {}).get('node_ids',[])),None)
                if target in ids:
                    st.session_state['graph_inspect']=target
                    if event.get('action')=='expand':expand(target)
                    st.rerun()
            st.caption('Pan · scroll to zoom · drag a node · click to inspect · double-click to expand. The graph toolbar provides Fit, zoom and layout reset. Expansion is capped at 15 neighbors and 80 displayed entities.')
    with right:
        with st.container(border=True):
            selected=st.selectbox('Selected node',ids,format_func=lambda k:labels[k],key='graph_inspect')
            row=next(n for n in rows if n['id']==selected);key=row['props']['concept_key']
            context_banner(labels[selected], 'Approved concept' if mode=='Concept graph' else 'Original source-record entity', 'graph', 'indigo')
            if mode=='Entity instances':
                st.dataframe([json.loads(row['props']['values_json'])],hide_index=True,width='stretch');st.caption('Missing values remain unknown; source identities are not merged.')
                with st.expander('Original values and source provenance'):st.json(json.loads(row['props']['raw_values_json']));st.json(json.loads(row['props']['locator_json']));st.caption(row['props']['identity_status']+' · '+row['props']['financial_grain'])
            else:st.write(concepts[key]['definition'])
            st.subheader('Linked roles')
            st.caption('Within this bounded view. Expand to retrieve additional neighbors; an empty view is not proof of no links.')
            incident=[e for e in links if selected in (e['start'],e['end'])]
            for e in incident[:12]:st.caption(labels[e['start']]+' → '+labels[e['end']])
            st.subheader('Supporting source evidence')
            for i,e in enumerate(svc.node_evidence(active['version'],selected)):
                p=e['props'];record=dict(evidence_id=e['id'],locator=json.loads(p['locator_json']),observed_content=json.loads(p['content_json']),fingerprint=p['fingerprint'])
                with st.expander('Source '+str(i+1)+' · '+Path(record['locator']['path']).name):evidence_view(record,svc,'node_'+selected+'_'+str(i))
            details_id('Graph reference',dict(node=selected,version=active['version']))


def ask_page():
    svc=service();active=active_info(svc);header('Ask Enterprise AI','Answers grounded in approved knowledge and original sources.','Active approved knowledge' if active else 'Graph unavailable')
    context_banner('Questions with context','Inspect saved executions below, or submit a new question with explicit budget consent. Source citations do not by themselves establish that an answer is complete or relevant.','spark','indigo')
    st.markdown('<a class="ow-jump" href="#ow-question-entry">Ask a new question &darr;</a>',unsafe_allow_html=True)
    if '_choose_question' in st.session_state:st.session_state['chosen_question']=st.session_state.pop('_choose_question')
    history=svc.question_history();verified=[q for q in history if q['status']=='Completed']
    if verified:
        ids=[q['question_id'] for q in verified]
        if st.session_state.get('chosen_question') not in ids:st.session_state['chosen_question']=ids[0]
        qid=st.selectbox('Stored question history',ids,format_func=lambda k:next(q['question'][:125]+' · '+q['created_at'][:16] for q in verified if q['question_id']==k),key='chosen_question')
        answer=svc.question(qid)
        context_banner('Saved execution / '+answer.get('status','Status unavailable'),'This output was saved previously against its approved source snapshot. Viewing it makes no new question request. Inspect its evidence and limitations.','document','indigo')
        if active and answer['graph_version']!=active['version']:st.warning('This saved answer belongs to a historical publication; it is not a fresh answer against the current graph.')
        context=svc.question_presentation_context(qid)
        render_business_answer(answer,context,svc.question_events(qid),svc,evidence_view)
    else:st.info('No verified saved question yet. A fresh submission runs the existing A07 workflow only after confirmation.')
    st.divider()
    prompts=['How many claim records are in the active snapshot?','Show approved document-to-claim associations.','Which claims have no observed remittance?']
    for col,prompt in zip(st.columns(3),prompts):
        if col.button(prompt,key='prompt_'+str(prompts.index(prompt))):st.session_state['draft_question']=prompt;st.rerun()
    budget=svc.budget();st.caption(f"Q&A recorded charge ceiling ${float(budget['ceiling']):.6f} · {budget['uncertain']} uncertain request charges remain fully reserved. A new question requires explicit approval of at most $0.20 additional, within the backend $0.50 cumulative limit.")
    st.markdown('<div id="ow-question-entry"></div>',unsafe_allow_html=True)
    st.subheader('Start a new question')
    with st.form('ask_question',clear_on_submit=True):
        question=st.text_area('Ask a business question',value=st.session_state.pop('draft_question',''),placeholder='Ask a question about your enterprise knowledge…',height=85)
        consent=st.checkbox('I authorize this question and its bounded API budget.')
        send=st.form_submit_button('Send',type='primary',icon=':material/send:',disabled=active is None)
    if send:
        if not question.strip():st.warning('Enter a business question.');return
        if not consent:st.warning('Confirm the question budget before sending.');return
        try:
            with st.status('A07 is interpreting, retrieving and verifying this question.',expanded=False) as status:
                result=svc.ask(question,True,uuid4().hex);status.update(label='Question execution saved',state='complete')
            st.session_state['_choose_question']=result['question_id'];st.rerun()
        except Exception as exc:safe_error(exc);st.info('The real error/checkpoint is saved. No model call is automatically repeated on refresh.')
    failed=[q for q in history if q['status']=='Failed']
    if failed:
        with st.expander('Failed executions and explicit resume'):
            qid=st.selectbox('Failed question',[q['question_id'] for q in failed],format_func=lambda k:next(q['question'] for q in failed if q['question_id']==k))
            st.dataframe(svc.question_events(qid),hide_index=True,width='stretch')
            st.caption('Pending question resumes may use the approved budget. They require a separate operator action; unknown charges remain guarded.')
            confirm=st.checkbox('I authorize resuming this saved question with at most $0.20 additional API budget.')
            if st.button('Resume saved question',disabled=not confirm):
                try:
                    with st.spinner('Resuming the saved question checkpoint…'):answer=svc.resume_question(qid,True,uuid4().hex)
                    st.session_state['_choose_question']=answer['question_id'];st.rerun()
                except Exception as exc:safe_error(exc)
