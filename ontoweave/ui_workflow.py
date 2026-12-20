"""Selected-run workflow presentation; no workflow execution or inferred liveness."""
import json
from datetime import datetime,timezone
from html import escape
from ontoweave.ui_style import icon


ROLES={'A01':'Supervisor','A02':'Structured Data Discovery','A03':'Unstructured Data Intelligence',
       'A04':'Operational Intelligence','A05':'Semantic Intelligence','A06':'Ontology & Knowledge Graph'}

CSS='''<style>
.ow-discovery-status{display:flex;justify-content:space-between;gap:16px;align-items:center;margin:0 0 16px;padding:12px 16px;background:#F1F8F9;border:1px solid #C5DEDF;border-radius:10px;color:#14283F}
.ow-discovery-status small{display:block;color:#5B7085;margin-top:4px}
.ow-discovery-diagram{display:grid;grid-template-columns:minmax(0,1fr) 185px;gap:20px;align-items:stretch}
.ow-discovery-main{min-width:0;overflow-x:auto;padding:12px 2px}
.ow-discovery-flow{display:grid;grid-template-columns:minmax(105px,1fr) 24px minmax(155px,1.35fr) 24px minmax(110px,1fr) 18px minmax(110px,1fr) 18px minmax(110px,1fr);align-items:center;gap:4px;min-width:750px}
.ow-agent-card{box-sizing:border-box;border:1px solid #C8DCE6;border-top:3px solid #087F85;border-radius:13px;background:linear-gradient(140deg,#FFFFFF,#F4F8FC);box-shadow:0 3px 10px #14243E06;padding:14px 12px;min-height:115px;color:#14283F;overflow-wrap:anywhere}
.ow-agent-card .ow-icon{margin-bottom:9px;width:32px;height:32px;border-radius:9px}.ow-agent-card .ow-icon svg{width:19px;height:19px}.ow-agent-duty{display:block;font-size:11px;color:#51667D;margin:0 0 10px;line-height:1.5}.ow-agent-card strong{display:block;font-size:15px}.ow-agent-name{display:block;font-size:13px;font-weight:600;line-height:1.35;margin:4px 0 9px}.ow-agent-history{font-size:11px;color:#536B80;line-height:1.4}.ow-agent-history time{display:block;font-size:10px;color:#718399;margin-top:3px}
.ow-parallel-branches{display:grid;gap:12px}.ow-parallel-branches .ow-agent-card{min-height:110px}.ow-agent-document{border-top-color:#8B6AD9}.ow-agent-operations{border-top-color:#DA913C}.ow-agent-semantic{border-top-color:#6D63C9}.ow-agent-review{border-top-color:#3586C7}
.ow-discovery-arrow{color:#6F879C;text-align:center;font-size:22px}.ow-discovery-rail{height:248px;position:relative;border-left:2px solid #8DA4B9;margin:0 4px}.ow-discovery-rail::before{content:'';position:absolute;left:-12px;top:50%;width:12px;border-top:2px solid #8DA4B9}.ow-discovery-rail span{position:absolute;left:0;width:16px;line-height:10px;color:#71899D;font-size:18px}.ow-discovery-rail span:nth-child(1){top:-4px}.ow-discovery-rail span:nth-child(2){top:calc(50% - 5px)}.ow-discovery-rail span:nth-child(3){bottom:-4px}.ow-discovery-join{transform:scaleX(-1)}
.ow-query-lane{border-left:1px solid #D9E3EC;padding:12px 0 12px 20px;color:#14283F;display:flex;flex-direction:column;justify-content:center}.ow-query-lane .ow-agent-card{border-top-color:#8B6AD9;background:#F6F3FD;margin-top:12px}.ow-query-lane p{font-size:12px;line-height:1.5;color:#64748B;margin:8px 0}.ow-query-tag{display:inline-block;align-self:flex-start;background:#ECE8FB;border-radius:5px;padding:3px 7px;font-size:11px;color:#65519F}
@media(max-width:1200px){.ow-discovery-diagram{grid-template-columns:1fr}.ow-query-lane{border-left:0;border-top:1px solid #D9E3EC;padding:14px 0;display:block}.ow-query-lane .ow-agent-card{display:inline-block;min-width:220px;min-height:95px}.ow-discovery-status{align-items:flex-start;flex-direction:column}}
</style>'''


def event_time(event):
    try:return datetime.fromisoformat(event['timestamp'].replace('Z','+00:00')).astimezone(timezone.utc)
    except (ValueError,KeyError,TypeError):return datetime.min.replace(tzinfo=timezone.utc)


def historical_statuses(events):
    states={}
    for event in sorted(events,key=event_time,reverse=True):
        agent=event.get('agent_id')
        if agent not in ROLES or agent in states or event.get('event_type')!='status':continue
        try:payload=json.loads(event['payload'])
        except (ValueError,TypeError):continue
        if isinstance(payload,dict) and isinstance(payload.get('status'),str):
            states[agent]=dict(status=payload['status'],timestamp=event['timestamp'])
    return states


def workflow_diagram(run,events,questions):
    """Static topology is approved architecture; all status text is persisted data."""
    states=historical_statuses(events)
    identities={'A01':('shield','teal','Coordinate'), 'A02':('database','teal','Profile structured evidence'), 'A03':('document','violet','Read original documents'), 'A04':('operations','amber','Inspect operational events'), 'A05':('spark','indigo','Converge semantic proposals'), 'A06':('graph','indigo','Publish approved knowledge')}
    def card(agent,extra=''):
        state=states.get(agent)
        history=('Recorded: '+escape(state['status'])+'<time>'+escape(state['timestamp'])+'</time>') if state else 'No status in loaded event history'
        symbol,tone,responsibility=identities[agent]
        return '<div class="ow-agent-card '+extra+'">'+icon(symbol,tone)+'<strong>'+agent+'</strong><span class="ow-agent-name">'+ROLES[agent]+'</span><span class="ow-agent-duty">'+responsibility+'</span><div class="ow-agent-history">'+history+'</div></div>'
    rail='<div class="ow-discovery-rail" aria-hidden="true"><span>→</span><span>→</span><span>→</span></div>'
    join='<div class="ow-discovery-rail ow-discovery-join" aria-hidden="true"><span>←</span><span>←</span><span>←</span></div>'
    review='<div class="ow-agent-card ow-agent-review"><strong>Human review</strong><span class="ow-agent-name">Persistent checkpoint</span><div class="ow-agent-history">Saved status: '+escape(run['status'])+'</div></div>'
    latest=max(questions,key=lambda q:q.get('created_at',''),default=None)
    query_history=('Latest saved question: '+escape(latest['status'])+'<br>'+escape(latest['created_at'])) if latest else 'No saved question execution'
    status='<div class="ow-discovery-status"><div><strong>Current saved WF01 checkpoint: '+escape(run['status'])+'</strong><small>Selected run created '+escape(run['created_at'])+'</small></div><div><small>Agent cards show historical events, not live activity.</small></div></div>'
    diagram='<div class="ow-discovery-diagram"><div class="ow-discovery-main"><div class="ow-discovery-flow">'+card('A01')+rail+'<div class="ow-parallel-branches" aria-label="Three parallel discovery branches">'+card('A02')+card('A03','ow-agent-document')+card('A04','ow-agent-operations')+'</div>'+join+card('A05','ow-agent-semantic')+'<div class="ow-discovery-arrow" aria-hidden="true">→</div>'+review+'<div class="ow-discovery-arrow" aria-hidden="true">→</div>'+card('A06')+'</div></div><aside class="ow-query-lane" aria-label="Separate on-demand query workflow"><strong>WF02 · Question answering</strong><span class="ow-query-tag">On demand · separate workflow</span><div class="ow-agent-card">'+icon('discover','violet')+'<strong>A07</strong><span class="ow-agent-name">GraphRAG Intelligence</span><div class="ow-agent-history">'+query_history+'</div></div><p>'+str(len(questions))+' saved questions in the loaded history. A07 is not a discovery branch.</p></aside></div>'
    return CSS+status+diagram
