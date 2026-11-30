"""Set one local demo employee password without resetting other data."""
import getpass
from app.auth import create_credentials
from app.db import conn

def main():
    with conn() as c:
        employees=c.execute('SELECT id,name,email FROM employees ORDER BY id').fetchall()
    for e in employees: print(f"{e['id']} | {e['name']} | {e['email']}")
    employee_id=input('Employee ID to set up: ').strip().upper()
    first=getpass.getpass('New password (12+ characters): ')
    second=getpass.getpass('Confirm password: ')
    if first!=second:print('Passwords do not match.');return
    try:create_credentials(employee_id,first);print('Demo login set. Repeat for other users as needed.')
    except ValueError as e: print(e)
if __name__=='__main__':main()
