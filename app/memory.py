"""Per-employee long-term memory (stored in the company DB). Users can view/delete it."""
import datetime
from .db import conn
from .guardrails import check_memory_note

MAX_NOTES = 20

def get_notes(employee_id):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, note, created FROM memories WHERE employee_id=? ORDER BY id DESC LIMIT ?", (employee_id, MAX_NOTES))]

def add_note(employee_id, note):
    if not check_memory_note(note):
        return False
    with conn() as c:
        c.execute("INSERT INTO memories(employee_id, note, created) VALUES (?,?,?)",
                  (employee_id, note.strip(), datetime.date.today().isoformat()))
    return True

def delete_note(employee_id, note_id):
    with conn() as c:
        c.execute("DELETE FROM memories WHERE id=? AND employee_id=?", (note_id, employee_id))

def clear(employee_id):
    with conn() as c:
        c.execute("DELETE FROM memories WHERE employee_id=?", (employee_id,))
