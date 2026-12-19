"""Durable conservative request reservations; no automatic retry or unknown pricing."""
import hashlib
import json
from decimal import Decimal
from uuid import uuid4
from langchain_core.messages import AIMessage
from ontoweave.repository import connect
from ontoweave.contracts import now

MODEL = 'gpt-4.1-mini'
PRICE_URL = 'https://developers.openai.com/api/docs/models/gpt-4.1-mini'
PRICE_CHECKED = '2026-12-18'
INPUT_RATE = Decimal('0.40') / 1_000_000
OUTPUT_RATE = Decimal('1.60') / 1_000_000


class BudgetStop(RuntimeError):
    pass


class Budget:
    def __init__(self, path, target='0.50', *, allow_parallel=False, label='Stage 2', price_checked=PRICE_CHECKED, max_input=64000):
        self.path = path
        self.target = Decimal(str(target))
        self.allow_parallel, self.label = allow_parallel, label
        self.price_checked=price_checked
        if not 8192<=max_input<=100000:raise ValueError('Input reservation bound must be 8192..100000')
        self.max_input=max_input
        path.parent.mkdir(parents=True,exist_ok=True)
        if not 0 < self.target <= Decimal('0.50'):
            raise ValueError('Stage 2 target must be positive and at most $0.50')
        with connect(path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS api_requests (
                request_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, agent_id TEXT NOT NULL,
                cache_key TEXT NOT NULL, state TEXT NOT NULL, reserved_usd TEXT NOT NULL,
                actual_usd TEXT, input_tokens INTEGER, output_tokens INTEGER,
                timestamp TEXT NOT NULL, response TEXT)''')

    def invoke(self, runnable, messages, schema, max_output, store):
        # UTF-8 byte count bounds text token count conservatively. Additional
        # envelope allowance covers chat framing and tool/JSON-schema overhead.
        request = dict(messages=[m.model_dump(mode='json') for m in messages], schema=schema,
                       model=MODEL, max_output=max_output, prompt_version='stage2-v1')
        serialized = json.dumps(request, ensure_ascii=False, sort_keys=True)
        upper_input = len(serialized.encode()) + 8192
        if upper_input > self.max_input:
            raise BudgetStop('Input byte/token reservation exceeds configured limit; narrow the request')
        reserved = upper_input*INPUT_RATE + max_output*OUTPUT_RATE
        key = hashlib.sha256(serialized.encode()).hexdigest()
        request_id = str(uuid4())
        cached_response = None
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            cached = db.execute("SELECT response,input_tokens,output_tokens FROM api_requests WHERE cache_key=? AND state='completed' LIMIT 1", (key,)).fetchone()
            if cached:
                cached_response = AIMessage.model_validate_json(cached[0])
            else:
                rows=db.execute('SELECT state,reserved_usd,actual_usd FROM api_requests').fetchall()
                if any(r[0]=='unknown' or (r[0]=='pending' and not self.allow_parallel) for r in rows):
                    raise BudgetStop('Unresolved API request cost; reconcile before further paid calls')
                spent=sum((Decimal(r[2] if r[2] is not None else r[1]) for r in rows),Decimal(0))
                if spent+reserved > self.target:
                    raise BudgetStop(self.label+' cumulative estimated spending target would be exceeded')
                db.execute('INSERT INTO api_requests VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                    (request_id,store.run_id,store.agent_id,key,'pending',str(reserved),None,None,None,now(),None))
        if cached_response is not None:
            store.event('cache_hit',request_key=key, billed_tokens_this_call=0)
            return cached_response
        store.event('llm_started',request_id=request_id,model=MODEL,reserved_usd=str(reserved),max_output_tokens=max_output)
        try:
            response=runnable.invoke(messages, config={'callbacks':[]})
        except Exception as exc:
            with connect(self.path) as db:
                db.execute("UPDATE api_requests SET state='unknown' WHERE request_id=?", (request_id,))
            store.event('error',operation='llm',error_type=type(exc).__name__,request_id=request_id)
            raise BudgetStop('API call failed; charge is uncertain and further paid calls are blocked') from None
        usage=response.usage_metadata or {}
        incoming,outgoing=usage.get('input_tokens'),usage.get('output_tokens')
        if type(incoming) is not int or type(outgoing) is not int:
            with connect(self.path) as db:
                db.execute("UPDATE api_requests SET state='unknown' WHERE request_id=?", (request_id,))
            raise BudgetStop('Missing usage metadata; cannot establish cost')
        cost=incoming*INPUT_RATE + outgoing*OUTPUT_RATE  # Ignore cache discount conservatively.
        with connect(self.path) as db:
            db.execute("UPDATE api_requests SET state='completed',actual_usd=?,input_tokens=?,output_tokens=?,response=? WHERE request_id=?",
                (str(cost),incoming,outgoing,response.model_dump_json(),request_id))
        store.event('llm_completed',request_id=request_id,input_tokens=incoming,output_tokens=outgoing,
                    estimated_usd=str(cost),finish_reason=response.response_metadata.get('finish_reason'))
        if incoming>upper_input or outgoing>max_output:
            raise BudgetStop('API usage exceeded reserved token limits; stop and inspect')
        return response

    def totals(self):
        with connect(self.path) as db:
            rows=db.execute('SELECT agent_id,state,input_tokens,output_tokens,actual_usd,reserved_usd FROM api_requests').fetchall()
        return dict(requests=len(rows), input_tokens=sum(r[2] or 0 for r in rows),
            output_tokens=sum(r[3] or 0 for r in rows),
            estimated_usd=str(sum((Decimal(r[4] or r[5]) for r in rows),Decimal(0))),
            unresolved=sum(r[1]!='completed' for r in rows),price_source=PRICE_URL,price_checked=self.price_checked)
