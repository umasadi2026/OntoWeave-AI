"""Streamlit adapter for the reusable, deterministic answer presentation model."""
from collections import defaultdict
from pathlib import PurePosixPath
import json
from html import escape
import streamlit as st
from ontoweave.answer_presentation import present_answer,refs


def render_business_answer(answer,context,events,svc,evidence_renderer):
    view=present_answer(answer,context.get('catalog'),context.get('retrieval'))
    left,right=st.columns([2.5,1.15])
    with left:
        with st.container(border=True):
            st.subheader(answer['question'])
            if view['kind'] in ('planning_error','unavailable'):st.error(view['lead'])
            elif view['kind']=='clarification':st.warning(view['lead'])
            else:
                st.caption('Saved response / inspect the evidence, scope and limitations')
                st.write(view['lead'])
                if view['scope']:st.caption(' · '.join(view['scope']))
                for start in range(0,min(len(view['metrics']),6),3):
                    metrics=view['metrics'][start:start+3]
                    for col,metric in zip(st.columns(len(metrics)),metrics):
                        col.metric(metric['label'],metric['value'])
                        col.caption((metric['group']+' · ' if metric['group'] else '')+refs(metric['source_refs'][:3]))
                        if metric['unknown_values']:col.caption('Incomplete: '+str(metric['unknown_values'])+' unknown values')
                if len(view['metrics'])>6:
                    with st.expander('All calculated groups'):
                        st.dataframe([dict(Measure=m['label'],Group=m['group'],Value=m['value'],Sources=refs(m['source_refs'])) for m in view['metrics']],hide_index=True,width='stretch')
                if view['kind'] in ('report','records'):
                    for group in view['record_groups']:
                        st.subheader(group['name'])
                        if group['count'] is not None and group['count']>group['preview']:st.caption(f"Showing {group['preview']} of {group['count']} matching records.")
                        if len(group['rows'])==1:
                            facts=group['rows'][0]['facts'];amounts=[f for f in facts if f['category']=='amount']
                            for start in range(0,len(amounts),3):
                                items=amounts[start:start+3]
                                for col,fact in zip(st.columns(len(items)),items):
                                    col.metric(fact['label'],fact['value']);col.caption(refs(fact['source_refs']))
                            other=[f for f in facts if f['category']!='amount']
                            if other:st.dataframe([dict(Detail=f['label'],Reported=f['value'],Source=refs(f['source_refs'])) for f in other],hide_index=True,width='stretch')
                        else:
                            page_size=answer.get('plan',{}).get('page_size',25)
                            pages=max(1,(len(group['rows'])+page_size-1)//page_size)
                            page=st.selectbox('Page · '+group['name'],range(1,pages+1),format_func=lambda p,total=pages:f'{p} of {total}',key='qa_page_'+answer['question_id']+'_'+group['concept']) if pages>1 else 1
                            visible=group['rows'][(page-1)*page_size:page*page_size]
                            if pages>1:st.caption(f"Showing {len(visible)} of {len(group['rows'])} verified records. Changing pages makes no new question request.")
                            st.dataframe([{**{f['label']:f['value'] for f in row['facts']},'Sources':refs(row['source_refs'])} for row in visible],hide_index=True,width='stretch')
                if view['connections']:
                    connections=view['connections']
                    # A report leads with its contents; its association remains easy to inspect.
                    panel=st.expander('How the reported records are connected') if view['kind']=='report' else st.container()
                    with panel:
                        for connection in connections:
                            st.subheader(connection['title']);st.write(connection['route'])
                            st.caption(refs(connection['source_refs'][:5]))
                            cols=st.columns(3)
                            cols[0].metric(connection['source_name']+' records linked',connection['source_records'])
                            cols[1].metric(connection['target_name']+' records linked',connection['target_records'])
                            cols[2].metric('Observed connection paths',connection['paths'])
                for quote in view['excerpts'][:3]:
                    with st.container(border=True):
                        st.caption('Original source wording '+refs(quote['source_refs']))
                        st.text(quote['text']+(' …' if quote['truncated'] else ''))
                if view['notes']:
                    st.subheader('What to keep in mind')
                    for note in view['notes']:st.info(note)
            with st.expander('Scope and all limitations'):
                st.write('This is the approved snapshot saved with this answer.')
                st.write(answer.get('limitations',[]))
                st.caption('All exception history, including resolved and deferred issues')
                st.json(answer.get('exceptions',[]))
            with st.expander('Technical records, calculations and graph details'):
                st.json({key:answer.get(key) for key in ('plan','records','calculations','graph_paths','connections','relationship_summaries','query_transformations','financial_policy','source_snapshot_id','graph_version','question_id','verification','document_statements','document_coverage','source_differences','pagination','answer_validation')})
            with st.expander('Original persisted response'):
                st.text(answer.get('answer',''))
    with right:
        with st.container(border=True):
            st.subheader('Sources')
            st.caption(str(len(view['sources']))+' source references in this saved execution. Open a source to inspect its original evidence.')
            if not view['sources']:st.caption('No supporting source evidence is available for this answer.')
            for source in view['sources'][:8]:
                st.markdown('<div class="ow-source-reference">['+str(source['number'])+'] '+escape(source['label'])+'</div>',unsafe_allow_html=True)
            if len(view['sources'])>8:
                with st.expander('All source references'):
                    for source in view['sources'][8:]:st.caption(f"[{source['number']}] {source['label']}")
            grouped=defaultdict(list)
            for source in view['sources']:grouped[source['path']].append(source)
            for path,items in grouped.items():
                with st.expander('Inspect '+PurePosixPath(path).name):
                    lookup={s['evidence_id']:s for s in items}
                    eid=st.selectbox('Original evidence',list(lookup),format_func=lambda eid,options=lookup:'['+str(options[eid]['number'])+'] '+options[eid]['label'],key='qa_source_'+answer['question_id']+'_'+path)
                    evidence_renderer(answer['citations'][eid],svc,'qa_source_view_'+answer['question_id']+'_'+path)
        with st.expander('Execution details'):
            tools=[json.loads(e['payload']).get('name') for e in events if e['event_type']=='tool']
            st.write('Graph retrieval: '+('Used' if any(t in tools for t in ('graph_entities','graph_traversal')) else 'Not used'))
            st.write('Vector retrieval: '+('Used' if 'vector_similarity' in tools else 'Not used'))
            usage=answer.get('usage',{})
            st.write(str(usage.get('input_tokens',0))+' input / '+str(usage.get('output_tokens',0))+' output tokens · estimated $'+str(usage.get('estimated_usd','unknown')))
            if events:st.caption('Recorded elapsed time: '+str(round(max(e['elapsed_seconds'] for e in events),2))+' seconds')
            st.dataframe(events,hide_index=True,width='stretch')
            st.json(dict(question=answer.get('question_id'),graph_version=answer.get('graph_version'),verification=answer.get('verification')))
    return view
