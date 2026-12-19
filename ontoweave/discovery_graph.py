"""A01 LangGraph supervision, true discovery fan-out/fan-in and durable human interrupt."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt,Command
from langgraph.checkpoint.sqlite import SqliteSaver
from ontoweave.discovery_agents import DiscoveryAgent,live_model
from ontoweave.discovery_store import DiscoveryStore
from ontoweave.discovery_governance import DiscoveryGovernance
from ontoweave.llm_budget import Budget
from ontoweave.repository import connect
from ontoweave.semantic_agent import SemanticAgent,SemanticContext
from ontoweave.stage1 import initialize
from ontoweave.trusted_registry import TrustedRegistry
from ontoweave.workflow_state import WorkflowState
from ontoweave.workflow_store import WorkflowStore


class DiscoveryWorkflow:
    def __init__(self,root,*,model=None,branch_runner=None,semantic_runner=None):
        self.root=Path(root).resolve();self.store=WorkflowStore(self.root)
        self.registry=TrustedRegistry(self.root)
        self.model=model;self.branch_runner=branch_runner;self.semantic_runner=semantic_runner
        self.budget=Budget(self.root/'runtime/stage3_usage.sqlite3',allow_parallel=True,label='Stage 3',price_checked='2026-12-19',max_input=100000)

    def supervisor(self,state):
        thread=WorkflowStore.thread_id(state['thread_id'])
        try:info=self.store.thread(thread)
        except KeyError:
            info=initialize(self.root)
            with connect(self.store.repo.path) as db:db.execute('INSERT INTO workflow_threads VALUES (?,?,?,?)',
                (thread,info['run_id'],info['snapshot_id'],'Running'))
        DiscoveryGovernance(self.root).verify_snapshot(info['run_id'])
        log=DiscoveryStore(self.root,info['run_id'],'A01')
        log.event('status',status='Running',phase='parallel_discovery',thread_id=thread)
        return dict(run_id=info['run_id'],snapshot_id=info['snapshot_id'],agents={},
            metadata_ref='metadata.sqlite3/records/'+info['run_id'],execution_events_ref='metadata.sqlite3/execution_events/'+info['run_id'],
            usage_ref='stage3_usage.sqlite3/api_requests/'+info['run_id'],ontology_version=None,graph_version=None)

    def branch(self,agent_id):
        def invoke(state):
            agent=DiscoveryAgent(self.root,state['run_id'],agent_id,defer_validation=True)
            try:
                if self.branch_runner:self.branch_runner(agent)
                else:agent.run(self.model,self.budget)
                status='Completed'
                agent.store.event('status',status='Completed',phase='branch_complete')
            except Exception as exc:
                agent.store.event('status',status='Failed',error_type=type(exc).__name__)
                status='Failed'
            return dict(agents={agent_id:dict(run_id=state['run_id'],agent_id=agent_id,status=status,
                result_ref='agent_results:'+state['run_id']+':'+agent_id)})
        return invoke

    def semantic(self,state):
        try:
            return self._semantic(state)
        except Exception as exc:
            self.store.set_status(state['thread_id'],'Failed')
            skipped=any(v['status']!='Completed' for v in state['agents'].values())
            DiscoveryStore(self.root,state['run_id'],'A05').event('status',status='Skipped' if skipped else 'Failed',error_type=type(exc).__name__)
            DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Failed',phase='semantic_convergence',error_type=type(exc).__name__)
            raise

    def _semantic(self,state):
        required={'A02','A03','A04'}
        if set(state['agents'])!=required or any(v['status']!='Completed' for v in state['agents'].values()):
            self.store.set_status(state['thread_id'],'Failed')
            raise ValueError('Required discovery branch failed; no semantic fallback is permitted')
        context=SemanticContext(self.root,state['run_id'],self.registry.valid_records())
        folder=self.root/'runtime/reviews';folder.mkdir(parents=True,exist_ok=True)
        import json
        (folder/(state['thread_id']+'_inputs.json')).write_text(json.dumps(dict(manifest=context.manifest(),inputs=context.payload),ensure_ascii=False,indent=2),encoding='utf-8')
        # Actual evidence coverage is required, not a canned successful agent status.
        kinds={r.get('evidence_type') for r in context.records.values()}
        if not {'schema','page','event_profile'}<=kinds:raise ValueError('Required discovery evidence is missing')
        semantic=SemanticAgent(self.root,state['run_id'])
        plan=self.semantic_runner(context) if self.semantic_runner else semantic.run(context,self.model,self.budget)
        plan=context.validate(plan)
        semantic.persist_candidates(plan,context)
        version=self.store.save_proposal(state['thread_id'],plan,context)
        self.store.set_status(state['thread_id'],'Review Required')
        semantic.store.event('status',status='Review Required',proposal_version=version)
        DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Waiting',phase='human_review')
        return dict(proposal_version=version,review_status='Review Required',publication_status='Not implemented in Stage 3')

    def human_review(self,state):
        packet=self.store.proposal(state['thread_id'],state['proposal_version'])
        # All mutation happens after interrupt returns a persisted, explicit operator decision.
        decision_id=interrupt(dict(thread_id=state['thread_id'],proposal_version=packet['version'],
            content_hash=packet['content_hash'],review_required=True,actions=['approve','correct','reject']))
        if not isinstance(decision_id,str):raise ValueError('Resume requires a persisted human decision ID')
        decision=self.store.decision(decision_id)
        if (decision['thread_id'],decision['version'],decision['content_hash'])!=(state['thread_id'],packet['version'],packet['content_hash']):
            raise ValueError('Decision does not match the interrupted proposal version')
        context=self.store.context(state['thread_id'],packet)
        context.validate(packet['plan'])
        if decision['action']=='correct':
            version=self.store.save_proposal(state['thread_id'],context.validate(decision['correction']),context)
            self.store.mark_applied(decision_id,'corrected')
            return dict(proposal_version=version,review_status='Review Required',review_decision_ref=decision_id)
        if decision['action']=='approve':
            self.registry.approve(self.store,state['thread_id'],packet,decision)
            self.store.set_status(state['thread_id'],'Waiting')
            DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Waiting',phase='publication_deferred')
            return dict(review_status='Approved',approval_id=decision_id,review_decision_ref=decision_id,publication_status='Deferred to Stage 4; no graph publication')
        self.store.mark_applied(decision_id,'rejected');self.store.set_status(state['thread_id'],'Completed')
        DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Completed',phase='proposal_rejected')
        return dict(review_status='Rejected',review_decision_ref=decision_id,publication_status='Not published')

    @contextmanager
    def graph(self):
        with SqliteSaver.from_conn_string(str(self.root/'runtime/checkpoints.sqlite3')) as saver:
            graph=StateGraph(WorkflowState)
            graph.add_node('A01',self.supervisor)
            for agent_id in ('A02','A03','A04'):graph.add_node(agent_id,self.branch(agent_id))
            graph.add_node('A05',self.semantic);graph.add_node('human_review',self.human_review)
            graph.add_node('A06',self.publication)
            graph.add_edge(START,'A01')
            for agent_id in ('A02','A03','A04'):graph.add_edge('A01',agent_id)
            graph.add_edge(['A02','A03','A04'],'A05');graph.add_edge('A05','human_review')
            graph.add_conditional_edges('human_review',lambda state:'human_review' if state['review_status']=='Review Required' else ('A06' if state['review_status']=='Approved' and state.get('publication_requested') else END),
                {'human_review':'human_review','A06':'A06',END:END})
            graph.add_edge('A06',END)
            yield graph.compile(checkpointer=saver)

    def publication(self,state):
        from ontoweave.ontology_publisher import OntologyPublisher
        try:
            report=OntologyPublisher(self.root).publish(state['thread_id'])
        except Exception as exc:
            self.store.set_status(state['thread_id'],'Failed')
            DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Failed',phase='publication',error_type=type(exc).__name__)
            raise
        self.store.set_status(state['thread_id'],'Completed')
        DiscoveryStore(self.root,state['run_id'],'A01').event('status',status='Completed',phase='publication')
        return dict(ontology_version=report['version'],graph_version=report['version'],publication_status='Completed',publication_requested=False,
            agents={'A06':dict(run_id=state['run_id'],agent_id='A06',status='Completed',result_ref='publications.sqlite3/'+report['version'])})

    @staticmethod
    def config(thread):return dict(configurable={'thread_id':thread},recursion_limit=30,max_concurrency=3)

    def start(self,thread=None):
        thread=WorkflowStore.thread_id(thread or 'wf-'+uuid4().hex)
        try:self.store.thread(thread)
        except KeyError:pass
        else:raise ValueError('Workflow already exists; inspect or resume instead')
        with self.graph() as graph:
            graph.invoke(dict(thread_id=thread,agents={}),self.config(thread))
        return self.status(thread)

    def status(self,thread):
        with self.graph() as graph:
            snapshot=graph.get_state(self.config(thread))
        usage={}
        if snapshot.values.get('run_id'):
            with connect(self.budget.path) as db:
                for agent,inputs,outputs,cost in db.execute('SELECT agent_id,sum(input_tokens),sum(output_tokens),sum(CAST(actual_usd AS REAL)) FROM api_requests WHERE run_id=? GROUP BY agent_id',(snapshot.values['run_id'],)):
                    usage[agent]=dict(input_tokens=inputs,output_tokens=outputs,estimated_usd=cost)
        return dict(thread_id=thread,state=snapshot.values,next=list(snapshot.next),
            interrupts=[dict(id=i.id,value=i.value) for i in snapshot.interrupts],actual_usage=usage)

    def resume(self,thread,decision_id=None):
        if decision_id is None:
            packet=self.store.proposal(thread)
            with connect(self.store.repo.path) as db:
                row=db.execute('SELECT decision_id FROM human_decisions WHERE thread_id=? AND version=?',(thread,packet['version'])).fetchone()
            if not row:raise ValueError('No persisted human decision to resume')
            decision_id=row[0]
        current=self.status(thread)
        if not current['interrupts']:
            decision=self.store.decision(decision_id)
            if decision['thread_id']!=thread:raise ValueError('Decision belongs to another workflow')
            with connect(self.store.repo.path) as db:
                applied=db.execute('SELECT 1 FROM review_applications WHERE decision_id=?',(decision_id,)).fetchone()
            if applied:return current
            raise ValueError('Workflow is not interrupted for this decision')
        with self.graph() as graph:graph.invoke(Command(resume=decision_id),self.config(thread))
        return self.status(thread)

    def retry_pending(self,thread):
        """Explicit operator retry only; request caching/budget rules still apply."""
        state=self.status(thread)
        if state['interrupts']:raise ValueError('Use a persisted human decision to resume review')
        if not state['next']:raise ValueError('No failed/pending task to retry')
        self.store.set_status(thread,'Running')
        with self.graph() as graph:graph.invoke(None,self.config(thread))
        return self.status(thread)

    def remediate_exceptions(self,thread,version,content_hash,corrections,quarantine,actor):
        current=self.status(thread)
        if current['next']!=['human_review']:raise ValueError('Only a pending human-review checkpoint may be remediated')
        packet=self.store.remediate_exceptions(thread,version,content_hash,corrections,quarantine,actor)
        if self.store.proposal(thread)['version']!=packet['version']:raise ValueError('A newer proposal superseded this remediation')
        if current['state']['proposal_version']==packet['version'] and current['interrupts']:return current
        with self.graph() as graph:
            graph.update_state(self.config(thread),dict(proposal_version=packet['version'],review_status='Review Required'),as_node='A05')
            graph.invoke(None,self.config(thread))
        DiscoveryStore(self.root,current['state']['run_id'],'A01').event('technical_remediation',proposal_version=packet['version'],approval=False)
        return self.status(thread)
