import sqlite3, json, datetime
from .config import DB_PATH

def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def audit(employee_id, event, detail):
    """Append-only audit trail of everything the assistant does."""
    with conn() as c:
        c.execute("INSERT INTO audit_log(ts, employee_id, event, detail) VALUES (?,?,?,?)",
                  (datetime.datetime.utcnow().isoformat(), employee_id, event, json.dumps(detail, default=str)[:4000]))
