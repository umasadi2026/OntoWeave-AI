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


def style():st.markdown(CSS,unsafe_allow_html=True)
def header(title,subtitle,tag=None):
    left,right=st.columns([4,1.8])
    with left:st.title(title);st.markdown('<div class="ow-sub">'+escape(subtitle)+'</div>',unsafe_allow_html=True)
    if tag:
        with right:st.markdown('<div class="ow-tag">'+escape(tag)+'</div>',unsafe_allow_html=True)
def metrics(items):
    for column,(label,value) in zip(st.columns(len(items)),items):
        with column:st.metric(label,value)
def details_id(label,value):
    with st.expander(label):st.code(str(value),language=None)
