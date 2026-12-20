"""Owned static presentation assets; no source/model HTML is rendered unsafely."""
from html import escape
import streamlit as st

CSS='''
<style>
[data-testid="stAppViewContainer"] {background:#F6F8FB;}
.block-container {max-width:1550px;padding:2rem 2.3rem 2rem;}
header[data-testid="stHeader"] {background:rgba(246,248,251,.94);}
h1,h2,h3 {letter-spacing:-.035em;color:#14283F;}
h1 {font-size:2.1rem!important;font-weight:760!important;line-height:1.15!important;}
h2 {font-size:1.35rem!important;} h3 {font-size:1.1rem!important;}
[data-testid="stSidebar"] {background:#14283F;min-width:255px;max-width:275px;}
[data-testid="stSidebar"] * {color:#EDF5FB;}
[data-testid="stSidebar"] button {border:0;background:transparent;text-align:left;}
[data-testid="stSidebar"] button:hover {background:#244258;}
[data-testid="stSidebar"] div[role="radiogroup"] label {padding:.75rem .6rem;border-radius:9px;margin:.1rem 0;}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {background:#087F85;}
[data-testid="stVerticalBlockBorderWrapper"]>div {border-color:#D9E3EC!important;border-radius:12px!important;background:white;}
[data-testid="stMetric"] {border:1px solid #D9E3EC;border-radius:12px;padding:1rem 1.15rem;background:white;min-height:105px;}
[data-testid="stMetricValue"] {font-size:1.9rem;font-weight:700;}
button[kind="primary"] {background:#087F85;border:1px solid #087F85;border-radius:8px;}
button {border-radius:8px!important;min-height:2.65rem;}
[data-testid="stDataFrame"] {border-radius:8px;}
.ow-sub {color:#64748B;font-size:1rem;margin:-.3rem 0 1.4rem;}
.ow-tag {display:inline-block;border:1px solid #B9DCDD;background:#E9F6F5;color:#126A68;border-radius:7px;padding:.35rem .7rem;font-size:.85rem;}
.ow-eyebrow {font-size:.72rem;letter-spacing:.12em;color:#087F85;font-weight:700;text-transform:uppercase;}
.ow-source {background:white;border:1px solid #D5E1EB;border-radius:12px;padding:1.3rem;min-height:175px;}
.ow-source h3 {font-size:1.2rem!important;margin:.5rem 0;}
.ow-source p {color:#64748B;font-size:.9rem;}
.ow-flow {display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;padding:1rem 0;}
.ow-flow span {background:#F1F8F9;border:1px solid #C5DEDF;padding:.6rem .8rem;border-radius:8px;font-size:.85rem;}
.ow-brand {display:flex;align-items:center;gap:14px;font-size:1.8rem;font-weight:750;color:#14283F;margin:1rem 0 2rem;}
.ow-hero {font-size:3.35rem;line-height:1.12;font-weight:780;letter-spacing:-.055em;color:#0E2038;margin:2rem 0 1.4rem;max-width:630px;}
.ow-lead {font-size:1.2rem;line-height:1.6;color:#5A6C81;max-width:600px;margin-bottom:2rem;}
.ow-footer {border-top:1px solid #D9E3EC;margin-top:4rem;padding-top:1rem;color:#7D8D9D;font-size:.82rem;}
@media(max-width:1000px){.block-container{padding:1rem}.ow-hero{font-size:2.5rem}}
</style>
'''


def style():st.markdown(CSS+ENTERPRISE_CSS,unsafe_allow_html=True)
def header(title,subtitle,tag=None):
    left,right=st.columns([4,1.8])
    with left:
        st.markdown('<div class="ow-eyebrow">OntoWeave AI / Enterprise workspace</div>',unsafe_allow_html=True)
        st.title(title);st.markdown('<div class="ow-sub">'+escape(subtitle)+'</div>',unsafe_allow_html=True)
    if tag:
        with right:st.markdown('<div class="ow-tag">'+escape(tag)+'</div>',unsafe_allow_html=True)
def metrics(items):
    for column,(label,value) in zip(st.columns(len(items)),items):
        with column:st.metric(label,value)
def details_id(label,value):
    with st.expander(label):st.code(str(value),language=None)


# Static enterprise skin. No remote fonts, assets, model output or execution flags.
ENTERPRISE_CSS='''<style>
:root{--ow-ink:#14243E;--ow-muted:#53657A;--ow-line:#DFE6EF;--ow-paper:#F5F7FB}
html,body,[data-testid="stApp"]{font-family:"Inter","Segoe UI",Arial,sans-serif;color:var(--ow-ink)}
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 92% 0%,#EAF2F8,transparent 36%),var(--ow-paper)}
.block-container{max-width:1580px;padding:2.4rem 2.5rem 3rem}
header[data-testid="stHeader"]{background:rgba(245,247,251,.94);border-bottom:1px solid #EDF0F6}
h1{font-size:2.35rem!important;font-weight:750!important;line-height:1.12!important}h2{font-size:1.4rem!important}h3{font-weight:650!important}p,li{line-height:1.6}
[data-testid="stCaptionContainer"]{color:var(--ow-muted)}
[data-testid="stSidebar"]{background:linear-gradient(160deg,#14283F,#101B30);border-right:1px solid #25344C}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"]{color:#B0C1D5}
[data-testid="stSidebar"] div[role="radiogroup"]{gap:.5rem}
[data-testid="stSidebar"] div[role="radiogroup"] label{padding:.85rem .75rem;border-radius:10px;border:1px solid transparent}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked){background:linear-gradient(100deg,#087F85,#096774);border-color:#2AA8AD;box-shadow:0 5px 18px #0002}
[data-testid="stSidebar"] div[role="radiogroup"] label:hover{border-color:#3A526B;background-color:#233A50}
[data-testid="stVerticalBlockBorderWrapper"]>div{border-color:var(--ow-line)!important;border-radius:16px!important;box-shadow:0 3px 15px #152A4505}
[data-testid="stMetric"]{border:1px solid var(--ow-line);border-top:3px solid #B8DCDC;border-radius:14px;padding:1.05rem 1.2rem;background:linear-gradient(130deg,#FFF,#F8FAFE);min-height:108px;box-shadow:0 3px 12px #14243E04}
[data-testid="stMetricLabel"]{color:var(--ow-muted);font-size:.85rem}[data-testid="stMetricValue"]{font-size:2rem;letter-spacing:-.04em;font-weight:740;color:var(--ow-ink);font-variant-numeric:tabular-nums}
button{border-radius:9px!important;font-weight:550!important}button[kind="primary"],button[data-testid="stBaseButton-primaryFormSubmit"]{background:linear-gradient(105deg,#087F85,#086775);box-shadow:0 4px 10px #087F8519}
button:focus-visible,a:focus-visible{outline:3px solid #7878EA!important;outline-offset:3px}
[data-testid="stDataFrame"]{border:1px solid #E3E9F1;border-radius:10px;overflow:hidden}
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea{border-radius:9px}[data-testid="stTextArea"] textarea{line-height:1.6;font-size:1rem}
[data-testid="stForm"]{background:linear-gradient(135deg,#FFF,#F1F7FA);border:1px solid #C9DEEA;border-radius:16px;padding:1.4rem}
[data-testid="stExpander"]{border-radius:10px;border-color:var(--ow-line)}
[data-testid="stTabs"] [data-baseweb="tab-list"]{gap:.3rem;background:#F1F4F9;padding:.3rem;border-radius:10px}
[data-testid="stTabs"] [data-baseweb="tab"]{padding:.55rem 1rem;border-radius:7px}[data-testid="stTabs"] [aria-selected="true"]{background:#FFF;color:#087F85;box-shadow:0 1px 5px #14243E0C}
[data-testid="stMain"] [data-testid="stRadio"] label{padding:.55rem .65rem;border-radius:9px;border-left:3px solid transparent}[data-testid="stMain"] [data-testid="stRadio"] label:has(input:checked){background:#EAF5F5;border-left-color:#087F85}[data-testid="stRadio"] label:has(input:checked){font-weight:650}[data-testid="stAlert"]{border-radius:11px}
.ow-sub{color:var(--ow-muted);line-height:1.6;max-width:850px}.ow-eyebrow{font-size:.7rem;letter-spacing:.15em;color:#08767E;font-weight:750}
.ow-tag{display:inline-flex;border:1px solid #C9DADD;background:#EDF6F6;color:#245D67;border-radius:100px;padding:.45rem .85rem;font-size:.78rem;font-weight:600;line-height:1.45;margin-top:1.4rem}
.ow-icon{display:inline-flex;align-items:center;justify-content:center;width:42px;height:42px;flex:0 0 42px;border-radius:12px}.ow-icon svg{width:23px;height:23px}
.ow-tone-teal{background:#E4F3F2;color:#087F85}.ow-tone-indigo{background:#EBECFC;color:#5556BD}.ow-tone-violet{background:#F0EBFC;color:#7753B7}.ow-tone-amber{background:#FFF2DF;color:#9B651B}.ow-tone-navy{background:#E9EEF6;color:#314E73}
.ow-source{position:relative;overflow:hidden;background:linear-gradient(130deg,#FFF,#F9FCFD);border:1px solid #D9E5EC;border-top:3px solid #087F85;border-radius:16px;padding:1.35rem;min-height:225px;box-shadow:0 4px 20px #14243E06}
.ow-source.indigo{border-top-color:#5B5BD6;background:linear-gradient(130deg,#FFF,#F6F6FE)}.ow-source.violet{border-top-color:#8B6AD9;background:linear-gradient(130deg,#FFF,#FAF7FF)}
.ow-source-top{display:flex;gap:13px;align-items:center;margin-bottom:.7rem}.ow-source h3{font-size:1.18rem!important;margin:.15rem 0 .6rem;padding:0}.ow-source p{color:var(--ow-muted);font-size:.87rem;line-height:1.6}.ow-source-stat{padding-top:.7rem;border-top:1px solid #E7ECF2;color:#2B435F;font-size:.82rem}
.ow-context{display:flex;align-items:flex-start;gap:13px;padding:1rem 1.1rem;margin:.4rem 0 1rem;border:1px solid #DDE5F0;border-radius:13px;background:linear-gradient(110deg,#FFF,#F0F4FB)}
.ow-context strong{display:block;color:#203B58;font-size:.88rem;margin-bottom:3px}.ow-context p{margin:0;color:var(--ow-muted);font-size:.82rem;line-height:1.6}.ow-context .ow-icon{width:34px;height:34px;flex-basis:34px;border-radius:9px}.ow-context .ow-icon svg{width:19px;height:19px}
.ow-brand{font-weight:750;letter-spacing:-.05em;color:#14243E;margin:.8rem 0 1.7rem}
.ow-hero{font-size:clamp(2.8rem,4.5vw,4.3rem);line-height:1.08;font-weight:780;letter-spacing:-.065em;color:#14243E;margin:1rem 0 1.4rem;max-width:700px}.ow-hero span{color:#087F85}
.ow-hero-heading{color:#213955;font-weight:650;font-size:1.4rem;line-height:1.4;letter-spacing:-.025em;max-width:530px;margin:1rem 0}
.ow-lead{font-size:1.05rem;line-height:1.75;color:var(--ow-muted);max-width:540px;margin-bottom:1.7rem}
.ow-pillar-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin:2.2rem 0 1rem}.ow-pillar{padding:1.35rem;border:1px solid #DFE7F0;border-radius:16px;background:#FFFFFFD9}.ow-pillar h3{margin:.9rem 0 .5rem;padding:0}.ow-pillar p{font-size:.9rem;color:var(--ow-muted);margin:0;line-height:1.7}
.ow-footer{margin-top:2.5rem;color:#60748B;display:flex;justify-content:space-between;gap:12px}
.ow-legend{display:flex;gap:8px;flex-wrap:wrap;padding:.6rem 0}.ow-legend-item{display:inline-flex;gap:8px;align-items:center;background:#F6F8FC;border:1px solid #DFE6EF;padding:6px 10px;border-radius:8px;font-size:.76rem;color:#344A65}.ow-swatch{width:11px;height:11px;border-radius:4px;display:inline-block}
.ow-source-reference{border-left:3px solid #B5CDDD;padding:.4rem .7rem;margin:.5rem 0;font-size:.83rem;color:#2C4965;background:#F6F9FD;border-radius:0 7px 7px 0;overflow-wrap:anywhere}
.ow-jump{display:inline-flex;gap:10px;align-items:center;color:#08767E!important;text-decoration:none;font-size:.85rem;font-weight:650;padding:.5rem 0}
[class*="st-key-knowledge_graph_"]{border:1px solid #DCE6EF;border-radius:12px;overflow:hidden;background:radial-gradient(ellipse at top,#F2F8FC,#FFF)}
@media(max-width:1000px){.block-container{padding:1.3rem}.ow-hero{font-size:3rem}.ow-pillar-grid{gap:10px}}
@media(max-width:650px){.ow-pillar-grid{grid-template-columns:1fr}.ow-hero{font-size:2.7rem}.ow-footer{flex-direction:column}.ow-tag{margin-top:0}.block-container{padding:1rem}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
</style>'''

ICONS={
    'discover':'<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5M10 7v6M7 10h6"/>',
    'database':'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    'document':'<path d="M6 3h8l5 5v13H6ZM14 3v6h5M9 13h7M9 17h5"/>',
    'graph':'<circle cx="5" cy="12" r="3"/><circle cx="17" cy="5" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8 10 6-4M8 14l7 4M18 8v8"/>',
    'shield':'<path d="M12 2 3 6v6c0 5 9 10 9 10s9-5 9-10V6ZM8 12l3 3 5-6"/>',
    'spark':'<path d="m12 3 2.7 6.3L21 12l-6.3 2.7L12 21l-2.7-6.3L3 12l6.3-2.7ZM20 2v4M18 4h4"/>',
    'operations':'<path d="M3 7h18M3 17h18M8 3v8M16 13v8"/><circle cx="8" cy="7" r="2"/><circle cx="16" cy="17" r="2"/>',
    'revenue':'<path d="M5 3h14v18l-3-2-4 2-4-2-3 2ZM9 7h6M9 11h6M9 15h3"/>',
}

def icon(name,tone='teal'):
    tone=tone if tone in ('teal','indigo','amber','violet','navy') else 'teal'
    return '<span class="ow-icon ow-tone-'+tone+'" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'+ICONS.get(name,ICONS['spark'])+'</svg></span>'

def context_banner(title,description,symbol='shield',tone='teal'):
    st.markdown('<div class="ow-context">'+icon(symbol,tone)+'<div><strong>'+escape(title)+'</strong><p>'+escape(description)+'</p></div></div>',unsafe_allow_html=True)

def source_card(sid,state,title,description,units,summary):
    tone,symbol={'S01':('teal','database'),'S02':('indigo','revenue'),'S03':('violet','document')}[sid]
    st.markdown('<div class="ow-source '+tone+'"><div class="ow-source-top">'+icon(symbol,tone)+'<div class="ow-eyebrow">'+escape(sid)+' / '+escape(state)+'</div></div><h3>'+escape(title)+'</h3><p>'+escape(description)+'</p><div class="ow-source-stat"><b>'+escape(units)+'</b> &middot; '+escape(summary)+'</div></div>',unsafe_allow_html=True)

def capability_pillars():
    pillars=[('discover','teal','Discover signals','Bring structured records, documents and operational evidence into view.'),('spark','indigo','Understand meaning','Connect observations to business concepts with traceable source evidence.'),('graph','violet','Connect with confidence','Review proposed knowledge and explore the relationships humans approve.')]
    st.markdown('<div class="ow-pillar-grid">'+''.join('<div class="ow-pillar">'+icon(symbol,tone)+'<h3>'+title+'</h3><p>'+description+'</p></div>' for symbol,tone,title,description in pillars)+'</div>',unsafe_allow_html=True)

def graph_legend(domains,shapes):
    st.markdown('<div class="ow-legend" aria-label="Business concept categories">'+''.join('<span class="ow-legend-item"><span class="ow-swatch" style="background:'+color+'"></span>'+escape(name)+' &middot; '+escape(shapes[name])+'</span>' for name,(color,_) in domains.items())+'</div>',unsafe_allow_html=True)
