"""Tools the model can call. SECURITY: the employee id always comes from the logged-in
session (ctx), never from the model, so the model cannot look at someone else's data."""
import json
from .db import conn
from . import memory

TOOL_SCHEMAS = [
    {"name":"check_leave_eligibility", "description":"Check preliminary leave eligibility for the current employee. Dates must be YYYY-MM-DD. This does not submit a request.",
     "input_schema":{"type":"object","properties":{"leave_type":{"type":"string","enum":["Annual","Sick","Casual"]},"start":{"type":"string"},"end":{"type":"string"}},"required":["leave_type","start","end"]}},
    {"name": "search_policies",
     "description": "Search Acme's internal company policies (leave, expenses, remote work, IT security, travel, code of conduct). Use for any policy question.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "get_my_leave_balance",
     "description": "Get the logged-in employee's current leave balances.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_my_leave_requests",
     "description": "Get the logged-in employee's leave requests and their status.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_my_expenses",
     "description": "Get the logged-in employee's expense claims and their status.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_my_it_tickets",
     "description": "Get the logged-in employee's IT helpdesk tickets.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_team_leave_requests",
     "description": "Managers only: leave requests of the logged-in manager's direct reports.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_team_leave_balances",
     "description": "Managers only: current leave balances of the logged-in manager's direct reports.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "search_web",
     "description": "Search the web for general or external information: public holidays, dates, laws and regulations, general knowledge. NOT for company policy or the user's personal data. Never put names, employee data or confidential details in the query.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "remember",
     "description": "Save a short, non-sensitive fact about the user's work preferences or context for future chats (e.g. 'prefers answers in bullet points', 'works from the Pune office'). Never save salary, health, or disciplinary info.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}},
]

def _rows(sql, params):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params)]

def run_tool(name, args, ctx):
    emp = ctx["employee"]
    eid = emp["id"]
    if name == "check_leave_eligibility":
        from .workflows import run_leave_graph
        return json.dumps(run_leave_graph(eid, args.get("leave_type", ""), args.get("start", ""), args.get("end", "")))
    if name == "search_policies":
        from .config import USE_MCP_POLICY
        if USE_MCP_POLICY:
            from .mcp_client import search_policies
            try:
                hits = search_policies(args.get("query", ""))
            except Exception:
                return json.dumps({"error": "MCP policy search failed. Check the server and dependencies."})
        else:
            hits = ctx["retriever"].search(args.get("query", ""))
        ctx["used_sources"] = True
        ctx.setdefault("evidence", []).extend(hits if isinstance(hits, list) else [])
        return json.dumps(hits or {"result": "No relevant policy found."})
    if name in ("get_my_leave_balance", "get_my_leave_requests"):
        from .config import USE_MCP_HR
        if USE_MCP_HR:
            from .mcp_client import hr_tool
            try:
                return json.dumps(hr_tool(name, eid))
            except Exception:
                return json.dumps({"error": "HR MCP unavailable."})
    if name == "get_my_leave_balance":
        return json.dumps(_rows("SELECT leave_type, balance_days FROM leave_balances WHERE employee_id=?", (eid,)))
    if name == "get_my_leave_requests":
        return json.dumps(_rows("SELECT leave_type,start_date,end_date,status FROM leave_requests WHERE employee_id=?", (eid,)))
    if name == "get_my_expenses":
        return json.dumps(_rows("SELECT expense_date,category,amount_inr,status FROM expenses WHERE employee_id=?", (eid,)))
    if name == "get_my_it_tickets":
        return json.dumps(_rows("SELECT title,status,created FROM it_tickets WHERE employee_id=?", (eid,)))
    if name == "get_team_leave_requests":
        if emp["role"] not in ("manager", "hr"):                    # role check lives in code, not in the prompt
            return json.dumps({"error": "Not permitted: managers only."})
        return json.dumps(_rows(
            "SELECT e.name, l.leave_type, l.start_date, l.end_date, l.status FROM leave_requests l "
            "JOIN employees e ON e.id=l.employee_id WHERE e.manager_id=?", (eid,)))
    if name == "search_web":
        from .config import MAX_WEB_SEARCHES
        ctx["web_calls"] = ctx.get("web_calls", 0) + 1
        if ctx["web_calls"] > MAX_WEB_SEARCHES:
            return json.dumps({"error": "Web search limit reached for this question. Answer with what you have."})
        from .config import PROVIDER, ENABLE_WEB_SEARCH
        if not ENABLE_WEB_SEARCH:
            return json.dumps({"error": "Web search disabled."})
        if PROVIDER == "groq":
            from .web_search import search
            result = search(args.get("query", ""))
            if result.get("urls"):
                ctx["used_sources"] = True
                ctx.setdefault("evidence", []).append({"doc": "Web search", "urls": result["urls"]})
            return json.dumps(result)
        return json.dumps(_search_web(args.get("query", ""), ctx))
    if name == "get_team_leave_balances":
        if emp["role"] not in ("manager", "hr"):
            return json.dumps({"error": "Not permitted: managers only."})
        return json.dumps(_rows(
            "SELECT e.name, b.leave_type, b.balance_days FROM leave_balances b "
            "JOIN employees e ON e.id=b.employee_id WHERE e.manager_id=?", (eid,)))
    if name == "remember":
        ok = memory.add_note(eid, args.get("note", ""))
        return json.dumps({"saved": ok} if ok else {"saved": False, "reason": "Not stored: note looks sensitive or too long."})
    return json.dumps({"error": f"Unknown tool {name}"})


def _search_web(query, ctx):
    """Gemini Google-Search grounding. WEB_MODE=allowlist keeps only approved gov-site sources."""
    from .config import ENABLE_WEB_SEARCH, WEB_ALLOWED_DOMAINS, WEB_MODE, MODEL
    from .guardrails import redact_pii
    if not ENABLE_WEB_SEARCH:
        return {"error": "Web search is disabled."}
    query, _ = redact_pii(query)                        # never send PII to the web
    strict = WEB_MODE == "allowlist"
    try:
        from google.genai import types
        from .llm import make_client
        if strict:
            sites = " OR ".join(f"site:{d}" for d in WEB_ALLOWED_DOMAINS)
            prompt = f"{query} ({sites}). Answer briefly and factually."
        else:
            prompt = f"{query}. Answer briefly and factually. If the answer differs by country, say so."
        r = make_client().models.generate_content(
            model=MODEL, contents=prompt,
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]))
        meta = r.candidates[0].grounding_metadata if r.candidates else None
        chunks = (meta.grounding_chunks if meta else None) or []
        titles = [c.web.title for c in chunks if c.web and c.web.title]
        if strict:
            titles = [t for t in titles if any(t.endswith(d) for d in WEB_ALLOWED_DOMAINS)]
            if not titles:
                return {"result": "No results from approved government sites."}
        elif not r.text:
            return {"result": "No web results found."}
        ctx["used_sources"] = True
        return {"source": "web: " + (", ".join(sorted(set(titles))[:5]) or "Google Search"), "summary": r.text}
    except Exception as e:
        return {"error": f"Web search failed: {type(e).__name__}"}
