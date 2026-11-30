"""Demo local MCP HR server: identity fixed by launching application, not tool args."""
import os
from mcp.server.fastmcp import FastMCP
from app.db import conn
server=FastMCP('Acme demo HR')

def identity():
    employee_id=os.environ.get('ACME_SESSION_EMPLOYEE_ID','')
    with conn() as c:
        if not c.execute('SELECT 1 FROM employees WHERE id=?',(employee_id,)).fetchone():
            raise ValueError('Employee session missing or invalid')
    return employee_id

@server.tool()
def get_my_leave_balance() -> list:
    """Read leave balances for the employee bound to this local process."""
    with conn() as c:
        return [dict(r) for r in c.execute('SELECT leave_type,balance_days FROM leave_balances WHERE employee_id=?',(identity(),))]

@server.tool()
def get_my_leave_requests() -> list:
    """Read leave requests for the employee bound to this local process."""
    with conn() as c:
        return [dict(r) for r in c.execute('SELECT leave_type,start_date,end_date,status FROM leave_requests WHERE employee_id=?',(identity(),))]

if __name__ == '__main__': server.run(transport='stdio')
