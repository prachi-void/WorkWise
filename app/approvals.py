"""Transactional demo manager approvals and in-app notifications."""
from datetime import date, timedelta, datetime, timezone
from .db import conn, audit

def init_notifications():
    with conn() as c: c.execute('CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,employee_id TEXT NOT NULL,message TEXT NOT NULL,created TEXT NOT NULL)')

def manager_inbox(manager_id):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT l.id,e.name,l.leave_type,l.start_date,l.end_date,l.status FROM leave_requests l JOIN employees e ON e.id=l.employee_id JOIN employees m ON m.id=e.manager_id WHERE e.manager_id=? AND m.role='manager' AND l.status='Pending' ORDER BY l.id",(manager_id,))]

def decide(manager_id,request_id,decision):
    if decision not in ('Approved','Rejected'): raise ValueError('Invalid decision')
    init_notifications()
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute("SELECT l.* FROM leave_requests l JOIN employees e ON e.id=l.employee_id JOIN employees m ON m.id=e.manager_id WHERE l.id=? AND e.manager_id=? AND m.role='manager'",(request_id,manager_id)).fetchone()
        if not row: raise ValueError('Request not found or not authorized.')
        if row['status']!='Pending': raise ValueError('Request already decided.')
        if decision=='Approved':
            a,b=date.fromisoformat(row['start_date']),date.fromisoformat(row['end_date'])
            days=sum((a+timedelta(days=i)).weekday()<5 for i in range((b-a).days+1))
            bal=c.execute('SELECT rowid,balance_days FROM leave_balances WHERE employee_id=? AND leave_type=?',(row['employee_id'],row['leave_type'])).fetchone()
            if not bal or days<1 or bal['balance_days']<days: raise ValueError('Insufficient balance; request remains pending.')
            c.execute('UPDATE leave_balances SET balance_days=balance_days-? WHERE rowid=?',(days,bal['rowid']))
        c.execute('UPDATE leave_requests SET status=? WHERE id=? AND status=?',(decision,request_id,'Pending'))
        c.execute('INSERT INTO notifications(employee_id,message,created) VALUES (?,?,?)',(row['employee_id'],f"Leave request #{request_id} was {decision.lower()}.",datetime.now(timezone.utc).isoformat()))
    audit(manager_id,'leave_decision',{'request_id':request_id,'decision':decision})

def notifications(employee_id):
    init_notifications()
    with conn() as c:return [dict(r) for r in c.execute('SELECT message,created FROM notifications WHERE employee_id=? ORDER BY id DESC LIMIT 20',(employee_id,))]
