"""Persist demo chat turns per employee; model context is a bounded recent window."""
from datetime import datetime, timezone
from .db import conn
from .guardrails import check_input, redact_pii

CONTEXT_TURNS = 10
DISPLAY_TURNS = 100

def _init():
    with conn() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            user_text TEXT NOT NULL,
            assistant_text TEXT NOT NULL,
            include_context INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )''')
        c.execute('CREATE INDEX IF NOT EXISTS idx_chat_employee_id ON chat_turns(employee_id,id)')

def save_turn(employee, prompt, answer, info):
    """Store a redacted turn; rejected input and failed turns never enter model context."""
    _init()
    verdict=check_input(prompt,employee)
    blocked=bool(info.get('blocked'))
    # Do not persist raw rejected/sensitive prompts. PII regexes are best-effort only.
    user_text=verdict.text if verdict.allowed and not blocked else '[Message not saved]'
    assistant_text,_=redact_pii(str(answer))
    with conn() as c:
        c.execute('INSERT INTO chat_turns(employee_id,user_text,assistant_text,include_context,created_at) VALUES(?,?,?,?,?)',
                  (employee['id'],user_text,assistant_text,int(verdict.allowed and not blocked),datetime.now(timezone.utc).isoformat()))

def load_turns(employee_id, limit=DISPLAY_TURNS, context_only=False):
    _init()
    limit=max(1,min(int(limit),DISPLAY_TURNS))
    with conn() as c:
        rows=c.execute('SELECT user_text,assistant_text FROM chat_turns WHERE employee_id=? AND (?=0 OR include_context=1) ORDER BY id DESC LIMIT ?',
                       (employee_id,int(context_only),limit)).fetchall()
    return [dict(row) for row in reversed(rows)]

def load_messages(employee_id, limit=DISPLAY_TURNS, context_only=False):
    messages=[]
    for turn in load_turns(employee_id,limit,context_only):
        messages.extend([{'role':'user','content':turn['user_text']}, {'role':'assistant','content':turn['assistant_text']}])
    return messages

def model_context(employee_id):
    return load_messages(employee_id,limit=CONTEXT_TURNS,context_only=True)

def clear(employee_id):
    _init()
    with conn() as c:c.execute('DELETE FROM chat_turns WHERE employee_id=?',(employee_id,))
