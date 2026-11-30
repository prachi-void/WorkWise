import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=False)
DATA_DIR = os.path.join(BASE_DIR, "data")
POLICY_DIR = os.path.join(DATA_DIR, "policies")
CHROMA_DIR = os.path.join(DATA_DIR, "chroma")
DB_PATH = os.path.join(DATA_DIR, "company.db")

PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower()
MODEL = (os.getenv("GROQ_MODEL", "openai/gpt-oss-20b") if PROVIDER == "groq"
         else os.getenv("MODEL", "gemini-3.8-flash"))
ENABLE_WEB_SEARCH = os.getenv("ENABLE_WEB_SEARCH", "1") == "1"
# WEB_MODE=open      -> general web search (holidays, laws, general knowledge)
# WEB_MODE=allowlist -> only the government domains below (stricter, safer)
WEB_MODE = os.getenv("WEB_MODE", "open")
# Used only in allowlist mode
WEB_ALLOWED_DOMAINS = ["labour.gov.in", "incometax.gov.in", "epfindia.gov.in", "mca.gov.in"]

RATE_LIMIT_PER_MIN = 10
MAX_INPUT_CHARS = 2000

# Reliability: nothing should ever "think" forever
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "40"))        # per Gemini request
TOTAL_DEADLINE_S = float(os.getenv("TOTAL_DEADLINE_S", "90"))  # whole question
MAX_WEB_SEARCHES = 2                                            # per question

USE_MCP_POLICY = os.getenv("USE_MCP_POLICY", "0") == "1"

USE_MCP_HR = os.getenv("USE_MCP_HR", "0") == "1"
