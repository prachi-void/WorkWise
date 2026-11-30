import time
from .config import LLM_TIMEOUT_S

def log(msg):
    """Progress lines appear in the terminal where you ran streamlit."""
    print(time.strftime("%H:%M:%S"), "[assistant]", msg, flush=True)

def make_client():
    """Gemini client with a hard request timeout and no hidden SDK retries."""
    from google import genai
    from google.genai import types
    kw = {"timeout": int(LLM_TIMEOUT_S * 1000)}
    try:
        opts = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1), **kw)
    except Exception:
        opts = types.HttpOptions(**kw)
    return genai.Client(http_options=opts)
