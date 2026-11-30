"""Policy retrieval: lexical baseline plus optional vector/lexical rank fusion."""
import re, glob, os, hashlib, json, math
from datetime import datetime, timezone, timedelta
from .config import POLICY_DIR, CHROMA_DIR, DATA_DIR
STOP=set('the a an of to in on for and or is are be do does can i my me how what when where who with at by it this that'.split())
def _tok(s):
    words=re.findall(r'[a-z0-9]+',s.lower())
    return [w[:-1] if len(w)>5 and w.endswith('s') and not w.endswith('ss') else w for w in words if w not in STOP]
def hash_embedding(text):
    """Offline normalized token-hash vector; not a semantic embedding."""
    vec=[0.0]*512
    for token in _tok(text):
        digest=hashlib.sha256(token.encode()).digest()
        index=int.from_bytes(digest[:4],'big')%len(vec)
        vec[index]+=1.0 if digest[4]&1 else -1.0
    norm=math.sqrt(sum(v*v for v in vec)) or 1.0
    return [v/norm for v in vec]

def load_chunks():
    path=os.path.join(DATA_DIR,'policy_history.json')
    if not os.path.exists(path):
        from scripts.create_history import build
        build()
    with open(path,encoding='utf8') as f:
        records=json.load(f)
    from scripts.create_history import sync_database
    sync_database(records)
    return records

def rewrite_followup(query,history):
    # Resolve short follow-ups without sending conversation history to external services.
    if re.match(r'\s*(and|what about|how about|and for)\b',query,re.I):
        previous=next((m.get('content','') for m in reversed(history or []) if m.get('role')=='user'),'')
        if previous: return previous[:300]+' '+query
    return query

class Retriever:
    def __init__(self):
        self.chunks=load_chunks(); self.col=None; self.backend='keyword'; self.hashed=False
        if os.getenv('USE_CHROMA','1')=='1':
            try:
                import chromadb
                client=chromadb.PersistentClient(path=CHROMA_DIR)
                col=client.get_or_create_collection('policies_history_v1')
                existing=col.get(include=['documents','metadatas'])
                current={c['id']:(c['text'],c['doc'],c['section'],c['updated']) for c in self.chunks}
                stored={i:(d,m.get('doc'),m.get('section'),m.get('updated')) for i,d,m in zip(existing['ids'],existing['documents'],existing['metadatas'])}
                if current!=stored:
                    client.delete_collection('policies_history_v1'); col=client.create_collection('policies_history_v1')
                    if self.chunks: col.add(ids=[c['id'] for c in self.chunks],documents=[c['text'] for c in self.chunks],metadatas=[{k:c[k] for k in ('doc','section','updated','policy_id','version','effective_from','effective_to')} for c in self.chunks])
                self.col=col; self.backend='hybrid'
            except Exception as e:
                try:
                    import chromadb
                    client=chromadb.PersistentClient(path=CHROMA_DIR)
                    col=client.get_or_create_collection('policies_history_hash_v1',embedding_function=None)
                    existing=col.get(include=['documents','metadatas'])
                    expected={c['id']:(c['text'],c['doc'],c['section'],c['updated']) for c in self.chunks}
                    actual={i:(d,m.get('doc'),m.get('section'),m.get('updated')) for i,d,m in zip(existing['ids'],existing['documents'],existing['metadatas'])}
                    if expected!=actual:
                        client.delete_collection('policies_history_hash_v1')
                        col=client.create_collection('policies_history_hash_v1',embedding_function=None)
                        if self.chunks: col.add(ids=[c['id'] for c in self.chunks],documents=[c['text'] for c in self.chunks],embeddings=[hash_embedding(c['text']) for c in self.chunks],metadatas=[{k:c[k] for k in ('doc','section','updated','policy_id','version','effective_from','effective_to')} for c in self.chunks])
                    self.col=col; self.backend='hybrid-hashed'; self.hashed=True
                    print('[retriever] Semantic embedding unavailable; using offline hashed vectors.')
                except Exception as fallback:
                    print(f'[retriever] Chroma unavailable ({type(fallback).__name__}); using keyword search')
    def search(self,query,k=4,mode='hybrid'):
        years=re.findall(r'\b(20\d{2})\b',query)
        year=years[-1] if years else str(datetime.now(timezone(timedelta(hours=5,minutes=30))).year)
        eligible=[c for c in self.chunks if c.get('version')==year]
        q=set(_tok(query)); scored=[]
        if not q:return []
        for c in eligible:
            words=_tok(c['doc']+' '+c['section']+' '+c['text']); head=set(_tok(c['doc']+' '+c['section']))
            score=sum(w in q for w in words)+3*len(q & head)
            if score: scored.append((score,c))
        scored.sort(key=lambda x:-x[0]); lexical=[c for _,c in scored]
        # Lexical baseline remains available for before/after evaluation.
        ranks={c['id']:1/(60+i) for i,c in enumerate(lexical,1)}
        if self.col and mode!='keyword':
            try:
                r=self.col.query(**({'query_embeddings':[hash_embedding(query)]} if self.hashed else {'query_texts':[query]}),n_results=min(max(k*3,8),len(eligible)),where={'version':year},include=['distances']) if eligible else {'ids':[[]], 'distances':[[]]}
                threshold=float(os.getenv('CHROMA_MAX_DISTANCE','1.0'))
                for i,(cid,distance) in enumerate(zip(r['ids'][0],r['distances'][0]),1):
                    if distance<=threshold:ranks[cid]=ranks.get(cid,0)+1/(60+i)
            except Exception: pass
        by_id={c['id']:c for c in self.chunks}
        ordered=sorted(ranks,key=lambda cid:-ranks[cid])[:k]
        return [{key:by_id[cid][key] for key in ('doc','section','updated','text','version','effective_from','effective_to')} for cid in ordered]
