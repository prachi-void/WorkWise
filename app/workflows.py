"""Demo leave checks and confirmation-bound write actions."""
import json, sqlite3, uuid
from datetime import date, timedelta, datetime, timezone
from typing import TypedDict
from .db import conn, audit

def company_today():
    """Current date for the demo company, whose offices are in India (IST)."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()

class LeaveState(TypedDict, total=False):
    employee_id: str
    leave_type: str
    start: str
    end: str
    result: dict


def evaluate_leave(employee_id, leave_type, start, end):
    """Conservative demo check: holiday exclusions require manual HR review."""
    try:
        a, b = date.fromisoformat(start), date.fromisoformat(end)
    except (ValueError, TypeError):
        return {'eligible': False, 'error': 'Use valid YYYY-MM-DD dates.'}
    if a < company_today():
        return {'eligible': False, 'error': 'Leave start date cannot be in the past (India time).'}
    if b < a or (b-a).days > 366:
        return {'eligible': False, 'error': 'End date must follow start date; maximum span is 367 days.'}
    leave_type = str(leave_type).title()
    if leave_type not in ('Annual','Sick','Casual'):
        return {'eligible': False, 'error': 'Choose Annual, Sick or Casual leave.'}
    with conn() as c:
        row = c.execute('SELECT balance_days FROM leave_balances WHERE employee_id=? AND leave_type=?', (employee_id, leave_type)).fetchone()
        overlap = c.execute("SELECT COUNT(*) FROM leave_requests WHERE employee_id=? AND status IN ('Pending','Approved') AND start_date<=? AND end_date>=?", (employee_id, end, start)).fetchone()[0]
    if row is None:
        return {'eligible': False, 'error': 'No balance found for this employee and leave type.'}
    days = sum((a+timedelta(days=i)).weekday() < 5 for i in range((b-a).days+1))
    balance = row['balance_days']
    errors = []
    if not days: errors.append('No weekdays in selected range.')
    if days > balance: errors.append('Weekday count exceeds the recorded balance.')
    if overlap: errors.append('An existing pending or approved request overlaps these dates.')
    if leave_type == 'Casual' and (b-a).days+1 > 3: errors.append('Casual leave is limited to 3 consecutive days.')
    return {'eligible': not errors, 'weekday_count': days, 'balance': balance, 'errors': errors,
            'review': 'Preliminary only: company holidays, location, approval and other policy rules require HR review.',
            'policy': 'Leave Policy, Annual/Sick/Casual Leave and How to Apply; updated 2026-04-01'}


def run_leave_graph(employee_id, leave_type, start, end):
    from langgraph.graph import StateGraph, START, END
    def validate(state):
        return {'result': evaluate_leave(state['employee_id'], state['leave_type'], state['start'], state['end'])}
    def explain(state):
        result = dict(state['result'])
        result['workflow'] = ['validate dates', 'check balance and overlaps', 'review policy']
        return {'result': result}
    graph = StateGraph(LeaveState)
    graph.add_node('check_balance_policy', validate)
    graph.add_node('explain_result', explain)
    graph.add_edge(START, 'check_balance_policy')
    def route(state):
        return 'explain_result' if state['result'].get('eligible') else 'decline_result'
    def decline(state):
        result = dict(state['result'])
        result['workflow'] = ['validate dates', 'check balance and overlaps', 'request needs changes']
        return {'result': result}
    graph.add_node('decline_result', decline)
    graph.add_conditional_edges('check_balance_policy', route, {'explain_result':'explain_result', 'decline_result':'decline_result'})
    graph.add_edge('decline_result', END)
    graph.add_edge('explain_result', END)
    return graph.compile().invoke({'employee_id': employee_id, 'leave_type': leave_type, 'start': start, 'end': end})['result']


def init_actions():
    with conn() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS demo_actions
          (token TEXT PRIMARY KEY, employee_id TEXT NOT NULL, kind TEXT NOT NULL,
           payload TEXT NOT NULL, status TEXT NOT NULL, result_id INTEGER, created TEXT NOT NULL)''')


def draft_action(employee_id, kind, payload):
    if kind not in ('leave', 'ticket'): raise ValueError('Unsupported action')
    if kind == 'leave':
        result = run_leave_graph(employee_id, payload.get('leave_type',''), payload.get('start',''), payload.get('end',''))
        if not result['eligible']: raise ValueError('; '.join(result.get('errors', []) or [result.get('error','Invalid request')]))
        payload = {k: payload[k] for k in ('leave_type','start','end')}
    else:
        title = str(payload.get('title','')).strip()
        if len(title) < 5 or len(title) > 160: raise ValueError('Ticket title must be 5–160 characters.')
        payload = {'title': title}
    init_actions()
    token = uuid.uuid4().hex
    with conn() as c:
        c.execute('INSERT INTO demo_actions VALUES (?,?,?,?,?,?,?)', (token,employee_id,kind,json.dumps(payload),'draft',None,datetime.now(timezone.utc).isoformat()))
    audit(employee_id, 'action_draft', {'kind': kind})
    return token


def confirm_action(employee_id, token):
    """Only the UI confirmation calls this; atomic and idempotent."""
    init_actions()
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM demo_actions WHERE token=? AND employee_id=?',(token,employee_id)).fetchone()
        if not row: raise ValueError('Draft not found for this employee.')
        if row['status'] == 'submitted': return {'id':row['result_id'], 'kind':row['kind'], 'already_submitted':True}
        if row['status'] != 'draft': raise ValueError('Draft is not active.')
        p=json.loads(row['payload'])
        if row['kind']=='leave':
            # Revalidate current balance and overlaps in the same write transaction.
            balance=c.execute('SELECT balance_days FROM leave_balances WHERE employee_id=? AND leave_type=?',(employee_id,p['leave_type'].title())).fetchone()
            overlap=c.execute("SELECT COUNT(*) FROM leave_requests WHERE employee_id=? AND status IN ('Pending','Approved') AND start_date<=? AND end_date>=?",(employee_id,p['end'],p['start'])).fetchone()[0]
            a,b=date.fromisoformat(p['start']),date.fromisoformat(p['end'])
            if a < company_today():
                raise ValueError('Leave start date is now in the past (India time). Create a new draft.')
            days=sum((a+timedelta(days=i)).weekday()<5 for i in range((b-a).days+1))
            if not balance or balance[0]<days or overlap: raise ValueError('Balance or overlapping leave changed. Create a new draft.')
            cur=c.execute("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,status) VALUES(?,?,?,?,?)",(employee_id,p['leave_type'].title(),p['start'],p['end'],'Pending'))
        else:
            cur=c.execute("INSERT INTO it_tickets(employee_id,title,status,created) VALUES(?,?,?,?)",(employee_id,p['title'],'Open',date.today().isoformat()))
        rid=cur.lastrowid
        c.execute("UPDATE demo_actions SET status='submitted',result_id=? WHERE token=?",(rid,token))
    audit(employee_id,'action_submitted',{'kind':row['kind'],'id':rid})
    return {'id':rid,'kind':row['kind'],'already_submitted':False}
