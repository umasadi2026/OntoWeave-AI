"""OntoWeave AI Stage 6 local Streamlit client; never runs agents on render."""
from pathlib import Path
import streamlit as st
from ontoweave.ui_style import style,capability_pillars

ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='OntoWeave AI',page_icon=str(ROOT/'assets/brand.svg'),layout='wide',initial_sidebar_state='expanded')
style()
if st.session_state.get('_ui_fixture_label'):st.warning(st.session_state['_ui_fixture_label'])
PAGES=['Source Ecosystem','Agent Discovery Center','Ontology Studio','Knowledge Graph Explorer','Ask Enterprise AI']
SLUGS={name:name.lower().replace(' ','-') for name in PAGES}
if '_goto' in st.session_state:
    page=st.session_state.pop('_goto');st.session_state['workspace']=page;st.session_state['nav']=page if page in PAGES else PAGES[0]
    if page in PAGES:st.query_params['workspace']=SLUGS[page]
    else:st.query_params.clear()
if 'workspace' not in st.session_state:
    requested=st.query_params.get('workspace','');st.session_state['workspace']=next((k for k,v in SLUGS.items() if v==requested),'Landing')

if st.session_state['workspace']=='Landing':
    # Static entry page: no backend constructor, database access or model call.
    st.markdown('<style>[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"]{display:none}</style>',unsafe_allow_html=True)
    a,b=st.columns([1,13])
    with a:st.image(str(ROOT/'assets/brand.svg'),width=55)
    with b:st.markdown('<div class="ow-brand">OntoWeave AI</div>',unsafe_allow_html=True)
    left,right=st.columns([1.03,1.0],gap='large')
    with left:
        st.markdown('<div class="ow-eyebrow">Enterprise intelligence / Human-governed</div>',unsafe_allow_html=True)
        st.markdown('<div class="ow-hero">Discover.<br>Understand.<br><span>Connect.</span></div>',unsafe_allow_html=True)
        st.markdown('<div class="ow-hero-heading">From disconnected data to trusted enterprise knowledge.</div>',unsafe_allow_html=True)
        st.markdown('<div class="ow-lead">Discover relationships across data systems, govern a unified ontology, and ask grounded business questions.</div>',unsafe_allow_html=True)
        if st.button('Explore →',type='primary',width=220):st.session_state['_goto']='Source Ecosystem';st.rerun()
        st.caption('Healthcare pilot · synthetic data · human-governed knowledge')
    with right:st.image(str(ROOT/'assets/landing.svg'),width='stretch')
    capability_pillars()
    st.markdown('<div class="ow-footer">OntoWeave AI · Connected evidence. Governed knowledge.</div>',unsafe_allow_html=True)
else:
    with st.sidebar:
        st.image(str(ROOT/'assets/brand.svg'),width=42)
        if st.button('OntoWeave AI',type='tertiary',width='stretch'):
            st.session_state['_goto']='Landing';st.rerun()
        st.caption('Discover. Understand. Connect.')
        selected=st.radio('Workspace',PAGES,index=PAGES.index(st.session_state['workspace']),key='nav',label_visibility='collapsed')
        st.session_state['workspace']=selected;st.query_params['workspace']=SLUGS[selected]
        st.divider();st.caption('● Local workspace' if ROOT.exists() else 'Workspace unavailable')
        st.caption('Neo4j · '+st.session_state.get('graph_connection','Not checked'))
        st.caption('Original sources are read-only. Human approval gates publication.')
    from ontoweave.ui_pages import sources_page,agents_page,ontology_page,graph_page,ask_page,safe_error
    try:
        dict(zip(PAGES,[sources_page,agents_page,ontology_page,graph_page,ask_page]))[selected]()
    except Exception as exc:
        safe_error(exc)
        st.info('The last published graph and persisted history remain intact. Check local services and reload this workspace.')
