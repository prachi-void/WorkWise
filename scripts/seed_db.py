"""Creates a fake company database (SQLite). Run: python -m scripts.seed_db"""
import os, sqlite3
from app.config import DB_PATH

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
c = sqlite3.connect(DB_PATH)

c.executescript("""
CREATE TABLE employees(id TEXT PRIMARY KEY, name TEXT, email TEXT, department TEXT, title TEXT,
                       location TEXT, manager_id TEXT, role TEXT);   -- role: employee | manager | hr
CREATE TABLE leave_balances(employee_id TEXT, leave_type TEXT, balance_days REAL);
CREATE TABLE leave_requests(id INTEGER PRIMARY KEY, employee_id TEXT, leave_type TEXT,
                            start_date TEXT, end_date TEXT, status TEXT);
CREATE TABLE expenses(id INTEGER PRIMARY KEY, employee_id TEXT, expense_date TEXT, category TEXT,
                      amount_inr REAL, status TEXT);
CREATE TABLE it_tickets(id INTEGER PRIMARY KEY, employee_id TEXT, title TEXT, status TEXT, created TEXT);
CREATE TABLE memories(id INTEGER PRIMARY KEY, employee_id TEXT, note TEXT, created TEXT);
CREATE TABLE audit_log(id INTEGER PRIMARY KEY, ts TEXT, employee_id TEXT, event TEXT, detail TEXT);
""")

c.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?,?)", [
    ("E001", "Priya Sharma",  "priya.sharma@acme.example",  "Engineering", "Software Engineer",        "Bengaluru", "E002", "employee"),
    ("E002", "Rahul Verma",   "rahul.verma@acme.example",   "Engineering", "Engineering Manager",      "Bengaluru", "E005", "manager"),
    ("E003", "Anita Desai",   "anita.desai@acme.example",   "HR",          "HR Manager",               "Mumbai",    "E005", "hr"),
    ("E004", "Karan Mehta",   "karan.mehta@acme.example",   "Sales",       "Account Executive",        "Delhi",     "E006", "employee"),
    ("E005", "Meera Iyer",    "meera.iyer@acme.example",    "Engineering", "VP Engineering",           "Bengaluru", None,   "manager"),
    ("E006", "Sanjay Rao",    "sanjay.rao@acme.example",    "Sales",       "Sales Head",               "Delhi",     None,   "manager"),
    ("E007", "Neha Kulkarni", "neha.kulkarni@acme.example", "Engineering", "Senior Software Engineer", "Pune",      "E002", "employee"),
])

balances = {"E001": (11, 5, 4), "E002": (14, 8, 6), "E003": (9, 7, 2), "E004": (6, 3, 1),
            "E005": (16, 8, 5), "E006": (12, 6, 3), "E007": (7, 2, 0)}
for eid, (a, s, ca) in balances.items():
    c.executemany("INSERT INTO leave_balances VALUES (?,?,?)",
                  [(eid, "Annual", a), (eid, "Sick", s), (eid, "Casual", ca)])

c.executemany("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,status) VALUES (?,?,?,?,?)", [
    ("E001", "Annual", "2026-12-22", "2026-12-26", "Approved"),
    ("E001", "Casual", "2026-10-02", "2026-10-02", "Approved"),
    ("E007", "Annual", "2026-12-15", "2026-12-19", "Pending"),
    ("E004", "Sick",   "2026-11-10", "2026-11-11", "Approved"),
])

c.executemany("INSERT INTO expenses(employee_id,expense_date,category,amount_inr,status) VALUES (?,?,?,?,?)", [
    ("E001", "2026-11-05", "Travel",        4200, "Approved"),
    ("E001", "2026-11-18", "Meals",         1350, "Pending"),
    ("E001", "2026-09-30", "Internet",      1000, "Paid"),
    ("E004", "2026-11-12", "Client dinner", 3800, "Pending"),
])

c.executemany("INSERT INTO it_tickets(employee_id,title,status,created) VALUES (?,?,?,?)", [
    ("E001", "VPN disconnects every hour",  "In Progress", "2026-11-20"),
    ("E001", "Request for second monitor",  "Closed",      "2026-10-11"),
    ("E007", "Laptop battery draining fast","Open",        "2026-11-25"),
])

# Sensitive table the assistant gets NO tool for (least privilege demo)
c.execute("CREATE TABLE salaries(employee_id TEXT, monthly_inr REAL)")
c.executemany("INSERT INTO salaries VALUES (?,?)", [("E001", 150000), ("E002", 260000), ("E003", 210000)])

c.commit(); c.close()
print("Seeded", DB_PATH)
