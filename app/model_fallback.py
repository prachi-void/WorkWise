"""Bounded same-provider fallback for transient failures. Does not execute tools."""
import os, time
from .config import MODEL

class ModelsUnavailable(Exception):
    def __init__(self, attempted, retry_after=None):
        super().__init__('Configured models unavailable')
        self.attempted=attempted
        self.retry_after=retry_after

def model_list():
    raw=os.getenv('GROQ_FALLBACK_MODELS','openai/gpt-oss-120b')
    seen=[]
    for name in [MODEL]+raw.split(','):
        name=name.strip().strip('"\'')
        if name and name not in seen:seen.append(name)
    return seen[:3]

def retry_seconds(exc):
    response=getattr(exc,'response',None)
    headers=getattr(response,'headers',{}) or {}
    try:
        value=float(headers.get('retry-after'))
        return int(value+0.999) if value>0 else None
    except (ValueError,TypeError): return None

def create_with_fallback(client, options, deadline, models=None):
    """Switch only on 429/5xx; authentication and other request errors propagate.
    Responses are not streamed and no tool is executed here, preventing replay.
    """
    attempted=[]; waits=[]
    for name in (models if models is not None else model_list()):
        remaining=deadline-time.monotonic()
        if remaining<=0:break
        attempted.append(name)
        params=dict(options,model=name,timeout=min(float(options.get('timeout',40)),remaining))
        try: return client.chat.completions.create(**params),name,attempted
        except Exception as exc:
            status=getattr(exc,'status_code',None)
            if status != 429 and not (isinstance(status,int) and 500<=status<=599):raise
            wait=retry_seconds(exc)
            if wait is not None:waits.append(wait)
    raise ModelsUnavailable(attempted,min(waits) if waits else None)
