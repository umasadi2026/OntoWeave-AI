"""Bounded embedding calls with durable reservations, exact usage and replay cache."""
import json,math
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from dotenv import dotenv_values
from ontoweave.repository import connect
from ontoweave.contracts import now
from ontoweave.sources import stable_id
from ontoweave.publication_plan import EMBED_MODEL,DIMENSIONS

RATE=Decimal('0.02')/1_000_000
PRICE_URL='https://developers.openai.com/api/docs/models/text-embedding-3-small'
PRICE_CHECKED='2026-12-19'


def live_embeddings_client(root):
    from openai import OpenAI
    settings=dotenv_values(Path(root)/'.env')
    key=settings.get('OPENAI_API_KEY')
    if not key:raise ValueError('Embedding credential is missing')
    return OpenAI(api_key=key,base_url='https://api.openai.com/v1',max_retries=0,timeout=90)


class EmbeddingBudget:
    def __init__(self,root,target='0.50'):
        self.path=Path(root)/'runtime/stage4_usage.sqlite3';self.path.parent.mkdir(parents=True,exist_ok=True)
        self.target=Decimal(str(target))
        if not Decimal(0)<self.target<=Decimal('0.50'):raise ValueError('Stage 4 target must be positive and at most $0.50')
        with connect(self.path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS embedding_requests(request_id TEXT PRIMARY KEY,publication_version TEXT NOT NULL,
                    state TEXT NOT NULL,reserved_usd TEXT NOT NULL,actual_usd TEXT,input_tokens INTEGER,input_hash TEXT NOT NULL,created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS embedding_cache(cache_key TEXT PRIMARY KEY,model TEXT NOT NULL,dimensions INTEGER NOT NULL,vector TEXT NOT NULL);
            ''')

    @staticmethod
    def validate(vector):
        if len(vector)!=DIMENSIONS or any(type(v) not in (int,float) or not math.isfinite(v) for v in vector) or not any(v!=0 for v in vector):
            raise ValueError('Embedding dimensions, values or norm are invalid')
        return vector

    def embed(self,texts,version,client):
        if not texts or len(texts)>128 or any(not isinstance(t,str) or not t.strip() or len(t.encode())>8192 for t in texts):
            raise ValueError('Embedding input exceeds text/batch bounds')
        keys=[stable_id('embedding',EMBED_MODEL,DIMENSIONS,t) for t in texts];cached={}
        with connect(self.path) as db:
            for key in keys:
                row=db.execute('SELECT vector FROM embedding_cache WHERE cache_key=? AND model=? AND dimensions=?',(key,EMBED_MODEL,DIMENSIONS)).fetchone()
                if row:cached[key]=self.validate(json.loads(row[0]))
        missing=list(dict.fromkeys(k for k in keys if k not in cached))
        if not missing:return [cached[k] for k in keys]
        originals={k:t for k,t in zip(keys,texts)};inputs=[originals[k] for k in missing]
        upper=sum(len(t.encode()) for t in inputs)+2048
        if upper>100000:raise ValueError('Embedding reservation exceeds input bound')
        reserve=upper*RATE;request_id='embedding-'+uuid4().hex
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            prior=db.execute('SELECT state,reserved_usd,actual_usd FROM embedding_requests').fetchall()
            if any(r[0]!='completed' for r in prior):raise ValueError('Unresolved embedding charge; further paid calls blocked')
            spent=sum((Decimal(r[2] or r[1]) for r in prior),Decimal(0))
            if spent+reserve>self.target:raise ValueError('Stage 4 cumulative spending ceiling exceeded')
            db.execute('INSERT INTO embedding_requests VALUES (?,?,?,?,?,?,?,?)',(request_id,version,'pending',str(reserve),None,None,stable_id('embedding_batch',inputs),now()))
        try:
            response=client.embeddings.create(model=EMBED_MODEL,input=inputs,dimensions=DIMENSIONS,encoding_format='float')
        except Exception:
            with connect(self.path) as db:db.execute('UPDATE embedding_requests SET state=? WHERE request_id=?',('unknown',request_id))
            raise ValueError('Embedding call failed; charge unknown, stop without retry') from None
        tokens=getattr(getattr(response,'usage',None),'total_tokens',None)
        if type(tokens) is not int or tokens<0:
            with connect(self.path) as db:db.execute('UPDATE embedding_requests SET state=? WHERE request_id=?',('unknown',request_id))
            raise ValueError('Embedding usage missing; further calls blocked')
        cost=tokens*RATE
        with connect(self.path) as db:db.execute('UPDATE embedding_requests SET state=?,actual_usd=?,input_tokens=? WHERE request_id=?',('completed',str(cost),tokens,request_id))
        if tokens>upper:raise ValueError('Embedding usage exceeded reserved token bounds')
        if response.model!=EMBED_MODEL or len(response.data)!=len(inputs):raise ValueError('Embedding model/response mismatch')
        ordered=sorted(response.data,key=lambda d:d.index)
        if [d.index for d in ordered]!=list(range(len(inputs))):raise ValueError('Embedding result indices invalid')
        vectors=[self.validate(d.embedding) for d in ordered]
        with connect(self.path) as db:
            for key,vector in zip(missing,vectors):db.execute('INSERT OR IGNORE INTO embedding_cache VALUES (?,?,?,?)',(key,EMBED_MODEL,DIMENSIONS,json.dumps(vector)))
        cached.update(zip(missing,vectors))
        return [cached[k] for k in keys]

    def totals(self):
        with connect(self.path) as db:rows=db.execute('SELECT state,input_tokens,actual_usd,reserved_usd FROM embedding_requests').fetchall()
        return dict(requests=len(rows),input_tokens=sum(r[1] or 0 for r in rows),estimated_usd=str(sum((Decimal(r[2] or r[3]) for r in rows),Decimal(0))),
            unresolved=sum(r[0]!='completed' for r in rows),model=EMBED_MODEL,dimensions=DIMENSIONS,price_source=PRICE_URL,price_checked=PRICE_CHECKED)
