"""Local password login for demo only; not enterprise SSO."""
import hashlib,hmac,secrets,time
from .db import conn
from collections import defaultdict,deque

_attempts=defaultdict(deque)
def init_auth():
    with conn() as c: c.execute('CREATE TABLE IF NOT EXISTS demo_credentials (employee_id TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL)')
def hash_password(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),310000).hex()
def create_credentials(employee_id,password):
    if len(password)<12:raise ValueError('Use at least 12 characters.')
    init_auth(); salt=secrets.token_hex(16)
    with conn() as c:
        if not c.execute('SELECT 1 FROM employees WHERE id=?',(employee_id,)).fetchone():raise ValueError('Unknown employee')
        c.execute('INSERT OR REPLACE INTO demo_credentials VALUES (?,?,?)',(employee_id,salt,hash_password(password,salt)))
def authenticate(email,password):
    init_auth(); key=email.strip().lower(); now=time.monotonic(); q=_attempts[key]
    while q and q[0] < now-60:q.popleft()
    if len(q)>=5:return None
    q.append(now)
    with conn() as c:row=c.execute('SELECT e.*, d.salt,d.password_hash FROM employees e JOIN demo_credentials d ON d.employee_id=e.id WHERE lower(e.email)=?',(key,)).fetchone()
    if not row:
        hash_password(password,'00'*16);return None
    if not hmac.compare_digest(hash_password(password,row['salt']),row['password_hash']):return None
    q.clear(); result=dict(row);result.pop('salt');result.pop('password_hash');return result
