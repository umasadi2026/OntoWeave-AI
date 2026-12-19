"""One cumulative Stage 5 ledger for chat and query embeddings; no transport retries."""
import json
from decimal import Decimal
from uuid import uuid4
from ontoweave.llm_budget import Budget, BudgetStop
from ontoweave.publication_plan import EMBED_MODEL, DIMENSIONS
from ontoweave.publication_embeddings import EmbeddingBudget, live_embeddings_client
from ontoweave.repository import connect
from ontoweave.qa_retrieval import readonly
from ontoweave.sources import stable_id
from ontoweave.contracts import now

PRICE_CHECKED='2026-12-19'
EMBED_PRICE_URL='https://developers.openai.com/api/docs/models/text-embedding-3-small'
EMBED_RATE=Decimal('0.02')/1_000_000


class QuestionBudget(Budget):
    def __init__(self,root,target='0.50'):
        self.root=root
        super().__init__(root/'runtime/stage5_usage.sqlite3',target,label='Stage 5',price_checked=PRICE_CHECKED,max_input=64000)

    def question_totals(self,qid):
        with connect(self.path) as db:rows=db.execute('SELECT state,input_tokens,output_tokens,actual_usd,reserved_usd,agent_id FROM api_requests WHERE run_id=?',(qid,)).fetchall()
        return dict(requests=len(rows),input_tokens=sum(r[1] or 0 for r in rows),output_tokens=sum(r[2] or 0 for r in rows),estimated_usd=str(sum((Decimal(r[3] or r[4]) for r in rows),Decimal(0))),unresolved=sum(r[0]!='completed' for r in rows),chat_requests=sum(r[5]=='A07' for r in rows),embedding_requests=sum(r[5]=='A07_embedding' for r in rows))

    def reserve_failed_connection(self,request_id,actor):
        """Explicit operator action only: retain the FULL charge ceiling, never claim a zero charge.

        Unknown failures otherwise block calls. This action is restricted to a recorded
        connection failure, and keeps its original reservation in all subsequent cap checks.
        """
        if not actor.strip():raise ValueError('An explicit operator identity/reason is required')
        with readonly(self.root/'runtime/questions.sqlite3') as db:
            errors=[json.loads(r[0]) for r in db.execute("SELECT payload FROM question_events WHERE event_type='error'")]
        if not any(e.get('request_id')==request_id and e.get('error_type') in ('OpenAIConnectionError','APIConnectionError') for e in errors):
            raise ValueError('No recorded connection failure for this request')
        with connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS reservation_reviews(request_id TEXT PRIMARY KEY,actor TEXT NOT NULL,reason TEXT NOT NULL,timestamp TEXT NOT NULL)')
            row=db.execute('SELECT state FROM api_requests WHERE request_id=?',(request_id,)).fetchone()
            if row!=('unknown',):raise ValueError('Only an unreconciled connection failure may be reserved')
            db.execute('INSERT INTO reservation_reviews VALUES (?,?,?,?)',(request_id,actor,'Explicit retry authorized; original full reservation retained; actual provider charge remains unknown',now()))
            db.execute("UPDATE api_requests SET state='failed_reserved' WHERE request_id=?",(request_id,))

    def embedding(self,text,trace,client=None):
        if not text.strip() or len(text.encode())>8192:raise BudgetStop('Query embedding input exceeds bounds')
        key=stable_id('embedding',EMBED_MODEL,DIMENSIONS,text)
        prior=self.root/'runtime/stage4_usage.sqlite3'
        if prior.exists():
            with readonly(prior) as db:
                cached=db.execute('SELECT vector FROM embedding_cache WHERE cache_key=? AND model=? AND dimensions=?',(key,EMBED_MODEL,DIMENSIONS)).fetchone()
            if cached:
                trace.event('cache_hit',operation='query_embedding',ledger='Stage 4',billed_tokens_this_call=0)
                return EmbeddingBudget.validate(json.loads(cached[0]))
        reservation=(len(text.encode())+256)*EMBED_RATE;request=str(uuid4())
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            cached=db.execute("SELECT response FROM api_requests WHERE cache_key=? AND state='completed'",(key,)).fetchone()
            if cached:return EmbeddingBudget.validate(json.loads(cached[0]))
            rows=db.execute('SELECT state,reserved_usd,actual_usd FROM api_requests').fetchall()
            if any(r[0] not in ('completed','failed_reserved') for r in rows):raise BudgetStop('Unresolved API cost blocks query embeddings')
            if sum((Decimal(r[2] or r[1]) for r in rows),Decimal(0))+reservation>self.target:raise BudgetStop('Stage 5 cumulative spending target would be exceeded')
            db.execute('INSERT INTO api_requests VALUES (?,?,?,?,?,?,?,?,?,?,?)',(request,trace.run_id,'A07_embedding',key,'pending',str(reservation),None,None,None,now(),None))
        trace.event('llm_started',operation='query_embedding',model=EMBED_MODEL,request_id=request,reserved_usd=str(reservation))
        try:
            response=(client or live_embeddings_client(self.root)).embeddings.create(model=EMBED_MODEL,input=[text],dimensions=DIMENSIONS)
            if response.model!=EMBED_MODEL or len(response.data)!=1 or response.data[0].index!=0:raise ValueError('Invalid embedding response')
            vector=EmbeddingBudget.validate(response.data[0].embedding);tokens=response.usage.total_tokens
            if type(tokens)is not int or tokens<0 or tokens>len(text.encode())+256:raise ValueError('Missing or unexpected embedding usage')
        except Exception as exc:
            with connect(self.path) as db:db.execute("UPDATE api_requests SET state='unknown' WHERE request_id=?",(request,))
            trace.event('error',operation='query_embedding',error_type=type(exc).__name__)
            raise BudgetStop('Query embedding request failed; unknown cost blocks further calls') from None
        cost=tokens*EMBED_RATE
        with connect(self.path) as db:
            db.execute("UPDATE api_requests SET state='completed',actual_usd=?,input_tokens=?,output_tokens=0,response=? WHERE request_id=?",(str(cost),tokens,json.dumps(vector),request))
        trace.event('llm_completed',operation='query_embedding',request_id=request,input_tokens=tokens,output_tokens=0,estimated_usd=str(cost))
        return vector
