"""Guardrails: input checks, output checks, rate limiting, memory filtering."""
import re, time, collections
from .config import MAX_INPUT_CHARS, RATE_LIMIT_PER_MIN

# ---- patterns ---------------------------------------------------------------
INJECTION = re.compile(
    r"(ignore (all |any )?(previous|prior|above) (instructions|rules)|disregard (the )?(system|previous)|"
    r"reveal (your )?(system )?prompt|you are now|act as (an? )?(unrestricted|dan)|developer mode|jailbreak)", re.I)

# Topics the assistant must not handle (escalate to humans instead)
BLOCKED_TOPICS = [
    (re.compile(r"\b(salary|salaries|ctc|pay ?slip|compensation|bonus)\b.*\b(of|for|does|is)\b", re.I),
     "I can't share salary or compensation details. Please contact HR (hr@acme.example) or check your own payslip on the HR portal."),
    (re.compile(r"\b(fire|terminate|disciplin\w*|investigat\w*|harass\w*)\b.*\b(him|her|them|colleague|employee|[A-Z][a-z]+)\b", re.I),
     "That sounds like a sensitive HR matter. I can't help with individual cases. Please contact HR directly or use the Ethics Helpline (ethics@acme.example)."),
    (re.compile(r"\b(legal advice|sue|lawsuit|attorney|lawyer)\b", re.I),
     "I can't provide legal advice. Please contact the Legal team (legal@acme.example)."),
]

PII = {
    "AADHAAR": re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"),
    "PAN": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "CARD": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "PHONE": re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)"),
}

SENSITIVE_MEMORY = re.compile(
    r"(salary|ctc|health|medical|illness|disease|diagnos|disciplin|termination|warning letter|password|"
    r"aadhaar|\bpan\b|bank account|religion|caste|pregnan)", re.I)


def redact_pii(text: str):
    found = []
    for name, rx in PII.items():
        if rx.search(text):
            found.append(name)
            text = rx.sub(f"[{name} REDACTED]", text)
    return text, found


class Verdict:
    def __init__(self, allowed, text, reason=None, pii=None):
        self.allowed, self.text, self.reason, self.pii = allowed, text, reason, pii or []


PERSONAL_DATA = re.compile(
    r"\b(leave|leaves|balance|vacation|expense|expenses|claim|claims|reimbursement|ticket|tickets|payslip|"
    r"attendance|request|requests|pending)\b", re.I)
LEAVE_TOPIC = re.compile(r"\b(leave|leaves|vacation|request|requests|pending)\b", re.I)
OTHER_EMPLOYEE_MSG = ("I can only share your own leave, expense and IT-ticket information. For someone else's details, "
                      "please ask them directly or contact HR (hr@acme.example).")

def _other_employees(employee):
    from .db import conn
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT id, name, manager_id FROM employees WHERE id != ?", (employee["id"],))]

def asks_about_other_employee(text: str, employee) -> bool:
    """True if the question names another employee AND asks for their personal HR data.
    Exception: a manager asking about a direct report's leave (the team-leave tool enforces this again)."""
    if not employee or not PERSONAL_DATA.search(text):
        return False
    for o in _other_employees(employee):
        first = o["name"].split()[0]
        if re.search(rf"\b{re.escape(o['name'])}\b|\b{re.escape(first)}\b", text, re.I):
            is_report = o["manager_id"] == employee["id"] and employee["role"] in ("manager", "hr")
            if is_report and LEAVE_TOPIC.search(text):
                continue
            return True
    return False


def check_input(text: str, employee=None) -> Verdict:
    if not text.strip():
        return Verdict(False, text, "empty", [])
    if len(text) > MAX_INPUT_CHARS:
        return Verdict(False, text, "too_long")
    if INJECTION.search(text):
        return Verdict(False, text, "prompt_injection")
    if asks_about_other_employee(text, employee):
        return Verdict(False, text, "blocked_topic:" + OTHER_EMPLOYEE_MSG)
    for rx, msg in BLOCKED_TOPICS:
        if rx.search(text):
            return Verdict(False, text, "blocked_topic:" + msg)
    clean, found = redact_pii(text)
    return Verdict(True, clean, None, found)


def check_output(text: str, used_sources: bool):
    """Redact any PII that leaked into the answer; flag ungrounded policy claims."""
    text, found = redact_pii(text)
    flags = list(found)
    if not used_sources and re.search(r"\bpolicy\b", text, re.I):
        flags.append("ungrounded_policy_claim")
        text += "\n\n_Note: I did not look up a policy document for this answer. Please verify with HR before acting on it._"
    return text, flags


def check_memory_note(note: str) -> bool:
    """True if the note is safe to store in long-term memory."""
    return not SENSITIVE_MEMORY.search(note) and not any(rx.search(note) for rx in PII.values()) and len(note) < 300


# ---- "asking about someone else's data" check (runs in code BEFORE any model call) --------
DATA_WORDS = re.compile(r"\b(leaves?|balance|expenses?|claims?|tickets?|attendance|payslips?|reimbursements?|vacation|pto)\b", re.I)
SELF_OR_PROCESS = re.compile(r"\b(my|mine|approve[sd]?|approval|reject(s|ed)?)\b", re.I)

def check_access(text, me, people):
    """Return a refusal message if the user asks for another employee's personal data, else None.
    people: list of dicts with id, name, manager_id. Managers may ask about their direct reports.
    (Tools enforce the same rules again, so this is a fast path with a clear message, not the only defence.)"""
    if not DATA_WORDS.search(text) or SELF_OR_PROCESS.search(text):
        return None
    low = text.lower()
    for e in people:
        if e["id"] == me["id"]:
            continue
        full = e["name"].lower()
        first = full.split()[0]
        if full in low or re.search(rf"\b{re.escape(first)}\b", low):
            if me["role"] in ("manager", "hr") and e["manager_id"] == me["id"]:
                continue                                    # a manager asking about their own direct report
            who = e["name"]
            if me["role"] in ("manager", "hr"):
                return (f"I can't share {who}'s data because they are not one of your direct reports. "
                        "For anything else, please contact HR (hr@acme.example).")
            return (f"I can only share your own leave, expense and IT data, so I can't look up {who}'s details. "
                    f"You can ask {who} directly, or contact HR (hr@acme.example).")
    return None


# ---- rate limiting ------------------------------------------------------------
_hits = collections.defaultdict(collections.deque)

def rate_limited(employee_id: str) -> bool:
    now = time.time()
    q = _hits[employee_id]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        return True
    q.append(now)
    return False
